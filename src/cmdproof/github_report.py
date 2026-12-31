"""GitHub reporting helpers for CmdProof scans.

Renders GitHub workflow annotations, Markdown job summaries and opt-in pull
request comments from a :class:`~cmdproof.models.ScanResult`. All command text
comes from scanned files and is treated as untrusted: it is escaped before it
is embedded in workflow commands or Markdown. Scanned commands are never
executed.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from cmdproof.models import Finding, ScanOccurrence, ScanResult, Severity, Status

SEVERITIES = ("info", "warning", "error")
_SEVERITY_RANK = {"info": 0, "warning": 1, "error": 2}

COMMENT_MARKER = "<!-- cmdproof:pr-summary -->"
MAX_COMMENT_FINDINGS = 25
MAX_COMMAND_CHARS = 300

Transport = Callable[[str, str, dict[str, str], "dict[str, Any] | None"], tuple[int, Any]]


def normalize_threshold(threshold: str) -> str:
    if threshold not in _SEVERITY_RANK:
        raise ValueError(f"unknown severity threshold {threshold!r}; expected one of {', '.join(SEVERITIES)}")
    return threshold


def finding_meets_threshold(finding: Finding, threshold: str = "info") -> bool:
    normalize_threshold(threshold)
    return _SEVERITY_RANK[finding.severity.value] >= _SEVERITY_RANK[threshold]


def occurrence_findings(occ: ScanOccurrence, threshold: str = "info") -> list[Finding]:
    return [f for f in occ.findings if finding_meets_threshold(f, threshold)]


def occurrence_is_blocking(occ: ScanOccurrence, threshold: str = "info") -> bool:
    """Return True if this occurrence should fail the job under blocking policies.

    Only findings at or above ``threshold`` count. An INVALID/UNVERIFIED
    occurrence with no findings at all still blocks (defensive fallback).
    """
    if occ.status not in (Status.INVALID, Status.UNVERIFIED):
        return False
    if not occ.findings:
        return True
    return any(finding_meets_threshold(f, threshold) for f in occ.findings)


# ---------------------------------------------------------------------------
# escaping helpers (untrusted scanned content)
# ---------------------------------------------------------------------------


def _strip_controls(text: str) -> str:
    return "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32).replace("\r\n", "\n").replace("\r", "\n")


def github_escape_data(value: str) -> str:
    """Escape workflow-command message data (GitHub runner rules)."""
    return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def github_escape_property(value: str) -> str:
    """Escape a workflow-command property value."""
    return github_escape_data(value).replace(":", "%3A").replace(",", "%2C")


def _one_line(text: str) -> str:
    return " ".join(_strip_controls(text).split())


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(1, limit - 12)].rstrip() + " … [truncated]"


def _sanitize_untrusted(text: str) -> str:
    cleaned = _strip_controls(text).replace("\x00", "")
    # Never let scanned content reproduce our dedupe marker verbatim.
    while COMMENT_MARKER in cleaned:
        cleaned = cleaned.replace(COMMENT_MARKER, "[cmdproof-marker-removed]")
    return cleaned


def _md_text(text: str) -> str:
    """Escape untrusted text used outside code fences/spans."""
    return html.escape(_one_line(text), quote=False)


def _longest_backtick_run(text: str) -> int:
    best = 0
    run = 0
    for ch in text:
        if ch == "`":
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def _inline_code(text: str, limit: int = 200) -> str:
    raw = _truncate(_one_line(_sanitize_untrusted(text)), limit)
    if not raw:
        return "`(empty)`"
    fence = "`" * (_longest_backtick_run(raw) + 1)
    pad = " " if raw.startswith("`") or raw.endswith("`") else ""
    return f"{fence}{pad}{raw}{pad}{fence}"


def _code_block(text: str) -> str:
    clean = _sanitize_untrusted(text)
    if len(clean) > MAX_COMMAND_CHARS:
        clean = _truncate(clean, MAX_COMMAND_CHARS)
    fence = "`" * max(3, _longest_backtick_run(clean) + 1)
    return f"{fence}bash\n{clean}\n{fence}"


# ---------------------------------------------------------------------------
# annotations
# ---------------------------------------------------------------------------


def _annotation_level(finding: Finding) -> str:
    if finding.severity == Severity.ERROR:
        return "error"
    if finding.severity == Severity.WARNING:
        return "warning"
    return "notice"


def _annotation_message(occ: ScanOccurrence, finding: Finding) -> str:
    command = _truncate(_one_line(_sanitize_untrusted(occ.command)), MAX_COMMAND_CHARS)
    parts = [f"Command: {command}", f"Problem: {_one_line(finding.message)}"]
    correction = corrected_command(occ.command, finding)
    if correction:
        parts.append(f"Suggested correction: {_one_line(correction)}")
    elif finding.suggestion:
        parts.append(f"Suggested correction: {_one_line(finding.suggestion)}")
    parts.append(f"Evidence: {evidence_summary(finding)}")
    return " | ".join(parts)


def evidence_summary(finding: Finding) -> str:
    """Human-readable evidence string derived from the finding's evidence block."""
    ev = finding.evidence
    name = (ev.spec_name or "").strip()
    version = (ev.spec_version or "").strip()
    if name:
        label = f"Verified {name} {version} command specification".replace("  ", " ")
        ref = (ev.reference or "").strip()
        return f"{label} ({ref})" if ref else label
    ref = (ev.reference or "").strip()
    if ref:
        return ref
    return ev.source.value if ev.source else "none"


