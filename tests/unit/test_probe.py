from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from cmdproof.probe import TRUSTED_PROBE_TOOLS, probe_tool
from cmdproof.registry import SpecStore, reset_default_store


def _write_fake_tool(directory: Path, name: str, body: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        path = directory / f"{name}.cmd"
        path.write_text(body, encoding="utf-8")
    else:
        path = directory / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
    return path


def test_probe_allowlist_rejects_arbitrary_tools(tmp_path) -> None:
    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    with pytest.raises(ValueError):
        probe_tool("definitely-not-allowlisted", store=store)
    with pytest.raises(ValueError):
        probe_tool("C:\\Windows\\System32\\cmd.exe", store=store)
    with pytest.raises(ValueError):
        probe_tool("../pytest", store=store)


def test_trusted_allowlist_contents() -> None:
    assert set(TRUSTED_PROBE_TOOLS) >= {"git", "docker", "kubectl", "gh", "npm", "pnpm", "pytest", "uv", "python"}
    for names in TRUSTED_PROBE_TOOLS.values():
        assert all("/" not in n and "\\" not in n for n in names)


@pytest.fixture()
def fake_probe_tool(tmp_path, monkeypatch):
    """Create a fake allowlisted executable and replace the allowlist temporarily."""

    def _make(name: str, body: str):
        bindir = tmp_path / "bin"
        _write_fake_tool(bindir, name, body)
        monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
        monkeypatch.setitem(TRUSTED_PROBE_TOOLS, name, (name,))
        return bindir

    return _make


def test_probe_captures_version_and_discovers_options(tmp_path, fake_probe_tool, monkeypatch) -> None:
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(tmp_path / "cache"))
    reset_default_store()
    name = "fakedemo"
    body = "@echo off\r\nif \"%1\"==\"--version\" (echo fakedemo 9.8.7 & exit /b 0)\r\nif \"%1\"==\"--help\" (echo Usage: fakedemo [OPTIONS] & echo   --brand-new-option   does things & exit /b 0)\r\nexit /b 0\r\n"
    if sys.platform != "win32":
        body = "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo fakedemo 9.8.7; exit 0; fi\nif [ \"$1\" = \"--help\" ]; then echo 'Usage: fakedemo [OPTIONS]'; echo '  --brand-new-option   does things'; exit 0; fi\n"
    fake_probe_tool(name, body)
    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    result = probe_tool(name, store=store)
    assert result.ok is True
    assert result.version == "9.8.7"
    assert result.timed_out is False
    assert "--brand-new-option" in result.new_options
    assert result.cached_spec_path and Path(result.cached_spec_path).is_file()
    assert (tmp_path / "cache" / "versions.json").is_file()
    # cached spec is now resolvable and the discovered option validates
    from cmdproof.validator import validate_command_text

    store.invalidate()
    res = validate_command_text("fakedemo --brand-new-option", store=store)
    assert res.spec is not None and res.spec.source == "cached-local"
    assert res.status.value == "VALID"
    bad = validate_command_text("fakedemo --brand-new-option=value", store=store)
    assert bad.status.value == "VALID"  # optional value accepted for probe-discovered options


def test_probe_timeout_is_enforced(tmp_path, fake_probe_tool, monkeypatch) -> None:
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(tmp_path / "cache"))
    name = "slowdemo"
    body = "@echo off\r\nping -n 30 127.0.0.1 > nul\r\n" if sys.platform == "win32" else "#!/bin/sh\nsleep 30\n"
    fake_probe_tool(name, body)
    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    result = probe_tool(name, store=store, timeout=0.7)
    assert result.ok is False
    assert result.timed_out is True
    assert result.duration_ms < 8000


def test_probe_uses_minimal_environment_and_no_secret_leak(tmp_path, fake_probe_tool, monkeypatch) -> None:
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("CMD_PROOF_TEST_SECRET", "super-secret-value-123")
    dump = tmp_path / "env-dump.txt"
    name = "envdemo"
    if sys.platform == "win32":
        body = f"@echo off\r\nset > \"{dump}\"\r\necho envdemo 1.2.3\r\nexit /b 0\r\n"
    else:
        body = f"#!/bin/sh\nenv > '{dump}'\necho envdemo 1.2.3\n"
    fake_probe_tool(name, body)
    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    result = probe_tool(name, store=store)
    assert result.ok is True
    text = dump.read_text(encoding="utf-8", errors="replace")
    assert "super-secret-value-123" not in text
    assert "CMD_PROOF_TEST_SECRET" not in text


def test_probe_refresh_false_does_not_write_cache(tmp_path, fake_probe_tool, monkeypatch) -> None:
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(tmp_path / "cache"))
    name = "readonlydemo"
    body = "@echo off\r\necho readonlydemo 1.0.0\r\n" if sys.platform == "win32" else "#!/bin/sh\necho readonlydemo 1.0.0\n"
    fake_probe_tool(name, body)
    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    result = probe_tool(name, store=store, refresh_spec=False)
    assert result.ok is True
    assert result.cached_spec_path is None
    assert not (tmp_path / "cache").exists()
