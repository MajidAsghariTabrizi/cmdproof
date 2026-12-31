# CmdProof

[![CI](https://github.com/MajidAsghariTabrizi/cmdproof/actions/workflows/ci.yml/badge.svg)](https://github.com/MajidAsghariTabrizi/cmdproof/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

### A type checker for terminal commands.

Validate CLI commands before your agents execute them.

**Catch invalid flags, unsupported subcommands and version mismatches before they become failed tool calls.**

[Quick Start](#30-second-installation) · [MCP Integration](#mcp-integration) · [Agent Hooks](#claude-code-native-hook) · [GitHub Repository](https://github.com/MajidAsghariTabrizi/cmdproof)

```console
$ cmdproof check "pytest --verbsoe"
CmdProof 0.1.0

INVALID COMMAND

Command: pytest --verbsoe
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Invalid option:
    --verbsoe
  Suggested correction:
    --verbose (confidence: high)
  Evidence:
    Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
  Confidence:
    HIGH (definitive)

Original command was NOT executed.
```

`VALID` · `INVALID` · `UNVERIFIED` · `UNSUPPORTED` — every finding carries a
reason, an evidence source and a confidence.

---

## The problem

AI coding agents and developers continuously generate and execute terminal
commands. Commands can look perfectly plausible and still fail:

- non-existent flags (`pytest --verbsoe`, `kubectl get pods --namespce prod`);
- wrong or missing subcommands (`git comit`, `docker compose upp`);
- missing or invalid option values (`--tb=wrong`, `git commit -m`);
- deprecated arguments and version-specific options;
- wrong argument counts (`docker run` without an image);
- shell syntax outside the simple command form (`&&`, pipes, substitutions).

Shell linters check the *shell language*; completion systems suggest tokens;
man pages need a human. **CmdProof checks the CLI contract of the command you
are about to run against evidence for the actual installed CLI — before
execution — and never runs the command to find out.**

## A real-world failure, caught before execution

An agent proposes:

```bash
docker compose up --invalid-flag
```

ShellCheck is happy (valid shell). The shell would run it and fail after
connecting to Docker. CmdProof answers:

```json
{
  "status": "INVALID",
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
      "evidence": {
        "source": "builtin-spec",
        "reference": "specs/docker/spec.json",
        "spec_name": "docker",
        "spec_version": "29.10.2"
      }
    }
  ],
  "original_command_executed": false
}
```

## Before / After

| | Without CmdProof | With CmdProof |
|---|---|---|
| Agent generates a command | Runs it; failure arrives as a tool error after side effects may have started | Runs `validate_command` / `cmdproof check` first |
| Typo in a flag | `pytest --verbsoe` → process exits with usage error | `INVALID · UNKNOWN_OPTION · --verbsoe → --verbose` |
| Unknown subcommand | `git comit -m x` → git suggests something generic | `INVALID · UNKNOWN_SUBCOMMAND · comit → commit` |
| Version drift | Flag from a newer/older CLI fails at runtime | `UNVERIFIED · VERSION_MISMATCH` for out-of-range versions |
| Tool not covered | — | `UNVERIFIED`, never a fake `VALID` |
| Pipelines / `&&` | Silently guessed | Explicit `UNSUPPORTED` (validate each simple command) |
| Execution approval | — | Unchanged: CmdProof never approves; the host's permission flow stays in charge |

## 30-second installation

Requires Python 3.11+. v0.1 is installed from GitHub (not yet published to
PyPI/npm):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or
pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or
pip install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

Then:

```bash
cmdproof check "pytest --verbsoe"
cmdproof list
```

The `[mcp]` extra adds the MCP server (`mcp>=2.4,<3`). Everything else needs
only `pydantic` and `packaging`. No API keys, no LLM, no telemetry, no network.

## CLI quickstart

```bash
# Validate a command string (quote it)
cmdproof check "pytest --verbsoe"

# Machine-readable output
cmdproof check --format json "docker compose up --invalid-flag"
cmdproof check --format sarif "pytest --verbsoe" > cmdproof.sarif

# Structured argv (no shell parsing at all)
cmdproof check-argv -- pytest --verbose tests/

# Target a specific CLI version
cmdproof check --target-version 10.0.0 "pytest --verbose"

# Scan documentation, scripts and CI files without executing them
cmdproof scan .
cmdproof scan --policy block-invalid --format sarif README.md .github/workflows/

# Registry and adapter inspection
cmdproof list
cmdproof inspect docker

# Explain a finding code, optionally with a command for context
cmdproof explain UNKNOWN_OPTION --command "pytest --verbsoe"

# Opt-in help probe (explicit; allowlisted tools only)
cmdproof specs refresh pytest --allow-help-probe

# Cache management
cmdproof cache info
cmdproof cache clear

# Guided setup for agent harnesses (diff + backup + confirmation)
cmdproof init --list
cmdproof init --harness claude-code --dry-run
```

Exit codes: `0` VALID · `1` INVALID · `2` UNVERIFIED/UNSUPPORTED (or blocked
under `block-unverified`) · `3` internal error/usage. JSON output is independent
of terminal formatting; diagnostics go to stderr. See [QUICKSTART.md](QUICKSTART.md).

Policies: `off`, `warn`, `block-invalid` (default), `block-unverified`.

## MCP integration

```bash
cmdproof mcp serve --transport stdio
```

Built on the official MCP Python SDK (`mcp>=2.4,<3`, `MCPServer` API, local
stdio transport only). Five tools:

| Tool | Purpose |
|---|---|
| `validate_command` | Validate `{ "command": "...", "shell": "posix" }` |
| `validate_argv` | Validate `{ "argv": ["docker", "compose", "up", "--invalid-flag"] }` |
| `scan_script` | Statically scan one file inside the configured workspace root |
| `list_supported_commands` | Supported tools, versions, provenance |
| `get_validation_explanation` | Explain finding codes and evidence behind findings |

Configuration (`mcpServers` format, for Claude Code / Cursor / Gemini CLI /
Cline / Roo Code and other MCP hosts):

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

VS Code `.vscode/mcp.json` uses `"servers"` + `"type": "stdio"` (see
[`integrations/vscode/mcp.json`](integrations/vscode/mcp.json)). Full details:
[docs/MCP.md](docs/MCP.md). Configs: [`integrations/mcp/`](integrations/mcp/).

## Claude Code native hook

Claude Code integration is a **native `PreToolUse` hook** (documented at
<https://code.claude.com/docs/en/hooks>) plus optional MCP and a reusable skill.

`.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "cmdproof hook claude-code", "timeout": 15 }
        ]
      }
    ]
  }
}
```

or run `cmdproof init --harness claude-code`.

The hook reads the `PreToolUse` payload on stdin, extracts
`tool_input.command`, validates it and:

- blocked: prints `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"CmdProof: INVALID command ..."}}` (exit 0);
- valid: prints **nothing** — the normal Claude Code permission flow continues;
- never returns `"allow"`, never rewrites the command, never bypasses approvals;
- `--policy block-invalid` (default) blocks definitive errors only;
  `--policy block-unverified` also blocks UNVERIFIED/UNSUPPORTED;
- malformed input or internal error: no output, exit 0 (fail-open).

Configs, skill install and limitations: [`integrations/claude-code/`](integrations/claude-code/)
and [`skills/cmdproof/SKILL.md`](skills/cmdproof/SKILL.md).

## OpenAI Codex native hook

Follows the current Codex hooks documentation
(<https://developers.openai.com/codex/hooks>). `.codex/hooks.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "cmdproof hook codex",
            "timeout": 15,
            "statusMessage": "Validating command with CmdProof"
          }
        ]
      }
    ]
  }
}
```

or run `cmdproof init --harness codex`. The handler returns the documented
`hookSpecificOutput` `permissionDecision: "deny"` shape for blocked commands and
no output for allowed ones. Codex requires you to review/trust non-managed
hooks via `/hooks`; CmdProof never bypasses that. MCP (`[mcp_servers.cmdproof]`),
`AGENTS.md` instructions and a local plugin bundle
(`.codex-plugin/plugin.json` + `hooks/hooks.json`) live in
[`integrations/codex/`](integrations/codex/).

## Cursor and Gemini CLI

Both are **MCP-based** (agent-invoked tools + instruction files). Neither
exposes a documented pre-execution hook used here, so CmdProof does not claim
guaranteed interception for them.

- **Cursor**: `.cursor/mcp.json` + `.cursor/rules/cmdproof.mdc` —
  [`integrations/cursor/`](integrations/cursor/)
- **Gemini CLI**: `.gemini/settings.json` (`mcpServers`) + `GEMINI.md` —
  [`integrations/gemini-cli/`](integrations/gemini-cli/)
- **VS Code / GitHub Copilot Agent Mode**: `.vscode/mcp.json` (`servers`) +
  `.github/copilot-instructions.md` — [`integrations/vscode/`](integrations/vscode/)

`cmdproof init --harness cursor --harness gemini-cli --harness vscode` merges
the configs after showing a diff and backing up existing files.

## OpenAI Agents SDK

```python
from agents import Agent, Runner
from cmdproof.integrations.openai_agents import cmdproof_tool

