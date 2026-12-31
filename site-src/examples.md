# Examples

All command outputs below are captured from real CmdProof 0.2.0 runs. CmdProof
never executes the commands it validates.

## Validate a command string

```console
$ cmdproof check "pytest --verbsoe"
CmdProof 0.2.0

INVALID COMMAND

Command: pytest --verbsoe
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'pytest'.

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Invalid option:
    --verbsoe
  Suggested correction:
    --verbose (confidence: high)
  Evidence:
    Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
  Confidence:
    HIGH (definitive)
  Docs: https://docs.pytest.org/en/stable/reference/reference.html#command-line-flags

Original command was NOT executed.
```

Exit code: `1`.

```console
$ cmdproof check "pytest --verbose"
CmdProof 0.2.0

VALID COMMAND

Command: pytest --verbose
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: VALID: matches the verified pytest 9.0.2 specification.

No findings.
Original command was NOT executed.
```

Exit code: `0`.

## Other tools

```bash
cmdproof check "kubectl get pods --namespce prod -n prod"
# INVALID · UNKNOWN_OPTION · suggestion --namespace

cmdproof check "git comit -m 'fix'"
# INVALID · UNKNOWN_SUBCOMMAND · suggestion commit

cmdproof check "docker compose up --invalid-flag"
# INVALID · UNKNOWN_OPTION

cmdproof check --target-version 10.0.0 "pytest --verbose"
# UNVERIFIED · VERSION_MISMATCH

cmdproof check "pip install requests"
# UNVERIFIED · UNVERIFIED_COMMAND (no spec; never a fake VALID)

cmdproof check "git status && git add ."
# UNSUPPORTED · UNSUPPORTED_SYNTAX
```

## Structured argv (no shell parsing)

```bash
cmdproof check-argv -- pytest --verbose tests/
cmdproof check-argv --format json -- pytest --verbsoe
```

## Machine-readable output

```bash
cmdproof check --format json "docker compose up --invalid-flag"
cmdproof check --format sarif "pytest --verbsoe" > cmdproof.sarif
cmdproof scan --format json --policy warn .
```

## Repository scan

```bash
cmdproof scan --policy block-invalid .

# Exclude generated documentation and fixtures
cmdproof scan --exclude 'docs/generated/' --exclude 'tests/fixtures/' .

# Scan only added lines from a git diff (same logic as the GitHub Action)
git diff --unified=0 origin/main...HEAD -- > pr.diff
cmdproof scan --diff-file pr.diff --policy block-invalid --exclude 'tests/' .

# Report-only mode for adoption pilots
cmdproof scan --policy warn --severity-threshold warning .
```

## GitHub Actions

```yaml
name: CmdProof
on: pull_request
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

Pull request reporting with opt-in comment:

```yaml
permissions:
  contents: read
  pull-requests: write
steps:
  - uses: actions/checkout@v7
  - uses: MajidAsghariTabrizi/cmdproof@v0.3.0
    with:
      paths: .
      policy: block-invalid
      changed-only: true
      comment: true
```

## MCP client

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"]
    }
  }
}
```

Tool call example: `validate_command({"command": "pytest --verbsoe"})` returns
structured JSON with `"status": "INVALID"`, `UNKNOWN_OPTION` and suggestion
`--verbose`.

## Native Claude Code hook

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "cmdproof hook claude-code", "timeout": 15 }
        ]
      }
    ]
  }
}
```

Blocked commands return `permissionDecision: "deny"` with a reason; valid
commands print nothing and continue the normal permission flow.
