---
title: "Your agent's terminal commands look right and fail: introducing CmdProof 0.2"
published: false
description: "A static type checker for terminal commands: validate CLI flags, subcommands and version ranges before execution. v0.2 adds GitHub pull request reporting."
tags: [cli, devtools, ai, opensource]
canonical_url: "" # set this to the original URL if you cross-post to the other platform
cover_image: "https://raw.githubusercontent.com/MajidAsghariTabrizi/cmdproof/main/docs/assets/social-preview.png" # verify the URL resolves after the v0.2.0 push
---

> **Canonical / source note (for the editor, not the reader):** publish this
> article on **one** platform first (Dev.to or Hashnode). If you cross-post it to
> the other, set `canonical_url` to the original URL so search engines see one
> canonical copy. This text is original to CmdProof and has not been published
> elsewhere. Cover asset: `docs/assets/social-preview.png` in the repo (confirm
> it is committed and the URL resolves before publishing).

AI coding agents are good at producing commands that look right. They are much
less reliable at remembering whether `pytest` takes `--verbsoe`, whether
`kubectl get pods` accepts `--namespce`, or whether the flag your README used
last year still exists in the version installed on the machine in front of
them.

The usual failure mode is quiet: the command is valid shell, so nothing warns
anyone before execution. It fails only when the CLI parses its arguments — after
the agent has already spent a tool call, and sometimes after part of the command
has started doing work.

I maintain **CmdProof**, a static type checker for terminal commands. It checks
a proposed command against version-aware, evidence-backed specifications of the
CLI and returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with findings,
evidence and optional suggested corrections. **It never executes the command it
validates and never approves execution.**

## The failure in one command

```console
$ cmdproof check "pytest --verbsoe"
CmdProof 0.2.0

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

Exit code `1` means a blocking invalid finding. The corrected command exits `0`:

```console
$ cmdproof check "pytest --verbose"
CmdProof 0.2.0

VALID COMMAND
...
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: VALID: matches the verified pytest 9.0.2 specification.
...
Original command was NOT executed.
```

(Output shortened for readability; the real command prints the full header and
"Original command was NOT executed.")

Other real examples from the repository:

| Proposed command | Result |
|---|---|
| `kubectl get pods --namespce prod -n prod` | `INVALID` · `UNKNOWN_OPTION` · suggests `--namespace` |
| `git comit -m 'fix'` | `INVALID` · `UNKNOWN_SUBCOMMAND` · suggests `commit` |
| `docker compose up --invalid-flag` | `INVALID` · `UNKNOWN_OPTION` |
| `pytest --verbose` with `--target-version 10.0.0` | `UNVERIFIED` · `VERSION_MISMATCH` |
| `pip install requests` (no spec) | `UNVERIFIED`, never a fake `VALID` |
| `git status && git add .` | `UNSUPPORTED` — validate each simple command separately |

Why not just lint the shell? A shell linter checks the shell language —
quoting, word splitting, portability. CmdProof checks the **CLI contract**:
does this executable have this subcommand, this flag, this value, at this
version? ShellCheck is still useful and CmdProof is not a replacement for it.

## What is new in 0.2.0: pull request reporting

v0.2.0 focuses on CI and code review. The composite GitHub Action
(`MajidAsghariTabrizi/cmdproof@v0.2.0`) now turns invalid CLI commands in
documentation, scripts and CI files into:

- **inline GitHub annotations** (workflow `::error` / `::warning` / `::notice`
  commands with file, line, command, problem, suggested correction and
  evidence),
- a **Markdown job summary** appended to `$GITHUB_STEP_SUMMARY`,
- an **opt-in single PR comment** (`comment: true`) that is created or updated
  using a hidden `<!-- cmdproof:pr-summary -->` marker — skipped gracefully on
  fork PRs where the token is read-only.

New action inputs in 0.2.0: `exclude`, `changed-only`, `severity-threshold`,
`annotations`, `summary` and `comment`. With `changed-only: true`, the action
computes `git diff --unified=0` between the PR base and HEAD and reports only
occurrences whose starting line is an added line. It never executes scanned
commands, never writes to the repository, and never checks out or runs PR code.
The only outbound HTTPS request is the optional PR comment.

A full workflow using only implemented inputs:

```yaml
name: CmdProof PR validation

