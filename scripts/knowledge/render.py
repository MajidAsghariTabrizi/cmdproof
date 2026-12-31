"""Render the derived ``/knowledge/`` page from specs and curated mistakes.

This module uses only the Python standard library. The GitHub Pages workflow
installs only the ``markdown`` package and does not install CmdProof itself, so
the page is built by reading JSON files directly from the repository:

* ``specs/index.json`` and each referenced ``specs/<tool>/spec.json``
* ``knowledge/common_mistakes.json`` (curated, evidence-verified examples)

Nothing here imports ``cmdproof`` or defines a second command-spec schema.
"""

from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote, urlparse

ROOT = Path(__file__).resolve().parents[2]
REPO_URL = "https://github.com/MajidAsghariTabrizi/cmdproof"
GITHUB_BLOB = f"{REPO_URL}/blob/main/"
SITE_BASE = "https://majidasgharitabrizi.github.io/cmdproof/"

SLUG = "knowledge"
TITLE = "Command intelligence knowledge base"
DESCRIPTION = (
    "How one verified CmdProof command specification supports validation, MCP, "
    "GitHub Actions, the playground, challenges, docs, tests, explanations, "
    "corrections and custom specifications."
)

EVIDENCE_TYPES = ("verified-spec", "docs-example", "public-issue")
CORRECTION_CONFIDENCE = ("high", "medium")
SURFACES = (
    "cli-validation",
    "mcp-validation",
    "github-action-reporting",
    "playground",
    "challenge",
    "docs",
    "regression-tests",
    "explanations",
    "agent-correction",
    "custom-enterprise-specifications",
)

# Fixed playground preset IDs that exist in scripts/playground/content.html.
# Only preset IDs are placed in URLs; command text never goes into a URL.
PLAYGROUND_PRESETS = {
    "mistake-pytest-verbsoe": "ai-typo",
    "mistake-git-comit": "ai-subcommand",
    "mistake-docker-plugins-set": "docker-plugin",
    "mistake-docker-image-missing-rm": "docker-mistake",
    "mistake-kubectl-namespce": "ai-flag",
}

# Relative links used on the page. The page is served at /knowledge/, depth 1.
ALLOWED_PAGE_LINKS = {
    "playground",
    "supported-commands",
    "adding-a-spec",
    "autopsy",
    "challenge",
    "report-card",
    "reliability",
    "limitations",
    "quickstart",
    "examples",
    "faq",
    "github-actions",
    "mcp",
    "integrations",
    "contributing",
}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _code(value: object) -> str:
    return f"<code>{_esc(value)}</code>"


def _blob_url(path: str) -> str:
    return GITHUB_BLOB + quote(path, safe="/")


def _path_link(path: str) -> str:
    return f'<a href="{_esc(_blob_url(path))}">{_code(path)}</a>'


def _path_links(paths: tuple[str, ...] | list[str]) -> str:
    return " · ".join(_path_link(p) for p in paths)


def _url_link(url: str, label: str | None = None) -> str:
    return f'<a href="{_esc(url)}">{_esc(label if label is not None else url)}</a>'


def _page_link(slug: str, label: str) -> str:
    if slug not in ALLOWED_PAGE_LINKS:
        raise ValueError(f"disallowed page slug: {slug}")
    return f'<a href="../{_esc(slug)}/">{_esc(label)}</a>'


def _fmt(number: int) -> str:
    return f"{number:,}"


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _iter_subcommands(node: dict):
    for sub in (node.get("subcommands") or {}).values():
        yield sub
        yield from _iter_subcommands(sub)


def _spec_stats(spec: dict) -> dict:
    subs = list(_iter_subcommands(spec))
    global_options = list(spec.get("global_options") or [])
    sub_options = [opt for sub in subs for opt in (sub.get("options") or [])]
    options = global_options + sub_options
    positionals = list(spec.get("positionals") or [])
    for sub in subs:
        positionals.extend(sub.get("positionals") or [])

    plugin_profiles: Counter[str] = Counter()
    if spec.get("plugin_capable"):
        for opt in options:
            doc_ref = opt.get("doc_ref")
            if doc_ref:
                plugin_profiles[doc_ref] += 1

    return {
        "top_subcommands": len(spec.get("subcommands") or {}),
        "subcommands": len(subs),
        "global_options": len(global_options),
        "subcommand_options": len(sub_options),
        "options": len(options),
        "deprecated_options": sum(1 for o in options if o.get("deprecated")),
        "deprecated_subcommands": sum(1 for s in subs if s.get("deprecated")),
        "takes_value": sum(1 for o in options if o.get("takes_value")),
        "value_choices": sum(1 for o in options if o.get("value_choices")),
        "positionals": len(positionals),
        "positional_choices": sum(1 for p in positionals if p.get("choices")),
        "aliased_subcommands": sum(1 for s in subs if s.get("aliases")),
        "aliased_options": sum(1 for o in options if o.get("aliases")),
        "version_gated": sum(1 for o in options if o.get("version_range"))
        + sum(1 for s in subs if s.get("version_range")),
        "plugin_profiles": sorted(plugin_profiles.items()),
    }


