# Changelog

All notable changes to CmdProof are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) with 0.x releases treating the public
output schema as versioned separately (`schema_version: "1"`).

## [Unreleased]

### Added

- Regression tests for quoted Git paths, timestamped headers, CRLF hunks
  and binary sections in changed-line scans.
- `cmdproof scan --format markdown` emits the existing bounded, escaped scan
  summary to stdout for any CI platform, without requiring GitHub settings or
  changing policy exit codes.
- **Browser playground** at the documentation site (`/playground/`): runs the
  real CmdProof `validate_command` engine via Pyodide in a Web Worker, with no
  install, no command retention and no execution. Includes presets, suggested
  corrections and conversion links.
- **Gemini CLI extension**: `gemini-extension.json` at the repository root plus
  `GEMINI.md` validation instructions, so the repository can be installed with
  `gemini extensions install https://github.com/MajidAsghariTabrizi/cmdproof`.
  Not live-tested inside the Gemini CLI binary in this environment; the MCP
  command it launches was verified locally over stdio.
- **Documentation**: Docker CLI documentation case study
  (`docs/articles/05-two-broken-docker-cli-examples.md`), command guides for
  Docker, kubectl, Git and pytest, and an articles index page.
- Regression pins for the Docker `plugin set` subcommand mistake and the
  `docker image --platform=...` open-policy behavior (the latter stays
  `UNVERIFIED` by design).

## [0.2.0] - 2026-12-31

Pull request validation and reporting.

### Added

- **GitHub pull request reporting**
  - `cmdproof scan --github-annotations` emits GitHub Actions workflow
    annotations (`::error` / `::warning` / `::notice`) with file, line, command,
    problem, suggested correction and evidence.
  - `cmdproof scan --github-summary` appends a Markdown report to
    `$GITHUB_STEP_SUMMARY`.
  - `cmdproof scan --github-comment` (opt-in) creates or updates a single pull
    request comment using a hidden `<!-- cmdproof:pr-summary -->` dedupe marker.
    Read-only tokens (fork pull requests, missing `pull-requests: write`) are
    skipped with a warning and never change the scan verdict.
  - `cmdproof scan --diff-file PATH` (or `-` for stdin) parses a unified diff
    (`git diff --unified=0`) and reports only occurrences on added lines
    (`filtered_out_not_changed` in JSON counts). Renames use the new path;
    deleted files are ignored.
  - `cmdproof scan --exclude GLOB` (repeatable) skips gitignore-like path globs
    (`docs/`, `**/guide.md`, `*.generated.md`).
  - `cmdproof scan --severity-threshold info|warning|error` controls which
    findings count toward blocking and GitHub reports (default `info` preserves
    v0.1 behavior).
  - Untrusted command text and file paths are escaped before being embedded in
    workflow commands or Markdown; scanned content cannot break out of code
    fences or reproduce the dedupe marker.
- **GitHub Action inputs** — `exclude`, `changed-only`, `severity-threshold`,
  `annotations`, `summary`, `comment`; action logic moved to
  `scripts/action_scan.sh` and covered by automated tests (including changed-only
  against a real temporary git repository).
- **Docs and integrations** — `docs/GITHUB_ACTIONS.md`,
  `docs/integrations/*` pages, `docs/COMPARISON.md`, integration configs for
  OpenCode and Cline, GitHub PR workflow `.github/workflows/cmdproof-pr.yml`.
- **Packaging** — `publish-pypi.yml` Trusted Publishing workflow
  (workflow_dispatch, OIDC, environment `pypi`), version single-source test.

### Changed

- `mcp>=2.4,<3` is now a default dependency so `pip install cmdproof` and
  `uvx cmdproof mcp serve` include the MCP server without extras (the `[mcp]`
  extra remains as a compatibility alias). Release workflow uses tag-specific
  notes when present and otherwise GitHub's generated release notes.
- Version bumped to 0.2.0. Added the MCP Registry ownership marker
  (`mcp-name`) to the README and a validated `server.json` metadata file.

## [0.1.0] - 2026-12-31

First public alpha release.

### Added

