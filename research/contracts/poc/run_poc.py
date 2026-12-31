"""Run the CmdProof Mission 07 CLI-contract POC and write results.json.

What it does (all local, deterministic except the recorded timestamp):

1. Exports two real built-in CmdProof specs to ``cli-contract-poc-v0.1``:
   ``uv pip`` (subtree with deprecated options, value choices and evidence) and
   ``pytest`` (full flat spec with plugin capability and provenance notes).
2. Diffs the synthetic ``acme-deploy`` contract 1.0.0 -> 1.1.0 and classifies
   the changes (added/deprecated/removed options, removed value choice,
   removed/added subcommand).
3. Runs the bridge demo: transforms the synthetic contracts (and the exported
   ``uv pip`` contract) back into native CmdProof specs and validates probe
   commands with the real engine.

POC ONLY. This is not a standard proposal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

POC_DIR = Path(__file__).resolve().parent
if str(POC_DIR) not in sys.path:
    sys.path.insert(0, str(POC_DIR))

import bridge  # noqa: E402
from check_compatibility import check_compatibility, load_contract  # noqa: E402
from export_contract import (  # noqa: E402
    CONTRACT_VERSION,
    POC_NOTICE,
    REPO_ROOT,
    count_contract,
    dumps_contract,
    export_contract,
    fingerprint,
    resolve_subtree,
)

RESEARCH_DIR = POC_DIR.parent
DEFAULT_RESULTS_PATH = RESEARCH_DIR / "results.json"
GENERATED_DIR = POC_DIR / "generated"
FIXTURES_DIR = POC_DIR / "fixtures"

EXPORTS: list[dict[str, Any]] = [
    {
        "name": "uv-pip",
        "tool": "uv",
        "subtree": "pip",
        "output": "research/contracts/poc/generated/uv-pip.contract.json",
    },
    {
        "name": "pytest",
        "tool": "pytest",
        "subtree": None,
        "output": "research/contracts/poc/generated/pytest.contract.json",
    },
]

LIMITATIONS = [
    "cli-contract-poc-v0.1 is a local proof-of-concept artifact, not a proposed standard; it has no external adoption and should not be presented as one.",
    "The contract describes syntax-level CLI surface (commands, options, choices, deprecations, version range) and provenance only; it does not describe runtime semantics, side effects, permissions or security.",
    "The exporter omits parser-mechanics flags (negatable, accepts_bool_literal, terminates_parsing, value_may_start_with_dash, pass_through_rest) and does not export global options outside a selected subtree.",
    "Compatibility rules are heuristic and directional (new contract vs old contract); they do not prove runtime compatibility or cover default-value/behavioural changes.",
    "The synthetic acme-deploy fixtures are invented for this POC and are not a real CLI; the bridge's validation of synthetic contracts maps provenance to a synthetic note only for local testing.",
]


def _sha256_file(path: Path) -> str:
    # Normalize CRLF so the digest is identical on Windows and Linux checkouts.
    return "sha256:" + hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _cmdproof_version() -> str:
    src_dir = REPO_ROOT / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    try:
        import cmdproof  # type: ignore[import-not-found]

        return str(cmdproof.__version__)
    except Exception:  # pragma: no cover - fallback when package cannot be imported
        return "unknown"


def _source_scope_stats(spec: dict[str, Any], path: list[str]) -> dict[str, int]:
    """Count options/commands/deprecated/choices/evidence in the selected scope of a native spec."""
    stats = {"commands": 0, "options": 0, "deprecated_options": 0, "choice_options": 0, "evidence_refs": 0}
    if path:
        node = resolve_subtree(spec, path)
        root = {
            "name": node.get("name", path[-1]),
            "options": node.get("options") or [],
            "subcommands": node.get("subcommands") or {},
            "doc_ref": node.get("doc_ref"),
        }
    else:
        root = {
            "name": spec["name"],
            "options": spec.get("global_options") or [],
            "subcommands": spec.get("subcommands") or {},
            "doc_ref": spec.get("doc_ref"),
        }

    def walk(node: dict[str, Any]) -> None:
        stats["commands"] += 1
        if node.get("doc_ref"):
            stats["evidence_refs"] += 1
        for opt in node.get("options") or []:
            stats["options"] += 1
            if opt.get("deprecated"):
                stats["deprecated_options"] += 1
            if opt.get("value_choices"):
                stats["choice_options"] += 1
            if opt.get("doc_ref"):
                stats["evidence_refs"] += 1
        for sub in (node.get("subcommands") or {}).values():
            walk(sub)

    walk(root)
    return stats


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:  # pragma: no cover - only when specs dir is outside the repo
        return path.as_posix()


def build_exports(*, write_generated: bool = True) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Export the selected built-in specs and return contracts plus summary records."""
    contracts: dict[str, dict[str, Any]] = {}
    summaries: list[dict[str, Any]] = []
    for item in EXPORTS:
        spec_path = REPO_ROOT / "specs" / item["tool"] / "spec.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        contract = export_contract(spec, subtree=item["subtree"])
        contracts[item["name"]] = contract
        counts = count_contract(contract)
        path = list(contract["scope"]["path"])
        source_stats = _source_scope_stats(spec, path)
        prov = contract["provenance"]
        source = spec["source"]
        preservation = {
            "references": prov["references"] == list(source.get("references") or []),
            "verified_version": prov["verified_version"] == source.get("verified_version"),
            "verified_at": prov["verified_at"] == source.get("verified_at"),
            "snapshot": prov.get("snapshot") == source.get("snapshot"),
            "release_version": contract["release"]["version"] == str(spec["version_tested"]),
            "version_range": contract["release"]["version_range"] == spec["version_range"],
            "source_type": prov["source_type"] == source.get("type"),
            "command_count": counts["commands"] == source_stats["commands"],
            "option_count": counts["options"] == source_stats["options"],
            "deprecated_flags": counts["deprecated_options"] == source_stats["deprecated_options"],
            "choices": counts["choice_options"] == source_stats["choice_options"],
            "evidence_refs": counts["evidence_refs"] == source_stats["evidence_refs"],
        }
        if write_generated:
            out_path = REPO_ROOT / item["output"]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(dumps_contract(contract), encoding="utf-8", newline="\n")
        summaries.append(
            {
                "name": item["name"],
                "tool": contract["tool"]["name"],
                "subtree": item["subtree"],
                "contract_version": contract["contract_version"],
                "output_file": item["output"],
                "source_spec": _rel(spec_path),
                "source_spec_sha256": _sha256_file(spec_path),
                "contract_sha256": fingerprint(contract),
                "release": contract["release"],
                "scope": contract["scope"],
                "counts": counts,
                "source_counts": source_stats,
                "provenance": {
                    "source_type": prov["source_type"],
                    "references": prov["references"],
                    "snapshot": prov.get("snapshot"),
                    "verified_version": prov["verified_version"],
                    "verified_at": prov["verified_at"],
                    "confidence": prov["confidence"],
                    "adapter_version": prov["adapter_version"],
                    "limitations_count": len(prov["limitations"]),
                },
                "preservation": preservation,
                "all_preserved": all(preservation.values()),
            }
        )
    return contracts, summaries