def _load_data(root: Path) -> tuple[dict, list[dict], list[dict]]:
    index = _read_json(root / "specs" / "index.json")
    keys_by_rel: dict[str, list[str]] = defaultdict(list)
    specs_by_rel: dict[str, dict] = {}
    for key, rel in index.items():
        keys_by_rel[rel].append(key)
        if rel not in specs_by_rel:
            specs_by_rel[rel] = _read_json(root / "specs" / rel)

    tools: list[dict] = []
    for rel in sorted(specs_by_rel, key=lambda item: specs_by_rel[item]["name"]):
        spec = specs_by_rel[rel]
        tools.append(
            {
                "rel": rel,
                "spec_path": f"specs/{rel}",
                "index_keys": sorted(keys_by_rel[rel]),
                "spec": spec,
                "stats": _spec_stats(spec),
            }
        )

    mistakes = _read_json(root / "knowledge" / "common_mistakes.json")
    if not isinstance(mistakes, list):
        raise ValueError("knowledge/common_mistakes.json must contain a JSON array")
    return index, tools, mistakes


def _profile_label(url: str) -> str:
    parsed = urlparse(url)
    if parsed.netloc == "github.com":
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[1]}"
    return parsed.netloc or url


def _evidence_html(evidence: dict) -> str:
    ref = str(evidence.get("reference", ""))
    ref_path = ref.split("#", 1)[0]
    bits = [f"<code>{_esc(evidence.get('type', 'unknown'))}</code>", _path_link(ref_path)]
    url = evidence.get("url")
    if url:
        bits.append(_url_link(str(url), "upstream reference"))
    note = evidence.get("note")
    if note:
        bits.append(_esc(note))
    return " · ".join(bits)


def _render_mistake_row(mistake: dict) -> str:
    invalid = _code(mistake["command_invalid"])
    corrected = _code(mistake["command_corrected"])
    codes = ", ".join(_code(code) for code in mistake["finding_codes"])
    confidence = _code(mistake["correction_confidence"])

    consumers: list[str] = []
    surfaces = mistake.get("surfaces") or []
    preset = PLAYGROUND_PRESETS.get(mistake["id"])
    if "playground" in surfaces and preset:
        label = "Try the same mistake in the playground"
        if mistake["id"] != "mistake-docker-image-missing-rm":
            label = "Try it in the playground"
        url = f"{SITE_BASE}playground/?try={quote(preset)}"
        consumers.append(f"{_url_link(url, label)} ({_code(preset)})")
    if "agent-correction" in surfaces:
        consumers.append(
            "Agent correction: deterministic high-confidence suggestion revalidates to the corrected command"
        )
    if not consumers:
        consumers.append("Documented example plus regression validation")
    consumers.append(f'<small>Surfaces: {_esc(", ".join(surfaces))}</small>')
    consumers.append(f"<small>Entry ID: {_code(mistake['id'])}</small>")

    return (
        "<tr>"
        f"<td>{invalid} → {corrected}</td>"
        f"<td>{codes}</td>"
        f"<td>{_esc(mistake['why'])}<br><small>Confidence: {confidence} · Evidence: {_evidence_html(mistake['evidence'])}</small></td>"
        f"<td>{'<br>'.join(consumers)}</td>"
        "</tr>"
    )