agent = Agent(
    name="Engineering Agent",
    instructions="""
    Before executing a proposed shell command,
    validate its CLI syntax with CmdProof.
    Never treat validation as execution approval.
    """,
    tools=[cmdproof_tool()],
)
```

Native wrapper returning a `FunctionTool` named `cmdproof_validate_command`.
Verified with `openai-agents 0.30.0`. Details:
[`integrations/openai-agents/`](integrations/openai-agents/).

## LangChain and CrewAI

```python
# LangChain (langchain-core 1.9.8 verified)
from cmdproof.integrations.langchain import cmdproof_validate_tool

tools = [cmdproof_validate_tool()]
result = tools[0].invoke({"command": "pytest --verbsoe"})
```

```python
# CrewAI (crewai 1.15.56 verified) — native tool + MCP config
from crewai import Agent
from crewai.mcp import MCPServerStdio
from cmdproof.integrations.crewai import cmdproof_validate_tool

agent = Agent(
    role="Software Engineer",
    goal="Implement reliable software changes",
    backstory="An engineering agent that validates commands.",
    tools=[cmdproof_validate_tool()],
    mcps=[MCPServerStdio(command="cmdproof", args=["mcp", "serve", "--transport", "stdio"], cache_tools_list=True)],
)
```

The CrewAI MCP client (`crewai.mcp.client.MCPClient` + `StdioTransport`) was
connected to `cmdproof mcp serve` in tests and listed/called the tools. See
[`integrations/langchain/`](integrations/langchain/),
[`integrations/crewai/`](integrations/crewai/).

## Google ADK

```python
from google.adk.agents import Agent
from cmdproof.integrations.google_adk import cmdproof_function_tool

