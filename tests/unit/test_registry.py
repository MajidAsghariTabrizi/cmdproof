from __future__ import annotations

import json

import pytest

from cmdproof import validate_command
from cmdproof.evidence import CATALOG
from cmdproof.models import CommandSpec, FindingCode, OptionSpec, PositionalSpec, SpecSource, Status, SubcommandSpec
from cmdproof.registry import (
    SpecStore,
    cache_info,
    clear_cache,
    extract_version,
    normalize_executable,
    version_in_range,
    write_cached_spec,
    write_cached_version,
)


@pytest.mark.parametrize("code", list(CATALOG), ids=lambda code: code.value)
def test_catalog_examples(code: FindingCode, store: SpecStore) -> None:
    entry = CATALOG[code]
    if entry.example_invalid is None:
        # Unknown executables emit UNVERIFIED_COMMAND. VERSION_MISMATCH needs a target version.
        assert code in {FindingCode.UNKNOWN_COMMAND, FindingCode.VERSION_MISMATCH}
    else:
        result = validate_command(entry.example_invalid, store=store)
        assert code in [finding.code for finding in result.findings]

    if entry.example_valid is None:
        assert code == FindingCode.VERSION_MISMATCH
    else:
        result = validate_command(entry.example_valid, store=store)
        assert result.status == Status.VALID
        assert result.findings == []


def test_extract_version_variants() -> None:
    assert extract_version("git version 2.49.0.windows.1") == "2.49.0"
    assert extract_version("Docker version 29.10.2, build abc") == "29.10.2"
    assert extract_version("Python 3.14.3") == "3.14.3"
    assert extract_version("pytest 9.0.2") == "9.0.2"
    assert extract_version("no version here") is None
    assert extract_version(None) is None


def test_version_in_range() -> None:
    assert version_in_range("9.0.2", ">=8.0,<10")
    assert not version_in_range("10.0.0", ">=8.0,<10")
    assert not version_in_range(None, ">=8.0,<10")
    assert version_in_range(None, "*")
    assert version_in_range("1.2.3", "*")
    assert not version_in_range("garbage", ">=1.0")
    assert version_in_range("2.49.0", ">=2.30,<3")


def test_normalize_executable() -> None:
    assert normalize_executable("/usr/bin/git") == "git"
    assert normalize_executable("C:\\Program Files\\Git\\cmd\\git.exe") == "git"
    assert normalize_executable("npm.cmd") == "npm"
    assert normalize_executable("pytest") == "pytest"
    assert normalize_executable("C:/tools/kubectl.EXE") == "kubectl"


def test_store_resolves_builtin(store: SpecStore) -> None:
    resolved = store.resolve("pytest")
    assert resolved is not None
    assert resolved.kind == "builtin"
    assert resolved.spec.name == "pytest"
    assert resolved.spec.version_tested == "9.0.2"


def test_store_resolves_aliases(store: SpecStore) -> None:
    assert store.resolve("python3").spec.name == "python"
    assert store.resolve("py.test").spec.name == "pytest"


def test_store_resolves_path(store: SpecStore) -> None:
    resolved = store.resolve("/usr/local/bin/docker")
    assert resolved is not None and resolved.spec.name == "docker"


def test_store_unknown_returns_none(store: SpecStore) -> None:
    assert store.resolve("definitely-not-a-cli-xyz") is None


def test_store_list_supported_covers_all_priority_tools(store: SpecStore) -> None:
    names = {c.name for c in store.list_supported()}
    assert {"git", "docker", "kubectl", "gh", "npm", "pnpm", "pytest", "uv", "python"} <= names
    docker = next(c for c in store.list_supported() if c.name == "docker")
    assert "compose" in docker.subcommands
    assert "compose" in docker.nested_subcommands


