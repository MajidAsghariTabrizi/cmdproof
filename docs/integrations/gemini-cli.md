# Gemini CLI integration

**Kind:** MCP compatibility + `GEMINI.md` instructions (configuration example).
Agent-invoked validation; no pre-execution hook is claimed. Not an official
Google integration.

## Install

Option A — install the repository as a Gemini CLI extension. The extension
manifest at the repository root (`gemini-extension.json`) starts the MCP server
with `uvx` from the pinned `v0.2.0` tag, and loads the validation instructions
from `GEMINI.md`. It requires [`uv`](https://docs.astral.sh/uv/) on `PATH`.

```bash
gemini extensions install https://github.com/MajidAsghariTabrizi/cmdproof
```

Option B — install CmdProof yourself and wire the project config:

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
- The extension manifest follows the documented extension format
  (`name`, `version`, `description`, `mcpServers`, `contextFileName`). The
  manifest's `uvx --from git+…@v0.2.0 cmdproof mcp serve --transport stdio`
  command was exercised locally (MCP initialize, five tools, `validate_command`
  on `pytest --verbsoe` → `INVALID`).
- **Not verified end-to-end inside the Gemini CLI binary in this environment**
  (the CLI is not installed here); the extension is a configuration example
  until a live install is recorded.

## Uninstall

Remove the `cmdproof` entry from `.gemini/settings.json` and the CmdProof block
from `GEMINI.md`.
