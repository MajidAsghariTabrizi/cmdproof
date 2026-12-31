# OpenAI Codex integration

Based on the current official Codex hooks documentation
(<https://developers.openai.com/codex/hooks>) and Codex MCP configuration.

| Layer | What it gives you | Kind |
|---|---|---|
| `hooks.json` / `config.toml.example` (`PreToolUse`, matcher `Bash`) | Blocks `Bash` tool calls that CmdProof marks invalid before they run | **Native pre-execution hook** |
| `config.toml.example` `[mcp_servers.cmdproof]` | MCP tools `validate_command`, `validate_argv`, `scan_script`, `list_supported_commands`, `get_validation_explanation` | MCP (agent-invoked) |
| `AGENTS.md` + root `AGENTS.md` | Tells Codex when/how to validate and how to interpret results | Instruction-only |
| `plugin/` | Local Codex plugin bundle: `.codex-plugin/plugin.json` + `hooks/hooks.json` | Native hook bundle |

## Install

Requirement: `cmdproof` on `PATH`.

### Automatic

```bash
cmdproof init --harness codex
```

Merges the `PreToolUse` entry into `.codex/hooks.json` (or the existing file),
prints a unified diff, backs up existing files and confirms before writing.
For `~/.codex/hooks.json` use `--scope user` (requires explicit confirmation).

### Manual

- Project hooks: copy `hooks.json` to `.codex/hooks.json`. Codex also reads
  `.codex/hooks.json` from trusted project layers and `$CODEX_HOME/hooks.json`
  for user scope. After adding or changing hooks, open `/hooks` in Codex to
  review and trust them — Codex requires explicit trust for non-managed hooks.
- Or inline `[[hooks.PreToolUse]]` from `config.toml.example` into
  `~/.codex/config.toml` (do not declare hooks in both `hooks.json` and
  `config.toml` in the same layer; Codex warns about that).
- MCP: add the `[mcp_servers.cmdproof]` block from `config.toml.example`.
- Instructions: append `AGENTS.md` from this folder to your project `AGENTS.md`.
- Plugin bundle (optional): install `plugin/` as a local plugin; its
  `.codex-plugin/plugin.json` points Codex at `./hooks/hooks.json`.

## Hook contract (as documented for Codex)

- Input JSON on stdin includes `hook_event_name: "PreToolUse"`, `tool_name:
  "Bash"`, `tool_input.command`, `session_id`, `cwd`, `permission_mode`, ...
- Blocked output:

  ```json
  {
    "hookSpecificOutput": {
      "hookEventName": "PreToolUse",
      "permissionDecision": "deny",
      "permissionDecisionReason": "CmdProof: INVALID command ..."
    }
  }
  ```

  (Codex also accepts the older `{"decision":"block","reason":"..."}` shape;
  CmdProof emits the current `hookSpecificOutput` shape.)
- Allowed commands: no output, exit 0 → the tool call continues through
  Codex's sandbox/approval flow. CmdProof never returns `"allow"` or
  `updatedInput` and never bypasses Codex policies.
- Malformed input / missing command / internal error: no output, exit 0
  (fail-open) with a note on stderr. Codex documents that a `PreToolUse` error,
  timeout or malformed response lets the tool run, so CmdProof does not rely on
  crashing the hook.
- Policy: default `block-invalid`; `--policy block-unverified` also blocks
  UNVERIFIED/UNSUPPORTED; `warn`/`off` never block. `--target-version` enables
  version checks.

## Verify

```bash
echo '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"pytest --verbsoe"}}' | cmdproof hook codex
echo '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"pytest -q"}}' | cmdproof hook codex   # no output
```

Automated tests: `tests/hooks/test_hooks.py` (payload shape for codex) and
`tests/integration/test_cli.py::test_hook_cli_blocks_invalid_command[codex]`.

## Limitations

- Codex hooks are documented as "a useful guardrail, not a complete enforcement
  boundary". Tools or paths that bypass the hook path (some specialised tools,
  `write_stdin` polling of already-approved sessions) are not covered.
- Codex requires trusting non-managed hooks; CmdProof cannot bypass that.
- Only `Bash` tool input is validated in v0.1.
- The exact hook availability depends on the Codex version installed; this
  repository verified the handler against the documented schema, not against a
  live Codex binary (no live Codex harness was executed while building v0.1).
