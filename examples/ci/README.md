# CI examples

- `github-actions.yml` — pull-request workflow using the repository action
  (`uses: MajidAsghariTabrizi/cmdproof@v0.2.0`).
- Pre-commit: `integrations/pre-commit/.pre-commit-config.example.yaml`.
- GitLab CI example (runner with CmdProof installed):

```yaml
cmdproof:
  image: python:3.12
  script:
    - pip install "cmdproof @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
    - cmdproof scan --policy block-invalid README.md scripts/ .gitlab-ci.yml
```
