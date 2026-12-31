# Hacker News submission draft

**Title:** Show HN: CmdProof – validate CLI commands before AI agents run them

**URL:** https://github.com/MajidAsghariTabrizi/cmdproof

**Text (optional first comment):**

Hi HN — I built CmdProof, a local-first "type checker" for terminal commands.

Agents generate commands like `pytest --verbsoe` or `kubectl get pods
--namespce prod`. Those are valid shell and pass ShellCheck, but fail when
executed. CmdProof validates a proposed command against a version-aware
specification of the CLI (captured from real `--help` output) before execution,
and never runs the command itself.

What it does:

- CLI (`cmdproof check/scan/list/inspect`), JSON and SARIF output, exit codes
- MCP server (5 tools, local stdio) using the official Python SDK
- Claude Code and Codex PreToolUse hooks that only ever deny or stay silent —
  never approve; the host's normal approval flow is untouched
- Python SDK + wrappers for OpenAI Agents SDK, LangChain, CrewAI, Google ADK
- GitHub Action + pre-commit hook + repo scanner (READMEs, scripts, workflows)

Design choices worth scrutinising:

- Evidence: built-in specs for git, docker+compose, kubectl, gh, npm, pnpm,
  pytest, uv, python are generated from captured `--help` snapshots that ship in
  the repo. No flag from memory.
- Honesty: unknown tools are UNVERIFIED (not VALID); pipelines/&&/$() are
  UNSUPPORTED; plugins/aliases/package scripts are UNVERIFIED unless a close
  typo of a known name; version mismatches are UNVERIFIED.
- Safety: validation never spawns a process; only an explicit, allowlisted
  `cmdproof specs refresh <tool> --allow-help-probe` runs `<tool> --help` with
  argv arrays, minimal env, timeout and bounded output.
- VALID is not authorization, and CmdProof is not a sandbox or security scanner.

Limitations in v0.1 (also in the docs): simple POSIX commands only, no
PowerShell/Bash compound parsing, partial spec coverage documented per tool,
not published on PyPI yet (install from git via `uv tool install`).

Benchmark: 247 curated cases, currently 100% agreement on that dataset, with
false positives/negatives listed explicitly in the report. I don't claim
universal accuracy — the point of publishing the dataset is that you can attack
it.

There is an adjacent project in the MCP schema space (`cli-schema-mcp`,
Kubernetes-family CLIs) and older tools like ShellCheck/actionlint/halp that
solve neighbouring problems; `docs/BENCHMARK.md` compares them. Feedback and
false-positive reports welcome.
