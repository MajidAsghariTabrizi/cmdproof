"""Optional framework adapters around the CmdProof validation engine.

Each module imports its third-party SDK lazily so ``import cmdproof`` never
requires any framework to be installed.

- :mod:`cmdproof.integrations.openai_agents` -> ``cmdproof_tool()``
- :mod:`cmdproof.integrations.langchain` -> ``cmdproof_validate_tool()``
- :mod:`cmdproof.integrations.crewai` -> ``cmdproof_validate_tool()``
- :mod:`cmdproof.integrations.google_adk` -> ``cmdproof_function_tool()``
"""

from __future__ import annotations

__all__ = [
    "openai_agents",
    "langchain",
    "crewai",
    "google_adk",
]
