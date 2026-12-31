# Harness Integrations

CmdProof integrates with agent harnesses in four different ways. They are **not
equivalent** — this page states exactly which is which.

| Integration | Kind | Enforcement | Verified here | Files |
|---|---|---|---|---|
| Claude Code | Native pre-execution hook + MCP + skill + instructions | Hook can deny `Bash` calls before execution | Hook decision shape + CLI handler tested in `tests/hooks` and `tests/integration/test_cli.py`; MCP stdio verified | `integrations/claude-code/`, `skills/cmdproof/` |
| OpenAI Codex | Native pre-execution hook (`PreToolUse`) + MCP + AGENTS.md + local plugin bundle | Hook can deny `Bash` calls | Hook decision shape + CLI handler tested; MCP stdio verified | `integrations/codex/`, `AGENTS.md` |
| Cursor | MCP-based (+ project rules) | Instruction/tool-use based; **no guaranteed pre-execution interception** documented | MCP stdio verified; `.cursor/mcp.json` schema from Cursor docs | `integrations/cursor/` |
| Gemini CLI | MCP-based (+ context/instructions) | Tool-use based | MCP stdio verified; `mcpServers` config from Gemini CLI docs | `integrations/gemini-cli/` |
| VS Code / GitHub Copilot Agent Mode | MCP-based | Tool-use based | MCP stdio verified; `.vscode/mcp.json` `servers` format per VS Code docs | `integrations/vscode/` |
| OpenAI Agents SDK | Native Python `FunctionTool` wrapper | Agent-invoked tool | Wrapper executed with `openai-agents 0.30.0` (isolated venv) | `integrations/openai-agents/`, `src/cmdproof/integrations/openai_agents.py` |
| LangChain | Native `StructuredTool` wrapper | Agent-invoked tool | Wrapper executed with `langchain-core 1.9.8` | `integrations/langchain/`, `src/cmdproof/integrations/langchain.py` |
| CrewAI | Native `BaseTool` wrapper + MCP client config | Agent-invoked tool | `BaseTool.run` verified with `crewai 1.15.56`; `MCPClient(StdioTransport)` connected to `cmdproof mcp serve` and returned INVALID | `integrations/crewai/`, `src/cmdproof/integrations/crewai.py` |
| Google ADK | Native `FunctionTool` wrapper + `McpToolset` | Agent-invoked tool | `FunctionTool` registered on `Agent` with `google-adk 2.17.1`; `McpToolset.get_tools()` listed all 5 CmdProof tools | `integrations/google-adk/`, `src/cmdproof/integrations/google_adk.py` |
| GitHub Action | CI step (composite action) | Non-zero exit fails the job | Action logic exercised via CLI/scan tests; workflow syntax checked in repo CI | `action.yml`, `integrations/github-action/` |
| pre-commit | Local commit hook | Non-zero exit blocks commit | `.pre-commit-hooks.yaml` contract; CLI exit codes tested | `.pre-commit-hooks.yaml`, `integrations/pre-commit/` |
| Portable skill | Instruction-only | None | — | `skills/cmdproof/SKILL.md` |
| `AGENTS.md` | Instruction-only | None | — | `AGENTS.md` |

"Verified here" means what was actually run on the maintainer's machine while
building v0.1.0. A host that was not run end-to-end (e.g. Cursor UI, Gemini CLI
binary, VS Code UI) is documented from its current official configuration
format and is marked MCP-based/instruction-based, not "enforced".

## Claude Code (native hook)

Official hooks reference: <https://code.claude.com/docs/en/hooks>

`.claude/settings.json`:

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

How it works:

1. Claude Code spawns the hook command and writes a JSON object to stdin with
   `hook_event_name: "PreToolUse"`, `tool_name: "Bash"`, and
   `tool_input.command`.
