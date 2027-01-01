from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

from cmdproof.registry import SpecStore
from cmdproof.registry import store as store_module


class _EntryPoint:
    def __init__(self, name: str, loader: Callable[[], Any]) -> None:
        self.name = name
        self._loader = loader

    def load(self) -> Any:
        return self._loader()


class _Loader:
    def __init__(self, specs: Any) -> None:
        self._specs = specs
        self.calls = 0

    def load_specs(self) -> Any:
        self.calls += 1
        if isinstance(self._specs, Exception):
            raise self._specs
        return self._specs


def _plugin_spec(name: str, executable: str | None = None) -> dict[str, Any]:
    return {
        "name": name,
        "executable": executable or name,
        "version_tested": "1.0.0",
        "version_range": ">=1.0,<2",
        "source": {"type": "verified-adapter", "references": ["https://example.test/adapter"]},
        "global_options": [{"long": "--flag", "description": "a flag"}],
    }


def _patch_entry_points(monkeypatch: pytest.MonkeyPatch, entry_points: list[_EntryPoint]) -> None:
    def fake_entry_points(*, group: str) -> list[_EntryPoint]:
        assert group == store_module.ADAPTER_ENTRY_POINT_GROUP
        return entry_points

    monkeypatch.setattr(store_module.importlib_metadata, "entry_points", fake_entry_points)


def _store(tmp_path: Path) -> SpecStore:
    return SpecStore(cache_root=tmp_path / "cache", load_plugins=True)


def test_plugin_module_with_load_specs_is_registered(tmp_path, monkeypatch) -> None:
    module = _Loader([_plugin_spec("acme-cli")])
    _patch_entry_points(monkeypatch, [_EntryPoint("acme", lambda: module)])

    store = _store(tmp_path)
    resolved = store.resolve("acme-cli")

    assert resolved is not None
    assert resolved.kind == "plugin"
    assert resolved.spec.name == "acme-cli"
    assert resolved.spec.source.type == "verified-adapter"
    assert resolved.spec.source.references == ["https://example.test/adapter"]
    assert module.calls == 1


def test_plugin_object_with_load_specs_attribute_is_registered(tmp_path, monkeypatch) -> None:
    loader = _Loader([_plugin_spec("obj-cli")])
    _patch_entry_points(monkeypatch, [_EntryPoint("obj", lambda: loader)])

    resolved = _store(tmp_path).resolve("obj-cli")

    assert resolved is not None
    assert resolved.kind == "plugin"
    assert resolved.spec.name == "obj-cli"
    assert loader.calls == 1


@pytest.mark.parametrize("failure", ["load", "load_specs"])
def test_broken_plugin_is_ignored_and_working_plugins_still_resolve(tmp_path, monkeypatch, failure) -> None:
    if failure == "load":
        broken = _EntryPoint("broken", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    else:
        broken = _EntryPoint("broken", lambda: _Loader(ValueError("bad specs")))
    working_loader = _Loader([_plugin_spec("working-cli")])
    working = _EntryPoint("working", lambda: working_loader)

    _patch_entry_points(monkeypatch, [broken, working])
    store = _store(tmp_path)

    resolved = store.resolve("working-cli")
    assert resolved is not None
    assert resolved.kind == "plugin"
    assert resolved.spec.name == "working-cli"
    assert working_loader.calls == 1
    assert store.resolve("broken-cli") is None
    assert store.resolve("pytest").kind == "builtin"


def test_plugin_without_load_specs_is_ignored(tmp_path, monkeypatch) -> None:
    _patch_entry_points(monkeypatch, [_EntryPoint("missing", lambda: object())])
    store = _store(tmp_path)

    assert store.resolve("missing-cli") is None
    assert store.resolve("pytest").kind == "builtin"


def test_invalid_plugin_spec_is_skipped_and_other_plugins_resolve(tmp_path, monkeypatch) -> None:
    invalid = _EntryPoint("invalid", lambda: _Loader([{"name": "invalid"}]))
    valid_loader = _Loader([_plugin_spec("valid-cli")])
    valid = _EntryPoint("valid", lambda: valid_loader)

    _patch_entry_points(monkeypatch, [invalid, valid])
    store = _store(tmp_path)

    assert store.resolve("invalid") is None
    resolved = store.resolve("valid-cli")
    assert resolved is not None
    assert resolved.kind == "plugin"
    assert resolved.spec.name == "valid-cli"
    assert valid_loader.calls == 1


def test_builtin_spec_wins_over_plugin_for_same_executable(tmp_path, monkeypatch) -> None:
    plugin_loader = _Loader([_plugin_spec("plugin-pytest", executable="pytest")])
    _patch_entry_points(monkeypatch, [_EntryPoint("plugin-pytest", lambda: plugin_loader)])
    store = _store(tmp_path)

    resolved = store.resolve("pytest")
    assert resolved is not None
    assert resolved.kind == "builtin"
    assert resolved.spec.name == "pytest"

    plugin = store.resolve("plugin-pytest")
    assert plugin is not None
    assert plugin.kind == "plugin"
    assert plugin.spec.name == "plugin-pytest"
    assert plugin_loader.calls == 1
