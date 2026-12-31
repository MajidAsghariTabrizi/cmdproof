"""Export a real built-in CmdProof spec (or subtree) to the POC CLI contract format.

POC ONLY. The emitted format is ``cli-contract-poc-v0.1``: a small, documented
artifact used to test whether a version-aware CLI contract can be exported with
provenance, inspected by agents and diffed for compatibility. It is **not** a
proposed industry standard.

The exporter is deliberately stdlib-only so the artifact can be reproduced
without installing CmdProof. It reads ``specs/<tool>/spec.json`` and maps:

* ``version_tested`` / ``version_range`` -> ``release.version`` / ``release.version_range``
* ``source`` (references, snapshot, verified_version, verified_at, confidence) -> ``provenance``
* ``global_options`` / ``subcommands`` / ``positionals`` -> ``root`` command tree
* option ``value_choices`` -> ``choices``, ``doc_ref`` -> ``evidence``
* deprecated flags and messages are preserved verbatim

Parser-mechanics flags (negatable, accepts_bool_literal, terminates_parsing,
value_may_start_with_dash, pass_through_rest) are intentionally omitted from the
POC format and recorded as a limitation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "cli-contract-poc-v0.1"
POC_STATUS = "proof-of-concept"
POC_NOTICE = (
    "Experimental POC artifact from CmdProof Mission 07. "
    "This is not a proposed standard and carries no compatibility promise."
)
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SPECS_DIR = REPO_ROOT / "specs"


class ExportError(ValueError):
    """Raised when a spec cannot be exported to the POC contract format."""


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ExportError(f"{label} must be an object")
    return value


def _export_option(opt: dict[str, Any]) -> dict[str, Any]:
    long_name = opt.get("long")
    short_name = opt.get("short")
    if not long_name and not short_name and not opt.get("aliases"):
        raise ExportError("option must define a long name, a short name, or aliases")
    out: dict[str, Any] = {}
    if long_name:
        out["long"] = long_name
    if short_name:
        out["short"] = short_name
    out["aliases"] = list(opt.get("aliases") or [])
    out["takes_value"] = bool(opt.get("takes_value", False))
    out["value_optional"] = bool(opt.get("value_optional", False))
    out["repeatable"] = bool(opt.get("repeatable", False))
    out["deprecated"] = bool(opt.get("deprecated", False))
    if opt.get("value_name"):
        out["value_name"] = opt["value_name"]
    choices = opt.get("value_choices")
    if choices:
        out["choices"] = list(choices)
    if out["deprecated"] and opt.get("deprecated_message"):
        out["deprecated_message"] = opt["deprecated_message"]
    out["description"] = opt.get("description") or ""
    if opt.get("version_range"):
        out["version_range"] = opt["version_range"]
    if opt.get("doc_ref"):
        out["evidence"] = opt["doc_ref"]
    return out


def _export_positional(pos: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "name": pos["name"],
        "min_count": int(pos.get("min_count", 0)),
    }
    if pos.get("max_count") is not None:
        out["max_count"] = int(pos["max_count"])
    if pos.get("choices"):
        out["choices"] = list(pos["choices"])
    out["description"] = pos.get("description") or ""
    return out


def _export_node(node: dict[str, Any], *, name: str | None = None) -> dict[str, Any]:
    node_name = name if name is not None else node.get("name")
    if not node_name:
        raise ExportError("command node is missing a name")
    out: dict[str, Any] = {
        "name": node_name,
        "description": node.get("description") or "",
        "aliases": list(node.get("aliases") or []),
        "deprecated": bool(node.get("deprecated", False)),
    }
    if out["deprecated"] and node.get("deprecated_message"):
        out["deprecated_message"] = node["deprecated_message"]
    out["options"] = [_export_option(o) for o in node.get("options") or []]
    out["positionals"] = [_export_positional(p) for p in node.get("positionals") or []]
    subcommands = node.get("subcommands") or {}
    exported_subs: dict[str, Any] = {}
    for sub_name in sorted(subcommands):
        sub = _require_mapping(subcommands[sub_name], f"subcommand {sub_name!r}")
        exported_subs[sub_name] = _export_node(sub, name=sub_name)
    out["subcommands"] = exported_subs
    for policy_key in ("unknown_option_policy", "unknown_subcommand_policy"):
        if node.get(policy_key) is not None:
            out[policy_key] = node[policy_key]
    if node.get("doc_ref"):
        out["evidence"] = node["doc_ref"]
    return out


def resolve_subtree(spec: dict[str, Any], path: list[str]) -> dict[str, Any]:
    """Return the subcommand node at ``path`` inside a native CommandSpec dict."""
    current: dict[str, Any] = spec
    for part in path:
        subs = current.get("subcommands") or {}
        if part not in subs:
            available = ", ".join(sorted(subs)) or "(none)"
            raise ExportError(f"subcommand {part!r} not found; available: {available}")
        current = _require_mapping(subs[part], f"subcommand {part!r}")
    return current


def fingerprint(obj: Any) -> str:
    """Stable SHA-256 fingerprint of a JSON object (sorted keys, compact)."""
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def export_contract(spec: dict[str, Any], *, subtree: str | None = None) -> dict[str, Any]:
    """Export a native CmdProof ``CommandSpec`` dict to ``cli-contract-poc-v0.1``."""
    spec = _require_mapping(spec, "spec")
    for key in ("name", "executable", "version_tested", "version_range", "source"):
        if not spec.get(key):
            raise ExportError(f"spec is missing required field {key!r}")
    source = _require_mapping(spec["source"], "spec.source")

    path: list[str] = []
    if subtree:
        path = [p for p in subtree.replace("/", ".").split(".") if p]
        if not path:
            raise ExportError("subtree path is empty")

    if path:
        node = resolve_subtree(spec, path)
        root = _export_node(node, name=path[-1])
        scope = {"kind": "subtree", "path": path}
    else:
        node = {
            "name": spec["name"],
            "description": spec.get("description") or "",
            "aliases": spec.get("aliases") or [],
            "deprecated": False,
            "options": spec.get("global_options") or [],
            "positionals": spec.get("positionals") or [],
            "subcommands": spec.get("subcommands") or {},
            "doc_ref": spec.get("doc_ref"),
        }
        root = _export_node(node)
        scope = {"kind": "full", "path": []}

    limitations = [
        "Syntax-level POC export of the pinned CmdProof spec: it does not describe runtime semantics, side effects, permissions or security requirements.",
        f"Applies only to release.version_range ({spec['version_range']}); behaviour outside that range is not covered.",
    ]
    if source.get("type") == "local-help-snapshot":
        limitations.append(
            "Derived from captured --help output: hidden, undocumented or plugin-provided options may be absent unless pinned in the source spec."
        )
    if spec.get("plugin_capable"):
        limitations.append(
            "Source spec declares plugin/extension capability; project- or plugin-added options may exist that this contract does not list."
        )
    if path:
        limitations.append(
            "Subtree export only: global options and sibling commands outside the selected path are not included."
        )
    if spec.get("unknown_option_policy") == "open" or spec.get("unknown_subcommand_policy") == "open":
        limitations.append(
            "Source spec has an open unknown-token policy; commands that look unknown may still be accepted at runtime."
        )
    limitations.append(
        "Parser-mechanics flags (negatable, accepts_bool_literal, terminates_parsing, value_may_start_with_dash, pass_through_rest) are omitted from cli-contract-poc-v0.1."
    )

    provenance: dict[str, Any] = {
        "source_type": source.get("type"),
        "references": list(source.get("references") or []),
        "verified_version": source.get("verified_version"),
        "verified_at": source.get("verified_at"),
        "confidence": spec.get("confidence"),
        "adapter_version": str(spec.get("adapter_version", "")),
        "limitations": limitations,
    }
    if source.get("snapshot"):
        provenance["snapshot"] = source["snapshot"]
    if source.get("notes"):
        provenance["notes"] = source["notes"]
    if spec.get("notes"):
        provenance["spec_notes"] = spec["notes"]

    return {
        "contract_version": CONTRACT_VERSION,
        "status": POC_STATUS,
        "notice": POC_NOTICE,
        "tool": {
            "name": spec["name"],
            "executable": spec["executable"],
            "aliases": list(spec.get("aliases") or []),
            "description": spec.get("description") or "",
            "platforms": list(spec.get("platforms") or ["cross-platform"]),
            "option_style": spec.get("option_style", "posix"),
            "unknown_option_policy": spec.get("unknown_option_policy", "closed"),
            "unknown_subcommand_policy": spec.get("unknown_subcommand_policy", "closed"),
            "plugin_capable": bool(spec.get("plugin_capable", False)),
        },
        "release": {
            "version": str(spec["version_tested"]),
            "version_range": spec["version_range"],
        },
        "scope": scope,
        "provenance": provenance,
        "root": root,
    }


def count_contract(contract: dict[str, Any]) -> dict[str, int]:
    """Count commands, options and preserved evidence in a POC contract."""
    counts = {
        "commands": 0,
        "options": 0,
        "positionals": 0,
        "deprecated_options": 0,
        "deprecated_commands": 0,
        "choice_options": 0,
        "evidence_refs": 0,
    }

    def walk(node: dict[str, Any]) -> None:
        counts["commands"] += 1
        if node.get("deprecated"):
            counts["deprecated_commands"] += 1
        if node.get("evidence"):
            counts["evidence_refs"] += 1
        for opt in node.get("options") or []:
            counts["options"] += 1
            if opt.get("deprecated"):
                counts["deprecated_options"] += 1
            if opt.get("choices"):
                counts["choice_options"] += 1
            if opt.get("evidence"):
                counts["evidence_refs"] += 1
        counts["positionals"] += len(node.get("positionals") or [])
        for sub in (node.get("subcommands") or {}).values():
            walk(sub)

    walk(contract["root"])
    return counts


def export_spec_file(spec_path: Path, *, subtree: str | None = None) -> dict[str, Any]:
    spec_path = Path(spec_path)
    if not spec_path.is_file():
        raise ExportError(f"spec file not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    return export_contract(spec, subtree=subtree)


def export_tool(tool: str, *, specs_dir: Path | None = None, subtree: str | None = None) -> tuple[dict[str, Any], Path]:
    specs_root = Path(specs_dir) if specs_dir is not None else DEFAULT_SPECS_DIR
    spec_path = specs_root / tool / "spec.json"
    return export_spec_file(spec_path, subtree=subtree), spec_path


def dumps_contract(contract: dict[str, Any]) -> str:
    return json.dumps(contract, ensure_ascii=False, indent=2) + "\n"


def write_contract(contract: dict[str, Any], out_path: Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(dumps_contract(contract), encoding="utf-8", newline="\n")
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export a built-in CmdProof spec to cli-contract-poc-v0.1 (POC).")
    parser.add_argument("--tool", required=True, help="Built-in tool name, e.g. uv or pytest")
    parser.add_argument("--subtree", default=None, help="Subcommand path to export, e.g. pip or pip.install")
    parser.add_argument("--specs-dir", default=str(DEFAULT_SPECS_DIR), help="Directory containing <tool>/spec.json")
    parser.add_argument("--out", default=None, help="Output contract JSON path (default: stdout)")
    args = parser.parse_args(argv)

    try:
        contract, spec_path = export_tool(args.tool, specs_dir=Path(args.specs_dir), subtree=args.subtree)
    except ExportError as exc:
        print(f"export error: {exc}", file=sys.stderr)
        return 2
    if args.out:
        out = write_contract(contract, Path(args.out))
        counts = count_contract(contract)
        print(
            json.dumps(
                {
                    "written": str(out),
                    "source_spec": str(spec_path),
                    "contract_version": CONTRACT_VERSION,
                    "scope": contract["scope"],
                    "counts": counts,
                },
                indent=2,
            )
        )
    else:
        sys.stdout.write(dumps_contract(contract))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