def _render_architecture_section(tools: list[dict], mistakes: list[dict], index: dict) -> str:
    total_top = sum(t["stats"]["top_subcommands"] for t in tools)
    total_subs = sum(t["stats"]["subcommands"] for t in tools)
    total_global = sum(t["stats"]["global_options"] for t in tools)
    total_sub_opts = sum(t["stats"]["subcommand_options"] for t in tools)
    total_options = sum(t["stats"]["options"] for t in tools)
    total_dep_opts = sum(t["stats"]["deprecated_options"] for t in tools)
    total_dep_subs = sum(t["stats"]["deprecated_subcommands"] for t in tools)
    total_takes_value = sum(t["stats"]["takes_value"] for t in tools)
    total_value_choices = sum(t["stats"]["value_choices"] for t in tools)
    total_positionals = sum(t["stats"]["positionals"] for t in tools)
    total_pos_choices = sum(t["stats"]["positional_choices"] for t in tools)
    total_aliased_subs = sum(t["stats"]["aliased_subcommands"] for t in tools)
    total_aliased_opts = sum(t["stats"]["aliased_options"] for t in tools)
    total_version_gated = sum(t["stats"]["version_gated"] for t in tools)
    plugin_tools = [t["spec"]["name"] for t in tools if t["spec"].get("plugin_capable")]
    external_tools = [t["spec"]["name"] for t in tools if t["spec"].get("external_subcommands")]
    verified_dates = sorted(
        {
            str(t["spec"].get("source", {}).get("verified_at"))
            for t in tools
            if t["spec"].get("source", {}).get("verified_at")
        }
    )
    alias_bits = []
    for tool in tools:
        spec = tool["spec"]
        if spec.get("aliases"):
            alias_bits.append(f"{spec['name']} → {', '.join(spec['aliases'])}")
    profiled = [t for t in tools if t["stats"]["plugin_profiles"]]
    profile_notes = []
    for tool in profiled:
        bits = [
            f"{_esc(_profile_label(url))} ({_fmt(count)} option entries)"
            for url, count in tool["stats"]["plugin_profiles"]
        ]
        profile_notes.append(f"{_esc(tool['spec']['name'])}: " + ", ".join(bits))
    plugin_summary = (
        f"plugin_capable: {_esc(', '.join(plugin_tools) or 'none')}; "
        f"external_subcommands: {_esc(', '.join(external_tools) or 'none')}; "
        f"pinned extension profiles: {'; '.join(profile_notes) or 'none'}"
    )
    conf_counts = Counter(m["correction_confidence"] for m in mistakes)
    auto_count = sum(1 for m in mistakes if "agent-correction" in (m.get("surfaces") or []))
    preset_count = sum(1 for m in mistakes if "playground" in (m.get("surfaces") or []))
    covered_tools = sorted({m["tool"] for m in mistakes})

    rows = [
        (
            "Tool name, executable and aliases",
            "<code>CommandSpec.name</code>, <code>executable</code>, <code>aliases</code>; <code>specs/index.json</code>",
            f"{_fmt(len(tools))} specs resolved from {_fmt(len(index))} index keys"
            + (f"; spec aliases: {'; '.join(_esc(bit) for bit in alias_bits)}" if alias_bits else ""),
        ),
        (
            "Command path",
            "<code>subcommands</code> tree; subcommand <code>aliases</code>",
            f"{_fmt(total_top)} top-level and {_fmt(total_subs)} total subcommand nodes; "
            f"{_fmt(total_aliased_subs)} nodes carry aliases",
        ),
        (
            "Version range",
            "<code>version_tested</code>, <code>version_range</code>; optional per-node <code>version_range</code>",
            f"{_fmt(len(tools))} specs declare a tested version and supported range; "
            f"{_fmt(total_version_gated)} per-node <code>version_range</code> gates in current specs",
        ),
        (
            "Supported options",
            "<code>global_options</code> + <code>subcommands[].options</code>",
            f"{_fmt(total_options)} option entries ({_fmt(total_global)} global + {_fmt(total_sub_opts)} subcommand); "
            f"{_fmt(total_aliased_opts)} options carry aliases",
        ),
        (
            "Required values",
            "<code>takes_value</code>, <code>value_optional</code>, <code>value_name</code>",
            f"{_fmt(total_takes_value)} option entries take a value (required unless <code>value_optional</code> is set)",
        ),
        (
            "Value constraints",
            "<code>value_choices</code> on options; positional <code>choices</code>",
            f"{_fmt(total_value_choices)} options with closed value choices; "
            f"{_fmt(total_pos_choices)} positional slots with choices",
        ),
        (
            "Argument structure",
            "<code>positionals</code> with <code>min_count</code>, <code>max_count</code>, <code>pass_through_rest</code>",
            f"{_fmt(total_positionals)} positional slots across the supported specs",
        ),
        (
            "Deprecated options and subcommands",
            "<code>deprecated</code>, <code>deprecated_message</code>; <code>DEPRECATED_OPTION</code> / <code>DEPRECATED_SUBCOMMAND</code>",
            f"{_fmt(total_dep_opts)} deprecated options and {_fmt(total_dep_subs)} deprecated subcommands",
        ),
        (
            "Known plugin dependencies",
            "<code>plugin_capable</code>, <code>external_subcommands</code>, option <code>doc_ref</code>",
            plugin_summary,
        ),
        (
            "Version-specific changes",
            "Per-node <code>version_range</code> and deprecated markers; no free-form changelog field",
            f"{_fmt(total_version_gated)} per-node <code>version_range</code> gates; changes are otherwise represented "
            "only by deprecated markers and the spec-level tested version and range",
        ),
        (
            "Evidence and provenance",
            "<code>source.type</code>, <code>references</code>, <code>snapshot</code>, <code>verified_at</code>, <code>verified_version</code>, <code>notes</code>; mistake <code>evidence</code>",
            f"{_fmt(len(tools))} specs carry source metadata (verified dates: "
            f"{_esc(', '.join(verified_dates) or 'none recorded')}); every mistake carries a typed evidence reference",
        ),
        (
            "Common mistakes and verified corrections",
            "<code>knowledge/common_mistakes.json</code> referencing <code>spec_path</code> and the spec's <code>tool</code>",
            f"{_fmt(len(mistakes))} entries across {_fmt(len(covered_tools))} tools; "
            f"{_fmt(conf_counts.get('high', 0))} high and {_fmt(conf_counts.get('medium', 0))} medium correction confidence; "
            f"{_fmt(auto_count)} deterministically auto-correctable; {_fmt(preset_count)} linked to existing playground presets",
        ),
        (
            "Confidence and intent limits",
            "<code>confidence</code>, spec <code>notes</code>, <code>correction_confidence</code>, <code>intent_claim</code>",
            f"all {_fmt(len(mistakes))} entries set <code>intent_claim: false</code>; corrections are verified valid "
            "commands, not inferred user intent",
        ),
    ]
    body_rows = "\n".join(
        f"<tr><th scope=\"row\">{dimension}</th><td>{location}</td><td>{derived}</td></tr>"
        for dimension, location, derived in rows
    )

    return f"""
<h2 id="architecture">One source of truth, many surfaces</h2>
<p>Everything on this page is derived at render time from two inputs that already
live in the repository: <code>specs/index.json</code> plus each
<code>specs/&lt;tool&gt;/spec.json</code>, and the small curated sidecar
<code>knowledge/common_mistakes.json</code>. The renderer
(<code>scripts/knowledge/render.py</code>) uses only the Python standard library
and does not import the CmdProof engine, so the documentation build needs no
extra dependency and the numbers cannot drift from the specs.</p>
<p><code>specs/*/spec.json</code> are the authoritative contracts consumed by the
validator, registry, MCP server, GitHub Action reporting, playground wheel and
tests. This page is a <strong>derived view</strong>, not a second schema: names,
aliases, version ranges, counts, provenance, deprecated markers and plugin flags
are read directly from the specs instead of being retyped. The curated mistakes
layer references specs by <code>spec_path</code> and reuses the validator's own
finding codes; it adds no runtime validation rules.</p>
<p>Current derived totals: <strong>{_fmt(len(tools))} tools</strong> from
{_fmt(len(index))} executable index keys, <strong>{_fmt(total_subs)} subcommand nodes</strong>,
<strong>{_fmt(total_options)} option entries</strong> (of which {_fmt(total_dep_opts)} are deprecated),
and <strong>{_fmt(len(mistakes))} curated mistake/correction pairs</strong> across
{_fmt(len(covered_tools))} tools.</p>

<h3 id="knowledge-dimensions">What one command entry carries</h3>
<table>
<thead><tr><th scope="col">Knowledge dimension</th><th scope="col">Authoritative location in existing specs</th><th scope="col">Derived state in current specs</th></tr></thead>
<tbody>
{body_rows}
</tbody>
</table>
"""