- **Core validation engine**
  - Static POSIX-style simple-command parser (quotes, escapes, `--`, short
    option bundles, `--option=value`). Pipelines, command lists, redirections,
    substitutions, variable expansion and multi-line input are reported as
    `UNSUPPORTED` instead of being silently ignored.
  - Structured argv validation (`validate_argv` / `check-argv`).
  - Version-aware command specifications for **git, docker (incl. docker
    compose), kubectl, gh, npm, pnpm, pytest, uv and python** with evidence
    provenance and raw help snapshots under `specs/<tool>/help/`.
  - Findings with codes, severity, confidence, evidence source and suggested
    corrections: `UNKNOWN_OPTION`, `UNKNOWN_SUBCOMMAND`, `MISSING_OPTION_VALUE`,
    `INVALID_OPTION_VALUE`, `INVALID_ARGUMENT_VALUE`, `UNEXPECTED_ARGUMENT`,
    `MISSING_REQUIRED_ARGUMENT`, `DUPLICATE_CONFLICT`, `DEPRECATED_OPTION`,
    `DEPRECATED_SUBCOMMAND`, `VERSION_MISMATCH`, `UNVERIFIED_COMMAND`,
    `UNSUPPORTED_SYNTAX`, `UNKNOWN_COMMAND`.
  - Known wrapper handling for `env`, `sudo`, `command`, `time`, `nohup` and
    `timeout`, plus leading `VAR=value` assignments.
  - Conservative edit-distance suggestions (single unambiguous best candidate).
  - `UNVERIFIED` for unknown executables or constructs outside the verified
    specification. Validation never executes the command.
- **CLI** — `cmdproof check`, `check-argv`, `scan`, `list`, `inspect`,
  `specs refresh --allow-help-probe`, `cache info|clear|path`, `explain`,
  `mcp serve`, `hook`, `init`, `version`; text, JSON and SARIF 2.1.0 output;
  stable exit codes (0/1/2/3).
- **Repository scanner** — static extraction from Markdown code blocks, shell
  scripts, Makefiles, GitHub Actions workflows, GitLab CI, Dockerfiles and
  Compose files. No execution; symlink/sensitive/oversized file handling.
- **MCP server** (official `mcp` Python SDK, `MCPServer`, stdio transport) with
  five tools: `validate_command`, `validate_argv`, `scan_script`,
  `list_supported_commands`, `get_validation_explanation`.
- **Explicit help probe (Mode B)** — allowlisted tools only, `shell=False`,
  minimal environment, temporary working directory, timeout with process-tree
  kill, bounded output, cached local specification + detected version.
- **Native pre-execution hooks** — Claude Code and OpenAI Codex `PreToolUse`
  handlers following the documented hook JSON schemas. Valid commands produce
  no decision (never an approval); blocking follows the configured policy.
- **Framework wrappers** — OpenAI Agents SDK (`FunctionTool`), LangChain
  (`StructuredTool`), CrewAI (`BaseTool` + MCP client verified), Google ADK
  (`FunctionTool` + `McpToolset` verified).
- **CI / hooks** — composite GitHub Action (`action.yml`),
  `.pre-commit-hooks.yaml`, example workflows and configs.
- **Guided setup** — `cmdproof init` plans config changes, prints diffs, backs
  up existing files and requires confirmation; never overwrites existing keys.
- **Docs and assets** — README, architecture, threat model, benchmark,
  integration guides, command specification guide, FAQ, SVG visual identity,
  asciinema demo recording script.
- **Tests** — deterministic unit, security, hook and integration suites,
  including fake-executable sentinel tests proving no command execution.
- **Benchmarks** — 247-case curated dataset with accuracy, precision/recall,
  latency and cache reporting (`benchmarks/reports/REPORT.md`).

### Known limitations

- Only simple POSIX-style commands are parsed; pipelines, chained commands,
  redirections, substitutions and scripting constructs return `UNSUPPORTED`.
- PowerShell, cmd.exe and Bash-specific syntax are not parsed in v0.1.
- Modelling is deep for common workflows but not exhaustive for every flag of
  every subcommand; see each spec's provenance notes and `docs/FAQ.md`.
- `git` aliases, external `git-<cmd>` commands, gh extensions, docker plugins
  and pnpm package scripts are reported as `UNVERIFIED` rather than guessed.
- Remote MCP transports (Streamable HTTP / SSE) are not implemented in v0.1.
- No PyPI/npm publication is performed by this release; install from GitHub.