root_agent = Agent(
    name="engineering_agent",
    model="gemini-2.5-flash",
    instruction="Validate proposed shell commands with CmdProof before executing them.",
    tools=[cmdproof_function_tool()],
)
```

MCP variant with `McpToolset(connection_params=StdioConnectionParams(...))`.
Verified with `google-adk 2.17.1` (FunctionTool accepted by `Agent`, McpToolset
listed all five tools). See [`integrations/google-adk/`](integrations/google-adk/).

## GitHub Actions

```yaml
name: CmdProof

on:
  pull_request:

jobs:
  command-validation:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Validate commands
        uses: MajidAsghariTabrizi/cmdproof@v0.1.0
        with:
          paths: |
            README.md
            scripts/
            .github/workflows/
```

The composite action (`action.yml` at the repository root) installs CmdProof
from the action path and runs `cmdproof scan`; non-zero exit fails the job.
Inputs: `paths`, `policy`, `format`, `target-version`, `python-version`.
See [`integrations/github-action/`](integrations/github-action/).

## Pre-commit

`.pre-commit-hooks.yaml` provides `cmdproof-scan` (policy `block-invalid`) and
`cmdproof-scan-strict` (`block-unverified`):

```yaml
repos:
  - repo: https://github.com/MajidAsghariTabrizi/cmdproof
    rev: v0.1.0
    hooks:
      - id: cmdproof-scan
