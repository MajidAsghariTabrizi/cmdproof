"""CmdProof — a type checker for terminal commands.

Public API:

>>> from cmdproof import validate_command
>>> result = validate_command("pytest --verbsoe")
>>> result.status.value
'INVALID'
"""

from cmdproof._version import __version__
from cmdproof.api import (
    CorrectionPlan,
    build_correction,
    explain_finding,
    list_supported_commands,
    scan_paths,
    scan_script,
    scan_text,
    validate_argv,
    validate_command,
)

__all__ = [
    "__version__",
    "CorrectionPlan",
    "build_correction",
    "explain_finding",
    "list_supported_commands",
    "scan_paths",
    "scan_script",
    "scan_text",
    "validate_argv",
    "validate_command",
]