def _dummy_spec(name: str, version: str = "1.0.0", range_: str = ">=1.0,<2") -> CommandSpec:
    return CommandSpec(
        name=name,
        executable=name,
        version_tested=version,
        version_range=range_,
        source=SpecSource(type="verified-adapter", references=["test"]),
        global_options=[OptionSpec(long="--flag", description="a flag")],
        subcommands={"run": SubcommandSpec(name="run", positionals=[PositionalSpec(name="args")])},
    )


def test_write_cached_spec_and_resolve(tmp_path) -> None:
    cache = tmp_path / "cache"
    store = SpecStore(cache_root=cache, load_plugins=False)
    assert store.resolve("dummy-cli") is None
    path = write_cached_spec(_dummy_spec("dummy-cli"), cache)
    assert path.is_file()
    store.invalidate()
    resolved = store.resolve("dummy-cli")
    assert resolved is not None
    assert resolved.kind == "cached-local"
    from cmdproof.validator import validate_command_text

    result = validate_command_text("dummy-cli --flag run", store=store)
    assert result.status.value == "VALID"
    assert result.findings == []
    bad = validate_command_text("dummy-cli --nope", store=store)
    assert bad.status.value == "INVALID"


def test_cached_version_drives_version_mismatch_resolution(tmp_path) -> None:
    cache = tmp_path / "cache"
    store = SpecStore(cache_root=cache, load_plugins=False)
    # Simulate an explicit probe that detected a newer pytest (outside builtin range)
    write_cached_version("pytest", "10.2.0", cache)
    newer = _dummy_spec("pytest", version="10.2.0", range_=">=10,<11")
    write_cached_spec(newer, cache)
    store.invalidate()
    from cmdproof.validator import validate_command_text

    result = validate_command_text("pytest --definitely-new-10-option", store=store)
    assert result.spec is not None
    assert result.spec.source == "cached-local"
    assert result.findings[0].code.value == "UNKNOWN_OPTION"


def test_cached_version_without_matching_spec_yields_version_mismatch(tmp_path) -> None:
    cache = tmp_path / "cache"
    store = SpecStore(cache_root=cache, load_plugins=False)
    write_cached_version("pytest", "11.0.0", cache)
    store.invalidate()
    from cmdproof.validator import validate_command_text

    result = validate_command_text("pytest --verbose", store=store)
    assert result.status.value == "UNVERIFIED"
    assert result.findings[0].code.value == "VERSION_MISMATCH"


def test_cache_info_and_clear(tmp_path) -> None:
    cache = tmp_path / "cache"
    write_cached_spec(_dummy_spec("cachecli"), cache)
    write_cached_version("cachecli", "1.0.0", cache)
    info = cache_info(cache)
    assert info["exists"] is True
    assert info["probed_specs"] == 1
    assert info["cached_versions"] == 1
    assert info["size_bytes"] > 0
    removed = clear_cache(cache)
    assert removed == 2
    info2 = cache_info(cache)
    assert info2["probed_specs"] == 0
    assert info2["cached_versions"] == 0


def test_unknown_spec_json_rejected_by_schema(tmp_path, store: SpecStore) -> None:
    bad = {"name": "bad", "executable": "bad", "version_tested": "1.0"}
    with pytest.raises(Exception):
        CommandSpec.model_validate(bad)  # missing source


def test_spec_model_forbids_extra_keys() -> None:
    raw = _dummy_spec("x").model_dump()
    raw["unexpected_key"] = 1
    with pytest.raises(Exception):
        CommandSpec.model_validate(raw)


def test_option_spec_validation() -> None:
    with pytest.raises(Exception):
        OptionSpec(long="verbose")  # must start with --
    with pytest.raises(Exception):
        OptionSpec(short="verbose")
    with pytest.raises(Exception):
        OptionSpec()  # no name
    with pytest.raises(Exception):
        OptionSpec(long="--color", value_choices=["a"], takes_value=False)


def test_list_supported_json_shape(store: SpecStore) -> None:
    payload = {"schema_version": "1", "commands": [c.model_dump(mode="json") for c in store.list_supported()]}
    text = json.dumps(payload)
    assert '"name": "git"' in text
