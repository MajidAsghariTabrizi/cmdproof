# Changelog

All notable changes to CmdProof are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) with 0.x releases treating the public
output schema as versioned separately (`schema_version: "1"`).

## [Unreleased]

### Added

- Runnable third-party adapter example with an installable Hello CLI package,
  verified command specification and offline walkthrough.

## [0.3.1] - 2027-01-01

Correction API, in-memory scanning, and a refreshed presentation.

### Added

- `cmdproof.build_correction()` (also exported from `cmdproof.api`) returning a
  typed `CorrectionPlan` (`correction_schema: "cmdproof-correction-v1"`):
  deterministic single-token replacements for high-confidence suggestions,
  static re-validation after each step, review-only options for medium/low
  confidence or ambiguous suggestions, the preserved original command, and
  `original_command_executed: false`. JSON Schema:
  `schemas/correction-plan.schema.json`.
- `cmdproof.scan_text(text, filename=..., policy=...)` (also in
  `cmdproof.api`): scans in-memory Markdown, shell, YAML, Dockerfile or compose
  text with the same extractors and validator as `cmdproof scan`, without
  touching the filesystem. Used by the browser Report card via Pyodide.
- Playground correction plan powered by the real `build_correction` engine in
  the browser: explicit diff, confidence, specification version, review-only
  options, copy button and re-validation.
- `docs/PYTHON_API.md`: public Python API reference.

### Fixed

- `cmdproof explain` catalog examples now reproduce their finding codes (PR
  #18 by @cdszz, with a parametrized test).
- PyPI long description refreshed from the current README (PyPI install
  commands and current status instead of the v0.3.0 tag-time text).

### Changed

- Current-facing docs, action examples and manifests reference v0.3.1.

## [0.3.0] - 2026-12-31

Reliability, adoption-safe defaults and distribution.

### Added

- **Command specification coverage** with upstream provenance:
  - `git notes` subcommands (`add`, `append`, `copy`, `edit`, `list`, `merge`,
    `prune`, `remove`, `show`, `get-ref`), shared `rev-list` revision options,
    `gc --no-prune`, `ls-remote --heads`, `blame -C/-M` optional repeatable
    values, `rev-parse` and `for-each-ref --sort -committerdate` dash values,
    and a corrected `git remote set-url` positional arity.
  - `docker build` documented buildx flags (`--load`, `--progress`, `--push`,
    `--output`, `--secret`, `--ssh`, `--cache-to`, `--attest`, ...),
    `docker run/create --net` hidden alias, `docker port` optional
    `[PRIVATE_PORT[/PROTO]]`, and hidden deprecated
    `docker compose build --force-rm/--no-rm` (Compose v5.8.1).
  - `kubectl` subcommand aliases parsed from help (`kubectl create deploy`),
    `proxy --accept-hosts` default values containing colons, and pflag
    `--flag=true|false` boolean literals across docker/kubectl/gh.
  - `npm` config shorthands (`--ws`, `-d`/`--verbose`/`--quiet`/`--silent`,
    `--porcelain`, `--desc`, `--reg`, `--iwr`), `--prefix` global config
    placement and `--message`/`-m`.
  - `uv` hidden flags and aliases from uv 0.14.0 clap definitions
    (`--preview`, `--preview-features`, `--no-installer-metadata`, `--pre`,
    `--dev`, `--from`, `--upgrade-package`, `--pin-python`, `--no-editable`,
    `--constraint`/`--override`/`--build-constraint`, `--force-reinstall`,
    repeatable `--bump` with `component=value`).
  - `pnpm` boolean `--flag=true|false` / `--no-flag` literals and the `pm`
    built-in escape-hatch subcommand.
- **Validation engine**
  - Ancestor command-group options are inherited by leaf subcommands (e.g.
    `gh pr create --repo`).
  - `--help`/`-h` short-circuit help invocations without requiring positionals
    (`docker run --help`, `kubectl explain --help`).
  - Dash-leading option values for options declared with
    `value_may_start_with_dash`, negation of optional-value options, and
    open-policy short-option handling.
  - `external_subcommands` spec flag: unknown top-level `gh` subcommands are
    reported as UNVERIFIED (extensions) while nested groups stay strict.
  - Single-edit suggestions are only high-confidence above 80% string
    similarity, so low-similarity suggestions (e.g. `pnpm jest`→`test`,
    `git clear`→`clean`) no longer escalate an open-policy unknown
    subcommand/option to blocking INVALID (reported UNVERIFIED with a
    medium-confidence suggestion); close typos such as `instal`→`install` or
    `imerge`→`merge` remain INVALID.
  - Option-less command groups no longer receive an implicit open option
    policy, so the documented `docker image --platform=... --force alpine`
    error in docker/cli docs is now detected as INVALID.
- **pytest plugin awareness**
  - Shipped extension profiles for common `pytest-xdist` and `pytest-cov`
    options (transcribed from upstream plugin sources at pinned commits).
  - Repository-level plugin context detection (`pytest_addoption`,
    `pytest_plugins = ...`, `[pytest11]`) makes unknown pytest options
    UNVERIFIED instead of INVALID for plugin-using projects; override with
    `cmdproof check --extension-context` or `cmdproof scan --extension-context`.
- **Scanner and parser**
  - Console snippets no longer extract program output (npm/pnpm/yarn log
    prefixes, aligned `Key:   value` labels, column tables) or indented
    captured help text as commands.
  - Template placeholders (`{{...}}`) are skipped with an explicit
    `placeholder-template` reason (`counts.skipped_placeholder`).
  - PowerShell stop-parsing (`--%`) and template placeholders return
    UNSUPPORTED instead of being validated as flags/args.
  - `cmdproof scan` reports extension-context detection in `counts`.
- **Adoption-safe defaults**
  - The GitHub Action default `policy` is now `warn` (report-only onboarding)
    for v0.3.0. Existing workflows that set `policy` explicitly are unchanged;
    set `policy: block-invalid` to fail jobs on INVALID commands. See
    `docs/ADOPTION.md`.
- **Release consistency and reliability reporting**
  - `scripts/check_release_consistency.py` validates version metadata across
    `pyproject.toml`, `_version.py`, `server.json`, `gemini-extension.json`,
    `CITATION.cff`, `action.yml`, `CHANGELOG.md`, release notes and workflows,
    and runs in CI.
  - Versioned reliability datasets and a public `/reliability/` dashboard on
    the documentation site.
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
  `docker image --platform=... --force alpine` documentation error, which is
  now detected as `INVALID` (previously `UNVERIFIED`).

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
