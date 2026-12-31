# VS Code / GitHub Copilot Agent Mode integration (MCP-based)

VS Code workspace MCP configuration lives in `.vscode/mcp.json` using the
`servers` object with an explicit `type` ("stdio" / "http").
Integration is **MCP-based** (agent-invoked tools); no pre-execution hook is
claimed.

| Layer | Files | Kind |
|---|---|---|
| MCP server | `mcp.json` → `.vscode/mcp.json` | MCP |
| Agent instructions | `copilot-instructions.md` → `.github/copilot-instructions.md` | Instruction-only |

## Install

```bash
cmdproof init --harness vscode --scope project
```

Manual: copy `mcp.json` to `.vscode/mcp.json`, copy `copilot-instructions.md`
to `.github/copilot-instructions.md` (or merge into existing instructions).
Open the MCP servers view in VS Code (`Chat: Open Customizations` → MCP Servers
or the `mcp.json` file) and start the `cmdproof` server.

Requirement: `cmdproof` on `PATH` with the `mcp` extra.

## Example invocation

Ask Copilot Agent: "Use cmdproof to validate `kubectl get pods --namespce prod`
and fix it." The agent calls `validate_command`, gets `INVALID` with suggestion
`--namespace`, validates the corrected command, then proceeds through VS Code's
normal terminal approval.

## Verified here

- MCP stdio server verified with the official MCP client
  (`tests/integration/test_mcp_server.py`); `servers`/`type: stdio` format
  follows the current VS Code MCP documentation.
- Not verified end-to-end inside the VS Code UI by the maintainer.

## Limitations

- No pre-execution enforcement.
- stdio only; no remote HTTP MCP endpoint in v0.1.
