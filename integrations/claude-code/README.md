# Claude Code integration

Three layers, in order of strength:

| Layer | What it gives you | Enforcement |
|---|---|---|
| `PreToolUse` hook (`settings.json`) | Blocks Bash commands that CmdProof marks `INVALID` (or `UNVERIFIED`/`UNSUPPORTED` with `--policy block-unverified`) before Claude Code runs them | Pre-execution — **this is the native integration** |
| MCP server (`.mcp.json`) | `validate_command`, `validate_argv`, `scan_script`, `list_supported_commands`, `get_validation_explanation` tools for the agent | Agent-invoked (tool use) |
| Skill (`skills/cmdproof/SKILL.md`) + `CLAUDE.md` snippet | Teaches Claude when and how to validate and how to read results | Instruction-only |

Hook JSON contract follows <https://code.claude.com/docs/en/hooks> (PreToolUse
hook input on stdin: `tool_name`, `tool_input.command`; output
`hookSpecificOutput.permissionDecision: "deny"` + `permissionDecisionReason`;
exit 0 with no output means "no decision").

## Install

Requirements: `cmdproof` on `PATH` (`uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"`).

### Automatic (recommended)

```bash
cmdproof init --harness claude-code
```

Shows a unified diff, preserves existing keys in `.claude/settings.json`,
backs up existing files and asks before writing (use `--dry-run` to preview or
`--yes` to skip the prompt).

### Manual

- Project scope: copy `settings.json` from this folder to `.claude/settings.json`
  (merge the `hooks.PreToolUse` entry if the file already exists).
- MCP tools: copy `.mcp.json` to the project root (or run
  `claude mcp add cmdproof -- cmdproof mcp serve --transport stdio`).
- Skill: copy `skills/cmdproof/` into `.claude/skills/cmdproof/`
  (or `~/.claude/skills/cmdproof/` for all projects).
- Instructions: append the block below to `CLAUDE.md`.

```markdown
## Command validation

Before running a newly generated or modified CLI command, validate it with
CmdProof: call the `validate_command` MCP tool, or run
`cmdproof check "<command>"`. If the result is INVALID, fix the command using
the finding and validate again. UNVERIFIED/UNSUPPORTED means the command was
not validated - do not claim it was. VALID is not execution approval; keep
using the normal permission flow.
```

## What the hook does

1. Claude Code runs `cmdproof hook claude-code` for `Bash` tool calls with the
   hook JSON on stdin.
2. CmdProof validates `tool_input.command`.
3. Blocked: prints

   ```json
   {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"CmdProof: INVALID command (1 error(s)). UNKNOWN_OPTION: unknown option '--verbsoe' for 'pytest'. Suggested correction: --verbose. The command was NOT executed. Fix it and validate again."}}
   ```

   and exits 0. Claude sees the reason, can correct the command and retry.
4. `VALID`: prints nothing and exits 0 → Claude Code's normal permission flow
   continues. CmdProof never returns `"allow"` or `updatedInput`.
5. `UNVERIFIED`/`UNSUPPORTED`: allowed through under default `block-invalid`;
   blocked if the hook command uses `--policy block-unverified`.
6. Malformed stdin / missing command / internal error: no output, exit 0
   (fail-open) with a message on stderr.

Policy and version options:

```json
{ "type": "command", "command": "cmdproof hook claude-code --policy block-invalid --target-version 9.0.2", "timeout": 15 }
```

or environment variables `CMDPROOF_HOOK_POLICY`, `CMDPROOF_TARGET_VERSION`.
`--policy warn` and `--policy off` never block.

## Verify manually

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"pytest --verbsoe"}}' | cmdproof hook claude-code
echo '{"tool_name":"Bash","tool_input":{"command":"pytest -q"}}' | cmdproof hook claude-code   # no output
```

The automated equivalents live in `tests/hooks/test_hooks.py` and
`tests/integration/test_cli.py` (`test_hook_cli_blocks_invalid_command`,
`test_hook_cli_valid_command_no_output`).

## Limitations

- Hooks only run for tool calls the host actually routes to hooks; they are a
  guardrail, not a sandbox. CmdProof does not replace Claude Code permissions.
- The hook validates shell **strings** (Bash tool), so complex constructs
  (pipelines, `&&`, substitutions) return `UNSUPPORTED` and are not blocked by
  default. MCP `validate_argv` is more precise when the agent tokenises itself.
- PowerShell tool calls are not handled by the `Bash`-matched hook in v0.1.
- No hook or MCP tool ever triggers `specs refresh` help probing.
