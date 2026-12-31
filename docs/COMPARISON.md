# How CmdProof compares with other tools

CmdProof is a **static type checker for terminal commands**. It checks whether a
command's flags, subcommands, option values and argument shape match
evidence-backed specifications for a specific version of a CLI. It does not run
the command it validates and it never approves execution.

*Data on this page was verified on **2026-12-31** from the public sources linked
under [Sources](#sources-verified-2026-12-31). Star and download counts change;
they are adoption signals, not quality ratings. CmdProof is an early-stage
project, and other tools listed here are more mature in their own areas.*

## What CmdProof does

- Validates simple CLI commands against **nine built-in, versioned
  specifications**: `git`, `docker` (including `docker compose`), `kubectl`,
  `gh`, `npm`, `pnpm`, `pytest`, `uv` and `python`, with wrapper handling for
  `env`, `sudo`, `command`, `time`, `nohup`, `timeout` and leading `VAR=value`.
  Options come from captured `--help` snapshots or curated official docs
  recorded in each spec's provenance.
- Returns one of four statuses: `VALID`, `INVALID`, `UNVERIFIED` or
  `UNSUPPORTED`, with structured findings that can include a finding code, the
  offending token, a suggested correction with confidence, and the evidence
  reference.
- Is **static by default**: validation runs no subprocess, shell, eval or
  network call. Unknown tools return `UNVERIFIED`; shell syntax outside a
  simple command (pipes, `&&`, redirections, substitutions) returns
  `UNSUPPORTED`. An explicit, allowlisted `--allow-help-probe` mode exists for
  refreshing a spec from `<tool> --help` when a maintainer asks for it.
- Uses one engine across surfaces: CLI, MCP server, native hooks for Claude
  Code and OpenAI Codex, MCP configuration for other hosts, GitHub Action,
  pre-commit hook, Python API, and wrappers for LangChain/LangGraph, CrewAI,
  OpenAI Agents SDK and Google ADK.
- Emits text, JSON and SARIF.
- Is MIT-licensed.

## At a glance

| Tool (license) | Main job | Checks CLI flags/subcommands against versioned specs? | Shell syntax analysis | Executes input? | Correction suggestions | Main surfaces |
|---|---|---|---|---|---|---|
| **CmdProof** (MIT) | Static CLI-contract validation for agents and developers | **Yes** — 9 developer CLIs, version ranges; `UNVERIFIED` outside scope | Simple POSIX commands only; complex syntax → `UNSUPPORTED` | **No** | Yes, with confidence; never auto-applied | CLI, MCP, hooks, CI, pre-commit, Python API |
| **cli-schema-mcp** (Apache-2.0) | MCP server exposing version-pinned CLI flag schemas | **Yes** — 8 Kubernetes/OpenShift-family CLIs; caller passes tool + version | Token-based flag checks; no shell AST validation observed | Not for `validate_command`; separate `detect_version` tool runs the CLI version command | No (returns error list; points agent to `get_flags`) | MCP (+ OCI schema artifact) |
| **ShellCheck** (GPL-3.0) | Static analysis of shell scripts | No — shell language, not per-CLI flags | Yes — sh/bash/dash/ksh/busybox scripts | No | Lint diagnostics with fix-oriented advice | CLI, editors, CI, online playground |
| **shfmt** (BSD-3-Clause) | Shell parser, formatter, interpreter | No | Yes — POSIX shell, Bash, Zsh, mksh | No (optional interpreter mode) | Formatting rewrites | CLI, Go library, editors |
| **bashate** (Apache-2.0) | Bash style checker ("pep8 for bash") | No | Bash scripts (style checks) | No | Style findings | CLI, CI |
| **checkbashisms** (GPL-2+, Debian devscripts) | Checks `/bin/sh` scripts for bashisms | No | POSIX sh portability checks | No | Warnings | CLI, Debian packaging/lint |
| **explainshell** (GPL-3.0) | Explains arguments using man pages | No — explanation, not a verdict | Parses with `bashlex`; distro man-page sets | No | None | Website, self-hosted |
| **tldr-pages** (CC-BY-4.0 content / MIT scripts) | Community cheat sheets with examples | No | n/a | No | None | Many CLI/web clients |
| **Fig completion specs / Amazon Q Developer CLI** (MIT / Apache-2.0), **inshellisense** (MIT), **carapace** (Apache-2.0 / MIT) | Declarative completion specs and multi-shell completion engines | No — completion candidates only | Interactive shell completion | No | Token/argument suggestions | Terminal, shells, IDEs |
| **clap** (MIT/Apache-2.0), **Click** (BSD-3-Clause), **Cobra** (Apache-2.0) | CLI frameworks that generate completions/man pages from an app's own definition | No — single-app definitions | n/a | No | Generated help/completions | Build tooling, docs |
| **OpenAI Codex `execpolicy`** (Apache-2.0) | Starlark rules for allow/prompt/forbid by command prefix | No — policy matching, not flag validity | Token-prefix matching | No | Optional justification text | Codex CLI |
| **Claude Code permissions, hooks, sandboxing** (proprietary product) | Allow/ask/deny rules, `PreToolUse` hook decisions, OS-level Bash sandbox | No — policy and containment | Host handles shell; hooks receive the command string | Runtime policy/sandbox | Denial reasons via hooks | Claude Code |
| **Safecmd** (Apache-2.0) / **Vetol** (MIT) | Allow/deny-list command checkers | No — user-defined policy, not per-CLI versioned flag sets | AST-based (shfmt parser / Bash AST) | `validate()` no; `safe_run` executes allowed commands | None (deny messages) | Python API (Safecmd); CLI for agent hooks (Vetol) |
| **shellfirm** (Apache-2.0) / **Tirith** (AGPL-3.0) | Safety guardrails / terminal security | No | Pattern/security analysis | Runtime interception | Safer alternatives (shellfirm) | Shell hooks, CLI |
| **MCP Inspector** (MIT→Apache-2.0), **Snyk Agent Scan** (Apache-2.0), **Cisco AI Defense MCP Scanner** (Apache-2.0) | Debug/test or security-scan MCP servers and agents | No — about MCP servers, not CLI commands | n/a | Connects to/scans servers | Findings/reports | npm/CLI/GUI/CI |

## Where other tools are the better choice

- **Shell-language problems** (quoting, word splitting, portability, subtle
  pitfalls) → **ShellCheck** (and `shfmt`/`bashate`/`checkbashisms` for
  formatting, style and POSIX portability). A shell linter should still be part
  of your CI and editor setup; CmdProof checks a different layer.
- **Understanding a command or learning examples** → **explainshell**,
  **tldr** clients and man pages. CmdProof tells you a flag is wrong; it is not
  a command explainer.
- **Kubernetes/OpenShift-family flag catalogs over MCP** →
  **cli-schema-mcp**, which covers 8 infrastructure CLIs across multiple pinned
  versions and can serve its catalog from an OCI artifact. If your agents work
  mainly with those CLIs and you want an MCP-only schema service, it is the
  closer fit. CmdProof's focus is developer-workflow CLIs (git, docker, gh,
  npm, pnpm, pytest, uv, python) and enforcement surfaces beyond MCP.
