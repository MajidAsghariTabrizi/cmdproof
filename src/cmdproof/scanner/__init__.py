"""Static repository scanner.

Extracts candidate CLI invocations from documentation, scripts and CI files
and validates them with the same engine used by ``cmdproof check``. Scanned
files are only ever read as data; nothing is executed.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from cmdproof._version import __version__
from cmdproof.github_report import normalize_threshold, occurrence_is_blocking
from cmdproof.limits import MAX_SCAN_FILE_BYTES, MAX_SCAN_FILES
from cmdproof.models import ScanOccurrence, ScanResult, Status, ValidationResult
from cmdproof.parser import parse_command
from cmdproof.registry import SpecStore, get_default_store
from cmdproof.validator import validate_argv_vector, validate_command_text

Policy = str
POLICIES = ("off", "warn", "block-invalid", "block-unverified")

MD_LANGS = {"bash", "sh", "shell", "zsh", "console", "shellsession", "sh-session", "terminal"}
SHELL_SUFFIXES = {".sh", ".bash", ".zsh", ".ksh"}
MD_SUFFIXES = {".md", ".markdown", ".mdx"}
YAML_SUFFIXES = {".yml", ".yaml"}

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "dist", "build", "__pycache__",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".idea", ".next", ".nuxt", "target",
    "vendor", "site-packages", ".cmdproof-cache",
}

SENSITIVE_PATTERNS = (
    re.compile(r"(^|/)\.env(\.|$)", re.I),
    re.compile(r"(^|/)id_(rsa|dsa|ecdsa|ed25519)", re.I),
    re.compile(r"\.(pem|key|p12|pfx|keystore)$", re.I),
    re.compile(r"(^|/)(\.npmrc|\.pypirc|\.netrc|credentials|secrets?\.(json|ya?ml|txt))$", re.I),
    re.compile(r"(^|/)\.ssh/", re.I),
    re.compile(r"(^|/)\.aws/", re.I),
)

# Documentation template placeholders (e.g. tldr's ``{{path/to/file}}``) are not
# runnable commands; they are recorded as skipped instead of validated.
PLACEHOLDER_RE = re.compile(r"\{\{[^{}]+\}\}")

# Console snippets mix commands with program output. These patterns recognise
# common output lines so they are not validated as if they were commands.
_PROMPT_RE = re.compile(r"^(\$|>|%)\s+(.*)$")
_LOG_OUTPUT_RE = re.compile(r"^(npm|pnpm|yarn)\s+(ERR!|WARN|notice|info|http|verb|silly|timing|error|warn)(?:\s|$)")
_OUTPUT_LABEL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 _./()-]{0,40}:\s{2,}\S")

# Repository-level evidence that a pytest project can define or load custom
# plugin options (``pytest_addoption``, ``pytest_plugins = [...]`` or a
# ``pytest11`` entry point). When present, unknown pytest options are reported
# as UNVERIFIED instead of INVALID.
PYTEST_PLUGIN_EVIDENCE_RE = re.compile(r"pytest_addoption|pytest_plugins\s*=|\[pytest11\]")
PYTEST_CONTEXT_FILES = ("conftest.py", "pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini")

# Shell builtins and ubiquitous utilities that are not CLIs with specifications.
# They are skipped so the scan focuses on commands CmdProof can actually verify.
SKIPPED_BUILTINS = {
    "cd", "echo", "printf", "set", "export", "unset", "source", ".", "eval", "exec", "exit", "return",
    "true", "false", "test", "[", "[[", "]]", "read", "local", "declare", "typeset", "readonly", "shift",
    "trap", "wait", "if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case",
    "esac", "in", "function", "select", "break", "continue", "alias", "unalias", "umask", "ulimit",
    "pwd", "jobs", "fg", "bg", "pushd", "popd", "dirs", "type", "hash", "let", "mkdir", "rm", "rmdir",
    "cp", "mv", "ln", "ls", "cat", "touch", "chmod", "chown", "chgrp", "find", "grep", "egrep", "fgrep",
    "sed", "awk", "sort", "uniq", "head", "tail", "wc", "cut", "tr", "tee", "xargs", "basename",
    "dirname", "realpath", "readlink", "mktemp", "sleep", "date", "which", "whoami", "id", "uname",
    "hostname", "curl", "wget", "tar", "zip", "unzip", "gzip", "gunzip", "diff", "patch", "jq", "yq",
    "apt", "apt-get", "apk", "brew", "yum", "dnf", "pacman", "choco", "winget", "npx", "corepack",
    "pip", "pip3", "pipx", "make", "cmake", "ssh", "scp", "rsync", "openssl", "gpg",
    "echo.", "write-host", "write-output", "get-childitem", "get-content", "set-location",
}


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Compile a gitignore-like glob (``*``, ``**``, ``?``, ``[...]``) for repo-relative POSIX paths."""
    pat = pattern.strip().replace("\\", "/")
    while pat.startswith("./"):
        pat = pat[2:]
    anchored = pat.startswith("/")
    if anchored:
        pat = pat[1:]
    pat = pat.rstrip("/")
    if not pat:
        return re.compile(r"(?!x)x")
    out: list[str] = []
    i = 0
    while i < len(pat):
        ch = pat[i]
        if ch == "*":
            if i + 1 < len(pat) and pat[i + 1] == "*":
                if i + 2 < len(pat) and pat[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                    continue
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
            i += 1
            continue
        if ch == "?":
            out.append("[^/]")
            i += 1
            continue
        if ch == "[":
            end = pat.find("]", i + 1)
            if end != -1:
                cls = pat[i + 1 : end]
                if cls.startswith("!"):
                    cls = "^" + cls[1:]
                out.append("[" + cls + "]")
                i = end + 1
                continue
        out.append(re.escape(ch))
        i += 1
    core = "".join(out)
    prefix = r"(?:.*/)?" if (not anchored and "/" not in pat) else ""
    return re.compile(rf"^{prefix}{core}(?:/.*)?$")


def compile_excludes(patterns: Sequence[str] | None) -> list[re.Pattern[str]]:
    if not patterns:
        return []
    if isinstance(patterns, str):
        patterns = [patterns]
    compiled: list[re.Pattern[str]] = []
    for raw in patterns:
        for piece in str(raw).splitlines():
            piece = piece.strip()
            if piece and not piece.startswith("#"):
                compiled.append(_glob_to_regex(piece))
    return compiled


def path_is_excluded(rel: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return any(rx.match(rel) for rx in patterns)


@dataclass
class Candidate:
    file: str
    line: int
    source: str
    command: str | None = None
    argv: list[str] | None = None


def classify_file(path: Path) -> str | None:
    name = path.name
    low = name.lower()
    if low in ("makefile", "gnumakefile") or low.endswith(".mk"):
        return "makefile"
    if low == "dockerfile" or low.startswith("dockerfile.") or low.endswith(".dockerfile"):
        return "dockerfile"
    parts = [p.lower() for p in path.parts]
    if low.endswith((".yml", ".yaml")) and ".github" in parts and "workflows" in parts:
        return "github-actions"
    if low == ".gitlab-ci.yml":
        return "gitlab-ci"
    if re.match(r"^(docker-)?compose([.-].*)?\.ya?ml$", low):
        return "compose"
    suffix = path.suffix.lower()
    if suffix in SHELL_SUFFIXES:
        return "shell"
    if suffix in MD_SUFFIXES:
        return "markdown"
    return None


def _join_continuations(lines: list[str]) -> list[tuple[int, str]]:
    """Join backslash-continued lines. Returns (first_line_number, text)."""
    out: list[tuple[int, str]] = []
    buf = ""
    start = 0
    for idx, raw in enumerate(lines, start=1):
        line = raw.rstrip("\n")
        if buf:
            buf += " " + line.strip()
        else:
            buf = line
            start = idx
        if buf.endswith("\\"):
            buf = buf[:-1].rstrip()
            continue
        out.append((start, buf))
        buf = ""
    if buf:
        out.append((start, buf))
    return out


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _extract_markdown(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    in_fence = False
    lang = ""
    block: list[tuple[int, str]] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        m = re.match(r"^(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)", stripped)
        if m:
            if not in_fence:
                in_fence = True
                lang = m.group(2).lower()
                block = []
            else:
                if lang in MD_LANGS:
                    out.extend(_extract_console_block(block, rel, "markdown"))
                in_fence = False
                lang = ""
            continue
        if in_fence:
            block.append((idx, line))
    return out


def _extract_console_block(block: list[tuple[int, str]], rel: str, source: str) -> list[Candidate]:
    out: list[Candidate] = []
    cleaned: list[tuple[int, str]] = []
    indents = [len(raw) - len(raw.lstrip(" \t")) for _, raw in block if raw.strip()]
    base_indent = min(indents) if indents else 0
    prev_continues = False
    for ln, raw in block:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        prompt = _PROMPT_RE.match(s)
        indent = len(raw) - len(raw.lstrip(" \t"))
        if prompt:
            s = prompt.group(2).strip()
            if not s:
                continue
        else:
            if not prev_continues and indent >= base_indent + 2:
                # Indented prose/help text inside a fenced block (e.g. captured
                # man-page or --help output) is not a command; continuation
                # lines of a backslash-continued command are still kept.
                continue
            if (
                _LOG_OUTPUT_RE.match(s)
                or _OUTPUT_LABEL_RE.match(s)
                or len(re.split(r"\s{2,}", s)) >= 3
            ):
                # Program output inside a console snippet: tool log prefixes,
                # aligned "Key:            value" labels (docker version output)
                # or column-aligned table rows (npm outdated, attestation tables).
                prev_continues = s.endswith("\\")
                continue
        cleaned.append((ln, s))
        prev_continues = s.endswith("\\")
    # join continuations while preserving line numbers
    buf = ""
    start = 0
    for ln, s in cleaned:
        if buf:
            buf += " " + s
        else:
            buf = s
            start = ln
        if buf.endswith("\\"):
            buf = buf[:-1].rstrip()
            continue
        out.append(Candidate(file=rel, line=start, source=source, command=buf))
        buf = ""
    if buf:
        out.append(Candidate(file=rel, line=start, source=source, command=buf))
    return out


def _extract_shell(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    raw_lines = text.splitlines()
    joined = _join_continuations(raw_lines)
    for ln, line in joined:
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("#!"):
            continue
        out.append(Candidate(file=rel, line=ln, source="shell", command=s))
    return out


def _extract_makefile(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    lines = text.splitlines()
    # join recipe continuations
    i = 0
    while i < len(lines):
        line = lines[i]
        start = i + 1
        if line.startswith("\t"):
            buf = line[1:]
            while buf.rstrip().endswith("\\") and i + 1 < len(lines):
                i += 1
                buf = buf.rstrip()[:-1].rstrip() + " " + lines[i].strip()
            i += 1
            cmd = buf.lstrip()
            while cmd and cmd[0] in "@-+":
                cmd = cmd[1:].lstrip()
            if cmd and not cmd.startswith("#"):
                out.append(Candidate(file=rel, line=start, source="makefile", command=cmd))
        else:
            i += 1
    return out


def _strip_run_flags(cmd: str) -> str:
    while cmd.startswith("--"):
        parts = cmd.split(None, 1)
        flag = parts[0]
        if "=" in flag or flag in ("--mount", "--network", "--security", "--device", "--cap-add"):
            # flags with separate values are rare on RUN; keep simple
            cmd = parts[1] if len(parts) > 1 else ""
        else:
            break
    return cmd.strip()


def _extract_dockerfile(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    joined = _join_continuations(text.splitlines())
    for ln, raw in joined:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper.startswith("RUN "):
            rest = line[4:].strip()
            rest = _strip_run_flags(rest)
            if rest.startswith("["):
                try:
                    arr = json.loads(rest)
                    if isinstance(arr, list) and all(isinstance(x, str) for x in arr) and arr:
                        out.append(Candidate(file=rel, line=ln, source="dockerfile", argv=arr))
                        continue
                except json.JSONDecodeError:
                    pass
            out.append(Candidate(file=rel, line=ln, source="dockerfile", command=rest))
        elif upper.startswith(("CMD ", "ENTRYPOINT ")):
            rest = line.split(None, 1)[1].strip()
            if rest.startswith("["):
                try:
                    arr = json.loads(rest)
                    if isinstance(arr, list) and arr and all(isinstance(x, str) for x in arr):
                        out.append(Candidate(file=rel, line=ln, source="dockerfile", argv=arr))
                except json.JSONDecodeError:
                    pass
    return out


def _extract_compose(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^(\s*)(command|entrypoint):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        indent = len(m.group(1))
        value = m.group(3).strip()
        lineno = i + 1
        if value in ("|", ">", "|-", ">-"):
            i += 1
            block: list[str] = []
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
                block.append(lines[i].strip())
                i += 1
            if block:
                out.append(Candidate(file=rel, line=lineno, source="compose", command=" ".join(block)))
            continue
        if value.startswith("["):
            try:
                arr = json.loads(value)
                if isinstance(arr, list) and arr and all(isinstance(x, str) for x in arr):
                    out.append(Candidate(file=rel, line=lineno, source="compose", argv=arr))
            except json.JSONDecodeError:
                pass
            i += 1
            continue
        if value:
            out.append(Candidate(file=rel, line=lineno, source="compose", command=_strip_quotes(value)))
            i += 1
            continue
        # block list
        i += 1
        items: list[str] = []
        while i < len(lines):
            nxt = lines[i]
            if not nxt.strip():
                i += 1
                continue
            ni = len(nxt) - len(nxt.lstrip())
            if ni <= indent:
                break
            sm = re.match(r"^\s*-\s*(.*)$", nxt)
            if not sm:
                break
            items.append(_strip_quotes(sm.group(1)))
            i += 1
        if items:
            out.append(Candidate(file=rel, line=lineno, source="compose", argv=items))
    return out


def _extract_github_actions(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^(\s*)(?:-\s+)?run:\s*(.*)$", line)
        if not m:
            i += 1
            continue
        indent = len(m.group(1))
        value = m.group(2).strip()
        lineno = i + 1
        if value in ("|", ">", "|-", ">-", "|+", ">+") or value == "":
            i += 1
            block: list[tuple[int, str]] = []
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block.append((i + 1, ""))
                    i += 1
                    continue
                ni = len(nxt) - len(nxt.lstrip())
                if ni <= indent:
                    break
                block.append((i + 1, nxt.strip()))
                i += 1
            out.extend(_extract_console_block(block, rel, "github-actions"))
            continue
        if value.startswith(("|", ">")):
            # e.g. `run: |` with trailing comment
            i += 1
            block = []
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block.append((i + 1, ""))
                    i += 1
                    continue
                ni = len(nxt) - len(nxt.lstrip())
                if ni <= indent:
                    break
                block.append((i + 1, nxt.strip()))
                i += 1
            out.extend(_extract_console_block(block, rel, "github-actions"))
            continue
        out.append(Candidate(file=rel, line=lineno, source="github-actions", command=_strip_quotes(value)))
        i += 1
    return out


def _extract_gitlab_ci(text: str, rel: str) -> list[Candidate]:
    out: list[Candidate] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^(\s*)(script|before_script|after_script):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        indent = len(m.group(1))
        value = m.group(3).strip()
        lineno = i + 1
        if value and value not in ("|", ">", "|-", ">-"):
            if value.startswith("["):
                try:
                    arr = json.loads(value)
                    if isinstance(arr, list) and all(isinstance(x, str) for x in arr):
                        for item in arr:
                            out.append(Candidate(file=rel, line=lineno, source="gitlab-ci", command=item))
                except json.JSONDecodeError:
                    pass
            else:
                out.append(Candidate(file=rel, line=lineno, source="gitlab-ci", command=_strip_quotes(value)))
            i += 1
            continue
        if value in ("|", ">", "|-", ">-"):
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    i += 1
                    continue
                ni = len(nxt) - len(nxt.lstrip())
                if ni <= indent:
                    break
                out.append(Candidate(file=rel, line=i + 1, source="gitlab-ci", command=nxt.strip()))
                i += 1
            continue
        # block list of commands
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if not nxt.strip() or nxt.lstrip().startswith("#"):
                i += 1
                continue
            ni = len(nxt) - len(nxt.lstrip())
            if ni <= indent:
                break
            sm = re.match(r"^\s*-\s+(.*)$", nxt)
            if not sm:
                break
            item = _strip_quotes(sm.group(1))
            if item in ("|", ">", "|-", ">-"):
                item_indent = ni
                i += 1
                while i < len(lines):
                    sub = lines[i]
                    if not sub.strip():
                        i += 1
                        continue
                    si = len(sub) - len(sub.lstrip())
                    if si <= item_indent:
                        break
                    out.append(Candidate(file=rel, line=i + 1, source="gitlab-ci", command=sub.strip()))
                    i += 1
                continue
            out.append(Candidate(file=rel, line=i + 1, source="gitlab-ci", command=item))
            i += 1
    return out


def extract_candidates(kind: str, text: str, rel: str) -> list[Candidate]:
    if kind == "markdown":
        return _extract_markdown(text, rel)
    if kind == "shell":
        return _extract_shell(text, rel)
    if kind == "makefile":
        return _extract_makefile(text, rel)
    if kind == "dockerfile":
        return _extract_dockerfile(text, rel)
    if kind == "compose":
        return _extract_compose(text, rel)
    if kind == "github-actions":
        return _extract_github_actions(text, rel)
    if kind == "gitlab-ci":
        return _extract_gitlab_ci(text, rel)
    return []


def _first_token(command: str) -> str:
    try:
        parsed = parse_command(command)
    except Exception:
        return ""
    if parsed.issues or not parsed.argv:
        return ""
    exe = parsed.argv[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    for suf in (".exe", ".cmd", ".bat"):
        if exe.endswith(suf):
            exe = exe[: -len(suf)]
    return exe


def _is_builtin_candidate(cand: Candidate) -> bool:
    if cand.argv:
        exe = cand.argv[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    elif cand.command:
        exe = _first_token(cand.command)
    else:
        return True
    for suf in (".exe", ".cmd", ".bat"):
        if exe.endswith(suf):
            exe = exe[: -len(suf)]
    return exe in SKIPPED_BUILTINS


def _validate_candidate(
    cand: Candidate,
    *,
    store: SpecStore,
    target_version: str | None,
    extension_context: bool = False,
) -> tuple[ValidationResult | None, str | None]:
    if cand.argv:
        result = validate_argv_vector(cand.argv, target_version=target_version, store=store, extension_context=extension_context)
    elif cand.command:
        result = validate_command_text(cand.command, target_version=target_version, store=store, extension_context=extension_context)
    else:
        return None, "empty"
    if result.status == Status.UNSUPPORTED:
        return None, "unsupported-syntax"
    return result, None


def scan_file(
    path: Path,
    *,
    root: Path,
    store: SpecStore,
    policy: str = "block-invalid",
    target_version: str | None = None,
    include_builtins: bool = False,
    extension_context: bool | None = None,
) -> tuple[list[ScanOccurrence], dict[str, int]]:
    """Scan one file. ``path`` must already be validated to be inside ``root``."""
    rel = path.relative_to(root).as_posix()
    kind = classify_file(path)
    counts: dict[str, int] = {}
    occurrences: list[ScanOccurrence] = []
    if kind is None:
        return occurrences, counts
    try:
        size = path.stat().st_size
    except OSError:
        return occurrences, counts
    if size > MAX_SCAN_FILE_BYTES:
        occurrences.append(ScanOccurrence(file=rel, line=0, source=kind, command="", skipped_reason="file-too-large"))
        counts["skipped_file_too_large"] = 1
        return occurrences, counts
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return occurrences, counts
    if extension_context is None:
        extension_context = bool(PYTEST_PLUGIN_EVIDENCE_RE.search(text))
    for cand in extract_candidates(kind, text, rel):
        command_text = cand.command if cand.command is not None else " ".join(cand.argv or [])
        if not command_text.strip():
            continue
        if PLACEHOLDER_RE.search(command_text):
            occurrences.append(ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, skipped_reason="placeholder-template"))
            counts["skipped_placeholder"] = counts.get("skipped_placeholder", 0) + 1
            continue
        if _is_builtin_candidate(cand):
            if include_builtins:
                occurrences.append(ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, skipped_reason="shell-builtin-or-utility"))
            counts["skipped_builtin"] = counts.get("skipped_builtin", 0) + 1
            continue
        result, skip = _validate_candidate(cand, store=store, target_version=target_version, extension_context=extension_context)
        if skip:
            occurrences.append(ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, skipped_reason=skip))
            counts["skipped_unsupported_syntax"] = counts.get("skipped_unsupported_syntax", 0) + 1
            continue
        assert result is not None
        occurrences.append(
            ScanOccurrence(
                file=rel,
                line=cand.line,
                source=cand.source,
                command=command_text,
                status=result.status,
                findings=result.findings,
            )
        )
        counts[result.status.value.lower()] = counts.get(result.status.value.lower(), 0) + 1
    return occurrences, counts


def _is_sensitive(rel_parts: Iterable[str]) -> bool:
    joined = "/".join(rel_parts)
    return any(p.search(joined) for p in SENSITIVE_PATTERNS)


def _scan_one_path(
    base: Path,
    *,
    root: Path,
    store: SpecStore,
    include_builtins: bool,
    target_version: str | None,
    counts: dict[str, int],
    occurrences: list[ScanOccurrence],
    files_scanned: list[int],
    excludes: Sequence[re.Pattern[str]] = (),
    changed_files: set[str] | None = None,
    extension_context: bool = False,
) -> None:
    if base.is_symlink():
        counts["skipped_symlink"] = counts.get("skipped_symlink", 0) + 1
        return
    if base.is_file():
        rel = base.relative_to(root).as_posix()
        if path_is_excluded(rel, excludes):
            counts["skipped_excluded"] = counts.get("skipped_excluded", 0) + 1
            return
        if changed_files is not None and rel not in changed_files:
            counts["skipped_not_changed"] = counts.get("skipped_not_changed", 0) + 1
            return
        rel_parts = base.relative_to(root).parts
        if _is_sensitive(rel_parts):
            counts["skipped_sensitive"] = counts.get("skipped_sensitive", 0) + 1
            return
        if classify_file(base) is None:
            return
        if files_scanned[0] >= MAX_SCAN_FILES:
            counts["limit_reached"] = 1
            return
        files_scanned[0] += 1
        occ, c = scan_file(base, root=root, store=store, target_version=target_version, include_builtins=include_builtins, extension_context=extension_context)
        occurrences.extend(occ)
        for k, v in c.items():
            counts[k] = counts.get(k, 0) + v
        return
    if base.is_dir():
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not (Path(dirpath) / d).is_symlink())
            for fn in sorted(filenames):
                p = Path(dirpath) / fn
                if p.is_symlink():
                    counts["skipped_symlink"] = counts.get("skipped_symlink", 0) + 1
                    continue
                rel = p.relative_to(root).as_posix()
                if path_is_excluded(rel, excludes):
                    counts["skipped_excluded"] = counts.get("skipped_excluded", 0) + 1
                    continue
                if changed_files is not None and rel not in changed_files:
                    counts["skipped_not_changed"] = counts.get("skipped_not_changed", 0) + 1
                    continue
                if files_scanned[0] >= MAX_SCAN_FILES:
                    counts["limit_reached"] = 1
                    return
                rel_parts = p.relative_to(root).parts
                if _is_sensitive(rel_parts):
                    counts["skipped_sensitive"] = counts.get("skipped_sensitive", 0) + 1
                    continue
                if classify_file(p) is None:
                    continue
                files_scanned[0] += 1
                occ, c = scan_file(p, root=root, store=store, target_version=target_version, include_builtins=include_builtins, extension_context=extension_context)
                occurrences.extend(occ)
                for k, v in c.items():
                    counts[k] = counts.get(k, 0) + v


def _filter_changed_lines(
    occurrences: Sequence[ScanOccurrence],
    diff_lines: Mapping[str, set[int]],
    counts: dict[str, int],
) -> list[ScanOccurrence]:
    """Keep only occurrences whose (start) line is an added line in the diff."""
    kept: list[ScanOccurrence] = []
    for occ in occurrences:
        added = diff_lines.get(occ.file)
        if added is not None and occ.line in added:
            kept.append(occ)
        else:
            counts["filtered_out_not_changed"] = counts.get("filtered_out_not_changed", 0) + 1
    return kept


def _aggregate(
    occurrences: Sequence[ScanOccurrence],
    counts: dict[str, int],
    policy: str,
    root_display: str,
    severity_threshold: str = "info",
) -> ScanResult:
    normalize_threshold(severity_threshold)
    invalid = sum(1 for o in occurrences if o.status == Status.INVALID)
    unverified = sum(1 for o in occurrences if o.status == Status.UNVERIFIED)
    valid = sum(1 for o in occurrences if o.status == Status.VALID)
    if invalid:
        status = Status.INVALID
    elif unverified:
        status = Status.UNVERIFIED
    else:
        status = Status.VALID
    invalid_blocking = sum(1 for o in occurrences if o.status == Status.INVALID and occurrence_is_blocking(o, severity_threshold))
    unverified_blocking = sum(
        1 for o in occurrences if o.status == Status.UNVERIFIED and occurrence_is_blocking(o, severity_threshold)
    )
    exit_code = 0
    if policy in ("block-invalid", "block-unverified") and invalid_blocking:
        exit_code = 1
    elif policy == "block-unverified" and unverified_blocking:
        exit_code = 2
    final_counts = {
        "occurrences": len(occurrences),
        "valid": valid,
        "invalid": invalid,
        "unverified": unverified,
        **counts,
    }
    return ScanResult(
        tool_version=__version__,
        root=root_display,
        policy=policy,  # type: ignore[arg-type]
        status=status,
        exit_code=exit_code,
        files_scanned=counts.get("_files_scanned", 0),
        occurrences=list(occurrences),
        counts={k: v for k, v in final_counts.items() if not k.startswith("_")},
    )


def _detect_extension_context(
    paths: Sequence[str | Path],
    root_path: Path,
    excludes: Sequence[re.Pattern[str]] = (),
    changed_files: set[str] | None = None,
) -> bool:
    """Detect repository evidence that pytest plugin options may be in use.

    Checks repository configuration files (``conftest.py``, ``pyproject.toml``,
    ``pytest.ini``, ``setup.cfg``, ``tox.ini``) and the text of the files that
    are about to be scanned for ``pytest_addoption``, ``pytest_plugins =`` or a
    ``pytest11`` entry point.
    """
    for name in PYTEST_CONTEXT_FILES:
        cfg = root_path / name
        if not cfg.is_file() or cfg.is_symlink():
            continue
        try:
            if cfg.stat().st_size <= MAX_SCAN_FILE_BYTES:
                text = cfg.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if PYTEST_PLUGIN_EVIDENCE_RE.search(text):
            return True
    checked = 0
    for p in paths:
        base = Path(p)
        if not base.is_absolute():
            base = Path.cwd() / base
        try:
            base = base.resolve()
        except OSError:
            continue
        candidates: list[Path] = []
        if base.is_file():
            candidates.append(base)
        elif base.is_dir():
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not (Path(dirpath) / d).is_symlink())
                candidates.extend(Path(dirpath) / fn for fn in sorted(filenames))
        for f in candidates:
            if checked >= MAX_SCAN_FILES:
                return False
            if f.is_symlink():
                continue
            try:
                rel = f.resolve().relative_to(root_path).as_posix()
            except (OSError, ValueError):
                continue
            if path_is_excluded(rel, excludes):
                continue
            if changed_files is not None and rel not in changed_files:
                continue
            if classify_file(f) is None:
                continue
            try:
                if f.stat().st_size > MAX_SCAN_FILE_BYTES:
                    continue
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            checked += 1
            if PYTEST_PLUGIN_EVIDENCE_RE.search(text):
                return True
    return False


def scan_paths(
    paths: Sequence[str | Path],
    *,
    root: str | Path | None = None,
    policy: str = "block-invalid",
    target_version: str | None = None,
    include_builtins: bool = False,
    exclude: Sequence[str] | None = None,
    diff_lines: Mapping[str, set[int]] | None = None,
    severity_threshold: str = "info",
    store: SpecStore | None = None,
    extension_context: bool | None = None,
) -> ScanResult:
    """Scan files or directories without executing anything.

    ``exclude`` holds gitignore-like globs matched against repo-relative POSIX
    paths. ``diff_lines`` (from :func:`cmdproof.changed.parse_added_lines`)
    limits the scan to files and lines added in a diff. ``severity_threshold``
    controls which findings contribute to blocking decisions under the active
    policy (``info`` preserves the v0.1.0 behavior). ``extension_context``
    forces (``True``) or disables (``False``) plugin/extension-aware
    validation; ``None`` auto-detects repository plugin evidence.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}; expected one of {', '.join(POLICIES)}")
    normalize_threshold(severity_threshold)
    excludes = compile_excludes(exclude)
    changed_files = set(diff_lines.keys()) if diff_lines is not None else None
    store = store or get_default_store()
    root_path = Path(root).resolve() if root is not None else Path.cwd().resolve()
    if root is None:
        # Use the common location of the requested paths as display root.
        resolved = [Path(p).resolve() for p in paths]
        if len(resolved) == 1:
            root_path = resolved[0] if resolved[0].is_dir() else resolved[0].parent
    counts: dict[str, int] = {}
    occurrences: list[ScanOccurrence] = []
    files_scanned = [0]
    if extension_context is None:
        extension_context = _detect_extension_context(paths, root_path, excludes=excludes, changed_files=changed_files)
    if extension_context:
        counts["extension_context_pytest"] = 1
    for p in paths:
        base = Path(p)
        if not base.is_absolute():
            base = (Path.cwd() / base)
        try:
            resolved = base.resolve(strict=True)
        except OSError:
            counts["missing_paths"] = counts.get("missing_paths", 0) + 1
            continue
        try:
            resolved.relative_to(root_path)
        except ValueError:
            # Path outside explicit root: skip it rather than escaping the workspace.
            counts["skipped_outside_root"] = counts.get("skipped_outside_root", 0) + 1
            continue
        _scan_one_path(
            resolved,
            root=root_path,
            store=store,
            include_builtins=include_builtins,
            target_version=target_version,
            counts=counts,
            occurrences=occurrences,
            files_scanned=files_scanned,
            excludes=excludes,
            changed_files=changed_files,
            extension_context=extension_context,
        )
    if diff_lines is not None:
        occurrences = _filter_changed_lines(occurrences, diff_lines, counts)
    counts["_files_scanned"] = files_scanned[0]
    try:
        display_root = root_path.relative_to(Path.cwd().resolve()).as_posix() or "."
    except Exception:
        display_root = str(root_path)
    return _aggregate(occurrences, counts, policy, display_root, severity_threshold=severity_threshold)


def scan_script_file(
    path: str | Path,
    *,
    workspace_root: str | Path | None = None,
    policy: str = "block-invalid",
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> ScanResult:
    """Scan a single script/doc file inside an explicit workspace root.

    Protects against path traversal, symlink escapes, sensitive files,
    oversized files and unsupported formats.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}; expected one of {', '.join(POLICIES)}")
    store = store or get_default_store()
    root = Path(workspace_root).resolve() if workspace_root else Path.cwd().resolve()
    requested = Path(path)
    if not requested.is_absolute():
        candidate = root / requested
    else:
        candidate = requested
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"file not found or not accessible: {path}") from exc
    try:
        rel = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("path is outside the configured workspace root") from exc
    if not resolved.is_file():
        raise ValueError("path is not a regular file")
    if candidate.is_symlink():
        raise ValueError("symlinks are not scanned")
    if _is_sensitive(rel.parts):
        raise ValueError("refusing to scan a sensitive file")
    kind = classify_file(resolved)
    if kind is None:
        raise ValueError("unsupported file type for scanning")
    size = resolved.stat().st_size
    counts: dict[str, int] = {"_files_scanned": 1}
    occurrences: list[ScanOccurrence] = []
    if size > MAX_SCAN_FILE_BYTES:
        raise ValueError(f"file exceeds the scan size limit of {MAX_SCAN_FILE_BYTES} bytes")
    text = resolved.read_text(encoding="utf-8", errors="replace")
    extension_context = bool(PYTEST_PLUGIN_EVIDENCE_RE.search(text))
    for cand in extract_candidates(kind, text, rel.as_posix()):
        command_text = cand.command if cand.command is not None else " ".join(cand.argv or [])
        if not command_text.strip():
            continue
        if PLACEHOLDER_RE.search(command_text):
            occurrences.append(ScanOccurrence(file=rel.as_posix(), line=cand.line, source=cand.source, command=command_text, skipped_reason="placeholder-template"))
            counts["skipped_placeholder"] = counts.get("skipped_placeholder", 0) + 1
            continue
        if _is_builtin_candidate(cand):
            counts["skipped_builtin"] = counts.get("skipped_builtin", 0) + 1
            continue
        result, skip = _validate_candidate(cand, store=store, target_version=target_version, extension_context=extension_context)
        if skip:
            occurrences.append(ScanOccurrence(file=rel.as_posix(), line=cand.line, source=cand.source, command=command_text, skipped_reason=skip))
            counts["skipped_unsupported_syntax"] = counts.get("skipped_unsupported_syntax", 0) + 1
            continue
        assert result is not None
        occurrences.append(
            ScanOccurrence(file=rel.as_posix(), line=cand.line, source=cand.source, command=command_text,
                           status=result.status, findings=result.findings)
        )
        counts[result.status.value.lower()] = counts.get(result.status.value.lower(), 0) + 1
    return _aggregate(occurrences, counts, policy, rel.as_posix())

def scan_text(
    text: str,
    *,
    filename: str = "README.md",
    policy: str = "warn",
    target_version: str | None = None,
    include_builtins: bool = False,
    severity_threshold: str = "info",
    store: SpecStore | None = None,
    extension_context: bool | None = None,
) -> ScanResult:
    """Scan in-memory documentation or script text without touching the filesystem.

    ``filename`` selects the extractor by extension (for example ``README.md``,
    ``scripts/setup.sh``, ``.github/workflows/ci.yml`` or ``Dockerfile``) and is
    used as the displayed relative path. Nothing is executed. This powers
    in-browser report cards (Pyodide) and other tools that hold text in memory.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}; expected one of {', '.join(POLICIES)}")
    normalize_threshold(severity_threshold)
    rel = str(filename).replace("\\", "/").lstrip("/") or "input.txt"
    kind = classify_file(Path(rel))
    if kind is None:
        raise ValueError("unsupported file type for scanning")
    if len(text.encode("utf-8", errors="replace")) > MAX_SCAN_FILE_BYTES:
        raise ValueError(f"text exceeds the scan size limit of {MAX_SCAN_FILE_BYTES} bytes")
    store = store or get_default_store()
    if extension_context is None:
        extension_context = bool(PYTEST_PLUGIN_EVIDENCE_RE.search(text))
    counts: dict[str, int] = {"_files_scanned": 1}
    if extension_context:
        counts["extension_context_pytest"] = 1
    occurrences: list[ScanOccurrence] = []
    for cand in extract_candidates(kind, text, rel):
        command_text = cand.command if cand.command is not None else " ".join(cand.argv or [])
        if not command_text.strip():
            continue
        if PLACEHOLDER_RE.search(command_text):
            occurrences.append(ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, skipped_reason="placeholder-template"))
            counts["skipped_placeholder"] = counts.get("skipped_placeholder", 0) + 1
            continue
        if _is_builtin_candidate(cand):
            if include_builtins:
                occurrences.append(ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, skipped_reason="shell-builtin-or-utility"))
            counts["skipped_builtin"] = counts.get("skipped_builtin", 0) + 1
            continue
        result, skip = _validate_candidate(cand, store=store, target_version=target_version, extension_context=extension_context)
        if skip:
            occurrences.append(ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, skipped_reason=skip))
            counts["skipped_unsupported_syntax"] = counts.get("skipped_unsupported_syntax", 0) + 1
            continue
        assert result is not None
        occurrences.append(
            ScanOccurrence(file=rel, line=cand.line, source=cand.source, command=command_text, status=result.status, findings=result.findings)
        )
        counts[result.status.value.lower()] = counts.get(result.status.value.lower(), 0) + 1
    return _aggregate(occurrences, counts, policy, rel, severity_threshold=severity_threshold)
