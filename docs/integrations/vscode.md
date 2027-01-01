# VS Code / GitHub Copilot integration

**Kind:** MCP compatibility + instruction file (configuration example).
Agent-invoked validation only; no pre-execution hook is claimed. Not an official
GitHub/Microsoft integration.

## Install

```bash
uv tool install "cmdproof[mcp]"
cmdproof init --harness vscode --scope project --dry-run
cmdproof init --harness vscode --scope project
```

Or copy [`integrations/vscode/mcp.json`](../../integrations/vscode/mcp.json) to
`.vscode/mcp.json`. VS Code uses `"servers"` plus `"type": "stdio"`:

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

Copy the validation instructions from
[`integrations/vscode/copilot-instructions.md`](../../integrations/vscode/copilot-instructions.md)
to `.github/copilot-instructions.md`.

## Verify

Open the MCP view in VS Code and confirm the `cmdproof` server lists six tools.
Ask Copilot Agent: "Validate `docker compose up --invalid-flag` with cmdproof."
Expected: `INVALID`, `UNKNOWN_OPTION`.

## Error behavior

`INVALID` → correct before executing; `UNVERIFIED`/`UNSUPPORTED` → not confirmed.
MCP failures never approve execution.

## Compatibility and verification status

- MCP server verified with the official MCP Python client.
- **Not live-tested inside VS Code in this environment**; MCP support in VS
  Code/Copilot evolves and may require enabling agent mode / MCP settings.

## Execution preflight (`plan_command`)

Use `plan_command` (or `cmdproof preflight "<command>" --harness vscode-copilot`)
before starting commands that may outlive a terminal call. The VS Code agent
terminal tool requires a `timeout` property, supports `awaitTerminal` to wait
for completion, "Continue in Background" for background work and
`killTerminal` to stop background terminals; background terminals are cleaned
up when their command finishes. Verify descendant cleanup where shells spawn
children. Guidance is advisory only. Sources:
<https://github.com/microsoft/vscode-docs/blob/main/docs/agents/run/tools.md>
and
<https://github.com/microsoft/vscode-docs/blob/main/release-notes/v1_109.md>.

## Uninstall

Delete the `cmdproof` entry from `.vscode/mcp.json` and remove the CmdProof
section from `.github/copilot-instructions.md`.
