"""Tests for the curated command knowledge base and the derived /knowledge/ page.

Every mistake entry is verified with the real CmdProof validator: the invalid
command must be INVALID with exactly the listed finding codes, and the corrected
command must be VALID. The page renderer is also checked to use only the Python
standard library and to derive its counts from ``specs/``.
"""

from __future__ import annotations

import ast
import html
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

from cmdproof import build_correction, validate_command
from cmdproof.models import FindingCode, Status

REPO_ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_PATH = REPO_ROOT / "knowledge" / "common_mistakes.json"
RENDER_PATH = REPO_ROOT / "scripts" / "knowledge" / "render.py"
SPECS_INDEX_PATH = REPO_ROOT / "specs" / "index.json"

REQUIRED_FIELDS = {
    "id",
    "tool",
    "tool_version",
    "spec_path",
    "command_invalid",
    "command_corrected",
    "finding_codes",
    "why",
    "correction_confidence",
    "evidence",
    "surfaces",
    "intent_claim",
}
EVIDENCE_TYPES = {"verified-spec", "docs-example", "public-issue"}
CORRECTION_CONFIDENCE = {"high", "medium"}
SURFACES = {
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
}
REQUIRED_TOOLS = {"pytest", "git", "docker", "kubectl", "gh", "npm", "uv", "python", "pnpm"}
ALLOWED_PAGE_SLUGS = {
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


def _load_mistakes() -> list[dict]:
    data = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, list), "common_mistakes.json must be a JSON array"
    return data


