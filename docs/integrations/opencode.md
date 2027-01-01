# OpenCode integration

**Kinds:** MCP compatibility + `AGENTS.md` instructions (configuration example).
Agent-invoked validation; no pre-execution hook is claimed. Not an official
partnership with the OpenCode project.

## Install

```bash
uv tool install "cmdproof[mcp]"
```

Add the MCP server with one command:

```bash
opencode mcp add cmdproof -- cmdproof mcp serve --transport stdio
```

Or merge `integrations/opencode/opencode.json` into your project `opencode.json`
/ `opencode.jsonc`. OpenCode V2 nests servers under `mcp.servers`:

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

Add `integrations/opencode/AGENTS.md` to your project `AGENTS.md` (or
`~/.config/opencode/AGENTS.md` for all projects). It tells the agent to validate
commands with `validate_argv`/`validate_command`, fix `INVALID` results using the
suggestion, and treat `VALID` as specification match — never as execution
approval.

## Verify

```bash
opencode mcp list
```

The `cmdproof` server appears in the list. In an OpenCode session, ask:
`Validate "pytest --verbsoe" with cmdproof.` Expected tool result:
`status: "INVALID"`, finding `UNKNOWN_OPTION`, suggestion `--verbose`.

CLI equivalent (no OpenCode needed):

```bash
cmdproof check "pytest --verbsoe"   # exit 1, INVALID, suggests --verbose
cmdproof check "pytest --verbose"   # exit 0, VALID
```

## Error behavior

- `INVALID` → correct the command and validate again before executing.
- `UNVERIFIED` / `UNSUPPORTED` → not confirmed; inspect the tool's help or ask.
- MCP failure → the agent falls back to the host's normal permission flow;
  CmdProof never approves execution.

## Compatibility and verification status

- Config schema verified against <https://opencode.ai/docs/mcp-servers/> on
  2026-12-31 (`mcp.servers.<name>` local server: `type`, `command` array;
  `cwd`, `environment`, `disabled` optional).
- MCP server verified with the official MCP Python client
  (`tests/integration/test_mcp_server.py`).
- **Not live-tested inside an OpenCode binary in this environment**; this is a
  configuration example, not a pre-execution hook. Validation depends on the
  agent calling the validated tools or following `AGENTS.md`.

## Execution preflight (`plan_command`)

Before starting a long-running command, call the read-only MCP tool
`plan_command` (or run `cmdproof preflight "<command>" --harness opencode`).
OpenCode's `shell` tool runs in the foreground by default with a two-minute
timeout; `background: true` returns immediately, has no timeout unless one is
supplied, and large output is shortened with the full output retained in a
managed file. For a `PERSISTENT` profile, start with `background: true` instead
of a foreground call; for `TTY_REQUIRED`/`INTERACTIVE`, ask the user to run it
in a terminal. Guidance is advisory only — CmdProof cannot enforce background
execution, cancellation or process-tree cleanup. See the
[agent execution preflight page](https://majidasgharitabrizi.github.io/cmdproof/agent-execution/).
Source: <https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/tools.mdx>.

## Uninstall

Remove the `cmdproof` entry under `mcp.servers` in your OpenCode config (or
delete the entry created by `opencode mcp add`). Remove the CmdProof block from
`AGENTS.md`.