- **Policy and containment** (allow/deny lists, risky-command interception,
  sandboxing) → Claude Code permissions/sandbox, Codex `execpolicy`,
  **shellfirm**, **Tirith**, **Safecmd**, **Vetol**, **Sage**, **ShellGuard**.
  CmdProof only reports whether a command is syntactically valid for the CLI;
  `VALID` does not mean safe, and CmdProof never decides whether to execute.
- **MCP server security and debugging** → **MCP Inspector**, **Snyk Agent
  Scan**, **Cisco AI Defense MCP Scanner**. CmdProof is an MCP server, not an
  MCP scanner.

## What CmdProof adds

- **CLI contract, not shell syntax.** It rejects `pytest --verbsoe` (with a
  `--verbose` suggestion) or `docker compose up --invalid-flag` with a specific
  finding, while a shell linter sees valid shell in both commands.
- **Version-aware with honest uncertainty.** Specs record the tested version,
  verified range and provenance; out-of-range versions yield
  `UNVERIFIED`/`VERSION_MISMATCH`, unsupported tools yield `UNVERIFIED`, and
  complex shell syntax yields `UNSUPPORTED` instead of a guessed result.
- **Never executes what it validates.** Validation is static; refreshing a spec
  by running `--help` is an explicit maintainer-only opt-in.