2. `cmdproof hook claude-code` validates the command.
3. For a blocked command it prints (exit 0):

   ```json
   {
     "hookSpecificOutput": {
       "hookEventName": "PreToolUse",
       "permissionDecision": "deny",
       "permissionDecisionReason": "CmdProof: INVALID command (1 error(s)). UNKNOWN_OPTION: unknown option '--verbsoe' for 'pytest'. Suggested correction: --verbose. The command was NOT executed. Fix it and validate again."
     }
   }
   ```

4. For `VALID` commands it prints **nothing** — the documented "no decision"
   path — so Claude Code's normal permission flow continues. CmdProof never
   returns `"allow"`.
5. `UNVERIFIED`/`UNSUPPORTED` are not blocked under the default
   `block-invalid` policy; use `--policy block-unverified` to block them.
6. Malformed stdin or internal errors produce no output and exit 0 (fail-open)
   with a message on stderr; a CmdProof crash never wedges the session.

Use `--policy warn` or `off` to disable blocking, or set
`CMDPROOF_HOOK_POLICY`. `--target-version 9.0.2` (or
`CMDPROOF_TARGET_VERSION`) enables version checks. MCP config and a reusable
skill are in `integrations/claude-code/` and `skills/cmdproof/SKILL.md`.

## OpenAI Codex (native hook)

Official hooks reference: <https://developers.openai.com/codex/hooks>

`.codex/hooks.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "cmdproof hook codex",
            "timeout": 15,
            "statusMessage": "Validating command with CmdProof"
          }
        ]
      }
    ]
  }
}
```

Codex sends the same `PreToolUse` input fields (`tool_name: "Bash"`,
`tool_input.command`, `hook_event_name`, `session_id`, ...). The handler returns
the documented `hookSpecificOutput` shape with `permissionDecision: "deny"`
(Codex also accepts the older `decision: "block"` shape, which CmdProof does
not need). For allowed commands no output is printed. Codex requires the user
to review/trust non-managed hooks via `/hooks` — CmdProof cannot and does not
bypass that.

`integrations/codex/` also contains a local plugin bundle
(`.codex-plugin/plugin.json` with bundled `hooks/hooks.json`), an MCP config
and an `AGENTS.md` snippet. Codex hooks are documented by OpenAI as a guardrail
rather than a complete enforcement boundary; do not rely on hooks alone for
security.

## Cursor (MCP-based)

`.cursor/mcp.json`:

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

Project rules (`integrations/cursor/rules/cmdproof.mdc`) instruct the agent to
call `validate_command` before running generated shell commands. Cursor does
not expose a documented pre-execution hook here, so this is **MCP/instruction
based**: there is no guaranteed interception.

## Gemini CLI (MCP-based)

`.gemini/settings.json` (per Gemini CLI MCP documentation, `mcpServers` object):

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"],
      "timeout": 30000,
      "trust": true
    }
  }
}
```

Add the instruction block from `integrations/gemini-cli/GEMINI.md` to project
context (`GEMINI.md`). MCP-based; no pre-execution interception.

## VS Code / GitHub Copilot Agent Mode (MCP-based)

`.vscode/mcp.json` uses `servers` and an explicit `type`:

```json
{
  "servers": {
    "cmdproof": {
      "type": "stdio",
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"]
    }
  }
}
```

Add `integrations/vscode/copilot-instructions.md` to
`.github/copilot-instructions.md` so Agent Mode calls CmdProof first.
MCP-based; no pre-execution interception.

## OpenAI Agents SDK (native wrapper)

```python
from agents import Agent
from cmdproof.integrations.openai_agents import cmdproof_tool

agent = Agent(
    name="Engineering Agent",
    instructions="Before executing a proposed shell command, validate it with CmdProof. "
                 "Never treat validation as execution approval.",
    tools=[cmdproof_tool()],
)
```

`cmdproof_tool()` returns a `FunctionTool` named `cmdproof_validate_command`
whose result is the JSON string of `ValidationResult`. Verified with
`openai-agents 0.30.0` in an isolated venv (its `openai` pin conflicts with
other frameworks installed together).

## LangChain (native wrapper)

```python
from cmdproof.integrations.langchain import cmdproof_validate_tool

