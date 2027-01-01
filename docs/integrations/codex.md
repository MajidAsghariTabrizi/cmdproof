# OpenAI Codex integration

**Kinds:** native hook + MCP compatibility + `AGENTS.md` instructions + local
plugin bundle. Not an official partnership or endorsement.

## Install

```bash
uv tool install "cmdproof[mcp]"
cmdproof init --harness codex --dry-run
cmdproof init --harness codex
```

Or copy the bundled files from `integrations/codex/`:

- `.codex/hooks.json` — native `PreToolUse` hook:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "cmdproof hook codex",
            "timeout": 15,
            "statusMessage": "Validating command with CmdProof"
          }
        ]
      }
    ]
  }
}
```

- `.codex/config.toml` (or `~/.codex/config.toml`) — MCP server:

```toml
[mcp_servers.cmdproof]
command = "cmdproof"
args = ["mcp", "serve", "--transport", "stdio"]
startup_timeout_sec = 20
```

- `AGENTS.md` — instruction block telling the agent when to call
  `validate_command`/`validate_argv`.
- `integrations/codex/plugin/` — local plugin bundle
  (`.codex-plugin/plugin.json` + `hooks/hooks.json`).

Codex requires you to review and trust non-managed hooks with `/hooks` in the
Codex CLI. CmdProof never bypasses that step.

## Expected behavior

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"docker compose up --invalid-flag"}}' | cmdproof hook codex
# {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"CmdProof: INVALID ..."}}
# exit 0

echo '{"tool_name":"Bash","tool_input":{"command":"docker compose up -d"}}' | cmdproof hook codex
# (no output) exit 0
```

Blocked commands receive `permissionDecision: "deny"` and a reason; valid
commands produce no output so Codex's normal approval flow continues. Malformed
stdin fails open (no output, exit 0). The hook never returns `"allow"` and never
rewrites the command. Only `Bash` tool calls are validated.

## Error behavior

- `--policy block-invalid` (default) blocks definitive errors only.
- `--policy block-unverified` also blocks `UNVERIFIED`/`UNSUPPORTED`.
- MCP tool errors never approve a command; the agent falls back to normal
  permission flow.

## Compatibility and verification status

- Hook contract covered by automated tests (`tests/hooks/`) against the
  documented Codex `PreToolUse` schema; MCP server verified with the official
  MCP client.
- **Not exercised inside a live Codex binary in this environment.** Codex hook
  and trust behavior may change; re-verify after upgrades.
- Reference: <https://developers.openai.com/codex/hooks>.

## Execution preflight (`plan_command`)

Use `plan_command` (or `cmdproof preflight "<command>" --harness codex`)
before running commands that may keep running. Codex `exec_command` runs in a
PTY and returns output or a `session_id`; continue with `write_stdin`. A
returned `session_id` is not proof that cleanup will be complete: public issue
reports describe Windows descendants surviving timeout/termination (#15868,
#32742, #34264), so verify processes after stopping. For `PERSISTENT` or
`TTY_REQUIRED` profiles avoid blocking foreground calls; guidance is advisory
only. Sources:
<https://github.com/openai/codex/blob/main/codex-rs/core/src/tools/handlers/shell_spec.rs>
and
<https://github.com/openai/codex/blob/main/codex-rs/core/src/unified_exec/process_manager.rs>.

## Uninstall

Restore the backup written by `cmdproof init`, or remove the `cmdproof` hook from
`.codex/hooks.json`, the `[mcp_servers.cmdproof]` block from `config.toml`, the
CmdProof block from `AGENTS.md`, and any copied `.codex-plugin` bundle. Untrust
the hook via `/hooks` if Codex still lists it.
