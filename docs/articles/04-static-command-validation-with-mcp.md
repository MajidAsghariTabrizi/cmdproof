# Static command validation over MCP: checking CLI flags before an agent calls the shell

An MCP server is only useful if the host actually calls it. CmdProof's MCP
surface gives an agent a way to ask "is this command valid for this CLI
version?" before it reaches for a shell — and the host or agent decides what to
do with the answer. CmdProof never runs the command it validates and never
approves execution. This article covers the server, client configuration, a real
MCP session, the safety model and the registry status.

## Install and run

CmdProof requires Python 3.11+. It is **not yet published on PyPI**; install
from GitHub or a downloaded release wheel:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or: pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof mcp serve --transport stdio
```

Since v0.2.0 the MCP Python SDK (`mcp>=2.4,<3`) is a default dependency, so the
`[mcp]` extra is only a backwards-compatible alias. The server is built on the
official MCP Python SDK (`MCPServer`) and speaks **local stdio only**; there is
no remote HTTP transport.

`--workspace-root DIR` (or `CMDPROOF_WORKSPACE_ROOT`) sets the root that
`scan_script` may read (default: current directory); `CMDPROOF_CACHE_DIR` sets
the cache location for probe-generated specs. `--transport stdio` is the only
supported transport.

## Client configuration

Generic `mcpServers` hosts:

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

Codex uses TOML:

```toml
[mcp_servers.cmdproof]
command = "cmdproof"
args = ["mcp", "serve", "--transport", "stdio"]
startup_timeout_sec = 20
```

VS Code uses `"servers"` with `"type": "stdio"`; OpenCode uses `mcp.servers`
with `"type": "local"`. Ready-made files for Claude Code, Cursor, Gemini CLI,
Cline, OpenCode, VS Code and Codex live under `integrations/`.

## What the server exposes

Five tools:

| Tool | Input | Returns |
|---|---|---|
| `validate_command` | `{"command": "...", "shell": "posix"}` | Status + structured findings |
| `validate_argv` | `{"argv": ["docker", "compose", "up", "--invalid-flag"]}` | Same schema, no shell parsing |
| `scan_script` | `{"path": "scripts/deploy.sh", "workspace_root": "."}` | Per-command results for one file in the workspace root |
| `list_supported_commands` | `{}` | Names, tested versions, ranges, subcommands, provenance |
| `get_validation_explanation` | `{"code": "UNKNOWN_OPTION"}` and/or a command/argv | Finding-code docs and related findings |

`validate_command` and `validate_argv` check flags, subcommands, option values,
positional shape and version range against the built-in specs: git 2.49.0,
docker 29.10.2 (including compose), kubectl 1.38.0, gh 2.96.0, npm 11.21.3, pnpm
12.19.0, pytest 9.0.2, uv 0.14.0 and python 3.14.3, each with a verified range
and provenance from captured `--help` snapshots or curated official docs.

## A real MCP session

I connected a local MCP client to `cmdproof mcp serve --transport stdio` (CmdProof
0.2.0, mcp 2.4.1, Python 3.14.3) and listed the tools:

```text
['validate_command', 'validate_argv', 'scan_script', 'list_supported_commands', 'get_validation_explanation']
```

Then I called `validate_command` with
`{"command": "docker compose up --invalid-flag", "shell": "posix"}`. The call
returned `is_error: false`; here is a trimmed excerpt of the structured result:

```json
{
  "schema_version": "1",
  "tool_version": "0.2.0",
  "status": "INVALID",
  "summary": "INVALID: 1 error(s) found in 'docker compose up'.",
  "original_command": "docker compose up --invalid-flag",
  "validation_mode": "static",
  "executable": "docker",
  "subcommand": ["compose", "up"],
  "spec": {
    "name": "docker",
    "version_tested": "29.10.2",
    "version_range": ">=24.0,<30",
    "source": "builtin",
    "spec_path": "specs/docker/spec.json"
  },
  "findings": [
    {
      "code": "UNKNOWN_OPTION",
      "severity": "error",
      "message": "unknown option '--invalid-flag' for 'docker compose up'",
      "token": "--invalid-flag",
      "confidence": "high",
      "definitive": true,
      "evidence": {
        "source": "builtin-spec",
        "reference": "specs/docker/spec.json"
      }
    }
  ]
}
```

The output is deterministic: no timestamps or durations in the schema, so the
same input yields byte-identical structured content. A `pytest --verbsoe` call
returns `UNKNOWN_OPTION` with `suggestion: "--verbose"`.

## The safety model

- **No execution during validation.** No subprocess, shell, eval or network
  call. A source-level test forbids `shell=True`, `os.system` and `os.popen` in
  package source, and sentinel fake-executable tests fail if the validated
  binary is ever spawned.
- **The help probe is separate and explicit.** The only path that runs a CLI is
  `cmdproof specs refresh <tool> --allow-help-probe` (allowlisted), never
  triggered by hooks, MCP or CI.
- **`scan_script` is confined.** It reads one supported file (Markdown, shell,
  Makefile, workflow, GitLab CI, Dockerfile, Compose) inside the workspace root;
  path traversal, symlink escapes/files, sensitive names (`.env*`, keys,
  credentials), files over 1 MiB and unsupported formats are refused. Errors
  return an `error` field with `status: "UNVERIFIED"`.
- **Bounded inputs, clean protocol.** Caps: command 8,192 chars; argv 256 items
  of 4,096 chars; path 4,096 chars. Nothing is written to stdout outside the MCP
  protocol; no telemetry.
- **Not authorization.** The result carries `original_command_executed: false`.
  `VALID` means "matches the verified specification", not "safe" or "approved".
  Keep the host's permission flow, sandboxing and allow-lists.

## MCP is not pre-execution interception

- With an **MCP-only host** (Cursor, Gemini CLI, VS Code, Cline, OpenCode…), the
  agent must invoke `validate_command` or `validate_argv` before running a shell
  command. CmdProof's instruction files ask it to, but nothing forces the call;
  no pre-execution interception is claimed.
- For **Claude Code and Codex**, CmdProof also ships native `PreToolUse` hook
  handlers (`cmdproof hook claude-code`, `cmdproof hook codex`): they deny
  definitively INVALID commands with a reason, print nothing for valid ones,
  never return "allow", never rewrite the command, and fail open on malformed
  input. Codex requires trusting hooks via `/hooks`.
- The handlers implement the documented `PreToolUse` schemas and pass automated
  tests, but were not exercised inside a live Claude Code or Codex binary in
  this environment.

## Registry readiness: prepared, not published

A `server.json` for `io.github.MajidAsghariTabrizi/cmdproof` is in the
repository (Official MCP Registry schema `2025-12-11`, version `0.2.0`, package
`registryType: "pypi"`, identifier `cmdproof`, stdio transport, package
arguments `mcp` and `serve`). Registry rules require the package to already
exist on PyPI: the registry hosts metadata only, and PyPI ownership is verified
through the `mcp-name: io.github.MajidAsghariTabrizi/cmdproof` token at the top
of the README.

**PyPI publishing is pending owner account setup**, so CmdProof is **not yet
listed in the Official MCP Registry**. A prepared registry metadata file passed
`mcp-publisher validate --offline` with mcp-publisher 1.8.63; validation of the
final 0.2.0 `server.json` and the online publish step happen after PyPI. Until
then, install from GitHub as shown above.

## Honest limitations

- Nine built-in CLIs; unknown tools are `UNVERIFIED`. Pass-through regions
  (`python -c`, `docker run IMAGE CMD...`, `npm run ... --`), open policies and
  opaque nodes (`docker buildx`) stay `UNVERIFIED`.
- Simple POSIX commands only: pipelines, `&&`/`||`, redirections, substitutions
  and multi-line input return `UNSUPPORTED`. PowerShell is not handled.
- Help snapshots were captured on Windows; platform-specific flags elsewhere may
  differ.
- Local stdio transport only; no remote HTTP.
- The 247-case benchmark (247/247 on that curated corpus) and 205-mutation
  synthetic study (188 detected, 4 false `VALID` in pass-through regions) are not
  universal accuracy claims.

Docs and configs: `docs/MCP.md` and `integrations/` in
<https://github.com/MajidAsghariTabrizi/cmdproof>. Feedback on tool schemas,
result shape, limits and host compatibility is welcome in the issue tracker.

---

*Disclosure: I maintain CmdProof (MIT) and was not paid to write this article.
The MCP tool list and call result above were captured from a real local stdio
session with CmdProof 0.2.0, mcp 2.4.1, Python 3.14.3 on Windows 11; the JSON
excerpt is trimmed for length.*
