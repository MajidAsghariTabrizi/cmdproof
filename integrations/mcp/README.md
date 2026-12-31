# Generic MCP configuration

CmdProof's MCP server uses the official MCP Python SDK (`mcp>=2.4,<3`) and the
local **stdio** transport only (no network listener in v0.1).

```bash
cmdproof mcp serve --transport stdio [--workspace-root /path/to/repo]
```

Requires the `mcp` extra:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

Server key: `cmdproof` (any key works; `cmdproof` is the convention used by the
bundled configs).

## `mcpServers` hosts (Claude Code, Cursor, Gemini CLI, Cline, Roo Code, ...)

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": [
        "mcp",
        "serve",
        "--transport",
        "stdio"
      ]
    }
  }
}
```

## VS Code (`servers` format)

```json
{
  "servers": {
    "cmdproof": {
      "type": "stdio",
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"]
    }
  }
}
```

## Run from a source checkout without installing

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "python",
      "args": ["-m", "cmdproof.mcp.server", "--workspace-root", "/path/to/repo"],
      "env": { "PYTHONPATH": "/path/to/cmdproof/src" }
    }
  }
}
```

## Tools

| Tool | Purpose |
|---|---|
| `validate_command` | Validate a simple POSIX command string |
| `validate_argv` | Validate a structured argv array |
| `scan_script` | Statically scan one file inside the workspace root |
| `list_supported_commands` | Registry with versions and provenance |
| `get_validation_explanation` | Explain finding codes and evidence |

`VALID` is not execution approval; no tool executes the validated command. See
[`docs/MCP.md`](../../docs/MCP.md).