def render_annotations(scan: ScanResult, *, threshold: str = "info") -> list[str]:
    """Render GitHub Actions workflow commands (one per qualifying finding)."""
    normalize_threshold(threshold)
    lines: list[str] = []
    for occ in scan.occurrences:
        if occ.status not in (Status.INVALID, Status.UNVERIFIED) or occ.line <= 0:
            continue
        for finding in occurrence_findings(occ, threshold):
            props = (
                f"file={github_escape_property(occ.file)},"
                f"line={occ.line},col=1,"
                f"title={github_escape_property('CmdProof ' + finding.code.value)}"
            )
            message = github_escape_data(_annotation_message(occ, finding))
            lines.append(f"::{_annotation_level(finding)} {props}::{message}")
    return lines


# ---------------------------------------------------------------------------
# Markdown reports
# ---------------------------------------------------------------------------


def corrected_command(command: str, finding: Finding) -> str | None:
    """Best-effort corrected command when a single-token suggestion is unambiguous."""
    token = finding.token
    suggestion = finding.suggestion
    if not token or not suggestion:
        return None
    if command.count(token) != 1:
        return None
    return command.replace(token, suggestion, 1)


def _evidence_line(finding: Finding) -> str:
    summary = _md_text(evidence_summary(finding))
    src = finding.evidence.source.value if finding.evidence.source else ""
    if src and src != "none":
        return f"{summary} (source: {_md_text(src)})"
    return summary


