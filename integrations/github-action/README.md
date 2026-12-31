# GitHub Action

The composite action lives at the repository root (`action.yml`), so it is
referenced as:

```yaml
name: CmdProof
on:
  pull_request:

permissions:
  contents: read

jobs:
  command-validation:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - name: Validate commands
        uses: MajidAsghariTabrizi/cmdproof@v0.3.0
        with:
          paths: |
            README.md
            scripts/
            .github/workflows/
          policy: block-invalid      # off | warn | block-invalid | block-unverified
          format: text               # text | json | sarif
          # target-version: "9.0.2"
          # python-version: "3.12"
          # exclude: |
          #   vendor/
          #   *.generated.md
          # changed-only: true
          # severity-threshold: info # info | warning | error
          # annotations: true
          # summary: true
          # comment: true            # opt-in, needs pull-requests: write
```

Pin a released tag (`v0.3.0`). `@v1` is reserved for a future stable major
release; only tags that exist may be referenced.

## What it does

1. `actions/setup-python@v7` with `python-version` (default 3.12).
2. Installs CmdProof from the action checkout (`pip install ${{ github.action_path }}`).
3. Runs `scripts/action_scan.sh`, which invokes
   `python -m cmdproof.cli scan --policy <policy> --format <format> [--target-version V] [--exclude GLOB]... [--diff-file pr.diff] [--severity-threshold T] [--github-annotations] [--github-summary] [--github-comment] <paths...>`.

Exit codes: `0` valid/clean, `1` blocking INVALID findings, `2` blocked
UNVERIFIED under `block-unverified` (or missing), `3` usage/internal error.
The step fails on non-zero exit so the job fails.

Inputs are passed through environment variables and parsed in bash; no user
input is interpolated into a shell command string.

## Pull request reporting

- **Annotations** (`annotations: true`, default): inline `::error` / `::warning`
  annotations with file, line, problem and suggested correction.
- **Job summary** (`summary: true`, default): Markdown report appended to
  `$GITHUB_STEP_SUMMARY`.
- **PR comment** (`comment: true`, opt-in): one comment per PR, updated on
  subsequent pushes via a hidden `<!-- cmdproof:pr-summary -->` marker. Needs
  `pull-requests: write`; for read-only tokens (fork PRs) it is skipped with a
  warning and never changes the scan verdict.
- **Changed lines** (`changed-only: true`): computes `git diff --unified=0`
  from the PR base SHA (or push base commit) and reports only findings whose
  starting line was added. Falls back to scanning all paths with a warning if
  the base cannot be resolved.

See [`docs/GITHUB_ACTIONS.md`](../../docs/GITHUB_ACTIONS.md) for the full input
reference, fork-PR behavior, severity thresholds, SARIF usage and safety model.

## Verified here

- The scan behaviour, policies, exit codes, changed-line diff parsing, GitHub
  annotations, Markdown escaping, comment create/update dedupe and permission
  failure handling are covered by unit and integration tests
  (`tests/unit/test_github_report.py`, `tests/integration/test_github_flow.py`,
  `tests/integration/test_cli.py`).
- `scripts/action_scan.sh` is exercised in tests, including `changed-only`
  against a real temporary git repository with a pre-existing invalid command.
- The composite action itself is verified on a real pull request in this
  repository (see `.github/workflows/cmdproof-pr.yml`).
