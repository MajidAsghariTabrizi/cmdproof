# Cline integration (MCP + custom instructions)

Cline supports local STDIO MCP servers configured under `mcpServers`
(<https://docs.cline.bot/mcp/configuring-mcp-servers>). CmdProof integrates as
an agent-invoked MCP tool plus an optional `.clinerules` instruction.

| Layer | File | Kind |
|---|---|---|
| MCP server | `cline_mcp_settings.example.json` / Cline UI → Configure MCP Servers | MCP compatibility |
| Agent context | `.clinerules` | Instruction-only |

## Install

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

In Cline: open the MCP Servers panel → Configure → Configure MCP Servers, and add
the `cmdproof` entry:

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

Copy `.clinerules` to your project root (or paste it into Cline custom
instructions). `autoApprove` is intentionally empty: tool calls run through
Cline's normal approval flow.

## Verify

After saving the config the `cmdproof` server should show five tools:
`validate_command`, `validate_argv`, `scan_script`, `list_supported_commands`,
`get_validation_explanation`. Ask Cline: "Validate `pytest --verbsoe` with
cmdproof" — expected `INVALID` with suggestion `--verbose`.

## Error behavior

`INVALID` commands should be corrected before execution; `UNVERIFIED` and
`UNSUPPORTED` mean CmdProof could not confirm the command (check help or ask).
MCP failures do not approve anything.

## Compatibility and verification status

- Config shape verified against Cline's MCP documentation on 2026-12-31
  (`mcpServers` with local stdio `command` + `args`).
- MCP server verified with the official MCP Python client in this repository.
- **Not live-tested inside the Cline extension in this environment**; MCP is
  agent-invoked (no pre-execution hook claimed).

## Uninstall

Remove the `cmdproof` entry from Cline's MCP settings and delete `.clinerules`.
