"""Tests for the Mission 07 machine-readable CLI contracts POC.

Covers: real-spec export with provenance/version-range/deprecated preservation,
synthetic contract compatibility classification, POC contract JSON Schema,
bridge validation with the real CmdProof engine, deterministic results.json, and
structural checks on the public report/sources.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
CONTRACTS = REPO / "research" / "contracts"
POC = CONTRACTS / "poc"
FIXTURES = POC / "fixtures"
GENERATED = POC / "generated"
SCHEMA_PATH = POC / "cli-contract-poc-v0.1.schema.json"

if str(POC) not in sys.path:
    sys.path.insert(0, str(POC))

import bridge  # noqa: E402
import check_compatibility as compat  # noqa: E402
import export_contract as exporter  # noqa: E402
import run_poc  # noqa: E402


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_validator() -> Any:
    jsonschema = pytest.importorskip("jsonschema")
    schema = _load(SCHEMA_PATH)
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(schema)


# ---------------------------------------------------------------------------
# Export: real built-in specs -> cli-contract-poc-v0.1
# ---------------------------------------------------------------------------


def test_export_preserves_provenance_and_version_range() -> None:
    spec = _load(REPO / "specs" / "uv" / "spec.json")
    contract = exporter.export_contract(spec, subtree="pip")

    assert contract["contract_version"] == "cli-contract-poc-v0.1"
    assert contract["status"] == "proof-of-concept"
    assert "not a proposed standard" in contract["notice"].lower()
    assert contract["tool"]["name"] == "uv"
    assert contract["scope"] == {"kind": "subtree", "path": ["pip"]}
    assert contract["release"] == {"version": spec["version_tested"], "version_range": spec["version_range"]}
    assert contract["release"]["version"] == "0.14.0"
    assert contract["release"]["version_range"] == ">=0.8,<1"

    prov = contract["provenance"]
    source = spec["source"]
    assert prov["source_type"] == source["type"] == "local-help-snapshot"
    assert prov["references"] == source["references"]
    assert prov["references"], "provenance references must not be empty"
    assert "https://docs.astral.sh/uv/reference/cli/" in prov["references"]
    assert "https://github.com/astral-sh/uv/blob/0.14.0/crates/uv-cli/src/lib.rs" in prov["references"]
    assert prov["snapshot"] == source["snapshot"] == "specs/uv/help/_root.txt"
    assert prov["verified_version"] == source["verified_version"] == "uv 0.14.0"
    assert prov["verified_at"] == source["verified_at"] == "2026-12-31"
    assert prov["confidence"] == spec["confidence"] == "high"
    assert prov["notes"] == source["notes"]
    assert prov["limitations"]
    assert any("Subtree export only" in item for item in prov["limitations"])
    assert any("plugin/extension" not in item for item in prov["limitations"])


def test_export_preserves_tree_deprecated_options_choices_and_evidence() -> None:
    contract, spec_path = exporter.export_tool("uv", subtree="pip")
    assert spec_path == REPO / "specs" / "uv" / "spec.json"
    spec = _load(spec_path)
    pip = spec["subcommands"]["pip"]

    root = contract["root"]
    assert root["name"] == "pip"
    assert sorted(root["subcommands"]) == sorted(pip["subcommands"])
    assert len(root["subcommands"]) == 9

    install = root["subcommands"]["install"]
    options = {o.get("long") or o.get("short"): o for o in install["options"]}
    index_url = options["--index-url"]
    assert index_url["deprecated"] is True
    assert index_url["deprecated_message"] == "(Deprecated: use `--default-index` instead)"
    assert index_url["short"] == "-i"
    assert options["--extra-index-url"]["deprecated"] is True
    assert options["--resolution"]["choices"] == ["highest", "lowest", "lowest-direct"]
    assert options["--python-platform"]["choices"][:3] == ["windows", "linux", "macos"]
    assert options["--reinstall"]["aliases"] == ["--force-reinstall"]
    assert options["--reinstall"]["evidence"] == "https://github.com/astral-sh/uv/blob/0.14.0/crates/uv-cli/src/lib.rs"
    assert "evidence" not in options["--resolution"]

    counts = exporter.count_contract(contract)
    source_deprecated = sum(
        1 for sub in pip["subcommands"].values() for opt in sub.get("options", []) if opt.get("deprecated")
    )
    source_choices = sum(
        1 for sub in pip["subcommands"].values() for opt in sub.get("options", []) if opt.get("value_choices")
    )
    source_evidence = sum(
        1 for sub in pip["subcommands"].values() for opt in sub.get("options", []) if opt.get("doc_ref")
    )
    assert counts["deprecated_options"] == source_deprecated == 10
    assert counts["choice_options"] == source_choices == 32
    assert counts["evidence_refs"] == source_evidence == 15
    assert counts["commands"] == 1 + len(pip["subcommands"]) == 10
    assert counts["options"] == sum(len(sub.get("options", [])) for sub in pip["subcommands"].values()) + len(
        pip.get("options", [])
    )
    assert counts["positionals"] == 9

    # deprecated option from another subcommand is preserved too
    list_opts = {o.get("long") for o in root["subcommands"]["list"]["options"] if o.get("deprecated")}
    assert list_opts == {"--index-url", "--extra-index-url"}


def test_export_full_pytest_spec_preserves_plugin_capability_and_schema() -> None:
    validator = _schema_validator()
    contract, _ = exporter.export_tool("pytest")
    assert contract["scope"] == {"kind": "full", "path": []}
    assert contract["root"]["name"] == "pytest"
    assert contract["release"] == {"version": "9.0.2", "version_range": ">=8.0,<10"}
    assert contract["tool"]["plugin_capable"] is True
    assert contract["tool"]["aliases"] == ["py.test"]
    assert len(contract["root"]["options"]) == 116
    assert contract["root"]["positionals"][0]["name"] == "file_or_dir"
    assert any("plugin/extension" in item for item in contract["provenance"]["limitations"])
    assert contract["provenance"]["references"] == _load(REPO / "specs" / "pytest" / "spec.json")["source"]["references"]
    assert list(validator.iter_errors(contract)) == []


@pytest.mark.parametrize(
    ("name", "tool", "subtree"),
    [("uv-pip", "uv", "pip"), ("pytest", "pytest", None)],
)
def test_generated_contract_files_match_exporter(name: str, tool: str, subtree: str | None) -> None:
    validator = _schema_validator()
    path = GENERATED / f"{name}.contract.json"
    committed = _load(path)
    fresh = exporter.export_contract(_load(REPO / "specs" / tool / "spec.json"), subtree=subtree)
    assert committed == fresh
    assert path.read_text(encoding="utf-8") == exporter.dumps_contract(fresh)
    assert list(validator.iter_errors(committed)) == []


def test_export_rejects_unknown_subtree() -> None:
    spec = _load(REPO / "specs" / "uv" / "spec.json")
    with pytest.raises(exporter.ExportError):
        exporter.export_contract(spec, subtree="does-not-exist")


# ---------------------------------------------------------------------------
# Synthetic fixtures + compatibility classification
# ---------------------------------------------------------------------------


def test_synthetic_fixtures_are_marked_synthetic_and_schema_valid() -> None:
    validator = _schema_validator()
    for version, path in (
        ("1.0.0", FIXTURES / "acme-deploy-1.0.0.contract.json"),
        ("1.1.0", FIXTURES / "acme-deploy-1.1.0.contract.json"),
    ):
        contract = _load(path)
        assert list(validator.iter_errors(contract)) == []
        assert contract["release"]["version"] == version
        assert contract["tool"]["name"] == "acme-deploy"
        assert contract["provenance"]["source_type"] == "synthetic-fixture"
        assert contract["provenance"]["confidence"] == "synthetic"
        assert "SYNTHETIC FIXTURE" in contract["notice"]
        assert any("not a real cli" in item.lower() for item in contract["provenance"]["limitations"])


def test_synthetic_compatibility_diff_classifies_all_changes() -> None:
    old = _load(FIXTURES / "acme-deploy-1.0.0.contract.json")
    new = _load(FIXTURES / "acme-deploy-1.1.0.contract.json")
    result = compat.check_compatibility(old, new)

    assert result["tool"] == "acme-deploy"
    assert result["from_version"] == "1.0.0"
    assert result["to_version"] == "1.1.0"
    assert result["verdict"] == "breaking"
    assert result["backward_compatible"] is False
    assert result["counts"] == {"breaking": 3, "warning": 1, "compatible": 4, "total": 8}

    triples = {(c["kind"], c["severity"], c["command"], c["subject"]) for c in result["changes"]}
    assert triples == {
        ("subcommand_removed", "breaking", "acme-deploy rollback", "rollback"),
        ("subcommand_added", "compatible", "acme-deploy revert", "revert"),
        ("option_removed", "breaking", "acme-deploy deploy", "--legacy-auth"),
        ("option_added", "compatible", "acme-deploy deploy", "--dry-run"),
        ("option_added", "compatible", "acme-deploy deploy", "--yes"),
        ("value_choice_removed", "breaking", "acme-deploy deploy", "--env=qa"),
        ("value_choice_added", "compatible", "acme-deploy deploy", "--env=preview"),
        ("option_deprecated", "warning", "acme-deploy deploy", "--force"),
    }
    # Options inside a removed subcommand are collapsed into the subcommand_removed change.
    assert all(change["subject"] != "--to-revision" for change in result["changes"])
    deprecated = next(c for c in result["changes"] if c["kind"] == "option_deprecated")
    assert "Use --yes instead" in deprecated["detail"]
    assert deprecated["after"] == "Use --yes instead; --force will be removed in 2.0.0."
    # unchanged elements are not reported
    subjects = {c["subject"] for c in result["changes"]}
    assert "--replicas" not in subjects
    assert "--to-revision" not in subjects
    assert "status" not in subjects


def test_identical_contracts_are_compatible() -> None:
    contract = _load(FIXTURES / "acme-deploy-1.1.0.contract.json")
    result = compat.check_compatibility(contract, contract)
    assert result["verdict"] == "compatible"
    assert result["backward_compatible"] is True
    assert result["changes"] == []
    assert result["counts"] == {"breaking": 0, "warning": 0, "compatible": 0, "total": 0}


def test_warning_only_deprecation_keeps_backward_compatibility() -> None:
    old = _load(FIXTURES / "acme-deploy-1.0.0.contract.json")
    new = copy.deepcopy(old)
    deploy = new["root"]["subcommands"]["deploy"]
    force = next(o for o in deploy["options"] if o["long"] == "--force")
    force["deprecated"] = True
    force["deprecated_message"] = "Use --yes instead."
    result = compat.check_compatibility(old, new)
    assert result["verdict"] == "compatible-with-warnings"
    assert result["backward_compatible"] is True
    assert result["counts"] == {"breaking": 0, "warning": 1, "compatible": 0, "total": 1}


def test_arity_and_constraint_changes_are_breaking() -> None:
    old = _load(FIXTURES / "acme-deploy-1.0.0.contract.json")
    new = copy.deepcopy(old)
    deploy = new["root"]["subcommands"]["deploy"]
    tag = next(o for o in deploy["options"] if o["long"] == "--tag")
    tag["takes_value"] = False
    tag.pop("value_name", None)
    replicas = next(o for o in deploy["options"] if o["long"] == "--replicas")
    replicas["choices"] = ["1", "2"]
    result = compat.check_compatibility(old, new)
    kinds = {(c["kind"], c["subject"], c["severity"]) for c in result["changes"]}
    assert ("option_arity_changed", "--tag", "breaking") in kinds
    assert ("value_constraint_added", "--replicas", "breaking") in kinds
    assert result["backward_compatible"] is False
    assert result["verdict"] == "breaking"


def test_compat_rejects_mismatched_contracts() -> None:
    old = _load(FIXTURES / "acme-deploy-1.0.0.contract.json")
    new = _load(FIXTURES / "acme-deploy-1.1.0.contract.json")
    with pytest.raises(ValueError):
        compat.check_compatibility({**old, "contract_version": "other-v9"}, new)
    other_tool = copy.deepcopy(new)
    other_tool["tool"]["executable"] = "other-cli"
    with pytest.raises(ValueError):
        compat.check_compatibility(old, other_tool)


def test_cli_entrypoints_for_export_and_compatibility(tmp_path: Path) -> None:
    out = tmp_path / "uv.contract.json"
    assert exporter.main(["--tool", "uv", "--subtree", "pip", "--out", str(out)]) == 0
    assert _load(out) == _load(GENERATED / "uv-pip.contract.json")
    assert exporter.main(["--tool", "uv", "--subtree", "nope", "--out", str(tmp_path / "nope.json")]) == 2

    diff_out = tmp_path / "diff.json"
    rc = compat.main(
        [
            str(FIXTURES / "acme-deploy-1.0.0.contract.json"),
            str(FIXTURES / "acme-deploy-1.1.0.contract.json"),
            "--out",
            str(diff_out),
            "--fail-on-breaking",
        ]
    )
    assert rc == 1
    assert _load(diff_out) == _load(GENERATED / "acme-deploy-1.0.0-to-1.1.0.compatibility.json")


# ---------------------------------------------------------------------------
# Bridge: POC contracts -> native CmdProof specs -> real validation
# ---------------------------------------------------------------------------


def test_bridge_native_validation_matches_contract_diff() -> None:
    result = bridge.run_bridge(FIXTURES)
    probes = {probe["command"]: probe for probe in result["probes"]}
    assert len(probes) == 5

    def outcome(command: str, version: str) -> tuple[str, list[str]]:
        res = probes[command]["results"][version]
        return res["status"], [f["code"] for f in res["findings"]]

    dry_run = "acme-deploy deploy --env production --tag v1.4.0 --dry-run"
    assert outcome(dry_run, "1.0.0") == ("INVALID", ["UNKNOWN_OPTION"])
    assert outcome(dry_run, "1.1.0") == ("VALID", [])

    force = "acme-deploy deploy --env production --tag v1.4.0 --force"
    assert outcome(force, "1.0.0") == ("VALID", [])
    assert outcome(force, "1.1.0") == ("VALID", ["DEPRECATED_OPTION"])
    deprecated = probes[force]["results"]["1.1.0"]["findings"][0]
    assert deprecated["severity"] == "warning"
    assert "Use --yes instead" in deprecated["message"]

    env_qa = "acme-deploy deploy --env qa --tag v1.4.0"
    assert outcome(env_qa, "1.0.0") == ("VALID", [])
    assert outcome(env_qa, "1.1.0") == ("INVALID", ["INVALID_OPTION_VALUE"])

    legacy = "acme-deploy deploy --env production --tag v1.4.0 --legacy-auth"
    assert outcome(legacy, "1.0.0") == ("VALID", [])
    assert outcome(legacy, "1.1.0") == ("INVALID", ["UNKNOWN_OPTION"])

    rollback = "acme-deploy rollback --to-revision 3"
    assert outcome(rollback, "1.0.0") == ("VALID", [])
    assert outcome(rollback, "1.1.0") == ("INVALID", ["UNKNOWN_SUBCOMMAND"])

    # every bridge probe maps to a change actually reported by the compatibility diff
    diff = compat.check_compatibility(
        _load(FIXTURES / "acme-deploy-1.0.0.contract.json"),
        _load(FIXTURES / "acme-deploy-1.1.0.contract.json"),
    )
    reported = {(c["kind"], c["severity"]) for c in diff["changes"]}
    for probe in result["probes"]:
        assert (probe["related_change"], probe["diff_severity"]) in reported


def test_exported_contract_round_trip_validates_with_cmdproof() -> None:
    contracts, summaries = run_poc.build_exports(write_generated=False)
    assert all(item["all_preserved"] for item in summaries)
    round_trip = bridge.run_exported_round_trip(contracts)

    uv_info = round_trip["native_spec_valid"]["uv-pip"]
    assert uv_info["native_spec_valid"] is True
    assert uv_info["name"] == "uv"
    assert uv_info["version_tested"] == "0.14.0"
    assert uv_info["version_range"] == ">=0.8,<1"
    assert uv_info["source_type"] == "local-help-snapshot"
    assert uv_info["root_subcommands"] == ["pip"]

    pytest_info = round_trip["native_spec_valid"]["pytest"]
    assert pytest_info["native_spec_valid"] is True
    assert pytest_info["version_tested"] == "9.0.2"
    assert pytest_info["root_subcommands"] == []

    probes = {probe["command"]: probe for probe in round_trip["uv_pip_probes"]}
    deprecated_cmd = "uv pip install --index-url https://example.com/simple requests"
    assert probes[deprecated_cmd]["status"] == "VALID"
    assert [f["code"] for f in probes[deprecated_cmd]["findings"]] == ["DEPRECATED_OPTION"]

    bad_choice = "uv pip install --resolution bogus requests"
    assert probes[bad_choice]["status"] == "INVALID"
    assert [f["code"] for f in probes[bad_choice]["findings"]] == ["INVALID_OPTION_VALUE"]

    valid_choice = "uv pip install --python-platform windows requests"
    assert probes[valid_choice]["status"] == "VALID"
    assert probes[valid_choice]["findings"] == []

    bad_sub = "uv pip bogus"
    assert probes[bad_sub]["status"] == "INVALID"
    assert [f["code"] for f in probes[bad_sub]["findings"]] == ["UNKNOWN_SUBCOMMAND"]


# ---------------------------------------------------------------------------
# results.json + public report structure
# ---------------------------------------------------------------------------


def test_results_json_is_current_and_deterministic() -> None:
    committed = _load(CONTRACTS / "results.json")
    assert committed["poc"]["contract_version"] == "cli-contract-poc-v0.1"
    assert committed["poc"]["not_a_standard"] is True
    assert committed["poc"]["status"] == "proof-of-concept"
    assert committed["poc"]["notice"]
    assert committed["generated_at"].endswith("Z")
    assert committed["tool_version"]["cmdproof"]
    assert [item["name"] for item in committed["exports"]] == ["uv-pip", "pytest"]
    assert all(item["all_preserved"] for item in committed["exports"])
    assert committed["compatibility"]["verdict"] == "breaking"
    assert committed["compatibility"]["counts"]["total"] == 8
    assert len(committed["bridge"]["synthetic"]["probes"]) == 5
    assert committed["limitations"]

    rebuilt = run_poc.build_results(generated_at=committed["generated_at"], write_generated=False)
    assert rebuilt == committed


def test_report_sources_and_docs_are_structurally_complete() -> None:
    report = (CONTRACTS / "report.md").read_text(encoding="utf-8")
    sources = (CONTRACTS / "sources.md").read_text(encoding="utf-8")
    readme = (CONTRACTS / "README.md").read_text(encoding="utf-8")
    format_doc = (POC / "FORMAT.md").read_text(encoding="utf-8")

    assert report.startswith("# ")
    lowered = report.lower()
    assert "not a new standard" in lowered or "not a proposed standard" in lowered
    assert "not a new standard" in readme.lower() or "not a proposed standard" in readme.lower()
    assert "not a proposed standard" in format_doc.lower()

    links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", report)
    assert links, "report should contain links"
    for link in links:
        assert link.startswith("https://") or link.startswith("#"), f"non-absolute report link: {link}"

    # URLs inside code spans/fences are command examples, not citations.
    prose = re.sub(r"```.*?```", " ", report, flags=re.S)
    prose = re.sub(r"`[^`]*`", " ", prose)
    report_urls = {u.rstrip(".,;:)") for u in re.findall(r"https://[^\s)\]>\"']+", prose)}
    source_urls = {u.rstrip(".,;:)") for u in re.findall(r"https://[^\s)\]>\"']+", sources)}
    missing = report_urls - source_urls
    assert not missing, f"report URLs missing from sources.md: {sorted(missing)}"
    assert len(report_urls) >= 15

    combined = (report + "\n" + sources).lower()
    for needle in (
        "clap_complete",
        "clap_mangen",
        "oclif.manifest.json",
        "cobra",
        "click",
        "typer",
        "argcomplete",
        "usage.jdx.dev",
        "carapace",
        "withfig/autocomplete",
        "inshellisense",
        "help2man",
        "modelcontextprotocol",
        "inputschema",
        "openai",
        "anthropic",
        "json-schema.org",
        "openapi",
    ):
        assert needle in combined, f"landscape missing {needle!r}"

    assert "sources.md" in readme or "sources.md" in report
    assert "run_poc.py" in readme
    assert "pytest" in readme
    assert "2026-12-31" in sources
    assert len(re.findall(r"https://", sources)) >= 20
