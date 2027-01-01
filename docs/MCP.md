# MCP Server

CmdProof ships an MCP server built on the official MCP Python SDK
(`mcp>=2.4,<3`, server API `MCPServer`). It is the primary integration surface
for AI ecosystems. v0.1 supports the local **stdio** transport only.

```bash
cmdproof mcp serve --transport stdio [--workspace-root DIR]
```

Requires the `mcp` extra:

```bash
uv tool install "cmdproof[mcp]"
# or: pip install "cmdproof[mcp]"
```

Listed in the Official MCP Registry as
`io.github.MajidAsghariTabrizi/cmdproof` (version 0.3.0; transport `stdio`,
args `mcp serve`).

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `CMDPROOF_WORKSPACE_ROOT` | current directory | Root `scan_script` and `plan_command` context reads are confined to (`--workspace-root` overrides) |
| `CMDPROOF_CACHE_DIR` | platform cache dir | Cache location for probe-generated specs |

The server never executes the command it validates, never writes to stdout
outside the MCP protocol, and never auto-triggers help probing.

## Tools

### 1. `validate_command`

Input:

```json
{ "command": "docker compose up --invalid-flag", "shell": "posix" }
```

- `command` (required, string): a simple POSIX-style command line.
- `shell` (optional, default `"posix"`): only `posix` is supported; any other
  value returns `UNSUPPORTED`.

Output (structured content, also serialized as a JSON text block):

```json
{
  "schema_version": "1",
  "tool_version": "0.2.0",
  "status": "INVALID",
  "original_command": "docker compose up --invalid-flag",
  "executable": "docker",
  "subcommand": ["compose", "up"],
  "findings": [
    {
      "code": "UNKNOWN_OPTION",
      "severity": "error",
      "message": "unknown option '--invalid-flag' for 'docker compose up'",
      "token": "--invalid-flag",
      "confidence": "high",
      "definitive": true,
      "evidence": { "source": "builtin-spec", "reference": "specs/docker/spec.json", "...": "..." }
    }
  ],
  "original_command_executed": false
}
```

### 2. `validate_argv`

Input: `{ "argv": ["docker", "compose", "up", "--invalid-flag"] }`.

No shell parsing is involved. Prefer this whenever the command is already
tokenised. Same output schema as `validate_command`.

### 3. `scan_script`

Input: `{ "path": "scripts/deploy.sh", "workspace_root": "." }` (`workspace_root`
optional; must resolve inside the server's configured root).

Reads one supported file (Markdown, shell script, Makefile, GitHub Actions
workflow, GitLab CI, Dockerfile, Compose file) inside the workspace root and
returns per-command results with `file`, `line`, `status`, `findings` and
summary `counts`. Nothing is executed.

Protections: path traversal, symlink escapes (`workspace_root` cannot escape),
symlink files rejected, sensitive file names refused (`.env*`, `id_rsa*`,
keys, credential files), 1 MiB file-size limit, unsupported formats refused.
Errors return `{ "error": "...", "status": "UNVERIFIED", ... }`.

### 4. `list_supported_commands`

Input: `{}`. Returns the registry:

```json
{
  "schema_version": "1",
  "tool_version": "0.2.0",
  "commands": [
    {
      "name": "docker",
      "version_tested": "29.10.2",
      "version_range": ">=24.0,<30",
      "subcommands": ["build", "compose", "container", "..."],
      "nested_subcommands": { "compose": ["build", "down", "up", "..."] },
      "source": { "type": "local-help-snapshot", "references": ["..."], "snapshot": "specs/docker/help/_root.txt", "verified_at": "2026-12-31", "verified_version": "Docker version 29.10.2" },
      "confidence": "high",
      "kind": "builtin"
    }
  ]
}
```

### 5. `get_validation_explanation`

Explain a finding code and the evidence behind it without executing anything.

- `{"code": "UNKNOWN_OPTION"}` → static documentation of the code.
- `{"command": "pytest --verbsoe"}` → validates the command and returns
  explanations plus related findings and the validation status.
- `{"argv": ["pytest", "--verbsoe"]}` → same using argv.
- `{"code": "UNKNOWN_OPTION", "command": "pytest --verbsoe"}` → filtered.

### 6. `plan_command`

Static execution preflight for a proposed command before a harness runs it.
Read-only; it never executes the command or project scripts, never starts or
kills processes and never approves execution. It reuses the existing validation
engine (`command_validity` embeds the unchanged validation result) and does not
duplicate `validate_command`.

Input:

```json
{ "command": "docker compose up", "shell": "posix", "harness": "claude-code", "context": "." }
```

- `command` (required, string): a simple POSIX-style command line.
- `shell` (optional, default `"posix"`).
- `harness` (optional): `opencode`, `claude-code`, `codex`, `cline`,
  `vscode-copilot` (aliases `claude`, `copilot`, `vscode` accepted). Omit for
  the conservative `generic` profile. Guidance is advisory only
  (`enforcement: "guidance_only"`) and never enforcement.
- `context` (optional): directory **relative to the server's configured
  workspace root** (absolute paths, traversal and symlink escapes are refused).
  Only allowlisted files are read as data: `package.json`, `pyproject.toml`,
  `docker-compose.yml`/`docker-compose.yaml`/`compose.yml`/`compose.yaml`,
  `Makefile`/`makefile`/`GNUmakefile` (≤200 KB each). Nothing is imported or
  executed.

Output: the versioned execution-preflight contract
(`contract: "cmdproof-execution-preflight-v1"`, `schema_version: "1.0"`) with
`command_validity`, `execution_profile` (`lifecycle`, `interaction`, `output`,
`recommended_mode`, `completion_strategy`, `cleanup_requirement`,
`confidence`), `risk_findings`, `recommended_harness_behavior`, `evidence`,
optional `context` summary, `execution_authorization: "NOT_EVALUATED"` and
`original_command_executed: false`. Errors return
`{ "error": "...", "status": "UNVERIFIED", "original_command_executed": false }`.
JSON Schema: [`schemas/execution-preflight.schema.json`](../schemas/execution-preflight.schema.json).
See the [agent execution preflight page](https://majidasgharitabrizi.github.io/cmdproof/agent-execution/)
for the dimension semantics, limitations and measured corpus results.

## Determinism, limits and errors

- Outputs are deterministic: the same input returns byte-identical structured
  content. There are no timestamps or measured durations in the result schema.
- Input limits: command ≤ 8192 chars, argv ≤ 256 items of ≤ 4096 chars each,
  path ≤ 4096 chars. Oversized inputs return `UNSUPPORTED` (or an `error` object
  for `scan_script`), never a hang.
- Tool argument schema errors are reported by the MCP SDK as tool errors; the
  server stays healthy for subsequent calls.
- No network calls, no file writes (except cache files when an explicit
  `cmdproof specs refresh` command is run outside MCP), no telemetry.

## Client configuration examples

Installed tool (Claude Code / Cursor / Gemini CLI style):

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

Without installing a console script, run from a checkout:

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

Host-specific files live under [`integrations/`](../integrations):
`claude-code/`, `codex/`, `cursor/`, `gemini-cli/`, `vscode/`, plus framework
examples (`openai-agents/`, `langchain/`, `crewai/`, `google-adk/`).

## What MCP does not do

- It does not approve or authorize shell execution; the host keeps its normal
  permission flow.
- It does not expose remote HTTP/SSE transports in v0.1.
- It does not probe executables or run the commands it validates.
