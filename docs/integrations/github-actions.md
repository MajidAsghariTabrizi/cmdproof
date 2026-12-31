# GitHub Actions integration

**Kind:** CI integration — composite GitHub Action
([Marketplace listing](https://github.com/marketplace/actions/cmdproof)) with
inline annotations, a job summary, optional deduplicated PR comment, changed-line
filtering, report-only mode and configurable blocking thresholds.

## Install

Add to `.github/workflows/cmdproof.yml`:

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
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.1
        with:
          paths: .
          policy: block-invalid
```

That workflow is covered by the repository's own PR validation workflow
(`.github/workflows/cmdproof-pr.yml`).

## Pull request reporting (opt-in comment)

```yaml
permissions:
  contents: read
  pull-requests: write    # only needed when comment: true

steps:
  - uses: actions/checkout@v7
  - uses: MajidAsghariTabrizi/cmdproof@v0.3.1
    with:
      paths: .
      policy: block-invalid
      changed-only: true
      exclude: |
        vendor/
        *.generated.md
      severity-threshold: info
      comment: true
```

## Expected output

- Inline annotations in the **Files changed** view:
  `::error file=README.md,line=47,title=CmdProof UNKNOWN_OPTION::Command: pytest --verbsoe | Problem: unknown option '--verbsoe' for 'pytest' | Suggested correction: pytest --verbose | Evidence: Verified pytest 9.0.2 command specification (...)`
- A Markdown job summary with status, files scanned, findings, suggested
  corrections and evidence.
- With `comment: true`, one PR comment containing a hidden dedupe marker; later
  pushes update the same comment.

## Inputs

`paths`, `policy` (`off|warn|block-invalid|block-unverified`), `format`
(`text|json|sarif`), `target-version`, `python-version`, `exclude`,
`changed-only`, `severity-threshold` (`info|warning|error`), `annotations`
(default `true`), `summary` (default `true`), `comment` (default `false`). Full
reference: [docs/GITHUB_ACTIONS.md](../GITHUB_ACTIONS.md).

## Error behavior and permissions

- Exit codes: `0` clean, `1` blocking invalid findings, `2` blocked unverified
  findings, `3` usage/internal error.
- Fork pull requests receive a read-only token: annotations, summary and blocking
  still work; an opt-in comment is skipped with a warning and never changes the
  verdict.
- The action never executes scanned commands and never writes to the repository.
- `comment: false` (default) needs only `contents: read`.

## Compatibility and verification status

- Unit/integration tests cover changed-line diff parsing, annotations escaping,
  Markdown escaping, comment create/update dedupe and permission failures
  (`tests/unit/test_github_report.py`, `tests/integration/test_github_flow.py`).
- The composite action is exercised on a real pull request in this repository
  (`.github/workflows/cmdproof-pr.yml`); evidence is recorded in the growth
  handoff for v0.3.0.
- Pin `@v0.3.0` (or a full commit SHA).

## Uninstall

Delete the workflow file or the CmdProof step. No repository state is left
behind (comments remain until deleted manually).
