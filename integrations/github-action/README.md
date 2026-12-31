# GitHub Action

The composite action lives at the repository root (`action.yml`), so it is
referenced as:

```yaml
name: CmdProof
on:
  pull_request:

jobs:
  command-validation:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Validate commands
        uses: MajidAsghariTabrizi/cmdproof@v0.1.0
        with:
          paths: |
            README.md
            scripts/
            .github/workflows/
          policy: block-invalid      # off | warn | block-invalid | block-unverified
          format: text               # text | json | sarif
          # target-version: "9.0.2"
          # python-version: "3.12"
```

Pin a released tag (`v0.1.0`). `@v1` is reserved for a future stable major
release; only tags that exist may be referenced.

## What it does

1. `actions/setup-python@v5` with `python-version` (default 3.12).
2. Installs CmdProof from the action checkout (`pip install ${{ github.action_path }}`).
3. Runs `cmdproof scan --policy <policy> --format <format> [--target-version V] <paths...>`.

Exit codes: `0` valid/clean, `1` blocking INVALID findings, `2` blocked
UNVERIFIED under `block-unverified` (or missing), `3` usage/internal error.
The step fails on non-zero exit so the job fails.

Inputs are passed through environment variables and split in bash; no user
input is interpolated into a shell command string.

## Verified here

- The scan behaviour, policies, exit codes and output formats are covered by
  unit/integration tests and `scripts/run_benchmarks.py`.
- The action YAML follows GitHub composite-action syntax; CI in the repository
  validates repository contents with CmdProof itself after release tagging.