def _render_markdown(
    scan: ScanResult,
    *,
    threshold: str,
    title: str,
    include_marker: bool,
    max_items: int,
    report_kind: str,
) -> str:
    normalize_threshold(threshold)
    invalid = sum(1 for o in scan.occurrences if o.status == Status.INVALID)
    unverified = sum(1 for o in scan.occurrences if o.status == Status.UNVERIFIED)
    valid = sum(1 for o in scan.occurrences if o.status == Status.VALID)
    reported: list[tuple[ScanOccurrence, Finding]] = []
    for occ in scan.occurrences:
        if occ.status not in (Status.INVALID, Status.UNVERIFIED):
            continue
        for finding in occurrence_findings(occ, threshold):
            reported.append((occ, finding))
    blocking = scan.policy in ("block-invalid", "block-unverified")
    mode = "blocking" if blocking else "report-only"
    lines: list[str] = []
    if include_marker:
        lines += [COMMENT_MARKER, ""]
    lines.append(f"## {title}")
    lines.append("")
    lines.append(
        f"**Status:** `{scan.status.value}` · **Policy:** `{scan.policy}` ({mode}) · "
        f"**Threshold:** `{threshold}` · **Files scanned:** {scan.files_scanned} · "
        f"**Occurrences:** {len(scan.occurrences)} (valid {valid}, invalid {invalid}, unverified {unverified})"
    )
    lines.append("")
    if not reported:
        lines.append(f"No invalid or unverified commands at or above the `{threshold}` severity threshold.")
    else:
        shown = reported[:max_items]
        lines.append(f"CmdProof found **{len(reported)}** finding(s) in **{len({id(o) for o, _ in reported})}** command(s).")
        lines.append("")
        for occ, finding in shown:
            location = f"{_inline_code(occ.file)}:{occ.line}"
            status = occ.status.value if occ.status else "UNKNOWN"
            lines.append(f"### {location} — {status}")
            lines.append("")
            lines.append(_code_block(occ.command))
            lines.append("")
            lines.append(f"- **Problem:** {_md_text(finding.message)} ({_inline_code(finding.code.value, 60)})")
            correction = corrected_command(occ.command, finding)
            if correction:
                lines.append(f"- **Suggested correction:** {_inline_code(correction, MAX_COMMAND_CHARS)}")
            elif finding.suggestion:
                lines.append(f"- **Suggested correction:** {_inline_code(finding.suggestion, 120)}")
            lines.append(f"- **Evidence:** {_evidence_line(finding)}")
            lines.append("")
        remaining = len(reported) - len(shown)
        if remaining > 0:
            lines.append(f"_… and {remaining} more finding(s). Run CmdProof locally for the full list._")
            lines.append("")
    lines.append(f"_CmdProof {scan.tool_version} — commands are validated statically and are never executed._")
    return "\n".join(lines).rstrip() + "\n"


def render_pr_comment(scan: ScanResult, *, threshold: str = "info", max_items: int = MAX_COMMENT_FINDINGS) -> str:
    """Render an opt-in pull request comment body (deterministic, marker-wrapped)."""
    return _render_markdown(
        scan,
        threshold=threshold,
        title="CmdProof validation report",
        include_marker=True,
        max_items=max_items,
        report_kind="pr",
    )


def render_job_summary(scan: ScanResult, *, threshold: str = "info", max_items: int = 50) -> str:
    """Render a GitHub job summary (``$GITHUB_STEP_SUMMARY``) Markdown body."""
    return _render_markdown(
        scan,
        threshold=threshold,
        title="CmdProof scan summary",
        include_marker=False,
        max_items=max_items,
        report_kind="summary",
    )


# ---------------------------------------------------------------------------
# PR comment posting (opt-in)
# ---------------------------------------------------------------------------


@dataclass
class CommentOutcome:
    action: str  # created | updated | skipped | failed
    status_code: int | None
    comment_id: int | None = None
    detail: str = ""