```

Staged files are passed to `cmdproof scan`; unsupported files are ignored;
scanned files are never executed. See
[`integrations/pre-commit/`](integrations/pre-commit/).

## Supported CLIs

Nine built-in, version-aware specifications (plus wrapper handling for `env`,
`sudo`, `command`, `time`, `nohup`, `timeout` and leading `VAR=value`):

| Tool | Tested against | Verified range | Coverage |
|---|---|---|---|
| `git` | 2.49.0 | `>=2.30,<3` | 60 subcommands incl. nested `stash`, `remote`, `worktree`; curated `config`, `rev-parse`, `log`/`show`/`diff` options |
| `docker` | 29.10.2 | `>=24.0,<30` | 58 commands incl. management groups and `docker compose` (Compose v5.8.1 tree); `buildx` is opaque (`UNVERIFIED`) |
| `kubectl` | 1.38.0 | `>=1.28,<2` | 43 commands incl. `config`, `set`, `rollout`, `auth`, `top` (resource aliases) |
| `gh` | 2.96.0 | `>=2.40,<3` | 33 groups, 194 leaf commands, aliases |
| `npm` | 11.21.3 | `>=9.0,<12` | 72 commands; merged config options; `--no-*`, `--flag=true|false`, `-D/-P/-O` |
| `pnpm` | 12.19.0 | `>=9.0,<13` | 97 commands with aliases; open option policy for rc options/scripts |
| `pytest` | 9.0.2 | `>=8.0,<10` | 91 options with closed value choices for `--tb`, `--color`, `--capture`, `--pastebin`, `--assert`, log levels |
| `uv` | 0.14.0 | `>=0.8,<1` | 23 commands, 54 leaf commands incl. `pip`, `tool`, `python`, `cache` |
| `python` | 3.14.3 | `>=3.10,<4` | 22 options; pass-through after `-c`, `-m`, script |

Every option comes from captured `--help` output (snapshots in
`specs/<tool>/help/`) or curated official documentation recorded in the spec's
`source`. Details and honesty rules: [docs/COMMAND_SPECIFICATIONS.md](docs/COMMAND_SPECIFICATIONS.md).

## Validation architecture

```text
                 AI agents / developers
                          |
     +--------------------+--------------------+
     |                    |                    |
    MCP             Native hooks         CLI / SDK / CI
     |                    |                    |
     +--------------------+--------------------+
                          |
                   CmdProof Core
          parse -> wrappers -> resolve -> version gate
                          |
     +--------------------+--------------------+
     |                    |                    |
   Parser             Resolver            Validator
     |                    |                    |
     +--------------------+--------------------+
                          |
                  Command Registry
        +-----------------+-----------------+
        |                 |                 |
  Built-in specs    Version cache    Explicit help probe
                          |
                 Structured findings
                          |
              +-----------+-----------+
              |           |           |
             Text        JSON        SARIF
