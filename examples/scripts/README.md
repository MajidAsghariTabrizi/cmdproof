# Script examples

These snippets are validated by CmdProof itself (see `cmdproof scan examples/`):

```bash
cmdproof check "pytest --verbsoe"            # INVALID -> exit 1, suggests --verbose
cmdproof check "docker compose up -d --build" # VALID -> exit 0
cmdproof check-argv -- git status -sb
cmdproof scan --format sarif . > cmdproof.sarif
echo '{"tool_name":"Bash","tool_input":{"command":"git comit -m x"}}' | cmdproof hook claude-code
```

Note: `git comit` is INVALID (suggestion `commit`), so the last hook example
prints a deny decision JSON and exits 0.