- **One engine, many integration points.** CLI, MCP, pre-execution hooks,
  GitHub Action, pre-commit and a Python API all return the same structured
  findings (text, JSON or SARIF).
- **Published benchmark with scope.** The repository includes a curated
  247-case benchmark and a regenerated report (`benchmarks/reports/REPORT.md`)
  that states agreement with that corpus and reports false positives/negatives
  explicitly rather than claiming universal accuracy.

## Honest limitations

- **Nine built-in CLIs**, not every CLI. Unknown tools return `UNVERIFIED`.
- **Simple POSIX commands only.** Pipelines, `&&`/`||` lists, redirections,
  command substitutions and multi-line snippets return `UNSUPPORTED`; validate
  each simple command separately. (ShellCheck and AST-based policy tools cover
  those constructs.)
- **No execution, no safety verdict.** CmdProof is not a sandbox, not a
  security scanner and not a permission system. A valid command can still be
  dangerous or semantically wrong.
- **Static validation has limits.** Some CLIs have opaque subsystems (for
  example `docker buildx` in the current spec is `UNVERIFIED`), and benchmark
  results describe the curated corpus on the recorded environment, not
  universal accuracy.
- **Early-stage project.** CmdProof is new and its adoption is currently small
  compared with ShellCheck, tldr or MCP Inspector. The closest adjacent
  project we found for version-pinned flag validation is `cli-schema-mcp`
  (Apache-2.0, created October 2026); we are not aware of another tool that
  combines CmdProof's developer-CLI coverage, evidence model and integration
  surfaces, but this is not a claim of being first or unique.

## Sources (verified 2026-12-31)

- CmdProof repository, README, `benchmarks/reports/REPORT.md`, `SECURITY.md`,
  `docs/COMMAND_SPECIFICATIONS.md`: <https://github.com/MajidAsghariTabrizi/cmdproof>
- ShellCheck: <https://github.com/koalaman/shellcheck>, man page
  <https://raw.githubusercontent.com/koalaman/shellcheck/master/shellcheck.1.md>,
  downloads <https://pypistats.org/packages/shellcheck-py>
- cli-schema-mcp: <https://github.com/tosin2013/cli-schema-mcp> (README and
  `cli_schema_mcp/src/tools/` source)
- shfmt / mvdan.cc/sh: <https://github.com/mvdan/sh>
- bashate: <https://github.com/openstack/bashate>; checkbashisms:
  <https://manpages.debian.org/unstable/devscripts/checkbashisms.1.en.html>
- explainshell: <https://github.com/idank/explainshell>, <https://explainshell.com/>
- tldr-pages: <https://github.com/tldr-pages/tldr>
- Fig / Amazon Q Developer CLI: <https://github.com/withfig/autocomplete>,
  <https://github.com/aws/amazon-q-developer-cli>; inshellisense:
  <https://github.com/microsoft/inshellisense>; carapace:
  <https://github.com/carapace-sh/carapace-bin>
- clap: <https://github.com/clap-rs/clap>; Click:
  <https://github.com/pallets/click>; Cobra: <https://github.com/spf13/cobra>
- OpenAI Codex execpolicy: <https://developers.openai.com/codex/exec-policy>
- Claude Code hooks/permissions/sandboxing:
  <https://code.claude.com/docs/en/hooks>,
  <https://code.claude.com/docs/en/permissions>,
  <https://code.claude.com/docs/en/sandboxing>
- Safecmd: <https://github.com/AnswerDotAI/safecmd>; Vetol:
  <https://github.com/tf63/vetol>; shellfirm:
  <https://github.com/kaplanelad/shellfirm>; Tirith:
  <https://github.com/sheeki03/tirith>; Sage:
  <https://github.com/gendigitalinc/sage>; ShellGuard:
  <https://github.com/fawdyinc/shellguard>
- MCP Inspector: <https://github.com/modelcontextprotocol/inspector>; Snyk
  Agent Scan: <https://github.com/snyk/agent-scan>; Cisco AI Defense MCP
  Scanner: <https://github.com/cisco-ai-defense/mcp-scanner>
