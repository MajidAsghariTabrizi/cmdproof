# Your command is valid. Your agent can still get stuck.

CmdProof's validator answers a narrow question: *does this simple command match the verified CLI
specification?* It does not answer whether an AI coding agent can safely run that command in its
shell tool. `docker compose up`, `npm run dev` and `pytest -vv` can be `VALID` — and still block a
foreground tool call until a timeout, stream output the harness cannot bound, or leave child
processes behind. Commands CmdProof has no spec for (for example `vim README.md`, classified
`UNVERIFIED`) can still be statically recognized as requiring a TTY or prompt-prone.

Agent Execution Preflight adds a second, independent static layer: a **versioned execution profile**
for a proposed command, plus risk findings, evidence and advisory harness guidance. It never
executes the command or project scripts, never starts or kills processes, never approves execution
and never replaces host permissions.

## 1. Why valid commands fail in agent harnesses

Validity and execution compatibility are different axes. A command can be syntactically perfect and
still mismatch the harness that runs it: a foreground shell tool waits for exit, but a dev server
does not exit; a non-interactive shell has no TTY, but a pager or editor needs one; a timeout kills
the shell that was launched, but not necessarily the reloader, watcher or search process it
spawned.

Public issue reports from agent-harness users describe exactly these failure shapes (read on
2027-01-01; they are linked as motivating examples, were not independently reproduced here, and do
not imply the defects remain unresolved):

