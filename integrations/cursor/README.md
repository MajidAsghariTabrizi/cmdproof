# Cursor integration (MCP-based)

Cursor integration is **MCP-based + project rules**. Cursor does not document a
pre-execution hook contract equivalent to Claude Code/Codex, so CmdProof does
**not** claim guaranteed pre-execution interception in Cursor — the agent must
call the tool, guided by the rule file.

| Layer | Files | Kind |
|---|---|---|
| MCP server | `mcp.json` → `.cursor/mcp.json` | MCP (agent-invoked) |
| Project rule | `rules/cmdproof.mdc` → `.cursor/rules/cmdproof.mdc` | Instruction-only |

## Install

```bash
cmdproof init --harness cursor --scope project
# writes/merges .cursor/mcp.json (backs up existing file, shows diff, confirms)
```

Manual: copy `mcp.json` to `.cursor/mcp.json` and `rules/cmdproof.mdc` to
`.cursor/rules/cmdproof.mdc`. In Cursor settings, confirm the `cmdproof` MCP
server is enabled and its tools are visible in the MCP tools list.

Requirement: `cmdproof` on `PATH` with the `mcp` extra.

## Example workflow

1. Agent proposes `pytest --verbsoe`.
2. Rule instructs agent to call `validate_command({"command":"pytest --verbsoe"})`.
3. Tool returns `INVALID` with `UNKNOWN_OPTION`, token `--verbsoe`, suggestion
   `--verbose`.
4. Agent validates `pytest --verbose tests/` → `VALID`, then proceeds through
   Cursor's normal approval flow.

## Verified here

- MCP server discovery/invocation/structured output verified over stdio
  (`tests/integration/test_mcp_server.py`); the config file uses Cursor's
  documented `mcpServers` shape.
- Not verified end-to-end inside the Cursor application by the maintainer.

## Limitations

- No enforced pre-execution hook: instruction/tool-use compliance depends on the
  model and Cursor's tool-calling.
- stdio only (no remote URL server in v0.1).