def _load_render_module():
    spec = importlib.util.spec_from_file_location("cmdproof_knowledge_render", RENDER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _specs_by_name() -> dict[str, dict]:
    index = json.loads(SPECS_INDEX_PATH.read_text(encoding="utf-8"))
    by_name: dict[str, dict] = {}
    seen_rel: set[str] = set()
    for rel in index.values():
        if rel in seen_rel:
            continue
        seen_rel.add(rel)
        spec = json.loads((REPO_ROOT / "specs" / rel).read_text(encoding="utf-8"))
        by_name[spec["name"]] = spec
    return by_name


def _walk_subcommands(node: dict):
    for sub in (node.get("subcommands") or {}).values():
        yield sub
        yield from _walk_subcommands(sub)


def _independent_spec_counts(spec: dict) -> dict:
    subs = list(_walk_subcommands(spec))
    global_options = list(spec.get("global_options") or [])
    sub_options = [opt for sub in subs for opt in (sub.get("options") or [])]
    options = global_options + sub_options
    return {
        "subcommands_top": len(spec.get("subcommands") or {}),
        "subcommands_total": len(subs),
        "options": len(options),
        "global_options": len(global_options),
        "subcommand_options": len(sub_options),
        "deprecated_options": sum(1 for opt in options if opt.get("deprecated")),
        "deprecated_subcommands": sum(1 for sub in subs if sub.get("deprecated")),
    }


def test_common_mistakes_schema_ids_and_coverage() -> None:
    entries = _load_mistakes()
    assert len(entries) >= 15, f"expected at least 15 curated entries, found {len(entries)}"
    specs = _specs_by_name()
    assert set(specs) == REQUIRED_TOOLS

    ids: list[str] = []
    for entry in entries:
        assert set(entry) == REQUIRED_FIELDS, f"unexpected field set in {entry.get('id')}"
        assert isinstance(entry["id"], str) and re.fullmatch(r"mistake-[a-z0-9-]+", entry["id"]), entry["id"]
        ids.append(entry["id"])
        assert entry["tool"] in specs, entry["id"]
        spec = specs[entry["tool"]]
        assert entry["tool_version"] == spec["version_tested"], entry["id"]
        assert entry["spec_path"] == f"specs/{entry['tool']}/spec.json", entry["id"]
        assert (REPO_ROOT / entry["spec_path"]).is_file(), entry["id"]
        assert isinstance(entry["command_invalid"], str) and entry["command_invalid"].strip(), entry["id"]
        assert isinstance(entry["command_corrected"], str) and entry["command_corrected"].strip(), entry["id"]
        assert entry["command_invalid"] != entry["command_corrected"], entry["id"]

        codes = entry["finding_codes"]
        assert isinstance(codes, list) and codes, entry["id"]
        assert len(codes) == len(set(codes)), f"duplicate finding codes in {entry['id']}"
        valid_codes = {code.value for code in FindingCode}
        assert set(codes) <= valid_codes, entry["id"]

        assert isinstance(entry["why"], str) and len(entry["why"]) >= 25, entry["id"]
        assert entry["correction_confidence"] in CORRECTION_CONFIDENCE, entry["id"]

        evidence = entry["evidence"]
        assert isinstance(evidence, dict), entry["id"]
        assert set(evidence) <= {"type", "reference", "url", "note"}, entry["id"]
        assert {"type", "reference", "note"} <= set(evidence), entry["id"]
        assert evidence["type"] in EVIDENCE_TYPES, entry["id"]
        ref_path = str(evidence["reference"]).split("#", 1)[0]
        assert ref_path and (REPO_ROOT / ref_path).is_file(), f"{entry['id']}: missing evidence {ref_path}"
        assert isinstance(evidence["note"], str) and evidence["note"].strip(), entry["id"]
        if "url" in evidence:
            assert str(evidence["url"]).startswith("https://"), entry["id"]

        surfaces = entry["surfaces"]
        assert isinstance(surfaces, list) and surfaces, entry["id"]
        assert len(surfaces) == len(set(surfaces)), entry["id"]
        assert set(surfaces) <= SURFACES, entry["id"]
        assert entry["intent_claim"] is False, f"{entry['id']} must never claim inferred intent"

    assert len(ids) == len(set(ids)), "mistake IDs must be unique"

    counts = Counter(entry["tool"] for entry in entries)
    assert set(counts) == REQUIRED_TOOLS, f"expected coverage of all tools, got {sorted(counts)}"
    assert len(counts) >= 6
    for tool in REQUIRED_TOOLS:
        assert counts[tool] >= 2, f"{tool} has {counts[tool]} curated mistakes (target at least 2)"


def test_every_mistake_invalid_is_invalid_with_expected_codes_and_corrected_is_valid() -> None:
    entries = _load_mistakes()
    for entry in entries:
        invalid = validate_command(entry["command_invalid"])
        assert invalid.status == Status.INVALID, f"{entry['id']}: got {invalid.status.value}"
        assert invalid.original_command_executed is False
        assert invalid.spec is not None, entry["id"]
        assert invalid.spec.name == entry["tool"], entry["id"]
        assert invalid.spec.version_tested == entry["tool_version"], entry["id"]
        assert invalid.spec.spec_path == entry["spec_path"], entry["id"]
        actual_codes = {finding.code.value for finding in invalid.findings}
        assert actual_codes == set(entry["finding_codes"]), (
            f"{entry['id']}: expected {sorted(entry['finding_codes'])}, got {sorted(actual_codes)} "
            f"({[finding.message for finding in invalid.findings]})"
        )

        corrected = validate_command(entry["command_corrected"])
        assert corrected.status == Status.VALID, (
            f"{entry['id']}: corrected command is {corrected.status.value} "
            f"({[finding.code.value for finding in corrected.findings]})"
        )
        assert corrected.original_command_executed is False
        assert corrected.spec is not None, entry["id"]
        assert corrected.spec.name == entry["tool"], entry["id"]
        assert corrected.spec.spec_path == entry["spec_path"], entry["id"]
        assert not [finding for finding in corrected.findings if finding.severity.value == "error"], entry["id"]


def test_agent_correction_surface_matches_deterministic_engine() -> None:
    auto_count = 0
    for entry in _load_mistakes():
        plan = build_correction(entry["command_invalid"])
        auto = (
            plan.original_status == Status.INVALID
            and plan.corrected_command == entry["command_corrected"]
            and plan.corrected_status == Status.VALID
            and plan.changed is True
        )
        declared = "agent-correction" in entry["surfaces"]
        assert declared == auto, f"{entry['id']}: declared={declared}, deterministic={auto}"
        if auto:
            auto_count += 1
            assert entry["correction_confidence"] == "high", entry["id"]
            assert plan.steps and all(step.confidence.value == "high" for step in plan.steps), entry["id"]
        if entry["correction_confidence"] == "medium":
            assert auto is False, f"medium-confidence entry {entry['id']} must not be auto-applied"
    assert auto_count >= 1
    assert sum(1 for entry in _load_mistakes() if entry["correction_confidence"] == "medium") >= 1


def test_render_knowledge_page_contract_and_derived_counts() -> None:
    render = _load_render_module()
    page = render.render_knowledge_page()
    assert set(page) == {"slug", "title", "description", "body_html"}
    assert page["slug"] == "knowledge"
    assert page["title"] == "Command intelligence knowledge base"
    assert isinstance(page["description"], str) and page["description"]
    body = page["body_html"]
    assert isinstance(body, str) and body
    assert "<h1>Command intelligence knowledge base</h1>" in body

    lowered = body.lower()
    for forbidden in ("<html", "<head", "<body", "<script", "<link"):
        assert forbidden not in lowered, f"body_html must not contain {forbidden}"

    # Links: no root-absolute links; relative links only target known site slugs.
    hrefs = re.findall(r'href="([^"]*)"', body)
    assert hrefs
    for raw_href in hrefs:
        href = html.unescape(raw_href)
        assert not href.startswith("/"), f"root-absolute link: {href}"
        if href.startswith(("https://", "#")):
            continue
        assert href.startswith("../"), f"unexpected link: {href}"
        slug = href[3:].split("/", 1)[0]
        assert slug in ALLOWED_PAGE_SLUGS, f"disallowed relative link: {href}"

    for anchor in ("architecture", "surfaces", "tools", "confidence", "contributing"):
        assert f'id="{anchor}"' in body
    for surface in (
        "CLI validation",
        "MCP validation",
        "GitHub Action reporting",
        "Playground",
        "Learning challenges",
        "Public documentation",
        "Regression tests",
        "Error explanations",
        "Agent-assisted correction",
        "Custom enterprise specifications",
    ):
        assert surface in body, f"missing surface row: {surface}"

    for evidence_path in (
        "src/cmdproof/validator/engine.py",
        "src/cmdproof/mcp/server.py",
        "src/cmdproof/github_report.py",
        "scripts/playground/",
        "scripts/challenge/questions.json",
        "scripts/knowledge/render.py",
        "tests/unit/test_knowledge_base.py",
        "src/cmdproof/evidence/__init__.py",
        "src/cmdproof/corrections.py",
        "schemas/command-spec.schema.json",
        "knowledge/common_mistakes.json",
    ):
        assert evidence_path in body, f"missing evidence path: {evidence_path}"

    # Counts are computed independently from specs and must appear in the page.
    specs = _specs_by_name()
    total_options = 0
    total_deprecated_options = 0
    for name, spec in specs.items():
        counts = _independent_spec_counts(spec)
        total_options += counts["options"]
        total_deprecated_options += counts["deprecated_options"]
        assert f'id="tool-{name}"' in body
        assert f"<code>{spec['version_tested']}</code>" in body
        assert f"{counts['options']:,}" in body, f"{name}: missing option count {counts['options']}"
        assert f"{counts['subcommands_total']:,}" in body, f"{name}: missing subcommand count"
        assert f"{counts['deprecated_options']:,}" in body, f"{name}: missing deprecated count"
    assert f"{total_options:,}" in body
    assert f"{total_deprecated_options:,}" in body

    entries = _load_mistakes()
    assert f"{len(entries)} curated mistake" in body
    for entry in entries:
        assert html.escape(entry["id"]) in body
        assert html.escape(entry["command_invalid"]) in body
        assert html.escape(entry["command_corrected"]) in body
        for code in entry["finding_codes"]:
            assert code in body
    assert "intent_claim" in body and "not inferred user intent" in body
    assert "execution approval" in body and "not</strong> execution approval" in body
    assert "not telemetry" in body

    # Deterministic render.
    assert render.render_knowledge_page() == page


def test_playground_links_use_existing_fixed_presets() -> None:
    render = _load_render_module()
    body = render.render_knowledge_page()["body_html"]
    used = set(re.findall(r"\?try=([a-z0-9-]+)", body))
    assert used, "expected at least one playground preset link"
    content = (REPO_ROOT / "scripts" / "playground" / "content.html").read_text(encoding="utf-8")
    preset_ids = set(re.findall(r'data-preset-id="([^"]+)"', content))
    assert preset_ids, "could not read playground preset IDs"
    assert used <= preset_ids, f"page links unknown playground presets: {sorted(used - preset_ids)}"

    entries = _load_mistakes()
    with_playground = {entry["id"] for entry in entries if "playground" in entry["surfaces"]}
    assert set(render.PLAYGROUND_PRESETS) == with_playground
    assert {render.PLAYGROUND_PRESETS[entry_id] for entry_id in with_playground} == used
    for entry in entries:
        declared = "playground" in entry["surfaces"]
        assert declared == (entry["id"] in render.PLAYGROUND_PRESETS), entry["id"]
        if declared:
            assert f"?try={render.PLAYGROUND_PRESETS[entry['id']]}" in body


def test_renderer_is_stdlib_only_and_does_not_import_cmdproof() -> None:
    source = RENDER_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            if node.module:
                imported.add(node.module.split(".", 1)[0])
    assert "cmdproof" not in imported, "render.py must not import cmdproof (docs workflow does not install it)"
    assert imported <= {"__future__", "html", "json", "collections", "pathlib", "urllib"}, imported
    assert "pydantic" not in source and "BaseModel" not in source


def test_renderer_derives_counts_from_supplied_root(tmp_path: Path) -> None:
    """A minimal synthetic root proves counts are derived from data, not hardcoded."""
    root = tmp_path
    (root / "specs" / "demo").mkdir(parents=True)
    (root / "knowledge").mkdir()
    (root / "specs" / "index.json").write_text(
        json.dumps({"demo": "demo/spec.json", "demo-alias": "demo/spec.json"}), encoding="utf-8"
    )
    demo_spec = {
        "schema_version": "1",
        "name": "demo",
        "executable": "demo",
        "aliases": ["demo-alias"],
        "description": "Synthetic demo CLI",
        "version_tested": "1.2.3",
        "version_range": ">=1.0,<2",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://example.com/demo"],
            "verified_at": "2027-01-01",
            "verified_version": "demo 1.2.3",
            "notes": "Synthetic spec for a renderer test.",
        },
        "confidence": "high",
        "adapter_version": "1",
        "global_options": [
            {"long": "--verbose", "short": "-v", "aliases": [], "takes_value": False},
            {"long": "--old", "short": None, "aliases": [], "takes_value": False, "deprecated": True},
        ],
        "subcommands": {
            "alpha": {
                "name": "alpha",
                "description": "Alpha command",
                "aliases": ["a"],
                "options": [
                    {"long": "--count", "short": None, "aliases": [], "takes_value": True, "value_choices": ["1", "2"]},
                    {"long": "--format", "short": None, "aliases": [], "takes_value": True},
                    {"long": "--dry-run", "short": None, "aliases": [], "takes_value": False},
                ],
                "subcommands": {
                    "beta": {
                        "name": "beta",
                        "description": "Beta command",
                        "aliases": [],
                        "options": [],
                        "subcommands": {},
                        "positionals": [],
                        "deprecated": True,
                    }
                },
                "positionals": [{"name": "target", "min_count": 1, "max_count": 1}],
                "deprecated": False,
            }
        },
        "positionals": [],
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "closed",
        "option_style": "posix",
        "plugin_capable": True,
        "external_subcommands": False,
        "opaque": False,
    }
    (root / "specs" / "demo" / "spec.json").write_text(json.dumps(demo_spec), encoding="utf-8")
    (root / "knowledge" / "common_mistakes.json").write_text("[]", encoding="utf-8")

    render = _load_render_module()
    body = render.render_knowledge_page(root)["body_html"]
    assert 'id="tool-demo"' in body
    assert "Synthetic demo CLI" in body
    # 2 global + 3 subcommand options = 5; 1 top-level + 1 nested subcommand = 2.
    assert "5 option entries" in body
    assert "2 subcommand nodes" in body
    assert "1 top-level and 2 total subcommand nodes" in body
    assert "1 deprecated options and 1 deprecated subcommands" in body
    assert "No curated common mistakes for this tool yet." in body
    assert 'id="tool-overview"' in body
