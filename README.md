<!-- mcp-name: io.github.MajidAsghariTabrizi/cmdproof -->

# CmdProof

### Command intelligence for developers and AI agents.

**Catch invalid CLI commands before they become failed tool calls, broken documentation or wasted retries.**

[![GitHub Marketplace](https://img.shields.io/badge/Marketplace-CmdProof-blue?logo=github)](https://github.com/marketplace/actions/cmdproof)
[![CI](https://github.com/MajidAsghariTabrizi/cmdproof/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MajidAsghariTabrizi/cmdproof/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/MajidAsghariTabrizi/cmdproof)](https://github.com/MajidAsghariTabrizi/cmdproof/releases)
[![PyPI](https://img.shields.io/pypi/v/cmdproof.svg)](https://pypi.org/project/cmdproof/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![CmdProof on Glama — tool definitions and maintenance](https://glama.ai/mcp/servers/MajidAsghariTabrizi/cmdproof/badges/score.svg)](https://glama.ai/mcp/servers/MajidAsghariTabrizi/cmdproof)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-blue.svg)](pyproject.toml)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-majidasgharitabrizi-cmdproof-822ae043/badge.svg)](https://www.tensorblock.co/mcp/servers/github-majidasgharitabrizi-cmdproof-822ae043)


CmdProof validates a proposed CLI command — flags, subcommands, option values and
version compatibility — against evidence-backed command specifications. It
returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with findings, evidence
and a correction plan. **It never executes the command it validates and never
approves execution.**

**Try it now — no install:** [Playground](https://majidasgharitabrizi.github.io/cmdproof/playground/) · [Challenge your AI](https://majidasgharitabrizi.github.io/cmdproof/challenge/) · [Scan your README](https://majidasgharitabrizi.github.io/cmdproof/report-card/) · [Command autopsy](https://majidasgharitabrizi.github.io/cmdproof/autopsy/)

[Reliability results](https://majidasgharitabrizi.github.io/cmdproof/reliability/) · [Terminal Intelligence Index](https://majidasgharitabrizi.github.io/cmdproof/research/intelligence/) · [Quick start](#installation) · [Docs site](https://majidasgharitabrizi.github.io/cmdproof/) · [GitHub Actions](#github-actions) · [MCP server](#mcp-server) · [AI coding agents](#ai-coding-agent-integration) · [Supported CLIs](#supported-clis) · [Benchmarks](#benchmarks)

![CmdProof terminal demo — real captured CLI output](https://raw.githubusercontent.com/MajidAsghariTabrizi/cmdproof/main/docs/assets/demo.gif)

<p align="center"><sub>Real CLI output captured by <code>scripts/render_docs_assets.py</code> (13-second loop). Also available as a static <a href="https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/assets/demo.svg">SVG</a>.</sub></p>

---

## Catch a real mistake in one second

An AI agent proposes a command with a plausible-sounding but nonexistent flag:

```bash
cmdproof check "pytest --verbsoe"
```

```console
$ cmdproof check "pytest --verbsoe"
CmdProof 0.3.1

INVALID COMMAND

Command: pytest --verbsoe
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'pytest'.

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
  Docs: https://docs.pytest.org/en/stable/reference/reference.html#command-line-flags

Original command was NOT executed.
```

The corrected command validates cleanly:

```console
$ cmdproof check "pytest --verbose"
CmdProof 0.3.1

VALID COMMAND

Command: pytest --verbose
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: VALID: matches the verified pytest 9.0.2 specification.

No findings.
Original command was NOT executed.
```

Other examples CmdProof catches without running anything:

| Proposed command | Result |
|---|---|
| `kubectl get pods --namespce prod -n prod` | `INVALID` · `UNKNOWN_OPTION` · suggested correction `--namespace` |
| `git comit -m 'fix'` | `INVALID` · `UNKNOWN_SUBCOMMAND` · suggested correction `commit` |
| `docker compose up --invalid-flag` | `INVALID` · `UNKNOWN_OPTION` |
| `pytest --verbose` with `--target-version 10.0.0` | `UNVERIFIED` · `VERSION_MISMATCH` |
| `pip install requests` or any CLI without a spec | `UNVERIFIED` (never a fake `VALID`) |
| `git status && git add .` | `UNSUPPORTED` (validate each simple command separately) |

Why not just lint the shell? Shell linters check the *shell language*; CmdProof
checks the **CLI contract** of the command against version-aware, evidence-backed
specifications before execution.

## Installation

Requires **Python 3.11+**. Install from [PyPI](https://pypi.org/project/cmdproof/):

```bash
# recommended: isolated CLI tool with MCP support
uv tool install "cmdproof[mcp]"

# or with pipx
pipx install "cmdproof[mcp]"

# or with pip
pip install "cmdproof[mcp]"
```

Or from a downloaded release wheel:

```bash
pip install "cmdproof-0.3.1-py3-none-any.whl[mcp]"
```

Verify the install:

```bash
cmdproof version
cmdproof check "pytest --verbsoe"   # exit code 1, INVALID, suggests --verbose
cmdproof list                       # 9 built-in command specifications
```

Since v0.2.0 the MCP server (`mcp>=2.4,<3`) is included by default; the `[mcp]`
extra is kept as a backwards-compatible alias. The only other runtime
dependencies are `pydantic` and `packaging`. No API keys, no LLM, no telemetry,
no network calls during validation.

> **PyPI status:** `cmdproof` 0.3.1 is published on PyPI
> (https://pypi.org/project/cmdproof/); the install commands above were verified
> from a clean environment. You can also install the pinned release from GitHub:
> `uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.3.1"`.

> **Official MCP Registry:** listed as `io.github.MajidAsghariTabrizi/cmdproof`
> (version 0.3.1; transport `stdio`, args `mcp serve`).

## GitHub Actions

Start in report-only mode. This workflow needs only `contents: read`.

```yaml
name: CmdProof

on:
  pull_request:

permissions:
  contents: read

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.1
        with:
          paths: .
          policy: warn
```

Invalid commands produce **inline GitHub annotations** (file, line, problem,
suggested correction and evidence) and a **Markdown job summary**. With `warn`,
findings do not fail the job. Review the [adoption guide](docs/ADOPTION.md)
before opting into `block-invalid`. To report on changed lines and add a PR comment, use these settings.

```yaml
permissions:
  contents: read
  pull-requests: write   # only needed for comment: true

steps:
  - uses: actions/checkout@v7
  - uses: MajidAsghariTabrizi/cmdproof@v0.3.1
    with:
      paths: .
      policy: warn
      changed-only: true      # only lines added relative to the PR base
      exclude: |
        vendor/
        *.generated.md
      severity-threshold: info # info | warning | error
      comment: true            # one deduplicated PR summary comment (skipped on fork PRs)
```

| Input | Default | Purpose |
|---|---|---|
| `paths` | `.` | Files/directories to scan |
| `policy` | `warn` | `off`, `warn` (report-only), `block-invalid`, `block-unverified` |
| `format` | `text` | `text`, `json` or `sarif` |
| `target-version` | — | Target CLI version for version-range checks |
| `exclude` | — | Gitignore-like path globs to skip |
| `changed-only` | `false` | Scan only lines added relative to the PR/push base |
| `severity-threshold` | `info` | Minimum severity that blocks or appears in GitHub reports |
| `annotations` | `true` | Inline workflow annotations |
| `summary` | `true` | Markdown job summary |
| `comment` | `false` | Opt-in single PR comment (needs `pull-requests: write`) |

[Marketplace listing](https://github.com/marketplace/actions/cmdproof) ·
[Full input reference, fork-PR behavior and local equivalents](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/GITHUB_ACTIONS.md) ·
[integration notes](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/integrations/github-action/README.md)

## MCP server

```bash
cmdproof mcp serve --transport stdio
```

Built on the official MCP Python SDK (`mcp>=2.4,<3`, local stdio transport).
Six tools let any MCP host validate commands and preflight their execution
compatibility *before* calling a shell:

| Tool | Purpose |
|---|---|
| `validate_command` | Validate a command string (`{"command": "...", "shell": "posix"}`) |
| `validate_argv` | Validate a structured argv vector |
| `plan_command` | Static execution preflight: lifecycle, interaction, output, recommended mode, completion, cleanup, risks and advisory harness guidance (never executes or approves) |
| `scan_script` | Statically scan one file inside the configured workspace root |
| `list_supported_commands` | Supported tools, versions and provenance |
| `get_validation_explanation` | Explain finding codes and evidence |

Add it to any `mcpServers`-style host (Claude Code, Cursor, Gemini CLI, Cline,
Roo Code, OpenCode, …):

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

VS Code uses `"servers"` with `"type": "stdio"`: see
[`integrations/vscode/mcp.json`](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/integrations/vscode/mcp.json). Full details:
[docs/MCP.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/MCP.md), configs in [`integrations/mcp/`](https://github.com/MajidAsghariTabrizi/cmdproof/tree/main/integrations/mcp/).

## Agent execution preflight

A valid command can still get an agent stuck: `docker compose up`, `npm run dev`
or `vim README.md` may block a foreground tool call, wait for a TTY, stream
unbounded output or leave descendants behind after a timeout. `cmdproof preflight`
adds a static, versioned execution profile (`lifecycle`, `interaction`, `output`,
`recommended_mode`, `completion_strategy`, `cleanup_requirement`, plus risk
findings, evidence and advisory harness guidance) while keeping command validity
separate and unchanged. With `--context DIR` it reads allowlisted project files
(`package.json`, `pyproject.toml`, compose files, `Makefile`) as data only and
abstains as `UNKNOWN` when a script cannot be resolved. It never executes the
command, never starts or kills processes and never approves execution.

```bash
cmdproof preflight "docker compose up" --harness claude-code --context .
```

Preflight is implemented on `main` and is not part of the published 0.3.1
package yet; the live documentation page deploys independently:
[Agent execution preflight](https://majidasgharitabrizi.github.io/cmdproof/agent-execution/)
(headline: *"Your command is valid. Your agent can still get stuck."*).

## AI coding agent integration

CmdProof meets agents where they run commands. Each integration is labelled
honestly by mechanism:

| Agent / framework | Mechanism | Getting started |
|---|---|---|
| **Claude Code** | Native `PreToolUse` hook (deny with reason; fail-open; never approves) + MCP + skill | [docs/integrations/claude-code.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/claude-code.md) · `cmdproof init --harness claude-code` |
| **OpenAI Codex** | Native hook + MCP + `AGENTS.md` instructions + plugin bundle | [docs/integrations/codex.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/codex.md) · `cmdproof init --harness codex` |
| **OpenCode** | MCP server configuration + `AGENTS.md` validation instructions | [docs/integrations/opencode.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/opencode.md) |
| **Cline** | MCP server configuration + custom instructions | [docs/integrations/cline.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/cline.md) |
| **OpenAI Agents SDK** | Native Python tool wrapper (verified with `openai-agents 0.30.0`) | [docs/integrations/openai-agents.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/openai-agents.md) |
| **LangChain / LangGraph** | Native tool wrapper (`langchain-core 1.9.8` verified) | [docs/integrations/langchain.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/langchain.md) |
| **CrewAI** | Native tool + MCP client (`crewai 1.15.56` verified) | [docs/integrations/crewai.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/crewai.md) |
| **Google ADK** | Function tool + `McpToolset` (`google-adk 2.17.1` verified) | [docs/integrations/google-adk.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/google-adk.md) |
| **Cursor / Gemini CLI / VS Code** | MCP configuration + instruction files (agent-invoked; no pre-execution hook claimed). Gemini CLI also ships an extension manifest (`gemini-extension.json`) → `gemini extensions install https://github.com/MajidAsghariTabrizi/cmdproof` | [Cursor](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/cursor.md) · [Gemini CLI](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/gemini-cli.md) · [VS Code](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/vscode.md) |
| **GitHub Actions** | Composite action with annotations, summary, opt-in PR comment | [docs/integrations/github-actions.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/integrations/github-actions.md) |

**Claude Code hook** (`.claude/settings.json` or `cmdproof init --harness claude-code`):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "cmdproof hook claude-code", "timeout": 15 }]
      }
    ]
  }
}
```

The hook reads the `PreToolUse` payload on stdin, validates `tool_input.command`
and returns `permissionDecision: "deny"` with a reason for blocked commands. It
prints nothing for valid commands, **never returns `"allow"`**, never rewrites
commands, and fails open on malformed input. **Codex** works the same way with
`.codex/hooks.json` (`cmdproof hook codex`); Codex requires you to trust
non-managed hooks via `/hooks`.

**OpenAI Agents SDK** example:

```python
from agents import Agent, Runner
from cmdproof.integrations.openai_agents import cmdproof_tool

agent = Agent(
    name="Engineering Agent",
    instructions="Before executing a shell command, validate it with CmdProof. Validation is not execution approval.",
    tools=[cmdproof_tool()],
)
```

**LangChain** example (the same tool works as a LangGraph tool node):

```python
from cmdproof.integrations.langchain import cmdproof_validate_tool

tools = [cmdproof_validate_tool()]
result = tools[0].invoke({"command": "pytest --verbsoe"})
```

**CrewAI**, **Google ADK**, and framework-specific MCP variants are documented in
their integration pages and in [`integrations/`](https://github.com/MajidAsghariTabrizi/cmdproof/tree/main/integrations/). See
[docs/HARNESS_INTEGRATIONS.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/HARNESS_INTEGRATIONS.md) for the full matrix.

### Pre-commit

`.pre-commit-hooks.yaml` provides `cmdproof-scan` (`block-invalid`) and
`cmdproof-scan-strict` (`block-unverified`):

```yaml
repos:
  - repo: https://github.com/MajidAsghariTabrizi/cmdproof
    rev: v0.3.1
    hooks:
      - id: cmdproof-scan
```

## CLI quickstart

```bash
# Validate a command string (quote it)
cmdproof check "pytest --verbsoe"

# Machine-readable output
cmdproof check --format json "docker compose up --invalid-flag"
cmdproof check --format sarif "pytest --verbsoe" > cmdproof.sarif

# Static argv validation (no shell parsing at all)
cmdproof check-argv -- pytest --verbose tests/

# Static execution preflight for AI agent harnesses (never executes or approves)
cmdproof preflight "docker compose up" --harness claude-code --context .
cmdproof preflight "npm run dev" --format json --context .

# Target a specific CLI version
cmdproof check --target-version 10.0.0 "pytest --verbose"

# Scan documentation, scripts and CI files without executing them
cmdproof scan .
cmdproof scan --policy block-invalid --format sarif README.md .github/workflows/
# Markdown report for non-GitHub CI summaries (bounded findings, same policy exit codes)
cmdproof scan --policy warn --format markdown README.md > cmdproof-summary.md

# Scope a scan to a git diff (same logic as the GitHub Action's changed-only mode)
git diff --unified=0 origin/main...HEAD -- > pr.diff
cmdproof scan --diff-file pr.diff --exclude 'tests/' --severity-threshold warning .

# Registry, inspection and explanations
cmdproof list
cmdproof inspect docker
cmdproof explain UNKNOWN_OPTION --command "pytest --verbsoe"

# Opt-in help probe (explicit; allowlisted tools only)
cmdproof specs refresh pytest --allow-help-probe

# Guided setup for agent harnesses (diff + backup + confirmation)
cmdproof init --list
cmdproof init --harness claude-code --dry-run
```

Exit codes: `0` VALID · `1` INVALID (or blocking findings) · `2` UNVERIFIED /
UNSUPPORTED (or blocked under `block-unverified`) · `3` internal error / usage.
Policies: `off`, `warn`, `block-invalid` (default), `block-unverified`. JSON and
SARIF output are independent of terminal formatting; diagnostics go to stderr.
See [QUICKSTART.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/QUICKSTART.md).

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
`source`. Unknown executables and out-of-range versions return `UNVERIFIED`
rather than a guess. Details and honesty rules:
[docs/COMMAND_SPECIFICATIONS.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/COMMAND_SPECIFICATIONS.md).

## Benchmarks

The benchmark corpus and harness live in [`benchmarks/`](https://github.com/MajidAsghariTabrizi/cmdproof/tree/main/benchmarks/); the report
[`benchmarks/reports/REPORT.md`](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/benchmarks/reports/REPORT.md) is regenerated
from real runs with `python scripts/run_benchmarks.py` — no number in it is
hand-written.

**Methodology.** The dataset contains **247 curated cases**: 142 valid, 1 valid with a warning,
55 invalid, 9 unverified, 18 version-mismatch
and 22 unsupported-syntax cases. Each case declares an input and the expected
status plus finding codes; the harness compares the engine's actual output
exactly, records false positives/negatives and suggestion accuracy, and measures
latency. The corpus is maintained in this repository by the project maintainer,
so it measures agreement with the curated expectations, **not** universal
accuracy or accuracy on naturally occurring agent output.

Recorded run (v0.3.0, Python 3.14.3 on Windows; see
[REPORT.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/benchmarks/reports/REPORT.md) for environment and raw numbers):

| Metric | Result |
|---|---|
| Exact agreement with expectations (status + finding codes) | **100%** (247/247) |
| Invalid-detection precision / recall | 100% / 100% |
| False positives / false negatives on this curated dataset | 0 / 0 |
| Suggestion accuracy (19 cases with an expected correction) | 100% |
| In-process validation, warm store | mean **0.507 ms**, median 0.297 ms, p95 1.577 ms |

Also see [docs/BENCHMARK.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/BENCHMARK.md) and the public
[comparison with adjacent tools](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/COMPARISON.md).

**Case study — Docker CLI documentation:** [Two broken Docker CLI examples — and which one CmdProof actually caught](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/articles/05-two-broken-docker-cli-examples.md).
CmdProof 0.3.1 flagged `docker plugins set` as `INVALID` (suggestion `plugin`); a second missing `rm` subcommand was surfaced as `UNVERIFIED` and confirmed by manual source review. Both were submitted as docs-only fixes
([docker/cli#7670](https://github.com/docker/cli/pull/7670), [#7671](https://github.com/docker/cli/pull/7671)); both were open and unmerged at the time of writing, and Docker has not endorsed CmdProof.

## Limitations

CmdProof is deliberately conservative and small. Know what it does **not** do:

- **Not a sandbox, security scanner or authorization system.** `VALID` means the
  command matches the verified specification; it does not mean the command is
  safe, and it never approves or bypasses host permissions or approvals.
- **Not a shell interpreter.** Only simple POSIX-style commands are parsed;
  pipelines, `&&`/`||` lists, redirections, substitutions, expansions, multi-line
  shell and PowerShell return `UNSUPPORTED` (validate each simple command
  separately).
- **Coverage is evidence-backed, not exhaustive.** Nine CLIs are built in.
  Pass-through regions (`docker run IMAGE COMMAND...`, `docker exec`,
  `python -c/-m/script`, `uv run`, `pnpm dlx` …), open policies (git aliases and
  external commands, gh extensions, npm/pnpm config keys and scripts) and opaque
  nodes (`docker buildx`) return `UNVERIFIED`. Unknown CLIs return `UNVERIFIED`;
  CmdProof never guesses.
- **Version ranges are bounded.** A command may be valid in another CLI version;
  out-of-range targets return `UNVERIFIED` + `VERSION_MISMATCH` unless the
  relevant spec range covers the requested version.
- **Help snapshots were captured on Windows** for the versions listed in the
  table; platform-specific flags on other operating systems may differ.
- **Hooks are guardrails, not sandboxes.** Claude Code and Codex hook handlers
  implement the documented `PreToolUse` schemas and pass automated tests; they
  were not exercised inside a live Claude Code or Codex binary in this
  environment. Codex requires you to trust hooks via `/hooks`. Only `Bash` tool
  calls are validated.
- **Cursor / Gemini CLI / VS Code integrations are MCP-based**: the agent must
  invoke the tool; no pre-execution interception is claimed.
- **MCP transport is local stdio only.** No remote HTTP transport.
- **GitHub Action changed-line filtering** uses each command's starting line; a
  multi-line command whose start line is unchanged is not reported in
  `changed-only` mode. PR comments are opt-in and skipped on fork PRs where the
  token is read-only.
- **Benchmark accuracy is corpus-specific** (247 curated cases on one machine),
  not a guarantee on natural agent traffic.
- **PyPI only (no npm package):** `cmdproof` 0.3.1 is published on PyPI;
  there is no npm package. GitHub Releases also carry the wheel and sdist.

Full security details: [SECURITY.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/SECURITY.md),
[docs/THREAT_MODEL.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/THREAT_MODEL.md).

## Architecture and safety model

One deterministic engine (`src/cmdproof/validator/engine.py`) is shared by the
CLI, MCP server, hooks, scanner, Python API and framework wrappers. Validation
never spawns the validated executable; enforced by sentinel fake-executable tests
and a source-level test forbidding `shell=True`, `os.system` and `os.popen` in
package source. The explicit opt-in help probe (`cmdproof specs refresh <tool>
--allow-help-probe`) is restricted to an allowlist and never triggered by hooks,
MCP or CI. See [ARCHITECTURE.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/ARCHITECTURE.md),
[`assets/architecture.svg`](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/assets/architecture.svg) and
[docs/THREAT_MODEL.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/THREAT_MODEL.md).

## Contributing

Contributions are welcome — especially evidence-backed spec coverage,
reproducible false-positive/negative reports with real help output, tests, and
integration improvements. Read [CONTRIBUTING.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/CONTRIBUTING.md),
[CODE_OF_CONDUCT.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/CODE_OF_CONDUCT.md) and [SECURITY.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/SECURITY.md) first.
Good starting points are issues labelled `good first issue` and `help wanted`.

```bash
git clone https://github.com/MajidAsghariTabrizi/cmdproof && cd cmdproof
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python -m pytest -q
python scripts/run_benchmarks.py
```

If CmdProof saved you a failed tool call, the most useful contribution is a
minimal reproduction: the command, the CLI version and the expected result.

## Roadmap

See [ROADMAP.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/ROADMAP.md). Highlights: PowerShell/Bash compound-command
segmentation, more built-in specs and community adapter tooling, deeper harness
integrations, remote MCP transport with authentication (only when properly
hardened), a curated public command-reliability study, and a stable v1 schema.
Out of scope: executing, rewriting or approving commands; acting as a sandbox or
security scanner.

## Documentation

[QUICKSTART.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/QUICKSTART.md) · [ARCHITECTURE.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/ARCHITECTURE.md) ·
[docs/BENCHMARK.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/BENCHMARK.md) · [docs/MCP.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/MCP.md) ·
[docs/HARNESS_INTEGRATIONS.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/HARNESS_INTEGRATIONS.md) ·
[docs/COMMAND_SPECIFICATIONS.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/COMMAND_SPECIFICATIONS.md) ·
[docs/GITHUB_ACTIONS.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/GITHUB_ACTIONS.md) ·
[docs/COMPARISON.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/COMPARISON.md) · [docs/FAQ.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/FAQ.md) ·
[docs/integrations/](https://github.com/MajidAsghariTabrizi/cmdproof/tree/main/docs/integrations/) · [technical articles](https://github.com/MajidAsghariTabrizi/cmdproof/tree/main/docs/articles/) · [releasing guide](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/docs/RELEASING.md) · [SUPPORT.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/SUPPORT.md) ·
[CHANGELOG.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/CHANGELOG.md)

## License

MIT — see [LICENSE](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/LICENSE).
