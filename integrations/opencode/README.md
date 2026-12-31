# OpenCode integration (MCP + AGENTS.md)

OpenCode supports local MCP servers over stdio
(<https://opencode.ai/docs/mcp-servers/>). CmdProof integrates as a local MCP
server and an `AGENTS.md` validation instruction.

| Layer | File | Kind |
|---|---|---|
| MCP server | `opencode.json` → `mcp.servers.cmdproof` | MCP compatibility |
| Agent context | `AGENTS.md` (project or `~/.config/opencode/AGENTS.md`) | Instruction-only |

## Install

Requires `cmdproof` on `PATH` with the `mcp` extra:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

One command (OpenCode writes the server entry to the project config):

```bash
opencode mcp add cmdproof -- cmdproof mcp serve --transport stdio
```

Or merge [`opencode.json`](opencode.json) into your project `opencode.json` /
`opencode.jsonc`. Note OpenCode V2 nests servers under `mcp.servers`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "cmdproof": {
        "type": "local",
        "command": ["cmdproof", "mcp", "serve", "--transport", "stdio"]
      }
    }
  }
}
```

Append [`AGENTS.md`](AGENTS.md) to your project `AGENTS.md` (or copy it to
`~/.config/opencode/AGENTS.md` for all projects).

## Verify

```bash
opencode mcp list
```

The `cmdproof` server should be listed. Once connected, ask OpenCode to validate
a command, for example: `Validate "pytest --verbsoe" with cmdproof.`

Expected result: `validate_command` returns `status: INVALID` with
`UNKNOWN_OPTION` and suggestion `--verbose`.

## Error behavior

- `INVALID`: the command should be corrected before execution.
- `UNVERIFIED`: the executable or construct is outside the verified
  specifications; ask the agent to check the tool's own help.
- `UNSUPPORTED`: compound shell syntax; validate each simple command separately.
- MCP server failures never cause CmdProof to approve a command; the agent
  should fall back to the host's normal permission flow.

## Compatibility and verification status

- Config schema (`mcp.servers.<name>.type = "local"`, `command` array) was
  checked against <https://opencode.ai/docs/mcp-servers/> on 2026-12-31.
- The MCP server itself is verified with the official MCP Python client
  (`tests/integration/test_mcp_server.py`).
- This integration is **not live-tested inside an OpenCode binary in this
  environment**; it is an MCP configuration example. Agent-invoked validation
  depends on the model following `AGENTS.md`/tool instructions; no
  pre-execution hook is claimed.

## Uninstall

- `opencode mcp` settings: remove the `cmdproof` entry from `mcp.servers` in your
  OpenCode config (or the project config file written by `opencode mcp add`).
- Remove the CmdProof block from `AGENTS.md`.
