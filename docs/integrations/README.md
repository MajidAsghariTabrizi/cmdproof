# AI coding agent integrations

CmdProof validates CLI commands statically against version-aware specifications.
It can be wired into agents and frameworks at several levels. Each page states
honestly which level it provides:

| Kind | What it means |
|---|---|
| **Native hook** | The agent calls `cmdproof hook <harness>` before a shell tool executes. Implements the documented hook schema; only `deny` or no output is ever returned. Automated schema tests exist; a live run inside the vendor binary is only claimed where noted. |
| **SDK integration** | A Python tool wrapper for an agent framework, exercised by automated tests against a real framework version. |
| **MCP compatibility** | CmdProof's stdio MCP server is configured in the host. The agent chooses to call the validation tools; no pre-execution interception is claimed. |
| **Configuration example** | A ready-to-copy config/instruction file. Not live-tested in the vendor application unless stated. |
| **Live-tested** | Exercised end-to-end in the real application in this environment (stated explicitly on the page when true). |

CmdProof is not an official partner or endorsed integration of any of these
projects unless explicitly stated. `VALID` is never execution approval.

## Index

| Target | Mechanism | Page | Bundled files |
|---|---|---|---|
| Claude Code | Native `PreToolUse` hook + MCP + skill | [claude-code.md](claude-code.md) | `integrations/claude-code/`, `skills/cmdproof/` |
| OpenAI Codex | Native hook + MCP + `AGENTS.md` + plugin bundle | [codex.md](codex.md) | `integrations/codex/` |
| OpenCode | MCP + `AGENTS.md` instructions | [opencode.md](opencode.md) | `integrations/opencode/` |
| Cline | MCP + `.clinerules` instructions | [cline.md](cline.md) | `integrations/cline/` |
| OpenAI Agents SDK | SDK tool wrapper (`FunctionTool`) | [openai-agents.md](openai-agents.md) | `integrations/openai-agents/` |
| LangChain / LangGraph | SDK tool wrapper (`StructuredTool`) | [langchain.md](langchain.md) | `integrations/langchain/` |
| CrewAI | SDK tool wrapper + MCP client | [crewai.md](crewai.md) | `integrations/crewai/` |
| Google ADK | SDK function tool + `McpToolset` | [google-adk.md](google-adk.md) | `integrations/google-adk/` |
| GitHub Actions | Composite action with annotations, summary, opt-in PR comment | [github-actions.md](github-actions.md) | `action.yml`, `integrations/github-action/` |
| Cursor | MCP + rule file (configuration example) | [cursor.md](cursor.md) | `integrations/cursor/` |
| Gemini CLI | MCP + `GEMINI.md` (configuration example) | [gemini-cli.md](gemini-cli.md) | `integrations/gemini-cli/` |
| VS Code / Copilot | MCP (`servers` format) + instructions (configuration example) | [vscode.md](vscode.md) | `integrations/vscode/` |

Pre-commit: [integrations/pre-commit/](../../integrations/pre-commit/README.md).
Generic MCP config: [docs/MCP.md](../MCP.md). Harness matrix:
[docs/HARNESS_INTEGRATIONS.md](../HARNESS_INTEGRATIONS.md).

## Common installation

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

Requires Python 3.11+. The `[mcp]` extra installs `mcp>=2.4,<3`.

## Common verification smoke test

```bash
cmdproof check "pytest --verbsoe"   # exit 1, INVALID, suggests --verbose
cmdproof check "pytest --verbose"   # exit 0, VALID
```

For MCP hosts, the server exposes `validate_command`, `validate_argv`,
`scan_script`, `list_supported_commands` and `get_validation_explanation`; it is
covered by automated tests using the official MCP Python client
(`tests/integration/test_mcp_server.py`).
