from __future__ import annotations

import json
from pathlib import Path

import pytest

from cmdproof.models import CommandSpec, Confidence, SubcommandSpec

REPO = Path(__file__).resolve().parents[2]
SPECS = REPO / "specs"
SPEC_FILES = sorted(SPECS.glob("*/spec.json"))
TOOLS = ["git", "docker", "kubectl", "gh", "npm", "pnpm", "pytest", "uv", "python"]


def test_all_priority_tools_have_specs() -> None:
    names = {p.parent.name for p in SPEC_FILES}
    assert set(TOOLS) <= names


@pytest.mark.parametrize("path", SPEC_FILES, ids=[p.parent.name for p in SPEC_FILES])
def test_spec_is_valid_and_has_provenance(path: Path) -> None:
    spec = CommandSpec.model_validate(json.loads(path.read_text(encoding="utf-8")))
    assert spec.schema_version == "1"
    assert spec.confidence == Confidence.HIGH
    assert spec.source.type in ("local-help-snapshot", "verified-adapter", "official-docs")
    assert spec.source.references, "spec must reference its sources"
    assert spec.source.verified_at, "spec must record when it was verified"
    assert spec.source.verified_version, "spec must record the version it was verified against"
    assert spec.version_tested
    assert spec.version_range
    if spec.source.type == "local-help-snapshot":
        assert spec.source.snapshot, "snapshot path required"
        snapshot = REPO / spec.source.snapshot
        assert snapshot.is_file(), f"missing snapshot {snapshot}"
        assert snapshot.stat().st_size > 100
    # every option has a unique name and valid shape
    seen: set[str] = set()
    for opt in spec.global_options:
        key = opt.long or opt.short or ""
        assert key and key not in seen
        seen.add(key)


def _walk(node: SubcommandSpec, path: str) -> list[tuple[str, SubcommandSpec]]:
    out = [(path, node)]
    for name, child in node.subcommands.items():
        out.extend(_walk(child, f"{path} {name}"))
    return out


@pytest.mark.parametrize("path", SPEC_FILES, ids=[p.parent.name for p in SPEC_FILES])
def test_subcommands_are_well_formed(path: Path) -> None:
    spec = CommandSpec.model_validate(json.loads(path.read_text(encoding="utf-8")))
    for name, sub in spec.subcommands.items():
        assert sub.name == name
        for label, node in _walk(sub, f"{spec.name} {name}"):
            names: set[str] = set()
            for opt in node.options:
                key = opt.long or opt.short or ""
                assert key, f"{label}: option without name"
                if key in names:
                    raise AssertionError(f"{label}: duplicate option {key}")
                names.add(key)


def test_index_is_consistent_with_specs() -> None:
    index = json.loads((SPECS / "index.json").read_text(encoding="utf-8"))
    for key, rel in index.items():
        assert (SPECS / rel).is_file(), f"index entry {key} -> {rel} missing"
    # aliases resolve
    assert index["python3"] == "python/spec.json"
    assert index["py.test"] == "pytest/spec.json"


def test_docker_spec_exposes_compose_tree() -> None:
    spec = CommandSpec.model_validate(json.loads((SPECS / "docker" / "spec.json").read_text(encoding="utf-8")))
    compose = spec.subcommands["compose"]
    assert "up" in compose.subcommands and "down" in compose.subcommands
    up = compose.subcommands["up"]
    assert any(o.long == "--detach" for o in up.options)
    assert any(o.long == "--build" for o in up.options)


def test_git_spec_has_curated_sections() -> None:
    spec = CommandSpec.model_validate(json.loads((SPECS / "git" / "spec.json").read_text(encoding="utf-8")))
    assert {"commit", "push", "stash", "remote", "worktree", "config", "log"} <= set(spec.subcommands)
    assert "push" in spec.subcommands["stash"].subcommands
    assert any(o.long == "--oneline" for o in spec.subcommands["log"].options)
    assert not spec.subcommands["stash"].opaque


def test_gh_spec_has_nested_leaves() -> None:
    spec = CommandSpec.model_validate(json.loads((SPECS / "gh" / "spec.json").read_text(encoding="utf-8")))
    assert "create" in spec.subcommands["pr"].subcommands
    assert "list" in spec.subcommands["issue"].subcommands
    assert any(o.long == "--title" for o in spec.subcommands["pr"].subcommands["create"].options)
    assert "new" in spec.subcommands["pr"].subcommands["create"].aliases


def test_uv_spec_exposes_pip_and_tool_groups() -> None:
    spec = CommandSpec.model_validate(json.loads((SPECS / "uv" / "spec.json").read_text(encoding="utf-8")))
    assert "install" in spec.subcommands["pip"].subcommands
    assert "run" in spec.subcommands["tool"].subcommands
    venv = spec.subcommands["venv"]
    assert any(o.long == "--python" for o in venv.options)


def test_npm_spec_marks_core_commands() -> None:
    spec = CommandSpec.model_validate(json.loads((SPECS / "npm" / "spec.json").read_text(encoding="utf-8")))
    assert {"install", "ci", "run", "test", "publish", "audit"} <= set(spec.subcommands)
    assert spec.option_style == "npm"
    bool_opts = [o for o in spec.global_options if o.long in ("--save-dev",)]
    assert bool_opts and bool_opts[0].negatable and bool_opts[0].accepts_bool_literal


def test_pnpm_spec_marks_core_commands() -> None:
    spec = CommandSpec.model_validate(json.loads((SPECS / "pnpm" / "spec.json").read_text(encoding="utf-8")))
    assert {"add", "install", "run", "test", "exec", "dlx"} <= set(spec.subcommands)
    assert "i" in spec.subcommands["install"].aliases


def test_schemas_match_models() -> None:
    from cmdproof.models import ValidationResult

    result_schema = json.loads((REPO / "schemas" / "validation-result.schema.json").read_text(encoding="utf-8"))
    spec_schema = json.loads((REPO / "schemas" / "command-spec.schema.json").read_text(encoding="utf-8"))
    for key in ("$schema", "$id"):
        result_schema.pop(key, None)
        spec_schema.pop(key, None)
    assert result_schema == ValidationResult.model_json_schema()
    assert spec_schema == CommandSpec.model_json_schema()
