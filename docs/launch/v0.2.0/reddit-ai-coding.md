# Reddit — AI-coding community draft (CmdProof v0.2.0)

> **Posting notes (not part of the post)**
> - **Primary target:** r/ChatGPTCoding's weekly self-promotion / project
>   feedback thread, not a standalone promo post. **Channel rules: UNKNOWN
>   directly** — `reddit.com` requests were reset from this environment on
>   2026-12-31. Search-index snippets for
>   <https://www.reddit.com/r/ChatGPTCoding/wiki/promotion/> (dated 2026-12-07)
>   indicate there is a "Where each kind of post goes" table and weekly
>   self-promotion/feedback threads, with rules like "only promote once per
>   project". **Open the wiki in a browser and follow the current thread before
>   posting.** Search snippets are not a substitute for the rules page.
> - Do **not** paste this into r/ClaudeAI, r/LocalLLaMA, r/cursor or another
>   subreddit: each has its own rules and some ban tool-promo posts entirely.
>   If you adapt it for a Claude-Code-focused community, lead with the
>   `PreToolUse` hook and its deny-only behavior instead of the benchmark.
> - If a standalone post is allowed, use the title below; if posting in the
>   weekly thread, skip the title and start at the body.
> - Preconditions: `v0.2.0` tag/release published; repo public. Not on PyPI.

**Target:** r/ChatGPTCoding (weekly project feedback / self-promotion thread)

**Title if a standalone post is permitted (76 chars):**

CmdProof: static CLI-command validation for coding agents (hook + MCP + CLI)

**Body:**

The failure I wanted to remove: the agent writes `pytest --verbsoe`, the tool
call runs, pytest exits with "unrecognized arguments", and the agent burns a
turn (and your tokens) reading the error and retrying. Same for
`kubectl get pods --namespce prod` or `git comit -m "fix"`.

I maintain **CmdProof**, a static checker for CLI commands: it validates flags,
subcommands, option values and version ranges against evidence-backed specs
(captured `--help` snapshots for git, docker + compose, kubectl, gh, npm, pnpm,
pytest, uv, python) and never executes the command it checks.

How it plugs into an agent setup:

- **Claude Code hook** (`.claude/settings.json` or `cmdproof init --harness claude-code`):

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

  It reads `tool_input.command` from the hook payload. If the command is
  definitively INVALID it returns `permissionDecision: "deny"` with the finding
  and suggested correction. If it is valid it prints nothing and **never returns
  "allow"** — your normal permission prompt still appears. Malformed input fails
  open. **Codex** works the same way with `.codex/hooks.json`
  (`cmdproof hook codex`; Codex requires trusting hooks via `/hooks`).

- **MCP server** for hosts that don't have a pre-execution hook: five tools over
  local stdio (`validate_command`, `validate_argv`, `scan_script`,
  `list_supported_commands`, `get_validation_explanation`).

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

  With MCP-only hosts (Cursor, Gemini CLI, VS Code, OpenCode, Cline) the agent
  has to call the tool; no pre-execution interception is claimed.

- **CI/docs** (new in 0.2.0): the GitHub Action reports invalid commands as PR
  annotations + a job summary, optionally one deduplicated comment, and
  `changed-only: true` limits it to added lines.

```console
$ cmdproof check "pytest --verbsoe"
INVALID COMMAND
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Suggested correction: --verbose (confidence: high)
Original command was NOT executed.
```

Install (not on PyPI yet):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof init --harness claude-code --dry-run
```

Caveats I'd rather state up front:

- Only nine CLIs are covered. Unknown tools return `UNVERIFIED`, never a fake
  `VALID`. Pipelines, `&&`, redirection and `$()` return `UNSUPPORTED` and are
  not blocked by default; PowerShell tool calls are not handled yet. Git aliases,
  gh extensions and pnpm scripts stay `UNVERIFIED` unless they are a close typo
  of a known name.
- The hooks implement the documented `PreToolUse` schemas and pass automated
  tests, but they were **not exercised inside a live Claude Code or Codex binary
  in this environment** — please treat them as beta and report breakage.
- 247/247 on a curated benchmark is agreement with that corpus, not universal
  accuracy; the 205-mutation synthetic study detected 188, with 4 false `VALID`
  in documented pass-through regions. Both reports are in the repo.
- `VALID` is not safety and not approval. Keep your sandbox, permissions and
  approvals.

Repo (MIT): https://github.com/MajidAsghariTabrizi/cmdproof

I maintain CmdProof. If your agent makes a CLI mistake CmdProof should have
caught, a minimal repro (command, CLI version, `--help` output) is the most
useful feedback.
