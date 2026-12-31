# Quickstart

CmdProof validates CLI commands against version-aware specifications **without
executing them**. This page gets you from zero to a validated command and an
MCP-connected agent in about five minutes.

## 1. Install

Requires Python 3.11+.

```bash
# Recommended (isolated tool install from the GitHub repository):
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.3.0"

# or with pip / pipx:
pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.3.0"
pip install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.3.0"
```

Without the `[mcp]` extra, CmdProof installs only `pydantic` and `packaging`
(the CLI, SDK, hooks, scanner and framework wrappers all work without `mcp`).
CmdProof is not yet published on PyPI; install from GitHub or from a built
wheel.

Check the install:

```bash
cmdproof version
cmdproof list
```

## 2. Validate your first command

```bash
$ cmdproof check "pytest --verbsoe"
CmdProof 0.3.0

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

Exit codes:

| Code | Meaning |
|---|---|
| `0` | `VALID` |
| `1` | `INVALID` |
| `2` | `UNVERIFIED` or `UNSUPPORTED` (or blocked by `block-unverified`) |
| `3` | Internal error / usage problem |

## 3. Machine-readable output

```bash
cmdproof check --format json "docker compose up --invalid-flag"
cmdproof check --format sarif "pytest --verbsoe" > cmdproof.sarif
```

## 4. Validate structured argv (preferred when already tokenised)

```bash
cmdproof check-argv -- pytest --verbose tests/
```

Argv mode involves no shell parsing at all.

## 5. Scan a repository

```bash
cmdproof scan .
cmdproof scan --format json --policy block-invalid README.md .github/workflows/
```

The scanner reads Markdown code blocks, shell scripts, Makefiles, GitHub
Actions workflows, GitLab CI files, Dockerfiles and Compose files. It never
executes anything. Shell builtins and ubiquitous utilities are skipped; complex
shell lines are recorded as skipped, not as failures.

Policies: `off`, `warn`, `block-invalid` (default), `block-unverified`.

## 6. Connect an agent over MCP

Add the server to your MCP host (Claude Code, Codex, Cursor, Gemini CLI,
VS Code, ...). The server speaks local **stdio** only:

```bash
cmdproof mcp serve --transport stdio
```

Example MCP configuration (Claude Code / Cursor / Gemini style):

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

VS Code `.vscode/mcp.json` uses `"servers"` and `"type": "stdio"` — see
`integrations/vscode/mcp.json`.

Tools exposed: `validate_command`, `validate_argv`, `scan_script`,
`list_supported_commands`, `get_validation_explanation`. See
[docs/MCP.md](docs/MCP.md).

## 7. Or let `cmdproof init` write the config

```bash
cmdproof init --list                # see harnesses and which are detected
cmdproof init --harness claude-code # shows a diff; asks before writing
cmdproof init --harness codex --harness cursor --yes
```

`init` detects `.claude/`, `.codex/`, `.cursor/`, `.gemini/`, `.vscode/`,
merges CmdProof entries without touching existing keys, prints a unified diff,
backs up any existing file (`*.bak-YYYYMMDD-HHMMSS`) and never overwrites an
existing `cmdproof` entry.

## 8. Native pre-execution hooks

- **Claude Code** (`.claude/settings.json`, documented PreToolUse hook):

  ```json
  {
    "hooks": {
      "PreToolUse": [
        {
          "matcher": "Bash",
          "hooks": [{ "type": "command", "command": "cmdproof hook claude-code", "timeout": 15 }]
        }
      ]
    }
  }
  ```

- **OpenAI Codex** (`.codex/hooks.json`, documented PreToolUse hook):

  ```json
  {
    "hooks": {
      "PreToolUse": [
        {
          "matcher": "Bash",
          "hooks": [{ "type": "command", "command": "cmdproof hook codex", "timeout": 15 }]
        }
      ]
    }
  }
  ```

Both handlers read the host's hook JSON on stdin, validate `tool_input.command`
and emit `hookSpecificOutput.permissionDecision: "deny"` with a reason **only**
when the configured policy says to block. For valid commands they print nothing
— CmdProof never approves execution. Policy is `block-invalid` by default;
override with `--policy warn|off|block-unverified` or `CMDPROOF_HOOK_POLICY`.

## 9. Python API

```python
from cmdproof import validate_command, validate_argv, scan_script, list_supported_commands, explain_finding

result = validate_command("docker compose up --invalid-flag")
print(result.status)            # Status.INVALID
print(result.findings[0].code)  # FindingCode.UNKNOWN_OPTION
print(result.findings[0].evidence.reference)
```

## 10. Verify your setup

```bash
cmdproof check "pytest --verbsoe" ; echo "exit=$?"   # 1
cmdproof check "pytest --verbose" ; echo "exit=$?"    # 0
echo '{"tool_name":"Bash","tool_input":{"command":"pytest --verbsoe"}}' | cmdproof hook claude-code
```

The last command should print a deny decision JSON. Nothing was executed.

## What CmdProof is not

`VALID` means the command matches the verified specification for that CLI
version. It does **not** mean the command is safe, correct or authorized.
CmdProof is not a sandbox or security boundary, and it never replaces your
host's permission and approval system.

Next: [docs/MCP.md](docs/MCP.md) · [docs/HARNESS_INTEGRATIONS.md](docs/HARNESS_INTEGRATIONS.md) · [docs/FAQ.md](docs/FAQ.md)
