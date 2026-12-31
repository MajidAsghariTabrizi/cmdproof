# CLI reference

Every command validates or inspects commands statically. CmdProof never executes
a command it validates and never approves execution.

## Global

```text
cmdproof [--version] <command> [options]
```

Exit codes (stable contract):

| Code | Meaning |
|---|---|
| `0` | `VALID` / scan clean or policy `warn`/`off` |
| `1` | `INVALID`, or blocking invalid findings in a scan |
| `2` | `UNVERIFIED`/`UNSUPPORTED`, or blocked unverified findings (`block-unverified`) |
| `3` | Internal error / usage problem |

## `cmdproof check <command>`

Validate a simple POSIX command string without executing it.

| Option | Description |
|---|---|
| `--format text\|json\|sarif` | Output format (default `text`) |
| `--shell posix` | Shell syntax family (POSIX only) |
| `--target-version VERSION` | Target CLI version for version-range checks (or `CMDPROOF_TARGET_VERSION`) |
| `--no-color` | Disable ANSI colors |

Pipelines, `&&`/`||`, redirections, substitutions and expansions return
`UNSUPPORTED`.

## `cmdproof check-argv -- <argv...>`

Validate a structured argv vector without any shell parsing. Supports
`--format` and `--target-version`.

## `cmdproof scan [paths...]`

Scan files/directories for CLI commands in Markdown code blocks, shell scripts,
Makefiles, GitHub Actions workflows, GitLab CI, Dockerfiles and Compose files.
Nothing is executed.

| Option | Description |
|---|---|
| `--policy off\|warn\|block-invalid\|block-unverified` | Blocking policy (default `block-invalid`; env `CMDPROOF_POLICY`) |
| `--format text\|json\|sarif` | Output format |
| `--root PATH` | Workspace root; paths outside it are skipped |
| `--target-version VERSION` | Target CLI version for version-range checks |
| `--include-builtins` | List skipped shell builtins/utilities |
| `--exclude GLOB` | Repeatable gitignore-like path globs (`docs/`, `**/guide.md`, `*.generated.md`) |
| `--diff-file PATH` | Unified diff (`git diff --unified=0`) limiting the scan to added lines; `-` reads stdin |
| `--severity-threshold info\|warning\|error` | Minimum finding severity counting toward blocking and GitHub reports (default `info`) |
| `--github-annotations` | Emit workflow annotations (`::error`/`::warning`/`::notice`); written to stderr for non-text formats |
| `--github-summary` | Append a Markdown report to `$GITHUB_STEP_SUMMARY` |
| `--github-comment` | Opt-in: create/update one PR comment using `GITHUB_TOKEN` + `GITHUB_REPOSITORY` |
| `--pr N` | Pull request number for `--github-comment` (default: from `GITHUB_EVENT_PATH`) |
| `--no-color` | Disable ANSI colors |

## `cmdproof list`

List supported executables, tested versions, ranges and option counts. Supports
`--format json`.

## `cmdproof inspect <name>`

Inspect a specification: executable, version range, source/provenance, snapshot,
references, coverage and subcommands. Supports `--format json`.

## `cmdproof explain <CODE> [--command CMD]`

Explain a finding code (`UNKNOWN_OPTION`, `UNKNOWN_SUBCOMMAND`,
`VERSION_MISMATCH`, `UNSUPPORTED_SYNTAX`, …), optionally with findings from a
specific command. Supports `--format json` and `--target-version`.

## `cmdproof hook <claude-code|codex|pre-tool-use>`

Read a `PreToolUse` hook payload from stdin and validate `tool_input.command`.
Blocked commands print `hookSpecificOutput` with `permissionDecision: "deny"` and
a reason; valid commands print nothing; malformed input fails open (no output,
exit 0). Never returns `"allow"`, never rewrites the command. Options:
`--policy block-invalid|block-unverified`, `--target-version`.

## `cmdproof init`

Guided setup for harnesses (`claude-code`, `codex`, `cursor`, `gemini-cli`,
`vscode`, or `all`): shows a diff, backs up existing files and asks for
confirmation. Options: `--harness`, `--scope project|user`, `--dry-run`,
`--yes`, `--list`.

## `cmdproof mcp serve`

Serve CmdProof over the Model Context Protocol on local stdio. Requires the
`[mcp]` extra (`mcp>=2.4,<3`). Tools: `validate_command`, `validate_argv`,
`scan_script`, `list_supported_commands`, `get_validation_explanation`. Option:
`--workspace-root DIR`.

## `cmdproof specs refresh <tool> --allow-help-probe`

Explicit opt-in help probe (allowlisted tools only): runs `<tool>
--version/--help` with argv arrays, no shell, sanitized environment and a
timeout, then caches a local spec. Never triggered by hooks, MCP or CI.

## `cmdproof cache info|path|clear`

Inspect, print or clear the local spec/version cache.

## `cmdproof version`

Print the CmdProof version.