- **OpenCode** — [#37007](https://github.com/anomalyco/opencode/issues/37007) reports long-running
  bash commands that could not be interrupted; [#49169](https://github.com/anomalyco/opencode/issues/49169)
  reports that a timeout killed the shell but did not abandon the stdio read (closed reports).
- **Claude Code** — [#85200](https://github.com/anthropics/claude-code/issues/85200) reports
  `TaskStop` not killing the process tree and leaving an orphaned child; [#90672](https://github.com/anthropics/claude-code/issues/90672)
  reports Bash timeouts not terminating the child process tree; [#101012](https://github.com/anthropics/claude-code/issues/101012)
  reports Git Bash children left behind on Windows.
- **OpenAI Codex** — [#15868](https://github.com/openai/codex/issues/15868) reports Windows `where /r`
  descendants surviving a timeout; [#32742](https://github.com/openai/codex/issues/32742) reports
  termination not killing the descendant tree; [#34264](https://github.com/openai/codex/issues/34264)
  reports PowerShell child processes surviving after an unbounded recursive scan.
- **Cline** — [#13246](https://github.com/cline/cline/issues/13246) reports the Background Console
  `run_commands` having a hard-coded 30-second timeout.

The common thread is static and predictable from the command itself: *what shape does this process
have, and what does the harness need to do to run it without hanging or leaking?* That is what
preflight classifies.

## 2. Background versus foreground execution

A foreground agent tool call typically waits for the process to exit and collects stdout/stderr.
That is right for a bounded build or query. It is wrong for anything that **keeps running until
stopped**:

| Command | Validity | Lifecycle | Recommended mode | Why |
| --- | --- | --- | --- | --- |
| `docker compose up` | VALID | PERSISTENT | BACKGROUND | Attached stack streams logs until stopped |
| `docker compose up -d` | VALID | BOUNDED | FOREGROUND | Returns after starting containers; they keep running |
| `npm run dev` (with `package.json`) | VALID | PERSISTENT | BACKGROUND | Resolves to `vite --host`; not executed to find out |
| `uvicorn app.main:app` | UNVERIFIED (no spec) | PERSISTENT | BACKGROUND | Server process; `--reload` adds child processes |
| `pytest -q` | VALID | LONG_RUNNING | FOREGROUND | Self-terminating but can exceed short timeouts |
| `git status` | VALID | BOUNDED | FOREGROUND | Exits quickly with an exit code |

Preflight distinguishes **PERSISTENT** (runs until stopped), **LONG_RUNNING** (long but
self-terminating, completion by exit code) and **BOUNDED**. A persistent command run in the
foreground is the classic `PERSISTENT_FOREGROUND` risk: a tool call that blocks until its timeout
or never returns. The recommended mode is BACKGROUND; how to actually start a background task is
harness-specific and advisory (section 8).

## 3. Timeouts and process trees

A timeout bounds how long a harness waits; it does not guarantee that the process *tree* is gone
afterwards. When a command spawns children — a reloader supervisor, multiple workers, a watcher, a
container runtime client, a recursive search — stopping only the parent shell can leave descendants
running, still consuming CPU/disk, still holding inherited stdout/stderr handles, or still
accepting input. The harness can then block reading a pipe whose parent is already dead.

Preflight models this with the **cleanup requirement** dimension:

- `PROCESS_TREE` — the command is known to spawn descendants or a container/service stack
  (`docker compose up`, `uvicorn --reload`, `--workers`, `nodemon`, `npm run dev`, `watch`).
  Expect `PROCESS_TREE_CLEANUP`; persistent tree-spawning commands also get
  `INHERITED_OUTPUT_HANDLE` because a surviving child can keep inherited stdio handles open.
- `PROCESS_GROUP` — a single long-lived process where stopping the process group is the expected
  unit (`tail -f`, `python -m http.server`, `kubectl port-forward`).
- `HARNESS_MANAGED` — bounded commands where normal harness job cleanup is enough.

The `timeout` wrapper is a special source of ambiguity: `timeout 30 docker compose up` still runs a
persistent stack and does not guarantee descendant termination, so it keeps the persistent profile
and adds `TIMEOUT_AMBIGUITY`. A timeout around an unresolved script abstains rather than inventing
a bound. Timeout ambiguity is flagged for long-running, unbounded and timeout-wrapped commands.

## 4. Interactive terminal problems

Agent shells usually do not provide a TTY. Two different failure shapes matter:

- **TTY_REQUIRED** — full-screen editors, pagers, monitors, REPLs, interactive shells, `ssh host`
  without a remote command, `docker exec -it` / `kubectl exec -it`, `git rebase -i`,
  `git add -p`, `git commit` without a message. These require a terminal; the recommended mode is
  INTERACTIVE and the agent should hand the command to the user rather than start it.
- **MAY_PROMPT** — bounded commands that may wait for input or credentials: `npm init` (unless
  `-y`), `docker login`, `gh auth login` (unless `--with-token`), `sudo` without `-n`, and SSH
  clones (`git clone git@…`). Prefer an explicit non-interactive flag; otherwise run in an
  interactive terminal.

The risk is not just "it fails": without a TTY, a prompt can wait until the harness timeout, or
consume whatever happens to be on stdin.

## 5. Output handling

Output shape determines whether an agent call returns useful data, truncates it, overflows context
or blocks on an endless stream. Preflight classifies output as **BOUNDED**, **STREAMING**,
**HIGH_VOLUME**, **UNBOUNDED** or **UNKNOWN**:

- `STREAMING` — continuous follow streams that stay open until stopped: `tail -f`, `docker logs -f`,
  `docker compose logs -f`, `kubectl logs -f`, `docker compose up` attached. Streaming commands get
  `STREAMING_OUTPUT`; a foreground call can collect or truncate an endless stream.
- `HIGH_VOLUME` — verbose builds and tests (`pytest -vv`, `npm install --loglevel verbose`,
  `docker build --progress=plain .`, `cargo build -v`) and local recursive searches
  (`find . -name '*.py'`, `rg TODO`). Expect truncation and redirect to a file when full output
  matters.
- `UNBOUNDED` — recursive scans over a broad root (`find / …`, `grep -rn … /`,
  `rg … /`, `cmd /c where /r C:\ …`, PowerShell `Get-ChildItem -Recurse -Path C:/ …`). These get
  `UNBOUNDED_RECURSIVE_SEARCH` and `UNBOUNDED_OUTPUT`; lifecycle and completion may also be UNKNOWN
  because the duration is not predictable.
- `docker compose logs` (without `-f`) is bounded by exit code but still `HIGH_VOLUME` without
  `--tail`.

## 6. How CmdProof Preflight works

Preflight is static and deterministic:

1. **Validation first, unchanged.** It runs the existing CmdProof validator and embeds the full
   result in `command_validity` (`schema_version: "1"`). Validity is *not* execution compatibility:
   an `INVALID` command still gets a profile, and a `VALID` command can be persistent, interactive
   or unbounded.
2. **Static rule catalog.** A curated catalog classifies the parsed simple command: persistent
   servers, watchers, interactive programs, prompt-prone commands, follow streams, build/test
   tools, recursive searches and known wrappers (`sudo`, `timeout`, `nohup`, `env`, `command`,
   `time`). When no rule applies, the profile is `UNKNOWN` — CmdProof does not guess.
3. **Optional read-only context.** With `--context DIR` (CLI) or `context` (MCP, confined to the
   configured workspace root), preflight inspects a fixed allowlist of project files as data only:
   `package.json` (`scripts`), `pyproject.toml` (`project.scripts`), `docker-compose.yml`/
   `docker-compose.yaml`/`compose.yml`/`compose.yaml` (top-level services and healthcheck
   presence), and `Makefile`/`makefile`/`GNUmakefile` (target recipe lines). Files over 200 KB,
   malformed files and symlinked context files are skipped with a note. Nothing is
   imported, executed or evaluated.
4. **Abstention.** If a package script, pnpm shortcut, Make target or `uv run` entry point cannot be
   resolved statically — no context, missing script, compound script body, cycle, unknown command
   — the profile abstains as `UNKNOWN` with `UNRESOLVED_SCRIPT`. Compound shell syntax
   (`&&`, `|`, `;`, redirections, substitutions) is outside the simple-command parser: validity is
   `UNSUPPORTED` and the profile abstains with `UNSUPPORTED_SHELL_SYNTAX`.

### The execution profile contract

The result has its own versioned contract (`contract: "cmdproof-execution-preflight-v1"`,
`schema_version: "1.0"`; JSON Schema:
[`schemas/execution-preflight.schema.json`](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/schemas/execution-preflight.schema.json)).
Existing validation and MCP contracts are unchanged.

| Dimension | Allowed values |
| --- | --- |
| `lifecycle` | `BOUNDED`, `PERSISTENT`, `LONG_RUNNING`, `UNKNOWN` |
| `interaction` | `NON_INTERACTIVE`, `MAY_PROMPT`, `TTY_REQUIRED`, `UNKNOWN` |
| `output` | `BOUNDED`, `STREAMING`, `HIGH_VOLUME`, `UNBOUNDED`, `UNKNOWN` |
| `recommended_mode` | `FOREGROUND`, `BACKGROUND`, `INTERACTIVE`, `UNKNOWN` |
| `completion_strategy` | `EXIT_CODE`, `HEALTH_CHECK`, `OUTPUT_MARKER`, `USER_STOP`, `UNKNOWN` |
| `cleanup_requirement` | `PROCESS_TREE`, `PROCESS_GROUP`, `HARNESS_MANAGED`, `UNKNOWN` |
| `confidence` | `HIGH`, `MEDIUM`, `LOW`, `UNKNOWN` |

`HEALTH_CHECK` is emitted only when `docker compose up --wait` is used with a compose file that
declares a healthcheck; otherwise completion is `EXIT_CODE` (or `UNKNOWN`). `OUTPUT_MARKER` is
reserved by the enum and not currently asserted.

Risk findings use fixed codes with severities: `PERSISTENT_FOREGROUND`,
`INHERITED_OUTPUT_HANDLE`, `TTY_REQUIRED`, `PROCESS_TREE_CLEANUP`, `TIMEOUT_AMBIGUITY`,
`UNBOUNDED_RECURSIVE_SEARCH`, `UNBOUNDED_OUTPUT`, `STREAMING_OUTPUT`, `HIGH_VOLUME_OUTPUT`,
`MAY_PROMPT`, `UNRESOLVED_SCRIPT`, `DETACHED_SERVICE_LEFTOVER`, `UNSUPPORTED_SHELL_SYNTAX` (INFO)
and `UNKNOWN_BEHAVIOR` (INFO). Every result carries `execution_authorization: "NOT_EVALUATED"` and
`original_command_executed: false`, plus deterministic evidence items. Output contains no
timestamps, so repeated runs are byte-identical.

### CLI and MCP

```bash
# Text output (exit code mirrors command validity only)
cmdproof preflight "docker compose up" --harness claude-code --context .

# Machine-readable JSON contract
cmdproof preflight "npm run dev" --format json --context .

# Static check only: CmdProof never runs the command, scripts, or containers
```

Exit codes mirror command validity: `0` VALID, `1` INVALID, `2` UNVERIFIED/UNSUPPORTED, `3`
internal or usage error (for example a missing `--context` directory or unknown harness). Risk
findings never change the exit code and never authorize or block execution.

The MCP server exposes this as the read-only `plan_command` tool (`command`, optional `shell`,
optional `harness`, optional workspace-relative `context`), reusing the same validation engine
rather than duplicating `validate_command`. It never executes commands.

<!--PREFLIGHT_DEMO-->

## 7. Limitations

- **Static only.** Preflight inspects command text and allowlisted context files. It never starts a
  process, never probes the environment and never observes runtime behavior. It cannot know what an
  arbitrary script does.
- **Rules are curated heuristics, not universal detection.** The catalog covers common servers,
  watchers, interactive tools, prompt-prone commands, streams, builds, recursive searches and
  wrappers. Anything else abstains as `UNKNOWN`. The regression corpus is curated (not a random
  sample); its metrics do not generalize into a detection-rate claim.
- **Simple-command parser only.** Pipelines, `&&`/`||` lists, redirections, substitutions and
  loops are `UNSUPPORTED`; the execution profile then abstains entirely. Windows `cmd` and
  PowerShell commands are classified only when they arrive as simple tokens; the parser is
  POSIX-style, so Windows paths with backslashes should be quoted or written with forward slashes.
- **Context is explicit and allowlisted.** Without `--context`/`context`, package scripts and
  Make targets cannot be resolved (the result abstains). Only the allowlisted files are read;
  `.env` files, lockfiles and arbitrary scripts are never read, and compound script bodies abstain
  instead of being partially interpreted.
- **Guidance is advisory, never enforcement.** `recommended_harness_behavior.enforcement` is always
  `"guidance_only"`. CmdProof cannot make a harness start something in the background, apply a
  timeout, cancel a process tree or clean up descendants. Host permissions, approvals and sandboxing
  are unaffected. Cleanup is never guaranteed.
- **Harness details change.** The guidance tables were checked against public documentation and
  issue reports on 2027-01-01 and cite their sources; verify the behavior of the version you use.
- **Release note.** Preflight is implemented on `main` and documented here; the current published
  package release (0.3.1) predates it. This documentation page deploys independently of a package
  release.

## 8. Harness integrations

`recommended_harness_behavior` adapts the profile to a named harness (or a conservative `generic`
profile when omitted). It reports `run_mode`, `background_required`,
`interactive_terminal_required`, `timeout_risk`, actionable guidance for starting, cancelling,
handling output and cleaning up, plus the documentation sources used. It is guidance only.

| Harness (`--harness`) | Process controls verified from public docs/source (2027-01-01) | Practical preflight usage |
| --- | --- | --- |
| `opencode` | `shell` tool: `background: true` returns immediately with no timeout unless supplied; foreground timeout defaults to 2 minutes; large output is shortened and retained in a managed file ([tools.mdx](https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/tools.mdx)) | Persistent commands → background task; do not rely on foreground for servers |
| `claude-code` | Bash `run_in_background: true`; foreground default 2 min / 10 min ceiling (`BASH_DEFAULT_TIMEOUT_MS`, `BASH_MAX_TIMEOUT_MS`); background task limit 30 min default / 2 h cap; `TaskStop`; `bashOutputMaxChars` 4,000–128,000 ([tools reference](https://code.claude.com/docs/en/tools-reference)) | Background + keep task id; verify process-tree cleanup after stopping |
| `codex` | `exec_command` runs in a PTY and returns output or a `session_id`; continue with `write_stdin` ([shell_spec.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/tools/handlers/shell_spec.rs)) | Avoid blocking calls for persistent work; verify descendants on Windows |
| `cline` | `--timeout` aborts a CLI run and in-flight `run_commands` kill the process tree ([run-agent.ts](https://github.com/cline/cline/blob/main/apps/cli/src/runtime/run-agent.ts)); issue #13246 reports a hard-coded 30 s timeout in Background Console | Prefer foreground for long bounded work; verify the installed version's background behavior |
| `vscode-copilot` | Agent terminal tool requires a `timeout`; `awaitTerminal` waits for completion; `killTerminal` stops background terminals; "Continue in Background" ([VS Code agent tools](https://github.com/microsoft/vscode-docs/blob/main/docs/agents/run/tools.md)) | Start in background, await completion, kill explicitly for cleanup |

Integration pages with setup details: [OpenCode](docs/integrations/opencode.md), [Claude Code](docs/integrations/claude-code.md),
[Codex](docs/integrations/codex.md), [Cline](docs/integrations/cline.md), [VS Code / Copilot](docs/integrations/vscode.md).
MCP server setup and the full tool list are in [docs/MCP.md](docs/MCP.md); the sources behind these
notes are collected in [research/execution/sources.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/execution/sources.md).

## 9. Reproducible examples

All rows below are static results from the real engine; reproduce any row with
`cmdproof preflight "<command>" --format json` (add `--context research/execution/fixtures/<fixture>` where a
fixture is listed). No command in the corpus or on this page was executed.

| Command | Context | Validity | Lifecycle | Interaction | Output | Mode | Completion | Cleanup | Key risk findings |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `docker compose up` | `docker-app` | VALID | PERSISTENT | NON_INTERACTIVE | STREAMING | BACKGROUND | USER_STOP | PROCESS_TREE | PERSISTENT_FOREGROUND, INHERITED_OUTPUT_HANDLE, PROCESS_TREE_CLEANUP, STREAMING_OUTPUT |
| `docker compose up -d` | `docker-app` | VALID | BOUNDED | NON_INTERACTIVE | BOUNDED | FOREGROUND | EXIT_CODE | HARNESS_MANAGED | DETACHED_SERVICE_LEFTOVER |
| `npm run dev` | `node-app` | VALID | PERSISTENT | NON_INTERACTIVE | STREAMING | BACKGROUND | USER_STOP | PROCESS_TREE | PERSISTENT_FOREGROUND, INHERITED_OUTPUT_HANDLE, PROCESS_TREE_CLEANUP, STREAMING_OUTPUT |
| `npm run dev` | none | VALID | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNRESOLVED_SCRIPT, UNKNOWN_BEHAVIOR |
| `pnpm dev` | `node-app` | UNVERIFIED | PERSISTENT | NON_INTERACTIVE | STREAMING | BACKGROUND | USER_STOP | PROCESS_TREE | PERSISTENT_FOREGROUND, INHERITED_OUTPUT_HANDLE, PROCESS_TREE_CLEANUP, STREAMING_OUTPUT |
| `vim README.md` | none | UNVERIFIED | PERSISTENT | TTY_REQUIRED | STREAMING | INTERACTIVE | USER_STOP | PROCESS_GROUP | TTY_REQUIRED, STREAMING_OUTPUT |
| `npm init` | none | VALID | BOUNDED | MAY_PROMPT | BOUNDED | INTERACTIVE | EXIT_CODE | HARNESS_MANAGED | MAY_PROMPT |
| `tail -f app.log` | none | UNVERIFIED | PERSISTENT | NON_INTERACTIVE | STREAMING | BACKGROUND | USER_STOP | PROCESS_GROUP | PERSISTENT_FOREGROUND, STREAMING_OUTPUT |
| `pytest -vv` | none | VALID | LONG_RUNNING | NON_INTERACTIVE | HIGH_VOLUME | FOREGROUND | EXIT_CODE | HARNESS_MANAGED | TIMEOUT_AMBIGUITY, HIGH_VOLUME_OUTPUT |
| `find / -name secret` | none | UNVERIFIED | UNKNOWN | NON_INTERACTIVE | UNBOUNDED | UNKNOWN | UNKNOWN | PROCESS_GROUP | UNBOUNDED_RECURSIVE_SEARCH, UNBOUNDED_OUTPUT, TIMEOUT_AMBIGUITY |
| `cmd /c where /r C:\ Windows` | none | UNVERIFIED | UNKNOWN | NON_INTERACTIVE | UNBOUNDED | UNKNOWN | UNKNOWN | PROCESS_TREE | UNBOUNDED_RECURSIVE_SEARCH, UNBOUNDED_OUTPUT, PROCESS_TREE_CLEANUP |
| `timeout 5 npm run dev` | `node-app` | VALID | PERSISTENT | NON_INTERACTIVE | STREAMING | BACKGROUND | USER_STOP | PROCESS_TREE | PERSISTENT_FOREGROUND, INHERITED_OUTPUT_HANDLE, PROCESS_TREE_CLEANUP, TIMEOUT_AMBIGUITY, STREAMING_OUTPUT |
| `npm run dev && echo done` | none | UNSUPPORTED | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNSUPPORTED_SHELL_SYNTAX |

Note `pnpm dev`: the existing validator does not model the `dev` shortcut, so validity stays
`UNVERIFIED`, while the execution profile resolves `package.json#scripts.dev` and classifies the
server. The two axes are independent by design.

### Measured classification quality

<!--PREFLIGHT_STATS-->

The evaluator never executes corpus commands and the browser demo never runs the engine: real
output is computed at site build time by importing the local CmdProof source. The engine and CLI
are documented in the [CLI reference](site-src/cli-reference.md) and [Python API](docs/PYTHON_API.md); the
machine-readable contract is in
[`schemas/execution-preflight.schema.json`](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/schemas/execution-preflight.schema.json).
