"""Hook decision tests for Claude Code and OpenAI Codex PreToolUse payloads."""

from __future__ import annotations

import pytest

from cmdproof.hooks import handle_hook_payload, handle_hook_stdin_text, render_hook_output


def payload(command: str, tool_name: str = "Bash", **extra) -> dict:
    data = {
        "session_id": "sess-1",
        "transcript_path": None,
        "cwd": "/repo",
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_use_id": "toolu_1",
        "tool_input": {"command": command, "description": "test"},
        "permission_mode": "default",
    }
    data.update(extra)
    return data


@pytest.mark.parametrize("harness", ["claude-code", "codex"])
def test_invalid_command_is_denied_with_documented_shape(harness, store) -> None:
    decision = handle_hook_payload(payload("pytest --verbsoe"), harness=harness, policy="block-invalid", store=store)
    assert decision.decision == "deny"
    assert decision.exit_code == 0
    assert decision.output is not None
    hso = decision.output["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse"
    assert hso["permissionDecision"] == "deny"
    assert "--verbsoe" in hso["permissionDecisionReason"]
    assert "--verbose" in hso["permissionDecisionReason"]
    assert "NOT executed" in hso["permissionDecisionReason"]
    # no undocumented approval fields
    assert "permissionDecision" in hso and hso["permissionDecision"] == "deny"
    assert "updatedInput" not in hso


@pytest.mark.parametrize("harness", ["claude-code", "codex"])
def test_valid_command_returns_no_decision_never_approves(harness, store) -> None:
    decision = handle_hook_payload(payload("pytest --verbose tests/"), harness=harness, policy="block-invalid", store=store)
    assert decision.decision == "none"
    assert decision.output is None
    assert render_hook_output(decision) == ""
    assert decision.result is not None and decision.result.status.value == "VALID"


@pytest.mark.parametrize("harness", ["claude-code", "codex"])
def test_unverifiable_commands_follow_policy(harness, store) -> None:
    for cmd in ("pip install requests", "git status && git add ."):
        default = handle_hook_payload(payload(cmd), harness=harness, policy="block-invalid", store=store)
        assert default.decision == "none", cmd
        strict = handle_hook_payload(payload(cmd), harness=harness, policy="block-unverified", store=store)
        assert strict.decision == "deny", cmd
        assert strict.output["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_policy_warn_and_off_never_block(store) -> None:
    for policy in ("warn", "off"):
        decision = handle_hook_payload(payload("pytest --verbsoe"), policy=policy, store=store)
        assert decision.decision == "none"
        assert decision.output is None


def test_non_shell_tools_are_ignored(store) -> None:
    for tool in ("Read", "Edit", "Write", "WebFetch", "mcp__fs__read"):
        decision = handle_hook_payload(payload("pytest --verbsoe", tool_name=tool), policy="block-unverified", store=store)
        assert decision.decision == "none"
        assert decision.output is None


def test_missing_command_or_bad_payload_fails_open(store) -> None:
    assert handle_hook_payload({}, store=store).decision == "none"
    assert handle_hook_payload(payload(""), store=store).decision == "none"
    assert handle_hook_payload({"tool_name": "Bash", "tool_input": {}}, store=store).decision == "none"
    assert handle_hook_payload("not-a-dict", store=store).decision == "none"  # type: ignore[arg-type]
    assert handle_hook_payload({"tool_name": "Bash", "tool_input": {"command": 123}}, store=store).decision == "none"


def test_malformed_stdin_fails_open(store) -> None:
    decision = handle_hook_stdin_text("{not json", policy="block-unverified", store=store)
    assert decision.decision == "none"
    assert decision.output is None


def test_nested_harness_payload_extras_are_tolerated(store) -> None:
    p = payload("docker compose up --invalid-flag", model="gpt-5-codex", turn_id="t1", permission_mode="bypassPermissions")
    decision = handle_hook_payload(p, harness="codex", policy="block-invalid", store=store)
    assert decision.decision == "deny"
    assert "docker compose up" not in (decision.output or {}).get("hookSpecificOutput", {}).get("updatedInput", "")


def test_invalid_policy_raises(store) -> None:
    with pytest.raises(ValueError):
        handle_hook_payload(payload("pytest -q"), policy="bogus", store=store)