def _render_surfaces_section() -> str:
    rows = [
        (
            "1",
            "CLI validation",
            "Parses a simple POSIX-style command and checks subcommands, options, values, positionals, version range and deprecated markers against the verified spec. Nothing is executed.",
            ("src/cmdproof/validator/engine.py", "src/cmdproof/parser/shell.py", "src/cmdproof/registry/store.py", "src/cmdproof/cli.py"),
            [("quickstart", "Quick start")],
        ),
        (
            "2",
            "MCP validation",
            "The MCP server exposes the same validator through the tools <code>validate_command</code>, <code>validate_argv</code>, <code>scan_script</code>, <code>list_supported_commands</code> and <code>get_validation_explanation</code>.",
            ("src/cmdproof/mcp/server.py", "docs/MCP.md"),
            [("mcp", "MCP server")],
        ),
        (
            "3",
            "GitHub Action reporting",
            "Scan results become pull-request annotations, job summaries and opt-in PR comments. Finding codes, messages and suggestions come from the same validator.",
            ("src/cmdproof/github_report.py", "action.yml", "docs/GITHUB_ACTIONS.md"),
            [("github-actions", "GitHub Actions")],
        ),
        (
            "4",
            "Playground",
            "The browser worker runs the real CmdProof wheel via Pyodide. Fixed preset links (<code>?try=&lt;preset-id&gt;</code>) demonstrate verified cases; this page links only preset IDs that exist in <code>scripts/playground/content.html</code>.",
            ("scripts/playground/content.html", "scripts/playground/playground.js", "scripts/playground/worker.js", "scripts/playground/README.md"),
            [("playground", "Playground")],
        ),
        (
            "5",
            "Learning challenges",
            "The challenge question bank validates its recorded commands with the same engine before marking a question verified.",
            ("scripts/challenge/questions.json", "scripts/challenge/verify_questions.py", "tests/unit/test_challenge_bank.py"),
            [("challenge", "Challenge")],
        ),
        (
            "6",
            "Public documentation",
            "This derived page, the supported-commands page and the command guides document the same specs and curated examples. Counts on this page are generated, not retyped.",
            ("scripts/knowledge/render.py", "knowledge/common_mistakes.json", "docs/KNOWLEDGE_BASE.md", "docs/COMMAND_SPECIFICATIONS.md"),
            [("supported-commands", "Supported commands")],
        ),
        (
            "7",
            "Regression tests",
            "Every curated mistake is revalidated: the invalid command must be <code>INVALID</code> with the listed finding codes and the corrected command must be <code>VALID</code>. Validator, correction and benchmark suites share the same specs.",
            ("tests/unit/test_knowledge_base.py", "tests/unit/test_validator_cases.py", "tests/unit/test_corrections.py", "benchmarks/datasets/invalid.jsonl"),
            [],
        ),
        (
            "8",
            "Error explanations",
            "Finding codes map to titles, summaries and how-to-fix guidance used by CLI and MCP explanations; curated mistakes reuse the same finding-code vocabulary.",
            ("src/cmdproof/evidence/__init__.py", "src/cmdproof/api.py", "src/cmdproof/models.py"),
            [],
        ),
        (
            "9",
            "Agent-assisted correction",
            "Deterministic <code>build_correction</code> applies only high-confidence validator suggestions, one token at a time, and revalidates each step; medium- and low-confidence suggestions stay review-only. The curated <code>command_corrected</code> values are separately verified examples, not runtime rules injected into the engine.",
            ("src/cmdproof/corrections.py", "src/cmdproof/suggestions/__init__.py", "src/cmdproof/validator/engine.py"),
            [],
        ),
        (
            "10",
            "Custom enterprise specifications",
            "The published <code>CommandSpec</code> schema and registry adapter path are shared; a knowledge entry references <code>spec_path</code> and <code>tool</code> and stores no validator logic. Evaluation: a private spec bundle can reuse this entry shape, but no enterprise knowledge loader ships in v0.3.x and this page derives built-in specs only.",
            ("schemas/command-spec.schema.json", "src/cmdproof/models.py", "src/cmdproof/registry/store.py", "docs/ADDING_A_SPEC.md"),
            [("adding-a-spec", "Adding a CLI specification")],
        ),
    ]
    body_rows = []
    for number, surface, consumes, paths, links in rows:
        link_html = ""
        if links:
            link_html = "<br>" + " · ".join(_page_link(slug, label) for slug, label in links)
        body_rows.append(
            f"<tr><td>{_esc(number)}</td><th scope=\"row\">{_esc(surface)}</th>"
            f"<td>{consumes}<br><small>Evidence: {_path_links(paths)}{link_html}</small></td></tr>"
        )
    return f"""
<h2 id="surfaces">Ten surfaces, one verified code path</h2>
<p>The same verified knowledge is consumed by ten surfaces. The table maps each
surface to the code or page that consumes it and to the repository paths that
make the linkage auditable.</p>
<table>
<thead><tr><th scope="col">#</th><th scope="col">Surface</th><th scope="col">How it consumes the same knowledge</th><th scope="col">Evidence paths</th></tr></thead>
<tbody>
{''.join(body_rows)}
</tbody>
</table>
"""


