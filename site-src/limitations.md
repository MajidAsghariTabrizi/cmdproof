# Limitations

CmdProof is deliberately conservative and small. Know what it does **not** do.

## Not a sandbox or security system

- CmdProof is **not** a sandbox, security scanner, policy engine or authorization
  system. `VALID` means "matches the verified specification"; it does not mean
  the command is safe and never approves execution or bypasses host permissions.
- Hooks are guardrails: they only deny or stay silent. They do not replace host
  sandboxes, approvals or user review.

## Parser scope

- Only **simple POSIX-style commands** are parsed. Pipelines, `&&`/`||` lists,
  redirections, substitutions, expansions, multi-line shell and PowerShell return
  `UNSUPPORTED`. Validate each simple command separately.
- Shell builtins and ubiquitous utilities are skipped by the repository scanner;
  it targets CLIs with specifications.

## Specification coverage

- Nine CLIs are built in: git, docker (+ compose), kubectl, gh, npm, pnpm, pytest,
  uv and python (plus wrappers `env`, `sudo`, `command`, `time`, `nohup`,
  `timeout` and leading `VAR=value`).
- Pass-through regions (`docker run IMAGE COMMAND...`, `docker exec`,
  `python -c/-m/script`, `uv run`, `pnpm dlx`, npm/pnpm `--` script arguments)
  return `UNVERIFIED`.
- Open policies (git aliases and external commands, gh extensions, npm/pnpm
  config keys and scripts) and opaque nodes (`docker buildx`) return `UNVERIFIED`.
- Unknown executables return `UNVERIFIED`; CmdProof never guesses.
- Out-of-range target versions return `UNVERIFIED` + `VERSION_MISMATCH`.
- Help snapshots were captured on Windows for the listed versions;
  platform-specific flags elsewhere may differ.

## Integrations

- Claude Code and Codex hook handlers implement the documented `PreToolUse`
  schemas and pass automated schema tests; they were **not exercised inside live
  vendor binaries in this environment**. Codex requires trusting hooks via
  `/hooks`. Only `Bash` tool calls are validated.
- Cursor, Gemini CLI, VS Code, OpenCode and Cline integrations are MCP-based
  configuration examples: the agent must call the tools; no pre-execution
  interception is claimed, and they were not live-tested inside those
  applications here.
- Framework wrappers (OpenAI Agents SDK 0.30.0, LangChain 1.9.8, CrewAI 1.15.56,
  Google ADK 2.17.1) are tested against those versions; pin versions in
  production.
- MCP transport is local stdio only; no remote HTTP transport.

## GitHub Action

- `changed-only` filtering uses each command's starting line; a multi-line
  command whose start line is unchanged is not reported. Run a full scan for
  release gates.
- PR comments are opt-in and skipped on read-only tokens (for example fork pull
  requests). `paths` and `exclude` are split on whitespace, so paths containing
  spaces are not supported.
- The action installs CmdProof from the pinned ref with pip and takes roughly
  20–30 seconds on a hosted runner.

## Benchmarks and research

- The 247-case benchmark corpus and the 205-case synthetic mutation study measure
  agreement on curated/synthetic inputs, not universal accuracy or naturally
  occurring agent error rates.
- No natural agent-output study has been executed yet; the protocol is in
  [research/methodology.md](research/methodology.md).

## Distribution

- CmdProof is not yet published on PyPI or npm. Install from GitHub or release
  artifacts. The PyPI Trusted Publishing workflow is prepared but requires owner
  account configuration.
