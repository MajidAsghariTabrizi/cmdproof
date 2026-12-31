# Configuration

CmdProof works with zero configuration and exposes a small set of flags and
environment variables for CI and agent workflows.

## Validation policies

`--policy` (or `CMDPROOF_POLICY` for `scan`, `CMDPROOF_HOOK_POLICY` for `hook`):

| Policy | Behavior |
|---|---|
| `off` | Never fail; still computes findings |
| `warn` | Report-only; never fail |
| `block-invalid` (default) | Fail on invalid findings (exit `1`) |
| `block-unverified` | Also fail on unverified findings (exit `2`) |

`VALID` is never execution approval and never bypasses host permissions.

## Severity threshold

`--severity-threshold info|warning|error` (default `info`) controls which
findings count toward blocking and GitHub reports:

- `info` — any finding counts (v0.1 behavior).
- `warning` — ignore info-only findings.
- `error` — only error findings (for example `UNKNOWN_OPTION`) block; warnings
  such as `UNVERIFIED_COMMAND` do not fail even under `block-unverified`.

## Path exclusions

Repeatable `--exclude GLOB` (or the Action's `exclude` input) skips
repo-relative paths using gitignore-like globs:

```bash
cmdproof scan --exclude 'vendor/' --exclude '*.generated.md' --exclude 'docs/legacy/**' .
```

- Trailing `/` excludes a directory and everything under it.
- A pattern without `/` matches any path segment (`*.generated.md`); to exclude
  only the repository-root README, anchor it as `/README.md`.
- `*` does not cross `/`; `**` does.
- Lines starting with `#` are ignored.

## Changed-line filtering

`cmdproof scan --diff-file pr.diff` (Action: `changed-only: true`) parses a
unified diff (`git diff --unified=0`) and only reports occurrences whose
**starting line** is an added line in the new file. Renames use the new path;
deleted files are ignored. JSON counts include `filtered_out_not_changed` and
`skipped_not_changed`.

If the Action cannot resolve the base commit, it emits a warning and scans all
requested paths rather than failing silently.

## GitHub reporting

| Flag | Action input | Requires |
|---|---|---|
| `--github-annotations` | `annotations: true` (default) | nothing |
| `--github-summary` | `summary: true` (default) | `GITHUB_STEP_SUMMARY` |
| `--github-comment` | `comment: true` (default `false`) | `GITHUB_TOKEN`/`GH_TOKEN`, `GITHUB_REPOSITORY`, PR number, `pull-requests: write` |

PR comments are opt-in, deduplicated with a hidden
`<!-- cmdproof:pr-summary -->` marker, and skipped gracefully when the token is
read-only (fork pull requests). Scanned command text is escaped before being
embedded in annotations, summaries or comments.

## Environment variables

| Variable | Used by | Purpose |
|---|---|---|
| `CMDPROOF_POLICY` | `scan` | Default policy |
| `CMDPROOF_HOOK_POLICY` | `hook` | Default hook policy |
| `CMDPROOF_TARGET_VERSION` | `check`, `check-argv`, `scan`, `hook` | Target CLI version |
| `CMDPROOF_CACHE_DIR` | all | Cache directory |
| `CMDPROOF_WORKSPACE_ROOT` | `mcp serve` | Default workspace root for `scan_script` |
| `GITHUB_STEP_SUMMARY` | `scan --github-summary` | Job summary file |
| `GITHUB_TOKEN` / `GH_TOKEN` | `scan --github-comment` | API token (never logged) |
| `GITHUB_REPOSITORY` | `scan --github-comment` | `owner/repo` |
| `GITHUB_EVENT_PATH` | `scan --github-comment` | Event payload used to read the PR number |
| `GITHUB_API_URL` | `scan --github-comment` | API base URL (default `https://api.github.com`) |
| `NO_COLOR` / `TERM=dumb` | all | Disable ANSI colors |

## GitHub Action inputs

`paths`, `policy`, `format`, `target-version`, `python-version`, `exclude`,
`changed-only`, `severity-threshold`, `annotations`, `summary`, `comment`.
See [GitHub Actions](docs/GITHUB_ACTIONS.md) for the full reference and
permission guidance.

## MCP server configuration

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio", "--workspace-root", "."]
    }
  }
}
```

VS Code uses `"servers"` with `"type": "stdio"`; OpenCode V2 nests servers under
`mcp.servers`. See [MCP](docs/MCP.md) and [integrations](docs/integrations/README.md).

## Hooks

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

Use `cmdproof hook codex` for Codex. `cmdproof init --harness <name>` merges
configs with a diff, backup and confirmation.