def _render_tool_card(tool: dict, tool_mistakes: list[dict]) -> str:
    spec = tool["spec"]
    stats = tool["stats"]
    name = spec["name"]
    source = spec.get("source") or {}
    aliases = spec.get("aliases") or []
    executable_bits = _code(spec["executable"])
    if aliases:
        executable_bits += " (aliases: " + ", ".join(_code(a) for a in aliases) + ")"
    executable_bits += "; <code>specs/index.json</code> keys: " + ", ".join(
        _code(key) for key in tool["index_keys"]
    )

    option_style = spec.get("option_style", "not declared")
    unknown_option = spec.get("unknown_option_policy", "not declared")
    unknown_subcommand = spec.get("unknown_subcommand_policy", "not declared")
    plugin_capable = bool(spec.get("plugin_capable"))
    external_subcommands = bool(spec.get("external_subcommands"))
    opaque = bool(spec.get("opaque"))

    references = source.get("references") or []
    reference_links = ", ".join(_url_link(str(url)) for url in references) if references else "none recorded"
    provenance = (
        f"source type <code>{_esc(source.get('type', 'not declared'))}</code>; "
        f"verified <code>{_esc(source.get('verified_at', 'not recorded'))}</code> "
        f"against <code>{_esc(source.get('verified_version', 'not recorded'))}</code>; "
        f"references: {reference_links}"
    )
    snapshot = source.get("snapshot")
    if snapshot:
        provenance += f"; help snapshot: {_path_link(str(snapshot))}"

    if stats["plugin_profiles"]:
        profile_bits = ", ".join(
            f"{_esc(_profile_label(url))} ({_fmt(count)} option entries; {_url_link(url, 'pinned source')})"
            for url, count in stats["plugin_profiles"]
        )
        plugin_line = (
            f"<li><strong>Known plugin dependencies:</strong> {profile_bits}. "
            "Other project-defined options are reported as <code>UNVERIFIED</code> when extension context is detected.</li>"
        )
    else:
        plugin_line = (
            "<li><strong>Known plugin dependencies:</strong> no pinned extension option profiles in this spec "
            f"(<code>plugin_capable: {str(plugin_capable).lower()}</code>, "
            f"<code>external_subcommands: {str(external_subcommands).lower()}</code>).</li>"
        )

    notes_parts = []
    if source.get("notes"):
        notes_parts.append(f"<p><strong>Source notes:</strong> {_esc(source['notes'])}</p>")
    if spec.get("notes"):
        notes_parts.append(f"<p><strong>Specification notes:</strong> {_esc(spec['notes'])}</p>")
    notes_html = ""
    if notes_parts:
        notes_html = (
            "<details><summary>Specification notes and limits</summary>"
            + "".join(notes_parts)
            + "</details>"
        )

    if tool_mistakes:
        mistake_rows = "".join(_render_mistake_row(m) for m in tool_mistakes)
        mistakes_html = f"""
<table>
<thead><tr><th scope="col">Mistake (INVALID) → verified correction (VALID)</th><th scope="col">Finding codes</th><th scope="col">Why and evidence</th><th scope="col">Consumers and links</th></tr></thead>
<tbody>
{mistake_rows}
</tbody>
</table>"""
    else:
        mistakes_html = "<p>No curated common mistakes for this tool yet.</p>"

    return f"""
<details id="tool-{_esc(name)}">
<summary><strong>{_esc(name)}</strong> — {_esc(spec.get("description", ""))} · tested <code>{_esc(spec["version_tested"])}</code> · {_fmt(stats["options"])} options · {_fmt(len(tool_mistakes))} curated mistakes</summary>
<h3>{_esc(name)}</h3>
<p>{_esc(spec.get("description", ""))}</p>
<ul>
<li><strong>Version:</strong> tested <code>{_esc(spec["version_tested"])}</code>; supported range <code>{_esc(spec["version_range"])}</code>; confidence <code>{_esc(spec["confidence"])}</code>; adapter <code>{_esc(spec["adapter_version"])}</code>.</li>
<li><strong>Executables and aliases:</strong> {executable_bits}.</li>
<li><strong>Command tree:</strong> {_fmt(stats["top_subcommands"])} top-level subcommands, {_fmt(stats["subcommands"])} total including nested; {_fmt(stats["aliased_subcommands"])} subcommands carry aliases.</li>
<li><strong>Options:</strong> {_fmt(stats["options"])} total ({_fmt(stats["global_options"])} global + {_fmt(stats["subcommand_options"])} subcommand); {_fmt(stats["takes_value"])} take a value; {_fmt(stats["value_choices"])} have closed value choices; {_fmt(stats["aliased_options"])} carry aliases.</li>
<li><strong>Deprecated markers:</strong> {_fmt(stats["deprecated_options"])} deprecated options and {_fmt(stats["deprecated_subcommands"])} deprecated subcommands.</li>
<li><strong>Arguments and version gating:</strong> {_fmt(stats["positionals"])} positional slots ({_fmt(stats["positional_choices"])} with closed choices); {_fmt(stats["version_gated"])} per-node <code>version_range</code> gates.</li>
<li><strong>Syntax and unknown handling:</strong> option style <code>{_esc(option_style)}</code>; unknown options <code>{_esc(unknown_option)}</code>; unknown subcommands <code>{_esc(unknown_subcommand)}</code>; plugin-capable <code>{str(plugin_capable).lower()}</code>; external subcommands <code>{str(external_subcommands).lower()}</code>; opaque <code>{str(opaque).lower()}</code>.</li>
{plugin_line}
<li><strong>Provenance:</strong> {provenance}.</li>
<li><strong>Spec file:</strong> {_path_link(tool["spec_path"])}.</li>
</ul>
{notes_html}
<h4>Common mistakes and verified corrections ({_fmt(len(tool_mistakes))})</h4>
{mistakes_html}
</details>"""


