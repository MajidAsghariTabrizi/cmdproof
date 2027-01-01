# Sources — execution preflight research

Accessed 2027-01-01. Public issue reports are cited as motivating evidence of
failure shapes; they were not independently reproduced for this work and their
state may change.

## Public issue reports

Raw captures were archived in the Mission 09 handoff workspace (not part of this repository); links and states below are from 2027-01-01.

| Harness | Issue | State at capture | Title (abridged) |
| --- | --- | --- | --- |
| OpenCode | <https://github.com/anomalyco/opencode/issues/37007> | closed | Cannot interrupt/stop long-running commands executed via the bash tool |
| OpenCode | <https://github.com/anomalyco/opencode/issues/49169> | closed | bash tool: timeout kills the shell but does not abandon the stdio read |
| Claude Code | <https://github.com/anthropics/claude-code/issues/85200> | open | TaskStop does not kill the process tree — orphaned `rm -rf /c` |
| Claude Code | <https://github.com/anthropics/claude-code/issues/90672> | closed | Bash tool timeout does not terminate the child process tree |
| Claude Code | <https://github.com/anthropics/claude-code/issues/101012> | open | [Windows] TaskStop / background-task kill leaves Git Bash child processes |
| Codex | <https://github.com/openai/codex/issues/15868> | open | Windows: timed-out `shell_command` leaves descendant `where.exe` processes running |
| Codex | <https://github.com/openai/codex/issues/32742> | open | [Windows Desktop] Terminating a shell command does not kill its descendant processes |
| Codex | <https://github.com/openai/codex/issues/34264> | open | Windows app leaves PowerShell child processes running after an unbounded recursive scan |
| Cline | <https://github.com/cline/cline/issues/13246> | open | Background Console `run_commands` has a hard-coded 30-second timeout |

## Harness documentation / source

- OpenCode tools docs: <https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/tools.mdx>
  (`shell` tool: foreground 2-minute default timeout; `background: true`
  returns immediately, no timeout unless supplied; large output shortened and
  retained in a managed file).
- Claude Code tools reference: <https://code.claude.com/docs/en/tools-reference>
  and Agent SDK: <https://code.claude.com/docs/en/agent-sdk/python>
  (`run_in_background`, `BASH_DEFAULT_TIMEOUT_MS`, `BASH_MAX_TIMEOUT_MS`,
  background 30-minute default / 2-hour cap, `TaskStop`, `bashOutputMaxChars`).
- Codex shell tool: <https://github.com/openai/codex/blob/main/codex-rs/core/src/tools/handlers/shell_spec.rs>
  and process manager: <https://github.com/openai/codex/blob/main/codex-rs/core/src/unified_exec/process_manager.rs>
  (`exec_command` in PTY; returns output or `session_id`; `write_stdin`;
  hook timeouts kill process group/JobObject).
- Cline: <https://github.com/cline/cline/blob/main/apps/cli/src/runtime/run-agent.ts>,
  <https://github.com/cline/cline/blob/main/docs/usage/cli-overview.mdx>,
  issue #13246.
- VS Code agent tools: <https://github.com/microsoft/vscode-docs/blob/main/docs/agents/run/tools.md>,
  release notes v1.109: <https://github.com/microsoft/vscode-docs/blob/main/release-notes/v1_109.md>
  (`timeout` property required, `awaitTerminal`, `killTerminal`, Continue in
  Background).

## Competitor snapshot (captured via GitHub API, 2027-01-01)

- ShellCheck — <https://github.com/koalaman/shellcheck> (40,688 stars at capture) —
  static analysis for bash/sh scripts.
- Shell MCP — <https://github.com/tumf/mcp-shell-server> (201 stars) — secure
  MCP server for allowlisted shell command *execution* with stdin, argv
  pipelines, timeouts and audit logging; README states it is not a sandbox.
- Background Process MCP — <https://github.com/waylaidwanderer/background-process-mcp>
  (11 stars) — MCP server to start, stop and monitor long-running CLI
  processes; related: <https://github.com/neptaco/mcproc> (10 stars).
- Adjacent guardrails: <https://github.com/kaplanelad/shellfirm> (957 stars),
  <https://github.com/cordum-io/cordum> (503 stars).