on:
  pull_request:

permissions:
  contents: read
  pull-requests: write   # only needed when comment: true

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
          exclude: |
            tests/
            vendor/
            *.generated.md
          severity-threshold: warning
          comment: true
```

If you want the smallest permission set, omit `comment` (it defaults to
`false`) and keep only `permissions: contents: read`. For a pilot, `policy:
warn` reports findings without failing the job.

The same logic is available locally:

```bash
cmdproof scan --policy block-invalid .
cmdproof scan --github-annotations --no-color docs/
git diff --unified=0 --no-color --diff-filter=ACMR origin/main...HEAD -- > pr.diff
cmdproof scan --diff-file pr.diff --exclude 'tests/' --severity-threshold warning .
```

Running the scanner on a two-bad-command Markdown file produces real output
like this:

```console
$ cmdproof scan sample.md
CmdProof 0.2.0 — repository scan
Root: .
Policy: block-invalid
INVALID (1 files scanned, 3 candidate commands)

  INVALID     sample.md:6  pytest --verbsoe
      UNKNOWN_OPTION: unknown option '--verbsoe' for 'pytest' -> --verbose
  INVALID     sample.md:7  git comit -m "fix"
      UNKNOWN_SUBCOMMAND: unknown subcommand 'comit' for 'git' -> commit

Counts: invalid=2, occurrences=3, unverified=0, valid=1
Original commands were NOT executed.
```

With `--format json` or `--format sarif`, stdout stays machine-readable and
diagnostics go to stderr.

## Agents can call it before executing

The same deterministic engine backs several integration surfaces:

- **MCP server** — five tools over local stdio (`validate_command`,
  `validate_argv`, `scan_script`, `list_supported_commands`,
  `get_validation_explanation`). Since 0.2.0 the `mcp` dependency is included by
  default (`mcp>=2.4,<3`); the `[mcp]` extra remains as a compatibility alias.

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

- **Claude Code and Codex `PreToolUse` hooks** — `cmdproof hook claude-code`
  and `cmdproof hook codex` return `permissionDecision: "deny"` with a reason
  only for blocked commands, print nothing for valid ones, **never return
  "allow"**, never rewrite commands, and fail open on malformed input. Codex
  requires you to trust hooks via `/hooks`.
- **Framework wrappers** — OpenAI Agents SDK, LangChain/LangGraph, CrewAI and
  Google ADK integration modules, each documented with the version it was
  verified against.
- **Pre-commit hook** — `cmdproof-scan` (`block-invalid`) and
  `cmdproof-scan-strict` (`block-unverified`).

MCP-based hosts (Cursor, Gemini CLI, VS Code, Cline, OpenCode) are labelled
honestly: the agent must call the validation tool. No pre-execution interception
is claimed for them.

## How the specifications stay honest

Nine CLIs are built in: git 2.49.0, docker 29.10.2 (including `docker compose`),
kubectl 1.38.0, gh 2.96.0, npm 11.21.3, pnpm 12.19.0, pytest 9.0.2, uv 0.14.0 and
python 3.14.3, each with a verified version range (for example pytest
`>=8.0,<10`, git `>=2.30,<3`, kubectl `>=1.28,<2`).

Options are generated from captured `--help` snapshots stored in the repository,
or curated from official documentation with the source recorded in the spec's
provenance. No flag is added from memory. The options that are not modelled stay
honestly uncertain: `docker buildx` is opaque, pass-through regions (`python -c`,
`docker run IMAGE CMD...`, `npm run ... --`) are `UNVERIFIED`, and an
out-of-range `--target-version` returns `UNVERIFIED` with `VERSION_MISMATCH`.

## Benchmarks, with the caveats attached

The repository contains two reproducible studies and publishes the mismatches:

- **Curated benchmark:** 247 maintainer-written cases (142 valid, 1
  valid-warning, 55 invalid, 9 unverified, 18 version-mismatch, 22
  unsupported-syntax). On the recorded run (CmdProof 0.2.0, Python 3.14.3,
  Windows), status + finding codes matched expectations **247/247**, with
  suggestion accuracy 19/19 on cases with an expected correction. Warm
  in-process validation averaged 0.447 ms (median 0.307 ms, p95 1.377 ms).
- **Synthetic typo study:** 205 deterministic adjacent-swap mutations of long
  options and subcommands where the mutated token is not a known
  option/subcommand in the pinned spec. **188/205 (91.71%)** were detected with
  the expected finding code, **4 returned `VALID`** in documented pass-through
  regions, 11 returned `UNVERIFIED` under open/opaque policies, and 4 returned
  `INVALID` with a different code or suggestion.

Neither number is a universal accuracy claim. The curated corpus was written by
the maintainer, the synthetic study measures clean single-token typos, no paid
model APIs were used, and no natural agent-output error rate was measured. A
protocol for that study is published but not executed. Run both locally:

```bash
python scripts/run_benchmarks.py
python research/scripts/run_research.py
```

## Installation

CmdProof requires Python 3.11+. **It is not yet published on PyPI**; install
from GitHub or from a downloaded release wheel:

```bash
# isolated CLI tool with MCP support
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"

