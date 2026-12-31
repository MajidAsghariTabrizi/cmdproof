# GitHub Actions integration

CmdProof ships a composite GitHub Action at the repository root (`action.yml`).
It validates CLI commands in documentation, scripts and CI files **without
executing them**, and can report findings directly inside a pull request.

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
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.0
        with:
          paths: .
          policy: block-invalid
```

That is the whole setup: every invalid command at or above the severity
threshold produces a file/line annotation, a Markdown job summary, and a
non-zero exit that fails the job.

## Inputs

| Input | Default | Description |
|---|---|---|
| `paths` | `.` | Whitespace/newline separated files or directories to scan (relative to the repository root). |
| `policy` | `warn` | `off`, `warn` (report-only, default since v0.3.0), `block-invalid`, or `block-unverified`. |
| `format` | `text` | `text`, `json`, or `sarif`. Annotations are written to stderr for non-text formats so stdout stays machine-readable. |
| `target-version` | *(empty)* | Optional target CLI version used for version-range checks. |
| `python-version` | `3.12` | Python used to install and run CmdProof. |
| `exclude` | *(empty)* | Whitespace/newline separated gitignore-like path globs to skip (for example `docs/generated/ *.generated.md`). |
| `changed-only` | `false` | When `true`, scan only **lines added** relative to the pull request base (or the push base commit). Falls back to scanning all paths with a warning when the base commit cannot be resolved. |
| `severity-threshold` | `info` | Minimum finding severity that counts toward blocking and GitHub reports: `info`, `warning`, or `error`. `info` preserves v0.1 behavior. |
| `annotations` | `true` | Emit GitHub workflow annotations (`::error` / `::warning` / `::notice`) with file, line, command, problem, suggested correction and evidence. |
| `summary` | `true` | Append a Markdown report to `$GITHUB_STEP_SUMMARY`. |
| `comment` | `false` | Opt-in: create or update **one** pull request summary comment. Requires `pull-requests: write`; skipped gracefully when the token is read-only. |

### Migrating from v0.2.0: default policy is now `warn`

The composite Action's default `policy` changed from `block-invalid` to `warn`
(report-only onboarding) in v0.3.0. Workflows that set `policy` explicitly are
unaffected. To keep failing jobs on `INVALID` commands, set it explicitly:

```yaml
- uses: MajidAsghariTabrizi/cmdproof@v0.3.0
  with:
    paths: .
    policy: block-invalid
```

See [`ADOPTION.md`](ADOPTION.md) for the staged evaluation checklist.

## Pull request validation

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
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.0
        with:
          paths: .
          policy: block-invalid
          changed-only: true
          exclude: |
            tests/
            vendor/
          comment: true
```

What happens on a pull request:

1. `changed-only: true` computes `git diff --unified=0` between the PR base
   commit and the checked-out HEAD (no PR code is executed).
2. Only files in the diff are scanned, and only occurrences whose starting line
   is an added line are reported (`filtered_out_not_changed` in JSON counts
   shows how many were skipped). Renamed files use their new path; deleted files
   are ignored.
3. Invalid findings are emitted as workflow annotations, so they appear inline
   in the **Files changed** view and in the job log.
4. A Markdown report is appended to the job summary.
5. With `comment: true`, one comment is created — or updated on later pushes —
   using a hidden `<!-- cmdproof:pr-summary -->` marker to avoid duplicates.
6. Blocking findings fail the step and the job; report-only mode
   (`policy: warn`) never fails.

### Fork pull requests and permissions

- `pull_request` workflows from forks receive a **read-only** `GITHUB_TOKEN`.
  CmdProof handles this: annotations, the summary, and the blocking exit code
  still work, while the opt-in comment is skipped with a warning
  (`pull-requests: write` is not available).
- The action never writes to the repository, never checks out or executes PR
  code, and only sends outbound HTTPS requests when `comment: true`.
- Keep `comment` off (default) if you prefer the minimal permission set
  `contents: read`.

### Report-only mode

```yaml
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.0
        with:
          paths: docs/
          policy: warn
          annotations: true
          summary: true
```

`policy: warn` reports findings without failing the job. Use it for adoption
pilots or documentation with intentional invalid examples.

### Severity thresholds

Findings carry `error`, `warning` or `info` severity. `severity-threshold`
controls which findings count toward blocking and GitHub reports:

- `info` (default): any finding counts (validates the same as v0.1.0).
- `warning`: ignore info-only findings.
- `error`: only error findings (for example `UNKNOWN_OPTION`) block; unverified
  commands (warning severity) are reported only in local output and do not
  fail even under `block-unverified`.

### Uploading SARIF to GitHub code scanning

```yaml
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.0
        with:
          paths: .
          format: sarif
          annotations: false
          summary: false
```

`format: sarif` prints SARIF 2.1.0 to stdout. Write it to a file with a
separate step if you want to upload it with
`github/codeql-action/upload-sarif` (that requires the repository's code
scanning settings to allow it).

## Local equivalent

The action is a thin wrapper around the CLI. Every input maps to `cmdproof scan`:

```bash
# Scan everything
cmdproof scan --policy block-invalid --exclude 'tests/' --exclude '*.generated.md' .

# Scan only lines added since a base commit (same diff logic as changed-only)
git diff --unified=0 --no-color --diff-filter=ACMR origin/main...HEAD -- > pr.diff
cmdproof scan --diff-file pr.diff --policy block-invalid .

# Same flags the action uses for reports (outside GitHub they are safe no-ops)
cmdproof scan --github-annotations --github-summary --severity-threshold warning .
```

Exit codes: `0` clean / valid, `1` blocking invalid findings, `2` blocked
unverified findings, `3` usage or internal error.

## Safety model

- Scanned commands are only ever read as text; CmdProof never executes them.
- Commands and file paths from scanned files are treated as untrusted: they are
  escaped before being embedded in workflow annotations or Markdown reports, and
  cannot break out of code fences or reproduce the comment dedupe marker.
- Sensitive files (`.env*`, keys, credentials) and symlinks are skipped by the
  scanner.
- PR comments are opt-in and use the job's least-privilege `GITHUB_TOKEN`;
  failures are reported as warnings and never change the scan verdict.
- The action installs CmdProof from the pinned action ref (`@v0.3.0`); pin to a
  commit SHA if your policy requires it.

## Notes and limitations

- `exclude` patterns without `/` match a path segment at any depth: `README.md`
  also excludes `examples/demo/README.md`. Prefix with `/` to anchor to the
  repository root (`/README.md`, `/QUICKSTART.md`).
- Changed-line filtering uses the **starting line** of each extracted command.
  A multi-line command whose start line is not part of the diff but whose
  continuation lines are changed is not reported in `changed-only` mode. Run a
  full scan (`changed-only: false`) for release gates.
- Supported command syntax is the same as the rest of CmdProof: simple
  POSIX-style commands; pipelines, lists, redirections and substitutions are
  skipped as `UNSUPPORTED` (not failures).
- The action sets up Python (default 3.12) and installs the action checkout with
  `pip`; it takes ~20–30 seconds on a hosted runner.
- `paths` and `exclude` entries are split on whitespace, so paths containing
  spaces are not supported.
