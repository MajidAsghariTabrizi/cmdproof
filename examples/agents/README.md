# Agent framework examples

Each example is a small runnable script plus README under `integrations/`:

- OpenAI Agents SDK — `integrations/openai-agents/example.py`
- LangChain — `integrations/langchain/example.py`
- CrewAI — `integrations/crewai/example.py`
- Google ADK — `integrations/google-adk/example.py`

All wrappers call the same local engine (`cmdproof.api.validate_command`) and
return the schema-versioned `ValidationResult` JSON. None of them executes the
validated command or authorizes execution.

The MCP-based alternative works for any MCP-capable agent: run
`cmdproof mcp serve --transport stdio` and call `validate_command` / `validate_argv`.
