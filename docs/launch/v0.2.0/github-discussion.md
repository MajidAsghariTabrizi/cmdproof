# GitHub Discussion — v0.2.0 announcement (post in `Announcements`)

> **Posting notes (not part of the post)**
> - Only the repository owner/maintainer should post this, in
>   **Discussions → Announcements** of `MajidAsghariTabrizi/cmdproof`
>   (Discussions are enabled on the repo). GitHub's Acceptable Use Policies
>   (sections 4 Spam and Inauthentic Activity; 10 Advertising on GitHub) apply:
>   keep it to the project's own space, no bulk posting to other repos, no
>   star/engagement incentives.
> - Post after the `v0.2.0` tag and release exist. Link the release; keep the
>   install paths GitHub-based because PyPI publishing is still pending.
> - Pin the discussion if the repo has no "v0.2.0" announcement pinned yet.

**Category:** Announcements

**Title:**

CmdProof 0.2.0 — PR validation reporting (annotations, summary, opt-in comment), changed-only scanning, and MCP included by default

**Body:**

CmdProof 0.2.0 is out. CmdProof is a static type checker for terminal commands:
it validates flags, subcommands, option values and version ranges against
version-aware, evidence-backed specifications and never executes the command it
validates.

**Release:** <!-- link the GitHub release URL after tagging v0.2.0 -->
`https://github.com/MajidAsghariTabrizi/cmdproof/releases/tag/v0.2.0`

## What's new in 0.2.0

### GitHub pull request reporting

The composite Action (`MajidAsghariTabrizi/cmdproof@v0.2.0`) now reports invalid
commands inside pull requests:

- **Inline annotations** for file, line, command, problem, suggested correction
  and evidence.
- A **Markdown job summary** appended to the workflow run.
- An **opt-in single PR comment** (`comment: true`) created or updated via a
  hidden `<!-- cmdproof:pr-summary -->` marker and skipped gracefully on fork
  PRs with a read-only token.
- New inputs: `exclude`, `changed-only`, `severity-threshold`, `annotations`,
  `summary`, `comment`.

```yaml
name: CmdProof
on: [pull_request]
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
          exclude: |
            tests/
            vendor/
          severity-threshold: warning
          comment: true
```

`changed-only: true` computes a diff against the PR base and reports only
occurrences whose starting line is added. The action never executes scanned
commands, never writes to the repository, and never checks out or runs PR code.
Keep `comment` off for the minimal `contents: read` permission set.

### CLI scanner additions

The same behavior is available locally:

```bash
cmdproof scan --github-annotations --github-summary --severity-threshold warning .
cmdproof scan --diff-file pr.diff --exclude 'tests/' .
```

New flags: `--github-annotations`, `--github-summary`, `--github-comment`,
`--diff-file`, `--exclude`, `--severity-threshold`.

### MCP server included by default

`mcp>=2.4,<3` is now a default dependency, so `pip install cmdproof` / a GitHub
install includes the MCP server without extras. The `[mcp]` extra remains as a
compatibility alias. A `server.json` for
`io.github.MajidAsghariTabrizi/cmdproof` is prepared in the repository; official
MCP Registry publication is pending PyPI publication, so it is not listed there
yet.

## Install (not on PyPI yet)

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or: pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or from the v0.2.0 release wheel:
# pip install "cmdproof-0.2.0-py3-none-any.whl[mcp]"
```

Quick checks:

```bash
cmdproof version
cmdproof check "pytest --verbsoe"   # INVALID, suggests --verbose; exit 1
cmdproof list                       # 9 built-in specifications
cmdproof scan .
```

## Honest scope

- Nine built-in CLIs: git, docker (+ compose), kubectl, gh, npm, pnpm, pytest,
  uv, python. Unknown tools are `UNVERIFIED`, never `VALID`.
- Simple POSIX-style commands only. Pipelines, `&&`/`||`, redirections and
  substitutions are `UNSUPPORTED`; PowerShell is not handled.
- `VALID` is not a safety verdict and not execution approval. CmdProof is not a
  sandbox, security scanner or ShellCheck replacement.
- Hooks implement the documented `PreToolUse` schemas and pass automated tests,
  but were not exercised inside a live Claude Code or Codex binary in this
  environment.
- 247/247 agreement is on the curated benchmark corpus only; the 205-mutation
  synthetic study detected 188, with 4 false `VALID` in documented pass-through
  regions. See `benchmarks/reports/REPORT.md` and `research/report.md`.

## What feedback helps most

1. Reproducible false positives/negatives: the command, the CLI version, and
   `--help` output for the subcommand.
2. Problems with the new PR reporting: fork-PR behavior, `changed-only`
   mismatches, annotation formatting, or permission issues.
3. MCP client compatibility reports (host, version, tool call, result).

Full details: `CHANGELOG.md`, `docs/GITHUB_ACTIONS.md`, and `docs/MCP.md`. Thanks
for trying it — I maintain CmdProof and read every issue.
