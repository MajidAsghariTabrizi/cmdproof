# Gemini CLI integration (MCP-based)

Gemini CLI reads MCP servers from `settings.json` under `mcpServers`
(<https://geminicli.com/docs/tools/mcp-server/>). Integration is **MCP-based**
(agent-invoked tools); there is no documented pre-execution hook used here.

| Layer | Files | Kind |
|---|---|---|
| MCP server | `settings.json` (`.gemini/settings.json`) | MCP |
| Agent context | `GEMINI.md` (or append to project `GEMINI.md`) | Instruction-only |

## Install

```bash
cmdproof init --harness gemini-cli --scope project
# merges .gemini/settings.json, prints diff, backs up existing file
```

Manual: copy `settings.json` to `.gemini/settings.json` (merge `mcpServers`)
and append `GEMINI.md` to your project context file. For user-wide setup use
`~/.gemini/settings.json` via `--scope user` (explicit confirmation required).

Requirement: `cmdproof` on `PATH` with the `mcp` extra.

## Verify tool discovery

Start Gemini CLI and run `/mcp` — the `cmdproof` server should be listed with
the tools `validate_command`, `validate_argv`, `scan_script`,
`list_supported_commands`, `get_validation_explanation`.

Example prompt: "Validate `docker compose up --invalid-flag` with CmdProof and
fix it."

## Verified here

- MCP stdio server verified with the official MCP client
  (`tests/integration/test_mcp_server.py`); the `mcpServers` entry matches the
  Gemini CLI settings format.
- Not verified end-to-end inside the Gemini CLI binary by the maintainer.

## Limitations

- No pre-execution enforcement; the model must choose to call the tool.
- stdio only.
