# Cursor integration

**Kind:** MCP compatibility + rule file (configuration example). Agent-invoked
validation only; no pre-execution hook is claimed. Not an official Cursor
integration.

## Install

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof init --harness cursor --scope project --dry-run
cmdproof init --harness cursor --scope project
```

Or copy [`integrations/cursor/mcp.json`](../../integrations/cursor/mcp.json) to
`.cursor/mcp.json` and
[`integrations/cursor/rules/cmdproof.mdc`](../../integrations/cursor/rules/cmdproof.mdc)
to `.cursor/rules/cmdproof.mdc`:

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

## Verify

Open Cursor → Settings → MCP and confirm the `cmdproof` server is connected with
five tools. Ask the agent: "Validate `kubectl get pods --namespce prod` with
cmdproof." Expected: `INVALID`, `UNKNOWN_OPTION`, suggestion `--namespace`.

## Error behavior

`INVALID` should be corrected before execution; `UNVERIFIED`/`UNSUPPORTED` mean
not confirmed. MCP errors never approve execution.

## Compatibility and verification status

- MCP stdio server verified with the official MCP Python client.
- Config shape follows Cursor's `mcpServers` MCP configuration. **Not
  live-tested inside the Cursor application in this environment**; Cursor's
  config keys may change.

## Uninstall

Remove the `cmdproof` entry from `.cursor/mcp.json` (or `~/.cursor/mcp.json`) and
delete the rule file.