# or with pipx
pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"

# or with pip
pip install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"

# or from a downloaded v0.2.0 wheel
pip install "cmdproof-0.2.0-py3-none-any.whl[mcp]"

cmdproof version
cmdproof check "pytest --verbsoe"
cmdproof list
```

Runtime dependencies are `pydantic`, `packaging` and (since 0.2.0) `mcp`. No API
keys, no LLM, no telemetry, no network calls during validation.

## Limitations worth knowing before you install

- **Not a sandbox, security scanner or authorization system.** `VALID` means
  the command matches the specification; it does not mean the command is safe.
  CmdProof never approves and never bypasses host permissions. Keep your
  sandbox and approvals.
- **Simple POSIX-style commands only.** Pipelines, `&&`/`||`, redirections,
  substitutions, variable expansion, multi-line shell and PowerShell return
  `UNSUPPORTED`.
- **Nine CLIs, evidence-backed but not exhaustive.** Unknown tools return
  `UNVERIFIED`.
- **Help snapshots were captured on Windows** for the listed versions;
  platform-specific flags elsewhere may differ.
- **Hooks are guardrails, not sandboxes.** They implement the documented
  `PreToolUse` schemas and pass automated tests, but were not exercised inside a
  live Claude Code or Codex binary in this environment.
- **GitHub Action changed-line filtering uses the command's starting line.** A
  multi-line command whose start line is unchanged is not reported in
  `changed-only` mode. `paths` and `exclude` entries are split on whitespace.
- **MCP transport is local stdio only**; there is no remote HTTP transport.
- **Benchmark numbers are corpus-specific**, on one machine.

## Disclosure

I maintain CmdProof (MIT). I was not paid to write this article, and no
third-party product or service is endorsed here. The repository, benchmark
report (`benchmarks/reports/REPORT.md`), research methodology
(`research/methodology.md`), comparison page (`docs/COMPARISON.md`) and issue
tracker are public:

- Repository: https://github.com/MajidAsghariTabrizi/cmdproof
- Releases: https://github.com/MajidAsghariTabrizi/cmdproof/releases
- Docs site: https://majidasgharitabrizi.github.io/cmdproof/

If CmdProof flags something that is actually valid, or misses something that is
invalid, a minimal reproduction with the CLI version and `--help` output is the
most useful feedback.
