"""Static renderer for the Command Autopsy library.

Pure standard library. Used by ``scripts/build_site.py`` via ``get_pages()``;
each returned page dict contains ``slug``, ``title``, ``description``,
``body_html`` (an HTML fragment with no document chrome or scripts) and an
optional ``toc`` fragment.

All content is read from ``cases.json`` next to this module and HTML-escaped
with :func:`html.escape`. Relative links are computed for the page depth so
that the site's internal link checker can validate them from the built page
location.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_CASES_PATH = _HERE / "cases.json"

_SAFE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")

# Playground preset links. playground.js reads both ``?try=<id>`` and
# ``#try=<id>`` (fixed preset IDs only; user text is never put in the URL).
# The fragment form is used here because build_site.py's internal link checker
# validates the path part without stripping a query string; switch this
# template to "?try=" if that checker is updated to ignore query strings.
PRESET_LINK_TEMPLATE = "{root}playground/?try={preset_id}"

SITE_BASE = "https://majidasgharitabrizi.github.io/cmdproof"

# Site pages this library links to (slugs that exist or are being added in
# Mission 07). Keep this list in sync with render.py's tests.
SITE_SLUGS = (
    "quickstart",
    "playground",
    "challenge",
    "challenge/daily",
    "challenge/agent",
    "report-card",
    "autopsy",
    "reliability",
    "research",
    "research/real-world",
    "supported-commands",
    "articles/05-two-broken-docker-cli-examples",
    "github-actions",
    "adoption",
    "limitations",
    "adding-a-spec",
    "contributing",
)


def load_cases() -> dict[str, Any]:
    """Read and return the canonical ``cases.json`` data."""
    with _CASES_PATH.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "cases" not in data:
        raise ValueError("cases.json must be an object with a 'cases' list")
    return data


def _esc(value: Any) -> str:
    """HTML-escape any value (quotes included) for text or attributes."""
    return html.escape("" if value is None else str(value), quote=True)


def _rich(value: Any) -> str:
    """Escape prose, then turn `backtick spans` into inline <code> elements.

    Escaping always happens first, so the only markup that can be introduced is
    the fixed ``<code>`` tag around already-escaped text.
    """
    return _INLINE_CODE_RE.sub(r"<code>\1</code>", _esc(value))


def _safe_id(value: str, what: str = "id") -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.match(value):
        raise ValueError(f"unsafe {what}: {value!r}")
    return value


def _root(depth: int) -> str:
    """Relative prefix from a page at ``depth`` back to the site root."""
    return "../" * depth


def _site_href(depth: int, slug: str) -> str:
    return _root(depth) + slug + "/"


def _playground_href(depth: int) -> str:
    return _root(depth) + "playground/"


def _preset_href(depth: int, preset_id: str) -> str:
    return PRESET_LINK_TEMPLATE.format(root=_root(depth), preset_id=_safe_id(preset_id, "preset id"))


def _status_class(status: str) -> str:
    key = (status or "").upper()
    if key == "VALID":
        return "autopsy-badge-valid"
    if key == "INVALID":
        return "autopsy-badge-invalid"
    if key == "UNVERIFIED":
        return "autopsy-badge-unverified"
    if key == "MERGED":
        return "autopsy-badge-valid"
    if key == "OPEN":
        return "autopsy-badge-open"
    return "autopsy-badge-neutral"


def _status_badge(status: str, label: str | None = None) -> str:
    text = label if label is not None else status
    return f'<span class="autopsy-badge {_status_class(status)}">{_esc(text)}</span>'


def _category_label(category: str) -> str:
    if category == "cmdproof_false_positive":
        return "CmdProof false positive"
    if category == "real_mistake":
        return "Real mistake"
    return category


def _category_class(category: str) -> str:
    return "autopsy-badge-fp" if category == "cmdproof_false_positive" else "autopsy-badge-real"


def _finding_codes(findings: list[dict[str, Any]] | None) -> list[str]:
    return [str(f.get("code", "")) for f in (findings or [])]


def _codes_text(findings: list[dict[str, Any]] | None, fallback: list[str] | None = None) -> str:
    codes = _finding_codes(findings) if findings else list(fallback or [])
    if not codes:
        return '<span class="autopsy-muted">None</span>'
    return " ".join(f"<code>{_esc(code)}</code>" for code in codes)


def _findings_table(findings: list[dict[str, Any]] | None, *, show_suggestion: bool = True) -> str:
    if not findings:
        return '<p class="autopsy-muted">No findings: the command validated with no errors or warnings.</p>'
    rows: list[str] = []
    for f in findings:
        conf = f.get("confidence") or "—"
        if f.get("suggestion_confidence"):
            conf = f"{conf} (suggestion {f['suggestion_confidence']})"
        suggestion = f.get("suggestion")
        if suggestion:
            sugg_html = f"<code>{_esc(suggestion)}</code>"
        else:
            sugg_html = '<span class="autopsy-muted">None</span>'
        rows.append(
            "<tr>"
            f"<td><code>{_esc(f.get('code', ''))}</code></td>"
            f"<td><code>{_esc(f.get('token') or '—')}</code></td>"
            f"<td>{_esc(f.get('message', ''))}</td>"
            f"<td>{sugg_html}</td>"
            + (f"<td>{_esc(conf)}</td>" if show_suggestion else "")
            + "</tr>"
        )
    head = (
        "<thead><tr><th scope=\"col\">Code</th><th scope=\"col\">Token</th>"
        "<th scope=\"col\">Message</th><th scope=\"col\">Suggestion</th>"
        + ("<th scope=\"col\">Confidence</th>" if show_suggestion else "")
        + "</tr></thead>"
    )
    return (
        '<div class="autopsy-table-wrap"><table class="autopsy-findings">'
        + head
        + "<tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _outcome_label(case: dict[str, Any]) -> tuple[str, str]:
    """Return (text, css class) describing v0.2.0 -> v0.3.0 for a false positive."""
    det = case.get("detection", {})
    before = str(det.get("v0_2_0", {}).get("status", "UNKNOWN")).upper()
    after = str(det.get("v0_3_0", {}).get("status", "UNKNOWN")).upper()
    if before == "INVALID" and after == "VALID":
        return "Resolved in v0.3.0", "autopsy-badge-valid"
    if before == "INVALID" and after == "UNVERIFIED":
        return "v0.3.0 abstains (UNVERIFIED)", "autopsy-badge-unverified"
    if before == "INVALID" and after == "INVALID":
        return "Still INVALID in v0.3.0 (known residual)", "autopsy-badge-invalid"
    return f"v0.2.0 {before} → v0.3.0 {after}", "autopsy-badge-neutral"


def _case_card(case: dict[str, Any], *, show_outcome: bool = False) -> str:
    slug = _safe_id(str(case.get("slug", "")), "case slug")
    cat = str(case.get("category", ""))
    upstream = case.get("upstream")
    det = case.get("detection", {})
    v020 = det.get("v0_2_0", {}).get("status", "NOT_RECORDED")
    v030 = det.get("v0_3_0", {}).get("status", "UNKNOWN")

    badges = [
        f'<span class="autopsy-badge {_category_class(cat)}">{_esc(_category_label(cat))}</span>',
        f'<span class="autopsy-badge autopsy-badge-tool">{_esc(case.get("tool", ""))} · {_esc(case.get("tool_version", ""))}</span>',
    ]
    if isinstance(upstream, dict):
        badges.append(
            f'<a class="autopsy-badge autopsy-badge-link {_status_class(upstream.get("status", ""))}" '
            f'href="{_esc(upstream.get("url", ""))}" rel="noopener">{_esc(upstream.get("repository", ""))} '
            f'{_esc(upstream.get("ref", ""))}: {_esc(upstream.get("status", ""))}</a>'
        )
    else:
        badges.append('<span class="autopsy-badge autopsy-badge-neutral">CmdProof\'s own verdict</span>')

    meta: list[str] = []
    if upstream is None:
        outcome_text, outcome_cls = _outcome_label(case)
        meta.append(
            f'<div><dt>Outcome</dt><dd><span class="autopsy-badge {outcome_cls}">{_esc(outcome_text)}</span></dd></div>'
        )
    meta.append(
        "<div><dt>Detection</dt><dd>"
        f"v0.2.0: {_status_badge(str(v020))} <span aria-hidden=\"true\">→</span> "
        f"v0.3.0: {_status_badge(str(v030))}"
        "</dd></div>"
    )
    if isinstance(upstream, dict):
        meta.append(
            f'<div><dt>Upstream checked</dt><dd><time datetime="{_esc(upstream.get("checked_at", ""))}">'
            f'{_esc(upstream.get("checked_at", ""))}</time></dd></div>'
        )

    return (
        '<article class="autopsy-card">'
        f'<div class="autopsy-card-badges">{"".join(badges)}</div>'
        f'<h3><a href="{slug}/">{_esc(case.get("title", ""))}</a></h3>'
        f'<p>{_rich(case.get("summary", ""))}</p>'
        f'<dl class="autopsy-card-meta">{"".join(meta)}</dl>'
        f'<p class="autopsy-card-more"><a class="autopsy-more" href="{slug}/">Read the full autopsy'
        '<span aria-hidden="true"> →</span></a></p>'
        "</article>"
    )


def _toc(items: list[tuple[str, str]]) -> str:
    links = "".join(f'<li><a href="#{_esc(anchor)}">{_esc(label)}</a></li>' for anchor, label in items)
    return f'<details class="toc"><summary>On this page</summary><ul>{links}</ul></details>'


def _render_index(data: dict[str, Any]) -> dict[str, Any]:
    index = data.get("index", {})
    cases: list[dict[str, Any]] = list(data.get("cases", []))
    depth = 1

    real = [c for c in cases if c.get("category") == "real_mistake"]
    fps = [c for c in cases if c.get("category") == "cmdproof_false_positive"]
    open_upstream = sum(
        1
        for c in cases
        if isinstance(c.get("upstream"), dict) and str(c["upstream"].get("status", "")).upper() == "OPEN"
    )

    description = (
        "Curated command mistakes and CmdProof's own false positives with verified corrections, "
        "upstream status, provenance and version-by-version detection results."
    )

    # Hero
    hero = (
        '<header class="autopsy-hero">'
        f'<p class="autopsy-eyebrow">{_esc(index.get("eyebrow", "Verified command library"))}</p>'
        f'<h1>{_esc(index.get("title", "Command autopsy"))}</h1>'
        f'<p class="autopsy-lead">{_rich(index.get("lead", ""))}</p>'
        '<div class="hero-actions">'
        f'<a class="btn primary" href="{_playground_href(depth)}">Try the cases in the playground</a>'
        f'<a class="btn" href="{_esc(index.get("contribution", {}).get("issue_url", ""))}" rel="noopener">Submit a command that fooled you</a>'
        f'<a class="btn" href="{_site_href(depth, "reliability")}">Reliability numbers</a>'
        "</div>"
        "</header>"
    )

    intro_ps = "".join(f"<p>{_rich(p)}</p>" for p in index.get("intro_paragraphs", []))
    stats = (
        '<dl class="autopsy-stats">'
        f'<div><dt>Cases</dt><dd>{len(cases)}</dd></div>'
        f'<div><dt>Real mistakes</dt><dd>{len(real)}</dd></div>'
        f'<div><dt>CmdProof false positives</dt><dd>{len(fps)}</dd></div>'
        f'<div><dt>Open upstream items</dt><dd>{open_upstream}</dd></div>'
        "</dl>"
    )
    overview = (
        '<section id="overview" aria-labelledby="overview-title">'
        '<h2 id="overview-title">What is in a case?</h2>'
        f"{intro_ps}"
        f"{stats}"
        '<ul class="autopsy-list">'
        "<li><strong>Original command or excerpt</strong> — a short, sanitized line from the public source.</li>"
        "<li><strong>Why it happened and syntax explanation</strong> — the mistake or limitation behind the verdict.</li>"
        "<li><strong>Verified correction</strong> — checked with CmdProof against the current tool specification.</li>"
        "<li><strong>Detection across versions</strong> — v0.2.0 only where a historical result was recorded (otherwise <code>NOT_RECORDED</code>), v0.3.0 from an actual local run.</li>"
        "<li><strong>Evidence and provenance</strong> — pinned source links, upstream status with a read-only check timestamp, and attribution.</li>"
        "</ul>"
        f'<p class="autopsy-muted">New here? Read the <a href="{_site_href(depth, "quickstart")}">quick start</a>, '
        f'open the <a href="{_playground_href(depth)}">browser playground</a> (no install), or read '
        f'<a href="{_site_href(depth, "limitations")}">what CmdProof does not verify</a>.</p>'
        "</section>"
    )

    # At-a-glance table
    rows: list[str] = []
    for c in cases:
        slug = _safe_id(str(c.get("slug", "")), "case slug")
        upstream = c.get("upstream")
        det = c.get("detection", {})
        v020 = str(det.get("v0_2_0", {}).get("status", "NOT_RECORDED"))
        v030 = str(det.get("v0_3_0", {}).get("status", "UNKNOWN"))
        if isinstance(upstream, dict):
            up_cell = (
                f'<a href="{_esc(upstream.get("url", ""))}" rel="noopener">{_esc(upstream.get("repository", ""))} '
                f'{_esc(upstream.get("ref", ""))}</a> '
                f'{_status_badge(str(upstream.get("status", "")))}'
            )
        else:
            up_cell = '<span class="autopsy-muted">Not applicable — CmdProof\'s own verdict</span>'
        rows.append(
            "<tr>"
            f'<th scope="row"><a href="{slug}/">{_esc(c.get("title", ""))}</a></th>'
            f'<td>{_esc(c.get("tool", ""))}</td>'
            f'<td><span class="autopsy-badge {_category_class(str(c.get("category", "")))}">'
            f'{_esc(_category_label(str(c.get("category", ""))))}</span></td>'
            f"<td>{_status_badge(v020)}</td>"
            f"<td>{_status_badge(v030)}</td>"
            f"<td>{up_cell}</td>"
            "</tr>"
        )
    glance = (
        '<section id="glance" aria-labelledby="glance-title">'
        '<h2 id="glance-title">All cases at a glance</h2>'
        '<div class="autopsy-table-wrap"><table class="autopsy-glance">'
        '<thead><tr><th scope="col">Case</th><th scope="col">Tool</th><th scope="col">Category</th>'
        '<th scope="col">v0.2.0</th><th scope="col">v0.3.0</th><th scope="col">Upstream</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        '<p class="autopsy-muted">v0.2.0 entries are historical records from CmdProof\'s documented studies; '
        "v0.3.0 entries are actual local runs on the current built-in specifications.</p>"
        "</section>"
    )

    real_cards = "".join(_case_card(c) for c in real)
    real_section = (
        '<section id="real-mistakes" aria-labelledby="real-title">'
        f'<h2 id="real-title">Real command mistakes <span class="autopsy-count">{len(real)}</span></h2>'
        "<p>Documented examples that fail as written: a wrong subcommand, a missing subcommand, or a flag that "
        "does not exist. Each has a public upstream reference and an upstream status refreshed at the timestamp shown.</p>"
        f'<div class="autopsy-grid">{real_cards}</div>'
        "</section>"
    )

    fp_ps = "".join(f"<p>{_rich(p)}</p>" for p in index.get("false_positive_intro", []))
    fp_cards = "".join(_case_card(c, show_outcome=True) for c in fps)
    fp_heading = _esc(index.get("false_positive_heading", "CmdProof's own false positives"))
    fp_section = (
        '<section id="false-positives" aria-labelledby="fp-title">'
        f'<h2 id="fp-title">{fp_heading} '
        f'<span class="autopsy-count">{len(fps)}</span></h2>'
        f"{fp_ps}"
        f'<div class="autopsy-grid">{fp_cards}</div>'
        "</section>"
    )

    # Try it links
    try_items: list[str] = []
    for c in cases:
        preset = c.get("playground_preset")
        slug = _safe_id(str(c.get("slug", "")), "case slug")
        if isinstance(preset, dict) and preset.get("id"):
            pid = _safe_id(str(preset["id"]), "preset id")
            try_items.append(
                "<li>"
                f'<code>{_esc(preset.get("command") or c.get("original_command") or "")}</code> '
                f'<a class="autopsy-more" href="{_preset_href(depth, pid)}">Try preset <code>{_esc(pid)}</code>'
                '<span aria-hidden="true"> →</span></a> '
                f'<span class="autopsy-muted">(<a href="{slug}/">{_esc(c.get("title", ""))}</a>)</span>'
                "</li>"
            )
        elif c.get("original_command"):
            try_items.append(
                "<li>"
                f'<code>{_esc(c.get("original_command", ""))}</code> '
                f'<a class="autopsy-more" href="{_playground_href(depth)}">Open the playground and paste it'
                '<span aria-hidden="true"> →</span></a> '
                f'<span class="autopsy-muted">(<a href="{slug}/">{_esc(c.get("title", ""))}</a>)</span>'
                "</li>"
            )
    try_section = (
        '<section id="try-it" aria-labelledby="try-title">'
        '<h2 id="try-title">Try these commands in your browser</h2>'
        "<p>The <a href=\"" + _playground_href(depth) + "\">CmdProof playground</a> runs the real CmdProof engine "
        "locally in your browser via WebAssembly. Preset links use fixed preset IDs only — your own command text "
        "never goes into a URL — and CmdProof never executes what you type.</p>"
        f'<ul class="autopsy-try-list">{"".join(try_items)}</ul>'
        "</section>"
    )

    contribution = index.get("contribution", {})
    rules = "".join(f"<li>{_rich(rule)}</li>" for rule in contribution.get("rules", []))
    contrib_ps = "".join(f"<p>{_rich(p)}</p>" for p in contribution.get("paragraphs", []))
    submit_section = (
        '<section id="submit" aria-labelledby="submit-title">'
        f'<h2 id="submit-title">{_esc(contribution.get("heading", "Submit a command that fooled you"))}</h2>'
        f"{contrib_ps}"
        '<p class="autopsy-callout autopsy-callout-warn"><strong>Sanitized examples only.</strong> Do not paste '
        "private shell history, secrets, tokens, API keys, customer names, internal hostnames or personal file paths. "
        "Reduce the case to the smallest command that shows the problem.</p>"
        f'<ul class="autopsy-list">{rules}</ul>'
        '<div class="hero-actions">'
        f'<a class="btn primary" href="{_esc(contribution.get("issue_url", ""))}" rel="noopener">'
        f'{_esc(contribution.get("issue_label", "Submit a command that fooled you"))}</a>'
        f'<a class="btn" href="{_esc(contribution.get("false_positive_url", ""))}" rel="noopener">'
        f'{_esc(contribution.get("false_positive_label", "Report a CmdProof false positive"))}</a>'
        f'<a class="btn" href="{_site_href(depth, "contributing")}">Contributing guide</a>'
        "</div>"
        f'<p class="autopsy-muted">Prefer to fix a spec yourself? Read '
        f'<a href="{_site_href(depth, "adding-a-spec")}">adding a spec</a> and '
        f'<a href="{_site_href(depth, "github-actions")}">running CmdProof in CI</a>.</p>'
        "</section>"
    )

    honest = "".join(f"<p>{_rich(p)}</p>" for p in index.get("honest_framing", []))
    method_section = (
        '<section id="method" aria-labelledby="method-title">'
        '<h2 id="method-title">Method, scope and honesty notes</h2>'
        f"{honest}"
        '<ul class="autopsy-list">'
        f'<li><a href="{_site_href(depth, "reliability")}">Reliability dashboard</a> — version-to-version metrics with denominators.</li>'
        f'<li><a href="{_site_href(depth, "research/real-world")}">Real-world CLI docs study</a> — the 30-repository study behind the historical false alerts.</li>'
        f'<li><a href="{_site_href(depth, "articles/05-two-broken-docker-cli-examples")}">Two broken Docker CLI examples</a> — the full Docker case study, including why one defect was only UNVERIFIED in v0.2.0.</li>'
        f'<li><a href="{_site_href(depth, "limitations")}">Limitations</a> — what static validation cannot verify.</li>'
        f'<li><a href="{_site_href(depth, "supported-commands")}">Supported commands</a> — the nine built-in specifications.</li>'
        "</ul>"
        "</section>"
    )

    attribution_section = (
        '<section id="attribution" aria-labelledby="attribution-title">'
        '<h2 id="attribution-title">Attribution and independence</h2>'
        f'<p class="autopsy-attribution">{_rich(index.get("attribution", ""))}</p>'
        f'<p class="autopsy-muted">Case data generated <time datetime="{_esc(data.get("generated_at", ""))}">'
        f'{_esc(data.get("generated_at", ""))}</time>. Machine-readable cases live in '
        "<code>scripts/autopsy/cases.json</code>.</p>"
        "</section>"
    )

    body = (
        '<div class="autopsy autopsy-index">'
        f"{hero}{overview}{glance}{real_section}{fp_section}{try_section}{submit_section}{method_section}{attribution_section}"
        "</div>"
    )
    toc = _toc(
        [
            ("glance", "All cases at a glance"),
            ("real-mistakes", "Real command mistakes"),
            ("false-positives", "CmdProof's own false positives"),
            ("try-it", "Try in the playground"),
            ("submit", "Submit a command that fooled you"),
            ("method", "Method and honesty notes"),
            ("attribution", "Attribution"),
        ]
    )
    return {
        "slug": "autopsy",
        "title": "Command autopsy",
        "description": description,
        "body_html": body,
        "toc": toc,
    }


def _render_case(case: dict[str, Any], all_cases: list[dict[str, Any]], index: dict[str, Any]) -> dict[str, Any]:
    slug = _safe_id(str(case.get("slug", "")), "case slug")
    depth = 2
    category = str(case.get("category", ""))
    upstream = case.get("upstream")
    det = case.get("detection", {})
    v020 = det.get("v0_2_0", {})
    v030 = det.get("v0_3_0", {})
    local = case.get("local_verification", {})
    share_path = str(case.get("share_path") or f"/autopsy/{slug}/")

    badges = [
        f'<span class="autopsy-badge {_category_class(category)}">{_esc(_category_label(category))}</span>',
        f'<span class="autopsy-badge autopsy-badge-tool">{_esc(case.get("tool", ""))} · {_esc(case.get("tool_version", ""))}</span>',
    ]
    if isinstance(upstream, dict):
        badges.append(
            f'<span class="autopsy-badge {_status_class(upstream.get("status", ""))}">Upstream {_esc(upstream.get("status", ""))}</span>'
        )
    else:
        badges.append('<span class="autopsy-badge autopsy-badge-fp">CmdProof\'s own verdict</span>')

    breadcrumb = (
        '<nav class="autopsy-breadcrumb" aria-label="Breadcrumb">'
        '<a href="../"><span aria-hidden="true">←</span> All command autopsies</a>'
        "</nav>"
    )

    meta_rows: list[str] = []
    meta_rows.append(("<dt>Category</dt>", f"<dd>{_esc(_category_label(category))}</dd>"))
    meta_rows.append(("<dt>Tool and specification</dt>", f"<dd><code>{_esc(case.get('tool', ''))}</code> — {_esc(case.get('tool_version', ''))}</dd>"))
    if isinstance(upstream, dict):
        meta_rows.append(
            (
                "<dt>Upstream status</dt>",
                f'<dd>{_status_badge(str(upstream.get("status", "")))} '
                f'<a href="{_esc(upstream.get("url", ""))}" rel="noopener">{_esc(upstream.get("repository", ""))} '
                f'{_esc(upstream.get("ref", ""))}</a> — checked <time datetime="{_esc(upstream.get("checked_at", ""))}">'
                f'{_esc(upstream.get("checked_at", ""))}</time>. {_rich(upstream.get("note", ""))}</dd>',
            )
        )
    else:
        meta_rows.append(
            (
                "<dt>Upstream status</dt>",
                "<dd><span class=\"autopsy-muted\">Not applicable — this case records a CmdProof false positive, "
                "not an upstream defect. The command is valid per the public source.</span></dd>",
            )
        )
    meta_rows.append(
        (
            "<dt>Shareable URL</dt>",
            f'<dd><code>{_esc(SITE_BASE + share_path)}</code></dd>',
        )
    )
    meta_html = "".join(f"{dt}{dd}" for dt, dd in meta_rows)

    hero = (
        '<header class="autopsy-hero">'
        f'<div class="autopsy-card-badges">{"".join(badges)}</div>'
        f'<h1>{_esc(case.get("title", ""))}</h1>'
        f'<p class="autopsy-lead">{_rich(case.get("summary", ""))}</p>'
        f'<dl class="autopsy-meta">{meta_html}</dl>'
        "</header>"
    )

    original_section = (
        '<section id="original" aria-labelledby="original-title">'
        '<h2 id="original-title">Original command or excerpt</h2>'
        '<p class="autopsy-caption">Short, sanitized excerpt from the public source.</p>'
        f'<pre><code>{_esc(case.get("original_excerpt", ""))}</code></pre>'
        f'<p>Command validated for this case: <code>{_esc(case.get("original_command", ""))}</code></p>'
        "</section>"
    )

    syntax = case.get("syntax_explanation")
    syntax_section = (
        '<section id="syntax" aria-labelledby="syntax-title">'
        '<h2 id="syntax-title">Syntax explanation</h2>'
        f'<p>{_rich(syntax)}</p>'
        "</section>"
        if syntax
        else ""
    )

    vc = str(case.get("verified_correction", ""))
    checks = case.get("correction_checks") or []
    check_cmds = [str(c.get("command", "")) for c in checks]
    if checks and vc in check_cmds:
        correction_html = f'<pre><code>{_esc(vc)}</code></pre>'
        rest = [c for c in checks if str(c.get("command", "")) != vc]
        if rest:
            items = "".join(
                f'<li><code>{_esc(c.get("command", ""))}</code> {_status_badge(str(c.get("status", "")), "verified " + str(c.get("status", "")))}</li>'
                for c in rest
            )
            correction_html += f'<p>Also verified against the current specification:</p><ul class="autopsy-checks">{items}</ul>'
    else:
        correction_html = f"<p>{_rich(vc)}</p>"
        if checks:
            items = "".join(
                f'<li><code>{_esc(c.get("command", ""))}</code> {_status_badge(str(c.get("status", "")), "verified " + str(c.get("status", "")))}</li>'
                for c in checks
            )
            correction_html += f'<p>Correction forms checked with CmdProof:</p><ul class="autopsy-checks">{items}</ul>'
    correction_section = (
        '<section id="correction" aria-labelledby="correction-title">'
        '<h2 id="correction-title">Verified correction</h2>'
        f"{correction_html}"
        "</section>"
    )

    # Detection across versions
    def detail_cell(d: dict[str, Any], is_v030: bool = False) -> str:
        parts: list[str] = []
        if d.get("note"):
            parts.append(f'<p>{_rich(d["note"])}</p>')
        if d.get("evidence_path"):
            parts.append(f'<p class="autopsy-muted">Evidence: <code>{_esc(d["evidence_path"])}</code></p>')
        if is_v030 and d.get("command"):
            parts.append(
                f'<p class="autopsy-muted">Actual local run at <time datetime="{_esc(d.get("checked_at", ""))}">'
                f'{_esc(d.get("checked_at", ""))}</time> on <code>{_esc(d["command"])}</code>.</p>'
            )
        return "".join(parts) or '<span class="autopsy-muted">—</span>'

    det_rows = (
        "<tr>"
        "<th scope=\"row\">CmdProof v0.2.0 <span class=\"autopsy-muted\">(recorded)</span></th>"
        f"<td>{_status_badge(str(v020.get('status', 'NOT_RECORDED')))}</td>"
        f"<td>{_codes_text(None, v020.get('codes'))}</td>"
        f"<td>{detail_cell(v020)}</td>"
        "</tr>"
        "<tr>"
        "<th scope=\"row\">CmdProof v0.3.0 <span class=\"autopsy-muted\">(current specs)</span></th>"
        f"<td>{_status_badge(str(v030.get('status', 'UNKNOWN')))}</td>"
        f"<td>{_codes_text(v030.get('findings'))}</td>"
        f"<td>{detail_cell(v030, is_v030=True)}</td>"
        "</tr>"
    )
    detection_section = (
        '<section id="detection" aria-labelledby="detection-title">'
        '<h2 id="detection-title">Detection across CmdProof versions</h2>'
        '<div class="autopsy-table-wrap"><table class="autopsy-detection">'
        '<thead><tr><th scope="col">Version</th><th scope="col">Verdict</th><th scope="col">Finding codes</th>'
        '<th scope="col">Record / evidence</th></tr></thead>'
        f"<tbody>{det_rows}</tbody></table></div>"
        '<p class="autopsy-muted">v0.2.0 is shown only when a historical result was recorded in the study evidence; '
        "otherwise it is marked <code>NOT_RECORDED</code> instead of guessing. v0.3.0 is an actual run on the current "
        "built-in specifications.</p>"
        "</section>"
    )

    local_section = (
        '<section id="local" aria-labelledby="local-title">'
        '<h2 id="local-title">Local verification</h2>'
        f'<p>{_rich(local.get("source", ""))}</p>'
        f'<pre><code>$ cmdproof check "{_esc(local.get("command", ""))}" --format json\n'
        f"Status: {_esc(local.get('status', ''))}</code></pre>"
        f'{_findings_table(local.get("findings"))}'
        "</section>"
    )

    ev_items: list[str] = []
    for ev in case.get("evidence", []):
        label = _esc(ev.get("label", "Evidence"))
        url = ev.get("url")
        if url:
            head = f'<a href="{_esc(url)}" rel="noopener">{label}</a>'
        else:
            head = f"<span>{label}</span>"
        note = f' <span class="autopsy-evidence-note">{_rich(ev.get("note", ""))}</span>' if ev.get("note") else ""
        ev_items.append(f"<li>{head}{note}</li>")
    evidence_section = (
        '<section id="evidence" aria-labelledby="evidence-title">'
        '<h2 id="evidence-title">Evidence and provenance</h2>'
        f'<ul class="autopsy-evidence">{"".join(ev_items)}</ul>'
        f'<p class="autopsy-attribution">{_rich(case.get("attribution", ""))}</p>'
        "</section>"
    )

    preset = case.get("playground_preset")
    if isinstance(preset, dict) and preset.get("id"):
        pid = _safe_id(str(preset["id"]), "preset id")
        preset_cmd = str(preset.get("command") or case.get("original_command", ""))
        try_html = (
            '<div class="hero-actions">'
            f'<a class="btn primary" href="{_preset_href(depth, pid)}">Open this command in the playground'
            '<span aria-hidden="true"> →</span></a>'
            f'<a class="btn" href="{_playground_href(depth)}">Playground home</a>'
            "</div>"
            f'<p class="autopsy-muted">Fixed preset ID: <code>{_esc(pid)}</code> — '
            f'<code>{_esc(preset_cmd)}</code>. The preset opens the playground with the command loaded; '
            "CmdProof validates statically and never executes it. If the preset has not been added to the playground "
            "yet, use the playground home link and paste the command.</p>"
        )
    else:
        try_html = (
            '<div class="hero-actions">'
            f'<a class="btn primary" href="{_playground_href(depth)}">Open the playground and paste this command</a>'
            f'<a class="btn" href="{_site_href(depth, "quickstart")}">Install CmdProof</a>'
            "</div>"
            '<p class="autopsy-muted">The playground runs CmdProof in your browser without executing the command. '
            "To run it on your machine, install CmdProof and pass the command string to <code>cmdproof check</code>.</p>"
        )
    try_section = (
        '<section id="try" aria-labelledby="try-title">'
        '<h2 id="try-title">Try it yourself</h2>'
        f"{try_html}"
        "</section>"
    )

    lesson_section = (
        '<section id="lesson" aria-labelledby="lesson-title">'
        '<h2 id="lesson-title">Lesson</h2>'
        f'<p class="autopsy-callout">{_rich(case.get("lesson", ""))}</p>'
        "</section>"
    )

    others = [
        c
        for c in all_cases
        if str(c.get("slug", "")) != slug
    ]
    other_items = "".join(
        f'<li><a href="../{_esc(_safe_id(str(c.get("slug", "")), "case slug"))}/">{_esc(c.get("title", ""))}</a> '
        f'<span class="autopsy-badge {_category_class(str(c.get("category", "")))}">{_esc(_category_label(str(c.get("category", ""))))}</span></li>'
        for c in others
    )
    more_section = (
        '<section id="more" aria-labelledby="more-title">'
        '<h2 id="more-title">More autopsies</h2>'
        f'<ul class="autopsy-list">{other_items}</ul>'
        f'<p><a class="autopsy-more" href="../"><span aria-hidden="true">←</span> Back to all command autopsies</a> · '
        f'<a href="{_esc(index.get("contribution", {}).get("issue_url", ""))}" rel="noopener">'
        "Submit a command that fooled you</a></p>"
        "</section>"
    )

    body = (
        '<div class="autopsy autopsy-case">'
        f"{breadcrumb}{hero}{original_section}{syntax_section}"
        '<section id="why" aria-labelledby="why-title"><h2 id="why-title">Why it happened</h2>'
        f'<p>{_rich(case.get("why_it_happened", ""))}</p></section>'
        f"{correction_section}{detection_section}{local_section}{evidence_section}{try_section}{lesson_section}{more_section}"
        "</div>"
    )
    toc = _toc(
        [
            ("original", "Original command"),
            ("why", "Why it happened"),
            ("syntax", "Syntax explanation"),
            ("correction", "Verified correction"),
            ("detection", "Detection across versions"),
            ("local", "Local verification"),
            ("evidence", "Evidence and provenance"),
            ("try", "Try it yourself"),
            ("lesson", "Lesson"),
            ("more", "More autopsies"),
        ]
    )
    description = str(case.get("summary") or case.get("title") or "")[:300]
    return {
        "slug": f"autopsy/{slug}",
        "title": str(case.get("title", slug)),
        "description": description,
        "body_html": body,
        "toc": toc,
    }


def get_pages() -> list[dict[str, Any]]:
    """Return the autopsy index page followed by one page per case."""
    data = load_cases()
    cases = list(data.get("cases", []))
    seen: set[str] = set()
    for case in cases:
        slug = _safe_id(str(case.get("slug", "")), "case slug")
        if slug in seen:
            raise ValueError(f"duplicate autopsy slug: {slug}")
        seen.add(slug)
    pages = [_render_index(data)]
    for case in cases:
        pages.append(_render_case(case, cases, data.get("index", {})))
    return pages


__all__ = ["load_cases", "get_pages", "SITE_SLUGS", "PRESET_LINK_TEMPLATE", "SITE_BASE"]
