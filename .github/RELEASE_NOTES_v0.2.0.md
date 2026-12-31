# CmdProof v0.2.0

**A type checker for terminal commands.** Catch invalid CLI commands before
your AI agent runs them — with pull request annotations, job summaries and
opt-in PR comments.

## Highlights

- **GitHub pull request validation**
  - Inline workflow annotations for invalid commands: file, line, command,
    problem, suggested correction and evidence.
  - Markdown job summaries appended to `$GITHUB_STEP_SUMMARY`.
  - Opt-in PR summary comment (one comment per PR, updated on later pushes via a
    hidden dedupe marker; skipped gracefully when the token is read-only, as on
    fork pull requests).
  - `changed-only: true` scans only lines added relative to the PR base or push
    base commit (`--diff-file` in the CLI).
  - `exclude` path globs, `severity-threshold` (`info` / `warning` / `error`),
    report-only `policy: warn`, and blocking `block-invalid` /
    `block-unverified`.
- **New Action inputs** — `exclude`, `changed-only`, `severity-threshold`,
  `annotations`, `summary`, `comment`. Existing v0.1 inputs keep their behavior;
  `severity-threshold: info` is the v0.1 default.
- **OpenCode and Cline configurations** — new MCP + instruction examples in
  `integrations/opencode/` and `integrations/cline/`, plus integration guides
  under `docs/integrations/`.
- **Documentation** — rewritten README with a real terminal demo
  (`docs/assets/demo.gif`, `demo.svg`, `social-preview.png`),
  `docs/GITHUB_ACTIONS.md`, `docs/COMPARISON.md`, and a public command
  reliability research report under `research/`.
- **Packaging** — PyPI Trusted Publishing workflow prepared
  (`.github/workflows/publish-pypi.yml`, manual `workflow_dispatch`); release
  workflow no longer hardcodes release notes.

## Quick start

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
      - uses: MajidAsghariTabrizi/cmdproof@v0.2.0
        with:
          paths: .
          policy: block-invalid
```

Pull request reporting with opt-in comment:

```yaml
permissions:
  contents: read
  pull-requests: write   # only needed for comment: true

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
          comment: true
```

## Install

v0.2.0 is not yet published to PyPI (publishing is pending owner account setup).
Install from GitHub or from the release wheel:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.2.0"
pip install "cmdproof-0.2.0-py3-none-any.whl[mcp]"
```

## Safety

- CmdProof never executes the commands it validates and never approves execution.
- Scanned command text and paths are escaped before being embedded in workflow
  annotations, Markdown summaries or PR comments.
- PR comments are opt-in, use the job's least-privilege token, and never change
  the scan verdict when permissions are missing.
- `VALID` is not execution approval; CmdProof is not a sandbox or security
  boundary.

## Limitations

- Changed-line filtering uses each command's starting line; multi-line commands
  whose start line is unchanged are not reported in `changed-only` mode.
- Simple POSIX-style commands only; pipelines, `&&`/`||` lists, redirections and
  substitutions return `UNSUPPORTED`.
- Nine built-in CLI specs; unknown executables return `UNVERIFIED`.
- Hooks for Claude Code / Codex are covered by schema tests but were not
  exercised inside live vendor binaries in this environment.

Full changelog: [CHANGELOG.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/v0.2.0/CHANGELOG.md).
