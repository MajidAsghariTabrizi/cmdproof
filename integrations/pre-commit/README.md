# pre-commit hook

`.pre-commit-hooks.yaml` at the repository root defines two hooks:

| id | Policy | Behaviour |
|---|---|---|
| `cmdproof-scan` | `block-invalid` (default) | Fails on INVALID commands in staged supported files |
| `cmdproof-scan-strict` | `block-unverified` | Also fails on UNVERIFIED/UNSUPPORTED |

Hook contract: `language: python`, `entry: cmdproof scan`,
`types_or: [markdown, shell, yaml, dockerfile, makefile]`,
`pass_filenames: true`, `require_serial: true`. pre-commit installs CmdProof
into its own virtualenv from this repository when the hook is installed, so the
repository must include `pyproject.toml` (it does).

## Usage

`.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/MajidAsghariTabrizi/cmdproof
    rev: v0.1.0
    hooks:
      - id: cmdproof-scan
      # - id: cmdproof-scan-strict
```

```bash
pre-commit install
pre-commit run cmdproof-scan --all-files
```

The hook passes staged filenames to `cmdproof scan`; unsupported file types are
ignored by pre-commit's `types_or` filter and by the scanner. Scanned scripts
are read as data and never executed.

## Limits

- Scans only files pre-commit passes (staged files by default).
- Complex shell lines (pipelines, `&&`, substitutions) are recorded as skipped
  rather than failures.
- `language: python` requires Python ≥ 3.10 in pre-commit's hook environment.