```

One deterministic engine (`src/cmdproof/validator/engine.py`) is shared by the
CLI, MCP server, hooks, scanner, Python API and framework wrappers. Specs live
in `specs/<tool>/spec.json` with `version_tested`, `version_range`, `source`
(references, snapshot, verified date/version) and confidence. Findings carry
`code`, `severity`, `message`, `token`, optional `suggestion`, `confidence`,
`definitive` and `evidence`. See [ARCHITECTURE.md](ARCHITECTURE.md) and
[`assets/architecture.svg`](assets/architecture.svg).

## Safety model

- **Validation never executes the command** — no subprocess, no shell, no eval,
  no expansion, no network. Enforced by sentinel fake-executable tests and a
  source test forbidding `shell=True`, `os.system`, `os.popen`.
- **Static by default (Mode A).** Unknown executables return `UNVERIFIED`, not
  `VALID`. Complex shell syntax returns `UNSUPPORTED`, not `VALID`.
- **Explicit help probe only (Mode B)**: `cmdproof specs refresh <tool>
  --allow-help-probe` runs `<tool> --version/--help` for allowlisted tool names
  with argv arrays, `shell=False`, `stdin=DEVNULL`, sanitised environment,
  temporary cwd, timeout with process-tree kill and bounded output. Hooks, MCP
  and CI never trigger it.
- **Never approves execution.** Hooks only deny or say nothing; `VALID` is not a
  permission decision and does not bypass host sandboxes, approvals or policies.
- **Not a sandbox or security boundary.** A valid command is not necessarily a
  safe command; a syntactically valid command is not necessarily semantically
  correct.
- **`scan_script` confinement**: workspace-root containment, symlink rejection,
  sensitive-file refusal, 1 MiB / 5000-file limits, supported formats only.

Full details: [SECURITY.md](SECURITY.md), [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Benchmark results

The benchmark lives in [`benchmarks/`](benchmarks/) and regenerates
[`benchmarks/reports/REPORT.md`](benchmarks/reports/REPORT.md) from
`python scripts/run_benchmarks.py`. No number in the report is hand-written.

Curated dataset: **247 cases** (142 valid incl. argv/warning, 55 invalid,
9 unverified, 18 version-mismatch, 22 unsupported-syntax).

Latest recorded run (v0.1.0, Python 3.14.3 on Windows; see REPORT.md for exact
environment and raw numbers):

| Metric | Result |
|---|---|
| Exact agreement with expectations (status + finding codes) | **100%** (247/247) |
| Invalid-detection precision / recall | 100% / 100% |
| False positives / false negatives on this curated dataset | 0 / 0 |
| Suggestion accuracy (19 cases with an expected correction) | 100% |
| In-process validation, warm store | mean **0.47 ms**, median 0.34 ms, p95 1.39 ms |
| First validation, fresh store (spec load + parse) | mean 7.9 ms |
| `cmdproof check` as a new process (incl. Python startup) | mean ~282 ms |
| Repository scan of benchmark fixture (7 files, 22 commands) | ~24 ms |

Interpretation: these numbers describe agreement with the curated corpus on one
machine — **not universal accuracy**. The report lists false positives and
false negatives explicitly rather than hiding them behind one aggregate number.

## Roadmap

See [ROADMAP.md](ROADMAP.md). Highlights: PowerShell/Bash compound-command
segmentation, more built-in specs and community adapter tooling, deeper harness
integrations, remote MCP transport with authentication (only when properly
hardened), stable v1 schema. Out of scope: executing, rewriting or approving
commands; acting as a sandbox or security scanner.

## Contributing

Contributions welcome — especially evidence-backed spec coverage, false
positive/negative reports with real help output, and tests. Read
[CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and
[SECURITY.md](SECURITY.md) first.

```bash
git clone https://github.com/MajidAsghariTabrizi/cmdproof && cd cmdproof
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python -m pytest -q
python scripts/run_benchmarks.py
```

More docs: [QUICKSTART.md](QUICKSTART.md) · [ARCHITECTURE.md](ARCHITECTURE.md) ·
[docs/BENCHMARK.md](docs/BENCHMARK.md) · [docs/MCP.md](docs/MCP.md) ·
[docs/HARNESS_INTEGRATIONS.md](docs/HARNESS_INTEGRATIONS.md) ·
[docs/COMMAND_SPECIFICATIONS.md](docs/COMMAND_SPECIFICATIONS.md) ·
[docs/FAQ.md](docs/FAQ.md) · [SUPPORT.md](SUPPORT.md) · [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