def _render_tools_section(tools: list[dict], mistakes: list[dict]) -> str:
    mistakes_by_tool: dict[str, list[dict]] = defaultdict(list)
    for entry in mistakes:
        mistakes_by_tool[entry["tool"]].append(entry)

    conf_counts = Counter(m["correction_confidence"] for m in mistakes)
    code_counts: Counter[str] = Counter()
    for entry in mistakes:
        code_counts.update(set(entry["finding_codes"]))
    auto_count = sum(1 for m in mistakes if "agent-correction" in (m.get("surfaces") or []))
    preset_count = sum(1 for m in mistakes if "playground" in (m.get("surfaces") or []))
    code_summary = ", ".join(
        f"{_code(code)} ({count})" for code, count in sorted(code_counts.items(), key=lambda item: (-item[1], item[0]))
    )

    overview_rows = []
    for tool in tools:
        spec = tool["spec"]
        stats = tool["stats"]
        name = spec["name"]
        count = len(mistakes_by_tool.get(name, []))
        overview_rows.append(
            "<tr>"
            f'<th scope="row"><a href="#tool-{_esc(name)}">{_esc(name)}</a></th>'
            f"<td><code>{_esc(spec['version_tested'])}</code><br><small><code>{_esc(spec['version_range'])}</code></small></td>"
            f"<td>{_fmt(stats['top_subcommands'])} / {_fmt(stats['subcommands'])}</td>"
            f"<td>{_fmt(stats['options'])}<br><small>{_fmt(stats['global_options'])} global + {_fmt(stats['subcommand_options'])} sub</small></td>"
            f"<td>{_fmt(stats['deprecated_options'])} options<br><small>{_fmt(stats['deprecated_subcommands'])} subcommands</small></td>"
            f"<td>plugin {str(bool(spec.get('plugin_capable'))).lower()}<br><small>external {str(bool(spec.get('external_subcommands'))).lower()}</small></td>"
            f"<td>{count}</td>"
            f"<td>{_path_link(tool['spec_path'])}</td>"
            "</tr>"
        )
    overview = f"""
<table>
<thead><tr>
<th scope="col">Tool</th>
<th scope="col">Tested version / range</th>
<th scope="col">Subcommands (top / all)</th>
<th scope="col">Options (global + sub)</th>
<th scope="col">Deprecated</th>
<th scope="col">Plugin / external</th>
<th scope="col">Curated mistakes</th>
<th scope="col">Spec</th>
</tr></thead>
<tbody>
{''.join(overview_rows)}
</tbody>
</table>"""

    cards = "\n".join(_render_tool_card(tool, mistakes_by_tool.get(tool["spec"]["name"], [])) for tool in tools)

    return f"""
<h2 id="tools">Tools and verified knowledge</h2>
<p>Generated from <code>specs/index.json</code>, each <code>specs/&lt;tool&gt;/spec.json</code>
and <code>knowledge/common_mistakes.json</code>. The layer currently holds
<strong>{_fmt(len(mistakes))} curated mistake entries across {_fmt(len(mistakes_by_tool))} tools</strong>:
{_fmt(conf_counts.get("high", 0))} high-confidence and {_fmt(conf_counts.get("medium", 0))} medium-confidence
corrections, {_fmt(auto_count)} automatically correctable by <code>build_correction</code>, and
{_fmt(preset_count)} linked to existing playground presets. Finding codes covered:
{code_summary}. Every entry sets <code>intent_claim: false</code>.</p>
<h3 id="tool-overview">Overview</h3>
{overview}
<h3 id="tool-cards">Per-tool specification cards</h3>
<p><small>Counts include root and nested subcommands; option counts sum global and subcommand options.
Tool cards are collapsed by default — expand one for its derived metadata, provenance,
plugin profiles, notes and mistakes. Each mistake pair is validated by
<code>tests/unit/test_knowledge_base.py</code>.</small></p>
{cards}
"""


