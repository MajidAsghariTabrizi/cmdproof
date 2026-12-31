"""Guided, non-destructive configuration for agent harnesses (``cmdproof init``).

Every change is planned first (diff shown), existing files are backed up, and
nothing is written without explicit confirmation. Existing configuration keys
are preserved; an existing CmdProof entry is never overwritten.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MCP_SERVER_ENTRY = {"command": "cmdproof", "args": ["mcp", "serve", "--transport", "stdio"]}
VSCODE_SERVER_ENTRY = {"type": "stdio", "command": "cmdproof", "args": ["mcp", "serve", "--transport", "stdio"]}
CLAUDE_HOOK_COMMAND = "cmdproof hook claude-code"
CODEX_HOOK_COMMAND = "cmdproof hook codex"

HARNESSES: dict[str, dict[str, Any]] = {
    "claude-code": {
        "label": "Claude Code (native PreToolUse hook)",
        "kind": "hook",
        "project": ".claude/settings.json",
        "user": ".claude/settings.json",
    },
    "codex": {
        "label": "OpenAI Codex (native PreToolUse hook)",
        "kind": "hook",
        "project": ".codex/hooks.json",
        "user": ".codex/hooks.json",
    },
    "cursor": {
        "label": "Cursor (MCP server)",
        "kind": "mcp",
        "project": ".cursor/mcp.json",
        "user": None,
    },
    "gemini-cli": {
        "label": "Gemini CLI (MCP server)",
        "kind": "mcp",
        "project": ".gemini/settings.json",
        "user": ".gemini/settings.json",
    },
    "vscode": {
        "label": "VS Code / GitHub Copilot (MCP server)",
        "kind": "mcp",
        "project": ".vscode/mcp.json",
        "user": None,
    },
}


@dataclass
class PlannedChange:
    harness: str
    path: Path
    old_text: str | None
    new_text: str
    diff: str
    changed: bool
    note: str = ""
    backup_path: Path | None = None


def detect_harnesses(base: Path, home: Path | None = None) -> list[str]:
    """Detect harnesses from existing project/home configuration directories."""
    home = home or Path.home()
    found: list[str] = []
    markers = {
        "claude-code": [base / ".claude", home / ".claude"],
        "codex": [base / ".codex", home / ".codex"],
        "cursor": [base / ".cursor", home / ".cursor"],
        "gemini-cli": [base / ".gemini", home / ".gemini"],
        "vscode": [base / ".vscode"],
    }
    for name, paths in markers.items():
        if any(p.exists() for p in paths):
            found.append(name)
    return found


def _load_json(path: Path) -> tuple[dict[str, Any], str | None]:
    if not path.is_file():
        return {}, None
    old = path.read_text(encoding="utf-8")
    try:
        data = json.loads(old)
        if not isinstance(data, dict):
            raise ValueError("top-level JSON value is not an object")
        return data, old
    except Exception as exc:
        raise ValueError(f"existing file {path} is not valid JSON ({exc}); refusing to modify it") from exc


def _merge_claude_hook(data: dict[str, Any]) -> tuple[dict[str, Any], bool, str]:
    new = json.loads(json.dumps(data))
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("existing 'hooks' key is not an object")
    pre = hooks.setdefault("PreToolUse", [])
    if not isinstance(pre, list):
        raise ValueError("existing 'hooks.PreToolUse' is not a list")
    for group in pre:
        if isinstance(group, dict):
            for h in group.get("hooks", []) or []:
                if isinstance(h, dict) and h.get("command") == CLAUDE_HOOK_COMMAND:
                    return new, False, "CmdProof hook already configured"
    entry = {
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": CLAUDE_HOOK_COMMAND, "timeout": 15}],
    }
    pre.append(entry)
    return new, True, "added PreToolUse hook for Bash"


def _merge_codex_hook(data: dict[str, Any]) -> tuple[dict[str, Any], bool, str]:
    new = json.loads(json.dumps(data))
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("existing 'hooks' key is not an object")
    pre = hooks.setdefault("PreToolUse", [])
    if not isinstance(pre, list):
        raise ValueError("existing 'hooks.PreToolUse' is not a list")
    for group in pre:
        if isinstance(group, dict):
            for h in group.get("hooks", []) or []:
                if isinstance(h, dict) and h.get("command") == CODEX_HOOK_COMMAND:
                    return new, False, "CmdProof hook already configured"
    entry = {
        "matcher": "Bash",
        "hooks": [
            {
                "type": "command",
                "command": CODEX_HOOK_COMMAND,
                "timeout": 15,
                "statusMessage": "Validating command with CmdProof",
            }
        ],
    }
    pre.append(entry)
    return new, True, "added PreToolUse hook for Bash"


def _merge_mcp(data: dict[str, Any], *, harness: str) -> tuple[dict[str, Any], bool, str]:
    new = json.loads(json.dumps(data))
    if harness == "vscode":
        container = new.setdefault("servers", {})
        if not isinstance(container, dict):
            raise ValueError("existing 'servers' key is not an object")
        if "cmdproof" in container:
            return new, False, "existing 'cmdproof' server entry preserved"
        container["cmdproof"] = dict(VSCODE_SERVER_ENTRY)
        return new, True, "added MCP server 'cmdproof'"
    container = new.setdefault("mcpServers", {})
    if not isinstance(container, dict):
        raise ValueError("existing 'mcpServers' key is not an object")
    if "cmdproof" in container:
        return new, False, "existing 'cmdproof' server entry preserved"
    container["cmdproof"] = dict(MCP_SERVER_ENTRY)
    return new, True, "added MCP server 'cmdproof'"


def plan_change(harness: str, scope: str, base: Path, home: Path | None = None) -> PlannedChange:
    if harness not in HARNESSES:
        raise ValueError(f"unknown harness {harness!r}; expected one of {', '.join(HARNESSES)}")
    home = home or Path.home()
    spec = HARNESSES[harness]
    rel = spec.get(scope)
    if not rel:
        raise ValueError(f"harness {harness!r} does not support scope {scope!r}")
    root = base if scope == "project" else home
    path = root / rel
    existing, old_text = _load_json(path)
    if spec["kind"] == "hook":
        if harness == "claude-code":
            merged, changed, note = _merge_claude_hook(existing)
        else:
            merged, changed, note = _merge_codex_hook(existing)
    else:
        merged, changed, note = _merge_mcp(existing, harness=harness)
    new_text = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
    old_display = old_text if old_text is not None else ""
    diff = "".join(
        difflib.unified_diff(
            old_display.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=str(path) + (" (existing)" if old_text is not None else " (new file)"),
            tofile=str(path) + " (proposed)",
        )
    )
    return PlannedChange(harness=harness, path=path, old_text=old_text, new_text=new_text, diff=diff, changed=changed, note=note)


def apply_change(change: PlannedChange) -> None:
    if not change.changed:
        return
    change.path.parent.mkdir(parents=True, exist_ok=True)
    if change.path.is_file():
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = change.path.with_name(change.path.name + f".bak-{stamp}")
        backup.write_bytes(change.path.read_bytes())
        change.backup_path = backup
    change.path.write_text(change.new_text, encoding="utf-8")
