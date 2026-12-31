# LangChain integration (native wrapper)

`cmdproof.integrations.langchain.cmdproof_validate_tool()` returns a LangChain
`StructuredTool` named `cmdproof_validate_command` with a Pydantic argument
schema (`command: str`).

Verified with **langchain-core 1.9.8**: `tool.invoke({"command": ...})` returned
the `ValidationResult` JSON string (`INVALID` for `docker compose up
--invalid-flag`, `VALID` for `docker compose up -d`).

## Install

```bash
pip install "cmdproof @ git+https://github.com/MajidAsghariTabrizi/cmdproof" langchain-core
```

## Example

```python
from cmdproof.integrations.langchain import cmdproof_validate_tool

tools = [cmdproof_validate_tool()]
result = tools[0].invoke({"command": "pytest --verbsoe"})
```

See `example.py` for a runnable script and a minimal LangChain agent example
comment.

## Notes

- The tool returns a JSON string; parse it to read `status`, `findings`,
  `suggestion` and `evidence`.
- `langchain-core` is imported lazily inside the factory; the wrapper module
  itself only needs Pydantic (already a CmdProof dependency).
- Requires LangChain's tool-calling agent to actually call the tool; no
  enforcement is added.
