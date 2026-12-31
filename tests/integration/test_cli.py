from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests" / "fixtures" / "repo_sample"


def run_cli(*args: str, input_text: str | None = None, cwd: Path | None = None, env_extra: dict | None = None, timeout: int = 60):
    env = dict(os.environ)
    env.setdefault("CMDPROOF_CACHE_DIR", str(Path(os.environ.get("TEMP", ".")) / "cmdproof-test-cache"))
    env["NO_COLOR"] = "1"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", "cmdproof.cli", *args],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd or REPO),
        env=env,
        timeout=timeout,
    )


# --------------------------------------------------------------------------- check


def test_check_invalid_human_output_and_exit_code(tmp_path) -> None:
    p = run_cli("check", "pytest --verbsoe", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 1
    out = p.stdout
    assert "INVALID COMMAND" in out
    assert "Executable: pytest" in out
    assert "UNKNOWN_OPTION" in out
    assert "--verbsoe" in out
    assert "--verbose" in out
    assert "Built-in command specification" in out
    assert "Confidence:" in out and "HIGH" in out
    assert "Original command was NOT executed." in out


def test_check_valid_exit_zero(tmp_path) -> None:
    p = run_cli("check", "pytest -q tests/", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 0
    assert "VALID COMMAND" in p.stdout


def test_check_unverified_and_unsupported_exit_two(tmp_path) -> None:
    p1 = run_cli("check", "pip install requests", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p1.returncode == 2
    assert "UNVERIFIED COMMAND" in p1.stdout
    p2 = run_cli("check", "git status && git add .", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p2.returncode == 2
    assert "UNSUPPORTED COMMAND" in p2.stdout


def test_check_json_is_machine_readable(tmp_path) -> None:
    p = run_cli("check", "--format", "json", "docker compose up --invalid-flag", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 1
    data = json.loads(p.stdout)
    assert data["schema_version"] == "1"
    assert data["status"] == "INVALID"
    assert data["executable"] == "docker"
    assert data["subcommand"] == ["compose", "up"]
    assert data["original_command_executed"] is False
    assert data["findings"][0]["code"] == "UNKNOWN_OPTION"
    assert data["findings"][0]["token"] == "--invalid-flag"
    assert data["findings"][0]["confidence"] == "high"
    assert data["findings"][0]["evidence"]["source"] == "builtin-spec"
    assert "INVALID COMMAND" not in p.stdout


def test_check_sarif_output(tmp_path) -> None:
    p = run_cli("check", "--format", "sarif", "pytest --verbsoe", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 1
    sarif = json.loads(p.stdout)
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    assert run["tool"]["driver"]["name"] == "CmdProof"
    assert run["results"][0]["ruleId"] == "UNKNOWN_OPTION"
    assert run["results"][0]["level"] == "error"
    assert run["tool"]["driver"]["rules"][0]["id"] == "UNKNOWN_OPTION"


def test_check_output_is_deterministic(tmp_path) -> None:
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}
    a = run_cli("check", "--format", "json", "gh pr create --titel x", env_extra=env)
    b = run_cli("check", "--format", "json", "gh pr create --titel x", env_extra=env)
    assert a.stdout == b.stdout


def test_check_target_version_flag(tmp_path) -> None:
    p = run_cli("check", "--target-version", "10.0.0", "pytest --verbose", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 2
    data = json.loads(run_cli("check", "--format", "json", "--target-version", "10.0.0", "pytest --verbose",
                              env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}).stdout)
    assert data["findings"][0]["code"] == "VERSION_MISMATCH"


# ---------------------------------------------------------------------- check-argv


def test_check_argv_valid_and_invalid(tmp_path) -> None:
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}
    p = run_cli("check-argv", "--", "pytest", "--verbose", "tests/", env_extra=env)
    assert p.returncode == 0
    data = json.loads(run_cli("check-argv", "--format", "json", "--", "pytest", "--verbsoe", env_extra=env).stdout)
    assert data["status"] == "INVALID"
    assert data["shell"] == "argv"
    assert data["argv"] == ["pytest", "--verbsoe"]
    assert "INVALID COMMAND" not in json.dumps(data)


def test_check_argv_requires_arguments(tmp_path) -> None:
    p = run_cli("check-argv", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 3


# ------------------------------------------------------------------------------ scan


def test_scan_fixture_json_and_exit_codes(tmp_path) -> None:
    cache = {"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}
    p = run_cli("scan", "--format", "json", str(FIXTURE), env_extra=cache)
    assert p.returncode == 1
    data = json.loads(p.stdout)
    assert data["status"] == "INVALID"
    assert data["original_commands_executed"] is False
    assert data["counts"]["invalid"] > 0
    assert data["counts"]["valid"] > 0
    assert data["files_scanned"] >= 7
    # policy warn -> no failure
    p2 = run_cli("scan", "--policy", "warn", str(FIXTURE), env_extra=cache)
    assert p2.returncode == 0
    # sarif
    p3 = run_cli("scan", "--format", "sarif", str(FIXTURE), env_extra=cache)
    sarif = json.loads(p3.stdout)
    assert len(sarif["runs"][0]["results"]) >= 5
    assert any(r.get("locations") for r in sarif["runs"][0]["results"])


def test_scan_human_output(tmp_path) -> None:
    p = run_cli("scan", str(FIXTURE), env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 1
    assert "repository scan" in p.stdout
    assert "Original commands were NOT executed." in p.stdout


# --------------------------------------------------------------------- list/inspect


def test_list_text_and_json(tmp_path) -> None:
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}
    p = run_cli("list", env_extra=env)
    assert p.returncode == 0
    for name in ("git", "docker", "kubectl", "gh", "npm", "pnpm", "pytest", "uv", "python"):
        assert name in p.stdout
    data = json.loads(run_cli("list", "--format", "json", env_extra=env).stdout)
    names = [c["name"] for c in data["commands"]]
    assert {"git", "docker", "pytest"} <= set(names)
    docker = next(c for c in data["commands"] if c["name"] == "docker")
    assert "compose" in docker["subcommands"]


def test_inspect_text_and_json(tmp_path) -> None:
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}
    p = run_cli("inspect", "docker", env_extra=env)
    assert p.returncode == 0
    assert "docker 29.10.2" in p.stdout
    assert "compose" in p.stdout
    data = json.loads(run_cli("inspect", "--format", "json", "pytest", env_extra=env).stdout)
    assert data["spec"]["name"] == "pytest"
    assert data["kind"] == "builtin"
    assert data["spec"]["source"]["type"] == "local-help-snapshot"


def test_inspect_unknown_tool(tmp_path) -> None:
    p = run_cli("inspect", "nope-cli", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 2
    assert "no specification found" in p.stderr


# -------------------------------------------------------------------- explain/cache


def test_explain_code_and_command(tmp_path) -> None:
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "c")}
    p = run_cli("explain", "UNKNOWN_OPTION", env_extra=env)
    assert p.returncode == 0
    assert "Unknown option" in p.stdout
    data = json.loads(run_cli("explain", "--format", "json", "UNKNOWN_OPTION", "--command", "pytest --verbsoe", env_extra=env).stdout)
    assert data["findings"] and data["findings"][0]["token"] == "--verbsoe"
    bad = run_cli("explain", "NOT_A_CODE", env_extra=env)
    assert bad.returncode == 3


def test_cache_info_path_clear(tmp_path) -> None:
    cache = tmp_path / "cache"
    env = {"CMDPROOF_CACHE_DIR": str(cache)}
    cache.mkdir(parents=True)
    (cache / "junk.txt").write_text("x", encoding="utf-8")
    p = run_cli("cache", "path", env_extra=env)
    assert p.stdout.strip() == str(cache)
    info = json.loads(run_cli("cache", "info", "--format", "json", env_extra=env).stdout)
    assert info["cache_dir"] == str(cache)
    assert info["size_bytes"] >= 1
    cleared = run_cli("cache", "clear", env_extra=env)
    assert cleared.returncode == 0
    assert "Removed 1" in cleared.stdout
    info2 = json.loads(run_cli("cache", "info", "--format", "json", env_extra=env).stdout)
    assert info2["size_bytes"] == 0


# ------------------------------------------------------------------ specs refresh


def test_specs_refresh_requires_explicit_flag(tmp_path) -> None:
    p = run_cli("specs", "refresh", "pytest", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 2
    assert "--allow-help-probe" in p.stderr
    assert not (tmp_path / "c").exists()


def test_specs_refresh_rejects_unknown_tool(tmp_path) -> None:
    p = run_cli("specs", "refresh", "not-a-tool", "--allow-help-probe", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 2
    assert "allowlist" in p.stderr


def test_specs_refresh_allowlisted_tool_without_executable(tmp_path, monkeypatch) -> None:
    # PATH without python/pytest -> probe reports not found cleanly (nothing executed)
    p = run_cli(
        "specs", "refresh", "pytest", "--allow-help-probe",
        env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c"), "PATH": str(tmp_path / "empty")},
    )
    assert p.returncode == 2
    assert "was not found on PATH" in (p.stderr + p.stdout)


# ----------------------------------------------------------------------------- hooks


def _hook(harness: str, command: str | None, tmp_path, extra_args: list[str] | None = None):
    payload = {
        "session_id": "s",
        "transcript_path": None,
        "cwd": "/repo",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_use_id": "t1",
        "tool_input": {"command": command} if command is not None else {},
        "permission_mode": "default",
    }
    return run_cli(
        "hook", harness, *(extra_args or []),
        input_text=json.dumps(payload),
        env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")},
    )


@pytest.mark.parametrize("harness", ["claude-code", "codex"])
def test_hook_cli_blocks_invalid_command(harness, tmp_path) -> None:
    p = _hook(harness, "pytest --verbsoe", tmp_path)
    assert p.returncode == 0
    data = json.loads(p.stdout)
    hso = data["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse"
    assert hso["permissionDecision"] == "deny"
    assert "--verbsoe" in hso["permissionDecisionReason"]
    assert "--verbose" in hso["permissionDecisionReason"]


@pytest.mark.parametrize("harness", ["claude-code", "codex"])
def test_hook_cli_valid_command_no_output(harness, tmp_path) -> None:
    p = _hook(harness, "pytest -q", tmp_path)
    assert p.returncode == 0
    assert p.stdout.strip() == ""


def test_hook_cli_malformed_json_fails_open(tmp_path) -> None:
    p = run_cli("hook", "claude-code", input_text="not json", env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "c")})
    assert p.returncode == 0
    assert p.stdout.strip() == ""


def test_hook_cli_block_unverified_policy(tmp_path) -> None:
    p = _hook("codex", "pip install requests", tmp_path, ["--policy", "block-unverified"])
    assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    p2 = _hook("codex", "pip install requests", tmp_path)
    assert p2.stdout.strip() == ""


# ------------------------------------------------------------------------------ init


def test_init_dry_run_shows_diff_and_writes_nothing(tmp_path) -> None:
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"model": "opus"}), encoding="utf-8")
    p = run_cli("init", "--harness", "claude-code", "--dry-run", cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    assert '"model": "opus"' in p.stdout  # existing content preserved in diff
    assert "cmdproof hook claude-code" in p.stdout
    assert "Dry run" in p.stdout
    assert json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8")) == {"model": "opus"}


def test_init_yes_writes_config_with_backup(tmp_path) -> None:
    (tmp_path / ".claude").mkdir()
    settings = tmp_path / ".claude" / "settings.json"
    settings.write_text(json.dumps({"model": "opus", "hooks": {"Stop": []}}), encoding="utf-8")
    p = run_cli("init", "--harness", "claude-code", "--yes", cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["model"] == "opus"
    assert data["hooks"]["Stop"] == []
    pre = data["hooks"]["PreToolUse"]
    assert pre[0]["matcher"] == "Bash"
    assert pre[0]["hooks"][0]["command"] == "cmdproof hook claude-code"
    backups = list((tmp_path / ".claude").glob("settings.json.bak-*"))
    assert len(backups) == 1
    # re-running is idempotent
    p2 = run_cli("init", "--harness", "claude-code", "--yes", cwd=tmp_path)
    assert p2.returncode == 0
    assert "Nothing to change" in p2.stdout
    data2 = json.loads(settings.read_text(encoding="utf-8"))
    assert data2 == data


def test_init_codex_and_mcp_harnesses(tmp_path) -> None:
    p = run_cli("init", "--harness", "codex", "--harness", "cursor", "--harness", "gemini-cli", "--harness", "vscode", "--yes", cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    codex = json.loads((tmp_path / ".codex" / "hooks.json").read_text(encoding="utf-8"))
    assert codex["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "cmdproof hook codex"
    cursor = json.loads((tmp_path / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
    assert cursor["mcpServers"]["cmdproof"]["args"] == ["mcp", "serve", "--transport", "stdio"]
    gemini = json.loads((tmp_path / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    assert gemini["mcpServers"]["cmdproof"]["command"] == "cmdproof"
    vscode = json.loads((tmp_path / ".vscode" / "mcp.json").read_text(encoding="utf-8"))
    assert vscode["servers"]["cmdproof"]["type"] == "stdio"


def test_init_refuses_invalid_existing_json(tmp_path) -> None:
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text("{broken", encoding="utf-8")
    p = run_cli("init", "--harness", "claude-code", "--yes", cwd=tmp_path)
    assert p.returncode == 2
    assert (tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8") == "{broken"


def test_init_refuses_to_overwrite_existing_cmdproof_entry(tmp_path) -> None:
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".cursor" / "mcp.json").write_text(json.dumps({"mcpServers": {"cmdproof": {"command": "custom"}}}), encoding="utf-8")
    p = run_cli("init", "--harness", "cursor", "--yes", cwd=tmp_path)
    assert p.returncode == 0
    data = json.loads((tmp_path / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
    assert data["mcpServers"]["cmdproof"] == {"command": "custom"}


def test_init_list_and_version(tmp_path) -> None:
    p = run_cli("init", "--list", cwd=tmp_path)
    assert p.returncode == 0
    for h in ("claude-code", "codex", "cursor", "gemini-cli", "vscode"):
        assert h in p.stdout
    v = run_cli("version")
    assert v.returncode == 0
    from cmdproof._version import __version__

    assert v.stdout.startswith(f"cmdproof {__version__}")
