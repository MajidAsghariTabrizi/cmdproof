# AI agents generate commands that look right and fail. CmdProof checks the CLI contract first.

*Launch article draft — v0.1.0*

Coding agents are very good at writing terminal commands that look plausible:

```bash
pytest --verbsoe
docker compose up --invalid-flag
kubectl get pods --namespce prod
git comit -m "fix"
```

Every one of these is valid shell. Every one fails when executed. The agent
learns about the mistake only after the tool call fails — sometimes after the
command has already started doing something.

ShellCheck does not catch these: it checks the shell language, not the CLI
contract. Completion systems know *some* flags but do not answer "is this exact
invocation valid for the CLI version installed here?". Man pages need a human.

CmdProof is a **type checker for terminal commands**. You give it a proposed
command; it checks the executable, subcommands, options, values, positional
arguments and version compatibility against a verified specification, then
returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with evidence and a
suggested correction. **It never runs the command.**

## A 30-second demo

```console
$ cmdproof check "pytest --verbsoe"
INVALID COMMAND
UNKNOWN_OPTION  unknown option '--verbsoe' for 'pytest'
Invalid option: --verbsoe
Suggested correction: --verbose (confidence: high)
Evidence: Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
Original command was NOT executed.
```

(Real captured output: `assets/terminal-demo.svg`, recording in `assets/demo.cast`.)

## Why it is not a linter, a sandbox or a guesser

Three design choices matter:

1. **Evidence, not memory.** Built-in specs (git, docker + compose, kubectl,
   gh, npm, pnpm, pytest, uv, python) are generated from captured `--help`
   output of real versions and stored with provenance; raw snapshots ship in
   the repository. Curated additions cite official docs.
2. **Honest statuses.** Unknown executables are `UNVERIFIED`, not `VALID`.
   Pipelines, `&&`, redirections, substitutions and `$VAR` return
   `UNSUPPORTED` instead of being silently ignored. Aliases/plugins/package
   scripts (git aliases, gh extensions, docker plugins, `pnpm lint`) are
   `UNVERIFIED` unless they are a clear typo of a known name. Version
   mismatches are `UNVERIFIED` with `VERSION_MISMATCH`.
3. **One engine, every surface.** The same validator backs:
   - a CLI (`check`, `check-argv`, `scan`, `list`, `inspect`, `explain`);
   - an MCP server with five tools over local stdio (`validate_command`,
     `validate_argv`, `scan_script`, `list_supported_commands`,
     `get_validation_explanation`);
   - native pre-execution hooks for Claude Code and OpenAI Codex that only ever
     **deny** or stay silent — never approve;
   - Python SDK wrappers for OpenAI Agents SDK, LangChain, CrewAI and Google
     ADK;
   - a GitHub Action and a pre-commit hook;
   - a repository scanner for READMEs, shell scripts, Makefiles, workflows,
     GitLab CI, Dockerfiles and Compose files.

## It never runs your command

Validation is pure static analysis: a bounded POSIX-style tokenizer and
argv validation, with no subprocess, shell, eval or expansion. The one place
CmdProof can execute anything is an explicit, opt-in, allowlisted help probe:

```bash
cmdproof specs refresh pytest --allow-help-probe
```

It runs `<tool> --version` and `<tool> --help` with an argv array,
`shell=False`, a minimal environment, temporary working directory, timeout with
process-tree kill and bounded output — and caches the local spec and detected
version. Hooks, MCP and CI never trigger it. Even so, the docs say plainly: a
`--help` invocation is not an absolute security guarantee.

And `VALID` is **not** an authorization. Hooks leave the host's normal
permission flow untouched. CmdProof is not a sandbox or security boundary.

## What is in v0.1.0

- `cmdproof` 0.1.0, Python ≥ 3.11, runtime dependencies `pydantic` + `packaging`,
  optional `mcp` extra.
- 9 built-in specs, 247-case benchmark dataset with published metrics and
  latency, 400+ deterministic tests covering parser, validation, security,
  hooks, MCP, CLI and CI surfaces.
- MIT license.

Install from GitHub:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

## What CmdProof is not

It is not the first project in this space (see `docs/BENCHMARK.md` for ShellCheck,
actionlint, halp and the adjacent `cli-schema-mcp`). It is not a ShellCheck
replacement. It does not support PowerShell or Bash compound commands yet. It
does not claim 100% accuracy everywhere — the benchmark reports its false
positives and negatives on a curated dataset and nothing more.

If your agent runs shell commands, try adding one line before execution:

> Validate proposed commands with CmdProof; fix `INVALID`; treat `UNVERIFIED`
> as unverified; never treat `VALID` as approval.

Repository: <https://github.com/MajidAsghariTabrizi/cmdproof>