def build_results(*, generated_at: str | None = None, write_generated: bool = True) -> dict[str, Any]:
    """Build the full results document. With a fixed ``generated_at`` the output is deterministic."""
    timestamp = generated_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    contracts, export_summaries = build_exports(write_generated=write_generated)

    old_contract = load_contract(FIXTURES_DIR / "acme-deploy-1.0.0.contract.json")
    new_contract = load_contract(FIXTURES_DIR / "acme-deploy-1.1.0.contract.json")
    diff = check_compatibility(old_contract, new_contract)
    if write_generated:
        diff_path = GENERATED_DIR / "acme-deploy-1.0.0-to-1.1.0.compatibility.json"
        diff_path.parent.mkdir(parents=True, exist_ok=True)
        diff_path.write_text(json.dumps(diff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    synthetic_bridge = bridge.run_bridge(FIXTURES_DIR)
    exported_bridge = bridge.run_exported_round_trip(contracts)

    return {
        "poc": {
            "name": "CmdProof CLI contracts POC",
            "contract_version": CONTRACT_VERSION,
            "status": "proof-of-concept",
            "not_a_standard": True,
            "notice": POC_NOTICE,
        },
        "generated_at": timestamp,
        "tool_version": {"cmdproof": _cmdproof_version()},
        "exports": export_summaries,
        "compatibility": {
            "fixtures": {
                "from": "research/contracts/poc/fixtures/acme-deploy-1.0.0.contract.json",
                "to": "research/contracts/poc/fixtures/acme-deploy-1.1.0.contract.json",
                "synthetic": True,
            },
            "output_file": "research/contracts/poc/generated/acme-deploy-1.0.0-to-1.1.0.compatibility.json",
            **diff,
        },
        "bridge": {
            "synthetic": synthetic_bridge,
            "exported_round_trip": exported_bridge,
        },
        "limitations": LIMITATIONS,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the CmdProof CLI contracts POC (local, read-only on specs).")
    parser.add_argument("--out", default=str(DEFAULT_RESULTS_PATH), help="Path for results.json")
    parser.add_argument(
        "--generated-at",
        default=None,
        help="Override the generated_at UTC timestamp (ISO 8601) for deterministic regeneration",
    )
    args = parser.parse_args(argv)

    results = build_results(generated_at=args.generated_at, write_generated=True)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    summary = {
        "results": str(out_path),
        "generated_at": results["generated_at"],
        "tool_version": results["tool_version"],
        "exports": [
            {
                "name": item["name"],
                "release": item["release"],
                "counts": item["counts"],
                "all_preserved": item["all_preserved"],
            }
            for item in results["exports"]
        ],
        "compatibility": {
            "verdict": results["compatibility"]["verdict"],
            "counts": results["compatibility"]["counts"],
            "changes": [
                f"{c['severity']}: {c['kind']} {c['command']} {c['subject']}" for c in results["compatibility"]["changes"]
            ],
        },
        "bridge_probes": [
            {
                "command": probe["command"],
                "1.0.0": probe["results"]["1.0.0"]["status"]
                + (
                    " [" + ",".join(f["code"] for f in probe["results"]["1.0.0"]["findings"]) + "]"
                    if probe["results"]["1.0.0"]["findings"]
                    else ""
                ),
                "1.1.0": probe["results"]["1.1.0"]["status"]
                + (
                    " [" + ",".join(f["code"] for f in probe["results"]["1.1.0"]["findings"]) + "]"
                    if probe["results"]["1.1.0"]["findings"]
                    else ""
                ),
            }
            for probe in results["bridge"]["synthetic"]["probes"]
        ],
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
