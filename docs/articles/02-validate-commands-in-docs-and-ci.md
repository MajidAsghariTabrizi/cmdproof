# Validate CLI commands in docs and CI: a GitHub Actions walkthrough with CmdProof

Copy-pasteable commands in a README are a quiet liability. Someone writes
`pytest --verbsoe` in a code block, a reviewer skims it, and months later a
reader (human or agent) copies the line and gets an error. Review catches prose;
it rarely tokenizes every command.

This walkthrough wires **CmdProof 0.2.0** into a repository so invalid CLI
commands in Markdown, shell scripts, Makefiles, GitHub Actions workflows, GitLab
CI, Dockerfiles and Compose files are reported on the pull request that
introduces them — and checked locally with the same engine. CmdProof never
executes the commands it scans. Its GitHub Action is a composite action that
installs CmdProof with `pip` (default Python 3.12, about 20–30 seconds on a
hosted runner) and scans the configured paths.

## 1. Reproduce the scan locally

CmdProof requires Python 3.11+. It is **not on PyPI yet**, so install from
GitHub or a release wheel:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or: pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

Create `sample.md` containing a Markdown block with two broken commands
(`pytest --verbsoe` and `git comit -m "fix"`) and one valid command
(`kubectl get pods --namespace prod`) — the two broken lines land on lines 6 and
7 of the file. Run the scanner:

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

Exit code `1` under the default `block-invalid` policy. With
`--github-annotations`, the same scan also emits workflow commands (one shown):

```console
$ cmdproof scan --github-annotations --no-color sample.md
...
::error file=sample.md,line=6,col=1,title=CmdProof UNKNOWN_OPTION::Command: pytest --verbsoe | Problem: unknown option '--verbsoe' for 'pytest' | Suggested correction: pytest --verbose | Evidence: Verified pytest 9.0.2 command specification (specs/pytest/spec.json)
```

## 2. The minimal workflow

The composite action is used as `MajidAsghariTabrizi/cmdproof@v0.2.0`. With
`comment` left at its default (`false`), it needs only `contents: read`:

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

Every invalid finding at or above the severity threshold produces a file/line
annotation, a Markdown job summary, and a non-zero exit that fails the job.

## 3. Pull request reporting in 0.2.0

The interesting inputs are the ones added in 0.2.0: `exclude`, `changed-only`,
`severity-threshold`, `annotations`, `summary` and `comment`. They are all
optional and all implemented in `action.yml`.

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
          annotations: true
          summary: true
          comment: true
```

Implemented inputs:

| Input | Default | Purpose |
|---|---|---|
| `paths` | `.` | Whitespace/newline separated files or directories to scan |
| `policy` | `block-invalid` | `off`, `warn` (report-only), `block-invalid`, `block-unverified` |
| `format` | `text` | `text`, `json` or `sarif`; annotations go to stderr for non-text formats |
| `target-version` | *(empty)* | Optional target CLI version for version-range checks |
| `python-version` | `3.12` | Python used to install and run CmdProof |
| `exclude` | *(empty)* | Gitignore-like path globs to skip |
| `changed-only` | `false` | Scan only lines added relative to the PR/push base |
| `severity-threshold` | `info` | Minimum severity that counts toward blocking and GitHub reports |
| `annotations` | `true` | Inline workflow annotations |
| `summary` | `true` | Markdown job summary |
| `comment` | `false` | Opt-in single PR comment; needs `pull-requests: write` |

How the PR path behaves, according to `docs/GITHUB_ACTIONS.md`:

1. With `changed-only: true`, the action computes `git diff --unified=0` between
   the PR base commit and the checked-out HEAD; no PR code is executed.
2. Only files in the diff are scanned, and only occurrences whose **starting
   line** is an added line are reported. Renames use the new path; deleted files
   are ignored. If the base cannot be resolved, it scans all paths with a warning.
3. Invalid findings become workflow annotations in the **Files changed** view
   and the job log, and a Markdown report is appended to the job summary.
4. With `comment: true`, one comment is created — or updated on later pushes —
   using a hidden `<!-- cmdproof:pr-summary -->` marker to avoid duplicates.
5. Blocking findings fail the job; `policy: warn` never fails.

### Fork PRs and permissions

Fork PRs get a read-only `GITHUB_TOKEN`: annotations, the summary and the
blocking exit code still work, while the opt-in comment is skipped with a
warning and never changes the verdict. The action never writes to the
repository, never checks out or runs PR code, and only makes an outbound HTTPS
request when `comment: true`.

## 4. Piloting and alternative outputs

For a first rollout, use report-only mode:

```yaml
      - uses: MajidAsghariTabrizi/cmdproof@v0.2.0
        with:
          paths: docs/
          policy: warn
          annotations: true
          summary: true
```

`policy: warn` reports findings without failing the job. The `exclude` and
`severity-threshold` inputs scope noise: `info` (default) lets any finding
count, `warning` ignores info-only findings, and `error` lets only error findings
(for example `UNKNOWN_OPTION`) block. Under `block-unverified`, unverified
commands (warning severity) do not fail once `severity-threshold: error` is set.

For machine-readable output, set `format: json` or `sarif`, or run the CLI in a
separate step:
`cmdproof scan --format sarif . > cmdproof.sarif`. Uploading that file with
`github/codeql-action/upload-sarif` requires the repository's code scanning
settings to allow it.

Locally: `git diff --unified=0 origin/main...HEAD > pr.diff` then
`cmdproof scan --diff-file pr.diff --exclude 'tests/' .`.

## Limitations to plan for

- **Changed-line filtering uses the command's starting line.** A multi-line
  command whose first line is unchanged but whose continuation lines changed is
  not reported in `changed-only` mode. Run a full scan for release gates.
- **Simple POSIX-style commands only.** Pipelines, lists, redirections and
  substitutions are skipped as `UNSUPPORTED` (not failures); PowerShell is not
  handled.
- **`paths` and `exclude` are split on whitespace**, so paths with spaces are
  unsupported.
- **Nine built-in CLIs** (git, docker + compose, kubectl, gh, npm, pnpm, pytest,
  uv, python). Unknown tools, pass-through regions (`docker run IMAGE CMD...`,
  `python -c`, `npm run ... --`) and opaque nodes stay `UNVERIFIED`.
- **Not a safety check.** A `VALID` verdict only means the command matches the
  specification; keep sandboxing, permissions and security scanning.
- **Benchmark scope.** 247/247 agreement is on the maintainer-curated corpus, not
  universal accuracy.
- **Release dependency.** `@v0.2.0` resolves only once the tag exists (pin to a
  commit SHA if required). PyPI publishing is pending; the action installs from
  its own action path.

## Install and source

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof scan --policy block-invalid .
```

Repository: <https://github.com/MajidAsghariTabrizi/cmdproof> · Action inputs
and limitations: `docs/GITHUB_ACTIONS.md` · Changelog: `CHANGELOG.md`.

---

*Disclosure: I maintain CmdProof (MIT) and was not paid to write this article.
The scan and annotation outputs above were captured locally with CmdProof 0.2.0
on Python 3.14.3, Windows 11; workflow snippets use only inputs defined in
`action.yml` as of 0.2.0.*
