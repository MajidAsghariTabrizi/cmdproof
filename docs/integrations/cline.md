# Cline integration

**Kinds:** MCP compatibility + `.clinerules` instructions (configuration
example). Agent-invoked validation; no pre-execution hook is claimed. Not an
official partnership.

## Install

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

In Cline: open the MCP Servers panel → **Configure** → **Configure MCP
Servers**, and add:

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"],
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

The same content is in
[`integrations/cline/cline_mcp_settings.example.json`](../../integrations/cline/cline_mcp_settings.example.json).
`autoApprove` is intentionally empty so tool calls use Cline's normal approval
flow.

Copy [`integrations/cline/.clinerules`](../../integrations/cline/.clinerules) to
your project root (or paste it into Cline custom instructions).

## Verify

After saving, the `cmdproof` server should list five tools:
`validate_command`, `validate_argv`, `scan_script`, `list_supported_commands`,
`get_validation_explanation`. Ask Cline: "Validate `pytest --verbsoe` with
cmdproof." Expected: `INVALID`, `UNKNOWN_OPTION`, suggestion `--verbose`.

## Error behavior

`INVALID` → correct before executing. `UNVERIFIED`/`UNSUPPORTED` → not
confirmed; inspect the tool's help or ask. MCP errors never approve a command.

## Compatibility and verification status

- Configuration shape (`mcpServers` with local stdio `command` + `args`) checked
  against <https://docs.cline.bot/mcp/configuring-mcp-servers> on 2026-12-31.
- MCP server verified with the official MCP Python client in this repository.
- **Not live-tested inside the Cline extension in this environment**; Cline may
  add/rename fields in its settings JSON. Treat this as a configuration example.

## Uninstall

Remove the `cmdproof` entry from Cline's MCP settings and delete `.clinerules`.