def _render_confidence_section(tools: list[dict], mistakes: list[dict]) -> str:
    total_dep_opts = sum(t["stats"]["deprecated_options"] for t in tools)
    total_dep_subs = sum(t["stats"]["deprecated_subcommands"] for t in tools)
    total_gated = sum(t["stats"]["version_gated"] for t in tools)
    pytest_tool = next((t for t in tools if t["spec"].get("plugin_capable")), None)
    profiles = []
    if pytest_tool is not None:
        for url, count in pytest_tool["stats"]["plugin_profiles"]:
            profiles.append(f"{_esc(_profile_label(url))} ({_fmt(count)} option entries, {_url_link(url, 'pinned source')})")
    profile_text = "; ".join(profiles) if profiles else "none"
    correction_conf = Counter(m["correction_confidence"] for m in mistakes)
    return f"""
<h2 id="confidence">Confidence and limitations</h2>
<h3 id="captured">What the specifications capture</h3>
<ul>
<li><strong>Command surface from captured help output.</strong> Built-in specs are generated from real help snapshots (see each tool's <code>source.snapshot</code>, <code>source.verified_at</code> and <code>source.verified_version</code>) plus curated public-documentation entries where help output is silent. The tested version and supported range are explicit on every spec.</li>
<li><strong>Static contract checks.</strong> Subcommand paths, option names, closed value choices, required values, positional arity, repeatability conflicts, deprecated markers and version-range gating where encoded.</li>
<li><strong>Abstention by design.</strong> Open policies and unknown constructs return <code>UNVERIFIED</code> rather than a guessed verdict; unsupported shell syntax returns <code>UNSUPPORTED</code>.</li>
<li><strong>Provenance.</strong> Every validated command can point to a built-in spec and docs references; every curated mistake carries a typed evidence record (verified spec, docs example or public issue) and expects exact finding codes.</li>
</ul>

<h3 id="not-captured">What is not modelled (honest gaps)</h3>
<ul>
<li><strong>Runtime behavior and safety.</strong> Specs describe the CLI surface, not authentication, network calls, filesystem effects, Kubernetes admission or server-side behavior. <code>VALID</code> means the command matches the verified specification; it is <strong>not</strong> execution approval, and CmdProof never executes the command. See the <a href="../limitations/">limitations page</a>.</li>
<li><strong>Environment and configuration files.</strong> Options supplied through <code>addopts</code>/ini files (pytest), <code>.npmrc</code> or pnpm rc files, git config or aliases, and project-defined plugin options are outside the command line. For pytest, plugin-aware classification can report unknown options as <code>UNVERIFIED</code> when project plugin context is detected.</li>
<li><strong>Free-form version change logs.</strong> Specs record a tested version, a supported range, deprecated markers and an optional per-node <code>version_range</code>. Current specs contain {_fmt(total_gated)} per-node <code>version_range</code> gates and no changelog or release-history field. Per-node deprecation is modelled for {_fmt(total_dep_opts)} options and {_fmt(total_dep_subs)} subcommands; behavioral differences between versions are not.</li>
<li><strong>General plugin dependency resolution.</strong> Only pytest has pinned extension option profiles ({profile_text}). Other extension mechanisms are represented by policies and flags such as <code>plugin_capable</code> and <code>external_subcommands</code>, not a dependency solver.</li>
<li><strong>User intent.</strong> No record claims inferred user intent. <code>intent_claim</code> is <code>false</code> for all {_fmt(len(mistakes))} curated mistakes. For the {correction_conf.get("medium", 0)} medium-confidence entries, the invalid form is definite but the corrected literal is an illustrative valid completion because other values are also allowed; corrections are never treated as proof of what a user meant.</li>
<li><strong>Error frequency.</strong> The common-mistakes layer is a curated set of evidence-verified examples, not telemetry and not a random sample of developer behavior. No frequency or population error-rate claim is made from it. Separate research reports keep their own denominators: for example, the real-world study scanned 30 pinned repositories and 28,386 extracted command occurrences with CmdProof 0.2.0 (<code>research/real-world/report.md</code>), and the curated benchmark has 247 maintainer-written cases — neither is used here as an error-rate estimate.</li>
<li><strong>Partial detection.</strong> A finding that is <code>UNVERIFIED</code> is abstention, not proof that a command is valid. Conversely, real defects can move between statuses as specs improve: the missing <code>rm</code> in a Docker image example was surfaced as <code>UNVERIFIED</code> in the v0.2.0 study and is reported as <code>INVALID</code> under the current spec, which is why entries here pin finding codes and tool versions.</li>
</ul>
<blockquote>Correction confidence on this page: <code>high</code> means the corrected form follows directly from the verified spec or a human-verified public fix (for example a high-confidence typo suggestion, a documented flag or a closed value choice). <code>medium</code> means the invalid form is definite but the corrected value is one illustrative valid completion among alternatives. In this dataset: {_fmt(correction_conf.get("high", 0))} high, {_fmt(correction_conf.get("medium", 0))} medium.</blockquote>
"""


