"""Bridge demo: feed POC contracts back into CmdProof's native spec engine.

POC ONLY. The POC contract is not CmdProof's native schema; this module shows
that a ``cli-contract-poc-v0.1`` document can be transformed into a native
``CommandSpec`` dict and validated by the real CmdProof engine. It is a one-way
demonstration of interoperability, not a production adapter.

Mapping notes:
* ``release.version`` / ``release.version_range`` -> ``version_tested`` / ``version_range``
* ``provenance`` -> ``source`` (``synthetic-fixture`` is mapped to
  ``verified-adapter`` with an explicit "synthetic" note so the strict native
  model accepts it; confidence becomes ``high`` for local validation only)
* ``option.choices`` -> ``value_choices``; ``evidence`` -> ``doc_ref``
* ``scope.kind == "subtree"`` is re-nested under ``scope.path`` with empty
  intermediate nodes.
* Parser-mechanics flags omitted by the POC format fall back to native defaults.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

POC_DIR = Path(__file__).resolve().parent
REPO_ROOT = POC_DIR.parents[2]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:  # pragma: no cover - import bootstrap
    sys.path.insert(0, str(SRC_DIR))

SYNTHETIC_PROBES: list[dict[str, str]] = [
    {
        "command": "acme-deploy deploy --env production --tag v1.4.0 --dry-run",
        "related_change": "option_added",
        "diff_severity": "compatible",
        "note": "Added flag only works in 1.1.0; an agent pinned to the 1.0.0 contract gets an unknown option.",
    },
    {
        "command": "acme-deploy deploy --env production --tag v1.4.0 --force",
        "related_change": "option_deprecated",
        "diff_severity": "warning",
        "note": "Still accepted in 1.1.0, but flagged as deprecated with a replacement hint.",
    },
    {
        "command": "acme-deploy deploy --env qa --tag v1.4.0",
        "related_change": "value_choice_removed",
        "diff_severity": "breaking",
        "note": "Valid under 1.0.0 choices; rejected under 1.1.0 after the 'qa' choice was removed.",
    },
    {
        "command": "acme-deploy deploy --env production --tag v1.4.0 --legacy-auth",
        "related_change": "option_removed",
        "diff_severity": "breaking",
        "note": "Valid under 1.0.0; unknown option under 1.1.0.",
    },
    {
        "command": "acme-deploy rollback --to-revision 3",
        "related_change": "subcommand_removed",
        "diff_severity": "breaking",
        "note": "Valid under 1.0.0; unknown subcommand under 1.1.0 (renamed to revert).",
    },
]

UV_PIP_PROBES: list[str] = [
    "uv pip install --index-url https://example.com/simple requests",
    "uv pip install --resolution bogus requests",
    "uv pip install --python-platform windows requests",
    "uv pip bogus",
]


def _native_option(opt: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "takes_value": bool(opt.get("takes_value", False)),
        "description": opt.get("description") or "",
    }
    for key in ("long", "short", "value_name", "deprecated_message", "version_range"):
        if opt.get(key):
            out[key] = opt[key]
    if opt.get("aliases"):
        out["aliases"] = list(opt["aliases"])
    if opt.get("value_optional"):
        out["value_optional"] = True
    if opt.get("choices"):
        out["value_choices"] = list(opt["choices"])
    if opt.get("repeatable"):
        out["repeatable"] = True
    if opt.get("deprecated"):
        out["deprecated"] = True
    if opt.get("evidence"):
        out["doc_ref"] = opt["evidence"]
    return out


def _native_positional(pos: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "name": pos["name"],
        "min_count": int(pos.get("min_count", 0)),
        "description": pos.get("description") or "",
    }
    if pos.get("max_count") is not None:
        out["max_count"] = int(pos["max_count"])
    if pos.get("choices"):
        out["choices"] = list(pos["choices"])
    return out


def _native_node(node: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "name": node["name"],
        "description": node.get("description") or "",
        "deprecated": bool(node.get("deprecated", False)),
        "options": [_native_option(o) for o in node.get("options") or []],
        "positionals": [_native_positional(p) for p in node.get("positionals") or []],
        "subcommands": {name: _native_node(sub) for name, sub in (node.get("subcommands") or {}).items()},
    }
    if node.get("aliases"):
        out["aliases"] = list(node["aliases"])
    for key in ("deprecated_message", "unknown_option_policy", "unknown_subcommand_policy"):
        if node.get(key):
            out[key] = node[key]
    if node.get("evidence"):
        out["doc_ref"] = node["evidence"]
    return out


def contract_to_native_spec(contract: dict[str, Any]) -> dict[str, Any]:
    """Transform a POC contract into a CmdProof ``CommandSpec``-shaped dict."""
    tool = contract["tool"]
    release = contract["release"]
    prov = contract["provenance"]
    scope = contract.get("scope") or {"kind": "full", "path": []}

    if prov.get("source_type") == "synthetic-fixture":
        native_source_type = "verified-adapter"
        native_confidence = "high"
        notes = (
            "SYNTHETIC FIXTURE mapped from cli-contract-poc-v0.1 for local POC validation only. "
            "acme-deploy is not a real tool; this spec exists only inside the bridge demo."
        )
    else:
        native_source_type = prov.get("source_type", "trusted-help-probe")
        native_confidence = prov.get("confidence", "high")
        notes = "Mapped from cli-contract-poc-v0.1 export for POC round-trip validation."

    source: dict[str, Any] = {
        "type": native_source_type,
        "references": list(prov.get("references") or []),
        "verified_at": prov.get("verified_at"),
        "verified_version": prov.get("verified_version"),
        "notes": notes,
    }
    if prov.get("snapshot"):
        source["snapshot"] = prov["snapshot"]

    adapter_version = str(prov.get("adapter_version") or "1")

    spec: dict[str, Any] = {
        "name": tool["name"],
        "executable": tool["executable"],
        "aliases": list(tool.get("aliases") or []),
        "description": tool.get("description") or "",
        "version_tested": str(release["version"]),
        "version_range": release["version_range"],
        "platforms": list(tool.get("platforms") or ["cross-platform"]),
        "source": source,
        "confidence": native_confidence,
        "adapter_version": adapter_version,
        "option_style": tool.get("option_style", "posix"),
        "unknown_option_policy": tool.get("unknown_option_policy", "closed"),
        "unknown_subcommand_policy": tool.get("unknown_subcommand_policy", "closed"),
        "plugin_capable": bool(tool.get("plugin_capable", False)),
        "global_options": [],
        "positionals": [],
        "subcommands": {},
    }

    root = _native_node(contract["root"])
    if scope.get("kind") == "subtree":
        path = list(scope.get("path") or [])
        if not path:
            raise ValueError("subtree scope requires a non-empty path")
        child = root
        child["name"] = path[-1]
        for part in reversed(path[:-1]):
            child = {
                "name": part,
                "description": "",
                "deprecated": False,
                "options": [],
                "positionals": [],
                "subcommands": {child["name"]: child},
            }
        spec["subcommands"] = {path[0]: child}
    else:
        spec["global_options"] = root["options"]
        spec["positionals"] = root["positionals"]
        spec["subcommands"] = root["subcommands"]
    return spec


def validate_native(native_spec: dict[str, Any], commands: list[str]) -> list[dict[str, Any]]:
    """Validate commands with the real CmdProof engine using an isolated SpecStore."""
    from cmdproof.api import validate_command
    from cmdproof.models import CommandSpec
    from cmdproof.registry import SpecStore

    validated = CommandSpec.model_validate(native_spec)
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="cmdproof-contract-bridge-") as tmp:
        base = Path(tmp)
        builtin = base / "specs"
        tool_dir = builtin / validated.name
        tool_dir.mkdir(parents=True)
        (tool_dir / "spec.json").write_text(validated.model_dump_json(by_alias=True, exclude_none=True), encoding="utf-8")
        cache = base / "cache"
        cache.mkdir()
        store = SpecStore(builtin_dirs=[builtin], cache_root=cache, load_plugins=False)
        for command in commands:
            result = validate_command(command, store=store)
            results.append(
                {
                    "command": command,
                    "status": result.status.value,
                    "findings": [
                        {
                            "code": finding.code.value,
                            "severity": finding.severity.value,
                            "message": finding.message,
                            "suggestion": finding.suggestion,
                        }
                        for finding in result.findings
                    ],
                }
            )
    return results


def run_bridge(fixtures_dir: Path) -> dict[str, Any]:
    """Run the synthetic-contract bridge probes (two contract versions)."""
    fixtures_dir = Path(fixtures_dir)
    contracts = {
        "1.0.0": json.loads((fixtures_dir / "acme-deploy-1.0.0.contract.json").read_text(encoding="utf-8")),
        "1.1.0": json.loads((fixtures_dir / "acme-deploy-1.1.0.contract.json").read_text(encoding="utf-8")),
    }
    native_specs = {version: contract_to_native_spec(contract) for version, contract in contracts.items()}
    commands = [probe["command"] for probe in SYNTHETIC_PROBES]
    per_version = {version: validate_native(native_specs[version], commands) for version in contracts}

    probes: list[dict[str, Any]] = []
    for index, probe in enumerate(SYNTHETIC_PROBES):
        probes.append(
            {
                **probe,
                "results": {
                    version: per_version[version][index] for version in ("1.0.0", "1.1.0")
                },
            }
        )
    return {
        "description": "Synthetic acme-deploy contracts transformed to native CommandSpec and validated by the real CmdProof engine.",
        "fixtures": {
            "1.0.0": "research/contracts/poc/fixtures/acme-deploy-1.0.0.contract.json",
            "1.1.0": "research/contracts/poc/fixtures/acme-deploy-1.1.0.contract.json",
        },
        "probes": probes,
    }


def run_exported_round_trip(contracts: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Validate native CmdProof specs rebuilt from exported POC contracts."""
    from cmdproof.models import CommandSpec

    validity: dict[str, Any] = {}
    for name, contract in contracts.items():
        native = contract_to_native_spec(contract)
        model = CommandSpec.model_validate(native)
        validity[name] = {
            "native_spec_valid": True,
            "name": model.name,
            "executable": model.executable,
            "version_tested": model.version_tested,
            "version_range": model.version_range,
            "source_type": model.source.type,
            "root_subcommands": sorted(model.subcommands),
        }
    uv_native = contract_to_native_spec(contracts["uv-pip"])
    return {
        "description": "Exported POC contracts transformed back to native CommandSpec; uv-pip contract then used to validate commands with the CmdProof engine.",
        "native_spec_valid": validity,
        "uv_pip_probes": validate_native(uv_native, UV_PIP_PROBES),
    }
