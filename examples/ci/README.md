# CI examples

- `github-actions.yml` — pull-request workflow using the repository action
  (`uses: MajidAsghariTabrizi/cmdproof@v0.3.1`).
- Pre-commit: `integrations/pre-commit/.pre-commit-config.example.yaml`.
- GitLab CI example (runner with CmdProof installed):

```yaml
cmdproof:
  image: python:3.12
  script:
    - pip install "cmdproof[mcp]"
    - cmdproof scan --policy block-invalid README.md scripts/ .gitlab-ci.yml
```
