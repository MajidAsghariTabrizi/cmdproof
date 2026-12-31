# Gemini CLI integration

**Kind:** MCP compatibility + `GEMINI.md` instructions (configuration example).
Agent-invoked validation; no pre-execution hook is claimed. Not an official
Google integration.

## Install

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof init --harness gemini-cli --scope project --dry-run
cmdproof init --harness gemini-cli --scope project
```

Or merge [`integrations/gemini-cli/settings.json`](../../integrations/gemini-cli/settings.json)
into `.gemini/settings.json` and
[`integrations/gemini-cli/GEMINI.md`](../../integrations/gemini-cli/GEMINI.md) into
your context file:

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

Run `/mcp` inside Gemini CLI; `cmdproof` should be listed with the five tools.
Ask: "Validate `pytest --verbsoe` with CmdProof and fix it." Expected:
`INVALID`, suggestion `--verbose`.

## Error behavior

`INVALID` should be fixed before execution; `UNVERIFIED`/`UNSUPPORTED` are not
confirmed; MCP failures never approve a command.

## Compatibility and verification status

- MCP server verified with the official MCP Python client; config matches the
  `mcpServers` format documented at <https://geminicli.com/docs/tools/mcp-server/>.
- **Not verified end-to-end inside the Gemini CLI binary in this environment.**

## Uninstall

Remove the `cmdproof` entry from `.gemini/settings.json` and the CmdProof block
from `GEMINI.md`.