def _render_contributing_section() -> str:
    spec_request = f"{REPO_URL}/issues/new?template=spec_request.yml"
    false_positive = f"{REPO_URL}/issues/new?template=false_positive.yml"
    compare = f"{REPO_URL}/compare"
    return f"""
<h2 id="contributing">Community contributions</h2>
<p>Contributions stay lightweight because the schema already exists: contributors
add evidence or specs, not a new framework.</p>
<h3 id="add-a-cli">Add or extend a CLI specification</h3>
<ol>
<li>Follow the <a href="../adding-a-spec/">Adding a CLI specification</a> guide (<code>docs/ADDING_A_SPEC.md</code>) and claim the work with the <a href="{_esc(spec_request)}">specification request form</a>.</li>
<li>Capture real help output at the pinned version, add or update the builder in <code>scripts/build_specs.py</code>, and regenerate the spec from snapshots. Never add a flag from memory.</li>
<li>Add validator and benchmark cases under <code>tests/unit/</code> and <code>benchmarks/datasets/</code>; the new tool card on this page appears automatically once <code>specs/index.json</code> and the spec exist.</li>
</ol>
<h3 id="add-a-mistake">Submit a verified common mistake</h3>
<ol>
<li>Add one entry to <code>knowledge/common_mistakes.json</code> with a unique <code>id</code>, <code>tool</code>, <code>tool_version</code>, <code>spec_path</code>, <code>command_invalid</code>, <code>command_corrected</code>, <code>finding_codes</code>, <code>why</code>, <code>correction_confidence</code>, <code>evidence</code>, <code>surfaces</code> and <code>intent_claim: false</code>.</li>
<li>Point <code>evidence</code> at a repository path (<code>specs/&lt;tool&gt;/spec.json</code>, a docs guide, or a public issue write-up) and optionally an upstream URL. Write the <code>why</code> in your own words.</li>
<li>Run <code>python -m pytest -q tests/unit/test_knowledge_base.py</code>. The test runs the real validator: the invalid command must be <code>INVALID</code> with the listed finding codes and the corrected command must be <code>VALID</code>. Use <code>correction_confidence: "medium"</code> when the correction is one illustrative valid completion among alternatives.</li>
<li>Do not claim inferred user intent or unsupported error frequency. <code>intent_claim</code> must stay <code>false</code>; add frequency claims only with a cited denominator.</li>
</ol>
<p>Use the existing <a href="{_esc(false_positive)}">false-positive form</a> (when CmdProof reported something wrongly) or open a <a href="{_esc(compare)}">pull request</a>. A separate issue template is not required for common-mistake entries; the JSON file and its test are the contribution contract. Detailed rules and the evidence policy live in <code>scripts/knowledge/README.md</code>.</p>
<p>This knowledge layer adds no schema to the published Python API and does not change
<code>cmdproof.validate_command</code>, <code>validate_argv</code>, <code>scan_text</code>, <code>build_correction</code> or MCP tool outputs; those public interfaces preserve their existing shape.</p>
"""


def render_knowledge_page(root: str | Path | None = None) -> dict:
    """Return the derived /knowledge/ page as a site-ready dictionary.

    Keys: ``slug``, ``title``, ``description`` and ``body_html`` (an HTML
    fragment with no document wrapper and no script/link tags).
    """
    root_path = Path(root) if root is not None else ROOT
    index, tools, mistakes = _load_data(root_path)

    toc = (
        '<details class="toc"><summary>On this page</summary><ul>'
        '<li><a href="#architecture">One source of truth</a></li>'
        '<li><a href="#surfaces">Ten surfaces</a></li>'
        '<li><a href="#tools">Tools and verified knowledge</a></li>'
        '<li><a href="#confidence">Confidence and limitations</a></li>'
        '<li><a href="#contributing">Community contributions</a></li>'
        "</ul></details>"
    )
    hero = f"""
<h1>{_esc(TITLE)}</h1>
<p>This page shows how a single verified command specification can serve
validation, reporting, examples, documentation, tests, explanations and
corrections without a second schema. Every count and list below is derived at
build time from <code>specs/</code> and the curated
<code>knowledge/common_mistakes.json</code>.</p>
<p class="hero-actions"><a class="btn primary" href="../playground/">Try the live playground</a>
<a class="btn" href="../supported-commands/">Supported commands</a>
<a class="btn" href="../adding-a-spec/">Add a CLI specification</a></p>
"""
    body = "\n".join(
        [
            toc,
            hero,
            _render_architecture_section(tools, mistakes, index),
            _render_surfaces_section(),
            _render_tools_section(tools, mistakes),
            _render_confidence_section(tools, mistakes),
            _render_contributing_section(),
        ]
    )
    return {
        "slug": SLUG,
        "title": TITLE,
        "description": DESCRIPTION,
        "body_html": body,
    }


if __name__ == "__main__":
    page = render_knowledge_page()
    print(f"{page['slug']}: {len(page['body_html'])} bytes")
