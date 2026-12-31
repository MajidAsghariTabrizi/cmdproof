# Installing the CmdProof agent skill

`SKILL.md` follows the Agent Skills format (YAML front matter with `name` and
`description`). The skill is instruction-only: pair it with an MCP config or a
hook for enforcement.

| Agent | Install |
|---|---|
| Claude Code | Copy `skills/cmdproof/` to `.claude/skills/cmdproof/` (project) or `~/.claude/skills/cmdproof/` (user) |
| OpenAI Codex | Copy `skills/cmdproof/` to `.codex/skills/cmdproof/` (or your Codex skills directory) and/or append `AGENTS.md` to project instructions |
| Cursor | Copy `SKILL.md` content into `.cursor/rules/cmdproof.mdc` (see `integrations/cursor/rules/`) or your skills folder |
| Gemini CLI | Reference the skill content in `GEMINI.md` (see `integrations/gemini-cli/GEMINI.md`) |
| Other compatible agents | Place the `cmdproof/` folder in the agent's skills directory; front matter is standard Agent Skills (`name`, `description`) |

Verify the agent sees the skill: in Claude Code, `/skills` should list
`cmdproof`.
