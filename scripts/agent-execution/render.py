"""Build-time renderer for the /agent-execution/ documentation page.

The interactive demonstration uses *real engine output*: every profile, risk
list and harness guidance payload embedded in the page is computed at site
build time by the local ``cmdproof.preflight.plan_command`` engine for a fixed
list of safe example commands and the read-only demo fixtures next to this
module. No command is executed at build time or in the browser, and the
browser only renders embedded data (no user-supplied commands are analyzed
client-side).
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT / "src"
FIXTURES = HERE / "fixtures"
RESULTS = ROOT / "research" / "execution" / "results.json"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

HARNESSES: list[tuple[str, str]] = [
    ("generic", "Generic"),
    ("opencode", "OpenCode"),
    ("claude-code", "Claude Code"),
    ("codex", "Codex"),
    ("cline", "Cline"),
    ("vscode-copilot", "VS Code / Copilot"),
]

PRESETS: list[dict[str, object]] = [
    {
        "id": "docker-compose-up",
        "command": "docker compose up",
        "context": "docker-app",
        "label": "docker compose up",
        "hint": "attached stack, with compose context",
    },
    {
        "id": "npm-run-dev-context",
        "command": "npm run dev",
        "context": "node-app",
        "label": "npm run dev",
        "hint": "script resolved from package.json",
    },
    {
        "id": "npm-run-dev-no-context",
        "command": "npm run dev",
        "context": None,
        "label": "npm run dev",
        "hint": "no project context: abstains",
    },
    {
        "id": "compose-detached",
        "command": "docker compose up -d",
        "context": "docker-app",
        "label": "docker compose up -d",
        "hint": "detached: returns, containers stay",
    },
    {
        "id": "vim",
        "command": "vim README.md",
        "context": None,
        "label": "vim README.md",
        "hint": "interactive TUI",
    },
    {
        "id": "pytest-vv",
        "command": "pytest -vv",
        "context": None,
        "label": "pytest -vv",
        "hint": "verbose test run",
    },
    {
        "id": "find-root",
        "command": "find / -name secret",
        "context": None,
        "label": "find / -name secret",
        "hint": "broad recursive scan",
    },
    {
        "id": "npm-init",
        "command": "npm init",
        "context": None,
        "label": "npm init",
        "hint": "may prompt for input",
    },
    {
        "id": "timeout-npm-dev",
        "command": "timeout 5 npm run dev",
        "context": "node-app",
        "label": "timeout 5 npm run dev",
        "hint": "typing a timeout does not settle cleanup",
    },
    {
        "id": "pipeline",
        "command": "npm run dev && echo done",
        "context": None,
        "label": "npm run dev && echo done",
        "hint": "compound shell syntax: unsupported",
    },
]

DEFAULT_PRESET = "docker-compose-up"
DEFAULT_HARNESS = "generic"


def _context_path(name: object) -> Path | None:
    if not name:
        return None
    return FIXTURES / str(name)


def _trim_shared(result: dict) -> dict:
    """Keep the real engine fields the page displays, plus the full evidence/profile."""
    return {
        "schema_version": result["schema_version"],
        "contract": result["contract"],
        "tool_version": result["tool_version"],
        "command": result["command"],
        "shell": result["shell"],
        "command_validity": {
            "schema_version": result["command_validity"]["schema_version"],
            "status": result["command_validity"]["status"],
            "summary": result["command_validity"]["summary"],
            "executable": result["command_validity"].get("executable"),
        },
        "execution_profile": result["execution_profile"],
        "risk_findings": result["risk_findings"],
        "execution_authorization": result["execution_authorization"],
        "original_command_executed": result["original_command_executed"],
        "evidence": result["evidence"],
        "context": result["context"],
    }


def build_demo_payload() -> dict:
    """Compute the demo dataset with the real local preflight engine."""
    from cmdproof.preflight import plan_command

    presets: list[dict] = []
    for preset in PRESETS:
        context_path = _context_path(preset["context"])
        base = plan_command(str(preset["command"]), context=context_path)
        shared = _trim_shared(base.model_dump(mode="json"))
        guidance: dict[str, dict] = {}
        for harness_key, _label in HARNESSES:
            requested = None if harness_key == "generic" else harness_key
            result = (
                base
                if requested is None
                else plan_command(str(preset["command"]), harness=requested, context=context_path)
            )
            guidance[harness_key] = result.recommended_harness_behavior.model_dump(mode="json")
        presets.append(
            {
                "id": preset["id"],
                "command": preset["command"],
                "context": preset["context"],
                "label": preset["label"],
                "hint": preset["hint"],
                "shared": shared,
                "guidance": guidance,
            }
        )
    return {
        "engine": "cmdproof.preflight.plan_command (site build time)",
        "default_preset": DEFAULT_PRESET,
        "default_harness": DEFAULT_HARNESS,
        "harnesses": [{"id": key, "label": label} for key, label in HARNESSES],
        "presets": presets,
    }


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _verdict_text(status: str, profile: dict) -> str:
    if status == "INVALID":
        return "Command is invalid — fix it first. The execution profile is reported separately."
    if status == "UNSUPPORTED":
        return "Shell syntax unsupported — execution profile abstains as UNKNOWN."
    if profile["recommended_mode"] == "UNKNOWN":
        return f"Command {status.lower()} — execution behavior is UNKNOWN (static evidence insufficient)."
    if profile["recommended_mode"] != "FOREGROUND":
        return (
            f"Command {status.lower()} — runs as {profile['lifecycle']}; "
            f"recommended mode {profile['recommended_mode']}."
        )
    if status == "VALID":
        if profile["lifecycle"] == "BOUNDED" and profile["output"] == "BOUNDED":
            return (
                "Command valid and bounded — recommended mode FOREGROUND with "
                f"{profile['cleanup_requirement']} cleanup."
            )
        return (
            f"Command valid — {profile['lifecycle'].lower().replace('_', ' ')} / "
            f"{profile['output'].lower().replace('_', ' ')}; recommended mode FOREGROUND, allow time for completion."
        )
    return f"Command {status.lower()} — recommended mode FOREGROUND."


def render_profile_html(shared: dict, guidance: dict) -> str:
    """Server-render one result (real engine output) as accessible HTML."""
    validity = shared["command_validity"]
    profile = shared["execution_profile"]
    context = shared.get("context")
    status = _esc(validity["status"])
    status_class = str(validity["status"]).lower()
    verdict = _esc(_verdict_text(str(validity["status"]), profile))

    ctx_html = ""
    if context:
        files = ", ".join(context["inspected_files"]) or "none"
        ctx_parts = [f"<p><strong>Context inspected:</strong> <code>{_esc(files)}</code></p>"]
        if context.get("resolved_command"):
            ctx_parts.append(
                f"<p><strong>Resolved command (static):</strong> <code>{_esc(context['resolved_command'])}</code></p>"
            )
        if context.get("resolution_chain"):
            items = "".join(f"<li><code>{_esc(step)}</code></li>" for step in context["resolution_chain"])
            ctx_parts.append(f"<p><strong>Resolution chain:</strong></p><ul class=\"preflight-chain\">{items}</ul>")
        if context.get("notes"):
            notes = "".join(f"<li>{_esc(note)}</li>" for note in context["notes"])
            ctx_parts.append(f"<ul class=\"preflight-notes\">{notes}</ul>")
        ctx_html = '<div class="preflight-context">' + "".join(ctx_parts) + "</div>"

    dims = [
        ("Lifecycle", "lifecycle", profile["lifecycle"]),
        ("Interaction", "interaction", profile["interaction"]),
        ("Output", "output", profile["output"]),
        ("Recommended mode", "recommended_mode", profile["recommended_mode"]),
        ("Completion", "completion_strategy", profile["completion_strategy"]),
        ("Cleanup", "cleanup_requirement", profile["cleanup_requirement"]),
    ]
    dim_cells = "".join(
        f'<div class="preflight-dim"><dt>{_esc(label)}</dt><dd data-dim="{_esc(key)}">{_esc(value)}</dd></div>'
        for label, key, value in dims
    )
    dim_cells += (
        f'<div class="preflight-dim"><dt>Confidence</dt><dd data-dim="confidence">{_esc(profile["confidence"])}</dd></div>'
    )

    if shared["risk_findings"]:
        risk_items = "".join(
            f'<li class="preflight-risk severity-{_esc(risk["severity"].lower())}">'
            f'<span class="risk-badge">{_esc(risk["severity"])}</span> '
            f'<code>{_esc(risk["code"])}</code> — {_esc(risk["message"])}</li>'
            for risk in shared["risk_findings"]
        )
        risks_html = f'<ul class="preflight-risks">{risk_items}</ul>'
    else:
        risks_html = '<p class="preflight-none">No static execution risk findings for this command.</p>'

    evidence_items = "".join(
        f'<li><span class="evidence-source">{_esc(item["source"])}</span> '
        f'<code>{_esc(item["reference"])}</code> — {_esc(item["detail"])}</li>'
        for item in shared["evidence"]
    )

    sources_html = ""
    if guidance.get("source_refs"):
        links = "".join(
            f'<li><a href="{_esc(ref)}" rel="noopener">{_esc(ref)}</a></li>' for ref in guidance["source_refs"]
        )
        sources_html = f'<details class="preflight-sources"><summary>Harness documentation sources</summary><ul>{links}</ul></details>'

    guidance_html = (
        f'<div class="preflight-guidance">'
        f'<p><strong>Harness profile:</strong> <span data-field="harness">{_esc(guidance["display_name"])}</span> '
        f'(<code>{_esc(guidance["harness"])}</code>) · <em>enforcement: {_esc(guidance["enforcement"])}</em></p>'
        f'<p><strong>Run mode:</strong> <code data-field="run_mode">{_esc(guidance["run_mode"])}</code> '
        f'· background required: <code data-field="background_required">{str(guidance["background_required"]).lower()}</code> '
        f'· interactive terminal required: <code data-field="interactive_terminal_required">{str(guidance["interactive_terminal_required"]).lower()}</code> '
        f'· timeout risk: <code data-field="timeout_risk">{_esc(guidance["timeout_risk"])}</code></p>'
        f'<dl class="preflight-guidance-list">'
        f'<dt>Action</dt><dd data-field="action">{_esc(guidance["action"])}</dd>'
        f'<dt>Cancellation</dt><dd data-field="cancellation">{_esc(guidance["cancellation"])}</dd>'
        f'<dt>Output handling</dt><dd data-field="output_handling">{_esc(guidance["output_handling"])}</dd>'
        f'<dt>Cleanup</dt><dd data-field="cleanup">{_esc(guidance["cleanup"])}</dd>'
        f'</dl>{sources_html}</div>'
    )

    return (
        f'<div class="preflight-result-body">'
        f'<p class="preflight-validity">'
        f'<span class="validity-badge {status_class}" data-field="command_status">{status}</span> '
        f'<span class="preflight-verdict" data-field="verdict">{verdict}</span></p>'
        f'<p class="preflight-summary" data-field="command_summary">{_esc(validity["summary"])}</p>'
        f'{ctx_html}'
        f'<h4>Execution profile</h4>'
        f'<dl class="preflight-dims">{dim_cells}</dl>'
        f'<h4>Risk findings</h4>{risks_html}'
        f'<h4>Recommended harness behavior <span class="preflight-advisory">(advisory guidance only — never enforcement)</span></h4>'
        f'{guidance_html}'
        f'<h4>Evidence</h4><ul class="preflight-evidence">{evidence_items}</ul>'
        f'<p class="preflight-auth">execution_authorization: <code>{_esc(shared["execution_authorization"])}</code> '
        f'· original_command_executed: <code>{str(shared["original_command_executed"]).lower()}</code> '
        f'· contract: <code>{_esc(shared["contract"])}</code> v{_esc(shared["schema_version"])} '
        f'· engine: CmdProof {_esc(shared["tool_version"])}</p>'
        f'</div>'
    )


def _initial_raw_json(shared: dict, guidance: dict) -> str:
    payload = {"preset": None, "result": {**shared, "harness": None if guidance["harness"] == "generic" else guidance["harness"], "recommended_harness_behavior": guidance}}
    return json.dumps(payload, indent=2, ensure_ascii=False)


def render_demo_html(payload: dict) -> str:
    by_id = {p["id"]: p for p in payload["presets"]}
    default = by_id[DEFAULT_PRESET]
    default_result = render_profile_html(default["shared"], default["guidance"][DEFAULT_HARNESS])
    default_raw = _initial_raw_json(default["shared"], default["guidance"][DEFAULT_HARNESS])

    preset_buttons = "".join(
        f'<button type="button" class="preflight-preset" data-preset="{_esc(p["id"])}" '
        f'aria-pressed="{"true" if p["id"] == DEFAULT_PRESET else "false"}">'
        f'<code>{_esc(p["label"])}</code><span class="preset-hint">{_esc(p["hint"])}</span></button>'
        for p in payload["presets"]
    )
    harness_buttons = "".join(
        f'<button type="button" class="preflight-harness-btn" data-harness="{_esc(h["id"])}" '
        f'aria-pressed="{"true" if h["id"] == DEFAULT_HARNESS else "false"}">{_esc(h["label"])}</button>'
        for h in payload["harnesses"]
    )
    embedded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    return (
        '<section class="preflight-demo" id="preflight-demo" aria-labelledby="preflight-demo-title">'
        '<div class="preflight-demo-head">'
        '<h3 id="preflight-demo-title">Interactive demo: real preflight output</h3>'
        '<p>Pick an example command and an agent harness. Every profile, risk finding, evidence line and '
        'guidance block below is real <code>cmdproof preflight</code> output computed by the engine at site build time '
        'for fixed safe examples and read-only demo fixtures. Nothing runs in your browser, nothing is sent anywhere, '
        'and the browser never analyzes arbitrary commands. Guidance is advisory only.</p>'
        '</div>'
        '<div class="preflight-controls">'
        f'<div class="preflight-presets" role="group" aria-label="Example commands">{preset_buttons}</div>'
        f'<div class="preflight-harnesses" role="group" aria-label="Harness guidance profile">{harness_buttons}</div>'
        '</div>'
        f'<div class="preflight-output" id="preflight-output" aria-live="polite" tabindex="0">{default_result}</div>'
        f'<details class="preflight-raw"><summary>Raw engine payload (JSON) for this selection</summary><pre id="preflight-raw" tabindex="0">{_esc(default_raw)}</pre></details>'
        '<noscript><p class="preflight-noscript">JavaScript is optional: the default result above is real engine output. '
        'Enable JavaScript to switch presets and harness profiles, or run <code>cmdproof preflight "&lt;command&gt;" --format json</code> locally.</p></noscript>'
        f'<script type="application/json" id="preflight-demo-data">{embedded}</script>'
        '</section>'
    )


def render_stats_html() -> str:
    """Render measured corpus metrics from the committed evaluation results."""
    if not RESULTS.is_file():
        return '<p class="preflight-notice">Corpus evaluation results are not available in this checkout.</p>'
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    s = results["summary"]
    cross = results["cross_platform_consistency"]
    lf = results["context_line_ending_consistency"]

    def pct(value: float | None) -> str:
        if value is None:
            return "not measured"
        return f"{100.0 * value:.2f}%"

    rows = [
        ("Corpus rows (curated regression corpus)", f"{s['total_rows']}"),
        ("Exact 6-dimension profile matches", f"{s['profile_exact_matches']}/{s['total_rows']} ({pct(s['profile_accuracy'])})"),
        ("Command validity agreement", f"{s['validity_matches']}/{s['validity_checked']} ({pct(s['validity_accuracy'])})"),
        ("Detection precision (non-abstain)", pct(s["precision"])),
        ("Recall on classifiable rows", pct(s["recall_non_abstain"])),
        ("False positives on expected-abstention rows", pct(s["false_positive_rate_on_abstention_rows"])),
        ("False negatives on classifiable rows", pct(s["false_negative_rate_on_classified_rows"])),
        ("Observed unknown (all-UNKNOWN) row rate", f"{pct(s['unknown_rate_observed'])} vs expected {pct(s['unknown_rate_expected'])}"),
        ("Required risk codes missing / forbidden codes present", f"{s['risk_required_codes_missing']} / {s['risk_forbidden_codes_present']}"),
        ("Cross-platform broad-scan decision consistency", f"{cross['broad_scan_rows_matching_decision']}/{cross['broad_scan_rows']} rows; "
         + ("single consistent decision shape" if cross["broad_scan_consistent_across_platforms"] else "inconsistent")),
        ("Cross-platform local-scan decision consistency", f"{cross['local_scan_rows_matching_decision']}/{cross['local_scan_rows']} rows; "
         + ("single consistent decision shape" if cross["local_scan_consistent_across_platforms"] else "inconsistent")),
        ("Context LF vs CRLF consistency", f"{lf['matches']}/{lf['commands_checked']} commands identical"),
    ]
    body = "".join(f"<tr><th scope=\"row\">{_esc(name)}</th><td>{_esc(value)}</td></tr>" for name, value in rows)
    return (
        '<div class="preflight-stats">'
        '<table><caption>Measured on the committed static regression corpus (no commands executed)</caption>'
        f'<tbody>{body}</tbody></table>'
        '<p class="preflight-note">These numbers describe a curated deterministic regression corpus whose expectations were '
        'authored alongside the static rules; they are not a random sample and do not support any universal-detection claim. '
        'Unknown is a deliberate abstention when static evidence is insufficient. Raw data: '
        '<a href="https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/execution/corpus.json">corpus.json</a> and '
        '<a href="https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/execution/results.json">results.json</a>.'
        '</p></div>'
    )


def render_page(markdown_source: str) -> tuple[str, str]:
    """Convert the markdown source and substitute the demo/stats markers."""
    import markdown as md_module

    md = md_module.Markdown(
        extensions=["fenced_code", "tables", "toc", "attr_list", "sane_lists"],
        extension_configs={"toc": {"permalink": False}},
    )
    body = md.convert(markdown_source)
    toc = md.toc or ""
    demo_html = render_demo_html(build_demo_payload())
    stats_html = render_stats_html()
    for marker, replacement, required in (
        ("<!--PREFLIGHT_DEMO-->", demo_html, True),
        ("<!--PREFLIGHT_STATS-->", stats_html, False),
    ):
        if marker in body:
            body = body.replace(marker, replacement)
        elif required:
            raise RuntimeError(f"agent-execution source is missing marker {marker}")
    if "<!--PREFLIGHT_DEMO-->" in body:
        raise RuntimeError("Unreplaced preflight demo marker")
    # main table is a scrollable region under the site CSS; make every table keyboard-focusable.
    body = body.replace("<table>", '<table tabindex="0">')
    return body, toc
