# CmdProof — a type checker for terminal commands

**Catch invalid CLI commands before your AI agent runs them.**

CmdProof validates a proposed CLI command — flags, subcommands, option values
and version compatibility — against evidence-backed command specifications. It
returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with findings,
evidence and suggested corrections. It **never executes** the command it
validates and **never approves execution**.

<p class="hero-actions">
<a class="btn primary" href="docs/GITHUB_ACTIONS.md">Add CmdProof to your workflow</a>
<a class="btn" href="https://github.com/marketplace/actions/cmdproof">GitHub Marketplace</a>
<a class="btn" href="QUICKSTART.md">Quick start</a>
</p>

![CmdProof terminal demo — real captured CLI output](docs/assets/demo.gif)

## Catch a real mistake in one second

```console
$ cmdproof check "pytest --verbsoe"
INVALID COMMAND
Command: pytest --verbsoe
Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Suggested correction:
    --verbose (confidence: high)
  Evidence:
    Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
Original command was NOT executed.
```

```console
$ cmdproof check "pytest --verbose"
VALID COMMAND
Summary: VALID: matches the verified pytest 9.0.2 specification.
Original command was NOT executed.
```

## Why CmdProof

- **Catches hallucinated flags and subcommands** — `--verbsoe`, `--namespce`,
  `git comit` — with suggested corrections and evidence.
- **Version-aware** — specs record the tested version and supported range;
  out-of-range targets return `UNVERIFIED` + `VERSION_MISMATCH`.
- **Never executes inspected commands** — static validation enforced by
  sentinel tests; safe for CI, hooks and docs scanning.
- **Works where agents run** — CLI, Python API, MCP stdio server, native
  Claude Code / Codex hooks, framework wrappers, pre-commit and a GitHub
  Action with PR annotations, job summaries and opt-in comments.
- **Honest by design** — unknown CLIs return `UNVERIFIED`, compound shell
  syntax returns `UNSUPPORTED`, and `VALID` is not execution approval.

## Quick install

Requires Python 3.11+. CmdProof is not yet on PyPI — install from GitHub or a
[release](https://github.com/MajidAsghariTabrizi/cmdproof/releases) artifact:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "pytest --verbsoe"
cmdproof list
```

## GitHub Actions in 10 lines

```yaml
name: CmdProof
on: pull_request
permissions:
  contents: read
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: MajidAsghariTabrizi/cmdproof@v0.2.0
        with:
          paths: .
          policy: block-invalid
          changed-only: true
```

Invalid commands become inline annotations and a job summary. Add
`comment: true` (with `pull-requests: write`) for one deduplicated PR comment.
See [GitHub Actions](docs/GITHUB_ACTIONS.md).

## Give your agent a validator

- [MCP server](docs/MCP.md): five tools over local stdio, works in Claude Code,
  Cursor, Gemini CLI, Cline, OpenCode and any MCP host.
- [AI coding agent integrations](docs/integrations/README.md): Claude Code hook,
  Codex hook, OpenCode, Cline, OpenAI Agents SDK, LangChain/LangGraph, CrewAI,
  Google ADK and more — each labelled by mechanism and verification level.
- [Supported CLIs](docs/COMMAND_SPECIFICATIONS.md): git, docker (+ compose),
  kubectl, gh, npm, pnpm, pytest, uv, python (with captured help snapshots).
- [Benchmarks](docs/BENCHMARK.md) and [research](research/report.md): what the
  247-case curated corpus and a 205-case synthetic typo study actually show —
  and what they do not.
- [Comparison with adjacent tools](docs/COMPARISON.md) · [Limitations](site-src/limitations.md)

## Documentation

[Quick start](QUICKSTART.md) · [CLI reference](site-src/cli-reference.md) ·
[Configuration](site-src/configuration.md) · [Examples](site-src/examples.md) ·
[FAQ](docs/FAQ.md) · [Contributing](CONTRIBUTING.md) ·
[Security](SECURITY.md) · [GitHub repository](https://github.com/MajidAsghariTabrizi/cmdproof)
