# MCP examples

- `claude-code.mcp.json` — project MCP configuration (`mcpServers` format) for
  Claude Code, Cursor and Gemini CLI style hosts.
- VS Code uses the `servers`/`type` format: see `integrations/vscode/mcp.json`.
- Codex uses `[mcp_servers.cmdproof]` in `config.toml`: see
  `integrations/codex/config.toml.example`.

Try it with the official MCP client:

```bash
python - <<'PY'
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command="cmdproof", args=["mcp", "serve", "--transport", "stdio"])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print([t.name for t in (await s.list_tools()).tools])
            res = await s.call_tool("validate_command", {"command": "pytest --verbsoe"})
            print(res.structured_content["status"])

asyncio.run(main())
PY
```
