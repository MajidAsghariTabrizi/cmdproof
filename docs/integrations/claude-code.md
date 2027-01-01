# Claude Code integration

**Kinds:** native `PreToolUse` hook + MCP compatibility + reusable skill.
Not an official partnership; no endorsement by Anthropic is implied.

## Install

```bash
uv tool install "cmdproof[mcp]"
cmdproof init --harness claude-code --dry-run   # preview the diff
cmdproof init --harness claude-code             # shows diff, backs up, asks for confirmation
```

Or merge `integrations/claude-code/settings.json` into `.claude/settings.json`
(project) or `~/.claude/settings.json` (user):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "cmdproof hook claude-code", "timeout": 15 }
        ]
      }
    ]
  }
}
```

Optional MCP server (`.mcp.json`, from `integrations/claude-code/.mcp.json`):

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"]
    }
  }
}
```

Optional skill: copy `skills/cmdproof/SKILL.md` into `.claude/skills/cmdproof/`
(see `skills/cmdproof/`).

## What happens

1. Before a `Bash` tool call, Claude Code sends the `PreToolUse` JSON on stdin to
   `cmdproof hook claude-code`.
2. CmdProof validates `tool_input.command` with the same engine as the CLI.
3. Blocked command → prints `hookSpecificOutput.permissionDecision: "deny"` with
   a reason such as `CmdProof: INVALID command: unknown option '--verbsoe' for
   'pytest'. Suggested correction: --verbose` and exits 0.
4. Valid command → prints **nothing**; Claude Code's normal permission flow
   continues.
5. Malformed input or internal error → no output, exit 0 (fail-open).

The hook never returns `"allow"`, never rewrites the command and never bypasses
permissions. Only `Bash` tool calls are validated.

## Expected output (hook CLI smoke test)

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"pytest --verbsoe"}}' | cmdproof hook claude-code
# {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"CmdProof: ... --verbsoe ... --verbose ..."}}
# exit 0

echo '{"tool_name":"Bash","tool_input":{"command":"pytest --verbose"}}' | cmdproof hook claude-code
# (no output) exit 0
```

Policy flags: `--policy block-invalid` (default) blocks definitive errors;
`--policy block-unverified` also blocks `UNVERIFIED`/`UNSUPPORTED`;
`--target-version` enables version-range checks.

## Error behavior

- Hook malformed input / crash: fail-open (no output, exit 0); it never approves.
- `UNVERIFIED`/`UNSUPPORTED` are not blocked by default; with
  `block-unverified` they are denied with a reason.
- The skill and MCP tools are agent-invoked; they are not a security boundary.

## Compatibility and verification status

- Hook handler contract tested against the documented Claude Code `PreToolUse`
  schema (`tests/hooks/`): deny output shape, silence on valid, fail-open on
  malformed input.
- **Not exercised inside a live Claude Code binary in this environment.**
  Claude Code hook schemas can change; re-verify after upgrading Claude Code.
- MCP server verified with the official MCP Python client.
- Docs reviewed: <https://code.claude.com/docs/en/hooks>.

## Execution preflight (`plan_command`)

Use `plan_command` (or `cmdproof preflight "<command>" --harness claude-code`)
before starting commands that may outlive a normal tool call. Foreground Bash
calls default to a two-minute timeout with a ten-minute ceiling
(`BASH_DEFAULT_TIMEOUT_MS` / `BASH_MAX_TIMEOUT_MS`); `run_in_background: true`
returns a task id for background work (30-minute default limit, capped at two
hours unless raised), stopped with `TaskStop`; `bashOutputMaxChars` bounds
inline output (4,000–128,000 characters). For `PERSISTENT` profiles prefer
`run_in_background` and verify the process tree after stopping — public issue
reports (#85200, #101012) describe orphaned descendants on some platforms.
Guidance is advisory only. Sources:
<https://code.claude.com/docs/en/tools-reference> and
<https://code.claude.com/docs/en/agent-sdk/python>.

## Uninstall

- `cmdproof init` wrote a backup next to the modified file; restore it, or remove
  the `cmdproof` entry from `hooks.PreToolUse` in `.claude/settings.json`.
- Remove the `cmdproof` entry from `.mcp.json` and delete
  `.claude/skills/cmdproof/` if installed.
