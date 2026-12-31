# CmdProof PR validation demo

This file intentionally contains one invalid CLI command so that the
`.github/workflows/cmdproof-pr.yml` workflow can be verified end to end:
inline annotations, job summary and the opt-in pull request comment.

```bash
pytest --verbsoe
pytest --verbose
```