tools = [cmdproof_validate_tool()]
result = tools[0].invoke({"command": "pytest --verbsoe"})
```

Verified with `langchain-core 1.9.8`.

## CrewAI (native wrapper + MCP)

```python
from crewai import Agent
from crewai.mcp import MCPServerStdio
from cmdproof.integrations.crewai import cmdproof_validate_tool

agent = Agent(
    role="Software Engineer",
    goal="Implement reliable software changes",
    backstory="An engineering agent that validates commands before running them.",
    tools=[cmdproof_validate_tool()],
    mcps=[
        MCPServerStdio(
            command="cmdproof",
            args=["mcp", "serve", "--transport", "stdio"],
            cache_tools_list=True,
        )
    ],
)
```

Verified with `crewai 1.15.56`: `BaseTool.run()` returns the JSON result, and
`crewai.mcp.client.MCPClient(StdioTransport(...))` connects to
`cmdproof mcp serve`, lists the five tools and returns INVALID for
`pytest --verbsoe`. Older CrewAI docs showing `"url": "http://localhost:8000/mcp"`
for MCP refer to remote HTTP servers; CmdProof v0.1 is stdio only, so the
`MCPServerStdio` command form is the supported one.

## Google ADK (native wrapper + MCP toolset)

```python
from google.adk.agents import Agent
from cmdproof.integrations.google_adk import cmdproof_function_tool

root_agent = Agent(
    name="engineering_agent",
    model="gemini-2.5-flash",
    instruction="Validate proposed shell commands with CmdProof before executing them.",
    tools=[cmdproof_function_tool()],
)
```

MCP variant:

```python
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="cmdproof",
            args=["mcp", "serve", "--transport", "stdio"],
        ),
        timeout=30,
    )
)
```

Verified with `google-adk 2.17.1`: `FunctionTool` is accepted by `Agent.tools`
and `McpToolset.get_tools()` returned all five CmdProof tools.

## GitHub Action

Root `action.yml` (composite):

```yaml
- uses: MajidAsghariTabrizi/cmdproof@v0.3.0
  with:
    paths: |
      README.md
      scripts/
      .github/workflows/
    policy: block-invalid
```

The action installs CmdProof from the action path with the configured Python
and runs `cmdproof scan` over the whitespace-separated `paths` input. Exit code
1 (invalid) or 2 (blocked unverified) fails the job. Tags/versions: use a
released tag (`v0.3.0`); see `integrations/github-action/README.md`.

v0.2.0 added pull request reporting (v0.3.0 makes report-only `warn` the default policy): inline workflow annotations, a Markdown job
summary, an opt-in deduplicated PR comment (`comment: true`, requires
`pull-requests: write`), changed-line scanning (`changed-only: true`), path
exclusions (`exclude`), and `severity-threshold` (`info`/`warning`/`error`). See
`docs/GITHUB_ACTIONS.md` and `docs/integrations/github-actions.md`.

## pre-commit

`.pre-commit-hooks.yaml` provides `cmdproof-scan` (`language: python`,
`entry: cmdproof scan`). Example `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/MajidAsghariTabrizi/cmdproof
    rev: v0.3.0
    hooks:
      - id: cmdproof-scan
```

Filenames are passed to `cmdproof scan`; supported file types are scanned
statically. See `integrations/pre-commit/README.md`.

## Instruction-only surfaces

`skills/cmdproof/SKILL.md` (Agent Skills front matter: `name`, `description`)
and root `AGENTS.md` teach agents when and how to call CmdProof and how to
interpret `INVALID` / `UNVERIFIED` / `UNSUPPORTED`. They do **not** enforce
anything by themselves; pair them with a hook or MCP config.