def _urllib_transport(method: str, url: str, headers: dict[str, str], payload: dict[str, Any] | None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https API URL from env/arg
            raw = response.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                body = raw[:500]
            return response.status, body
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            body = raw[:500]
        return exc.code, body


def _api_error_detail(body: Any) -> str:
    if isinstance(body, dict):
        message = body.get("message")
        if message:
            return str(message)[:200]
    if isinstance(body, str):
        return body[:200]
    return ""


def post_or_update_pr_comment(
    body: str,
    *,
    token: str,
    repo: str,
    pr_number: int,
    api_url: str = "https://api.github.com",
    marker: str = COMMENT_MARKER,
    transport: Transport | None = None,
    max_pages: int = 10,
) -> CommentOutcome:
    """Create or update the single CmdProof comment on a pull request.

    Requires a token with permission to write pull request comments. Failures
    (including read-only tokens on fork pull requests) are reported as an
    outcome instead of raising so the calling scan keeps its own exit code.
    """
    if not token:
        return CommentOutcome("skipped", None, None, "no GitHub token available")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo or ""):
        return CommentOutcome("skipped", None, None, "GITHUB_REPOSITORY is missing or invalid")
    if not isinstance(pr_number, int) or pr_number <= 0:
        return CommentOutcome("skipped", None, None, "pull request number is missing")
    if marker not in body:
        return CommentOutcome("failed", None, None, "comment body is missing its dedupe marker")
    base = api_url.rstrip("/")
    transport = transport or _urllib_transport
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "cmdproof",
        "Content-Type": "application/json",
    }
    existing_id: int | None = None
    try:
        for page in range(1, max_pages + 1):
            url = f"{base}/repos/{repo}/issues/{pr_number}/comments?per_page=100&page={page}"
            status, data = transport("GET", url, headers, None)
            if status != 200:
                detail = _api_error_detail(data)
                if status in (401, 403, 404, 422):
                    return CommentOutcome(
                        "skipped",
                        status,
                        None,
                        f"GitHub denied comment access (HTTP {status}). PR comments are opt-in and need "
                        "`pull-requests: write`; fork pull requests receive a read-only token."
                        + (f" ({detail})" if detail else ""),
                    )
                return CommentOutcome("failed", status, None, f"listing comments failed: HTTP {status} {detail}".strip())
            if not isinstance(data, list):
                break
            for item in data:
                if isinstance(item, dict) and marker in str(item.get("body") or ""):
                    cid = item.get("id")
                    if isinstance(cid, int):
                        existing_id = cid
                        break
            if existing_id is not None or len(data) < 100:
                break
        if existing_id is not None:
            status, data = transport(
                "PATCH", f"{base}/repos/{repo}/issues/comments/{existing_id}", headers, {"body": body}
            )
            if status == 200:
                return CommentOutcome("updated", status, existing_id, "existing CmdProof comment updated")
            detail = _api_error_detail(data)
            return CommentOutcome("failed", status, existing_id, f"updating comment failed: HTTP {status} {detail}".strip())
        status, data = transport("POST", f"{base}/repos/{repo}/issues/{pr_number}/comments", headers, {"body": body})
        if status == 201:
            cid = data.get("id") if isinstance(data, dict) else None
            return CommentOutcome("created", status, cid if isinstance(cid, int) else None, "CmdProof comment created")
        detail = _api_error_detail(data)
        if status in (401, 403, 404, 422):
            return CommentOutcome(
                "skipped",
                status,
                None,
                f"GitHub denied comment creation (HTTP {status}). PR comments are opt-in and need "
                "`pull-requests: write`; fork pull requests receive a read-only token."
                + (f" ({detail})" if detail else ""),
            )
        return CommentOutcome("failed", status, None, f"creating comment failed: HTTP {status} {detail}".strip())
    except Exception as exc:  # network/TLS/timeout - never break the scan because of reporting
        return CommentOutcome("failed", None, None, f"comment request failed: {type(exc).__name__}: {exc}")


def github_pr_number(event_path: str | os.PathLike[str] | None = None) -> int | None:
    """Extract the pull request number from the GitHub Actions event payload."""
    raw_path = event_path or os.environ.get("GITHUB_EVENT_PATH")
    if not raw_path:
        return None
    try:
        data = json.loads(Path(raw_path).read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    pr = data.get("pull_request")
    if isinstance(pr, dict):
        num = pr.get("number") or data.get("number")
        if isinstance(num, int) and num > 0:
            return num
    if "pull_request" in data or "issue" in data:
        num = data.get("number")
        if isinstance(num, int) and num > 0:
            return num
    return None


def append_job_summary(markdown: str, *, env: dict[str, str] | None = None) -> bool:
    """Append Markdown to ``$GITHUB_STEP_SUMMARY``; returns False if unavailable."""
    env = env if env is not None else dict(os.environ)
    target = env.get("GITHUB_STEP_SUMMARY")
    if not target:
        return False
    try:
        with open(target, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(markdown)
            if not markdown.endswith("\n"):
                fh.write("\n")
        return True
    except OSError:
        return False
