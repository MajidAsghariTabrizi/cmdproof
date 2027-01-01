"""Stable public Python API for CmdProof."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

from cmdproof.corrections import CorrectionPlan, build_correction
from cmdproof.evidence import explain_finding_code
from cmdproof.models import Explanation, Finding, FindingCode, ScanResult, SupportedCommand, ValidationResult
from cmdproof.registry import SpecStore, get_default_store
from cmdproof.scanner import scan_paths as _scan_paths
from cmdproof.scanner import scan_script_file
from cmdproof.scanner import scan_text as _scan_text
from cmdproof.validator import validate_argv_vector, validate_command_text

if TYPE_CHECKING:
    from cmdproof.preflight.models import PreflightResult


def validate_command(
    command: str,
    *,
    shell: str = "posix",
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> ValidationResult:
    """Validate a simple POSIX-style command string without executing it.

    ``shell`` currently supports ``"posix"`` only. Pipelines, lists,
    redirections, substitutions and expansions return ``UNSUPPORTED``.
    ``extension_context`` enables plugin/extension-aware classification for
    tools whose option surface can be extended by project plugins (e.g.
    pytest): unknown options are then reported as UNVERIFIED instead of
    INVALID.
    """
    return validate_command_text(
        command,
        shell=shell,
        target_version=target_version,
        store=store or get_default_store(),
        extension_context=extension_context,
    )


def validate_argv(
    argv: Sequence[str],
    *,
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> ValidationResult:
    """Validate a structured argv vector (preferred over shell strings)."""
    if isinstance(argv, (str, bytes)):
        # Route through the parser so the user gets the structured UNSUPPORTED result.
        return validate_argv_vector(list(argv), target_version=target_version, store=store or get_default_store(), extension_context=extension_context)  # type: ignore[arg-type]
    return validate_argv_vector(list(argv), target_version=target_version, store=store or get_default_store(), extension_context=extension_context)


def scan_paths(
    paths: Sequence[str | Path],
    *,
    root: str | Path | None = None,
    policy: str = "block-invalid",
    target_version: str | None = None,
    include_builtins: bool = False,
    exclude: Sequence[str] | None = None,
    diff_lines: dict[str, set[int]] | None = None,
    severity_threshold: str = "info",
    store: SpecStore | None = None,
    extension_context: bool | None = None,
) -> ScanResult:
    """Scan files or directories for CLI commands. Nothing is executed.

    Optional ``exclude`` globs, ``diff_lines`` (from
    :func:`cmdproof.changed.parse_added_lines`) and ``severity_threshold``
    support pull request validation workflows. ``extension_context`` forces or
    disables plugin/extension-aware validation; ``None`` auto-detects.
    """
    return _scan_paths(
        paths,
        root=root,
        policy=policy,
        target_version=target_version,
        include_builtins=include_builtins,
        exclude=exclude,
        diff_lines=diff_lines,
        severity_threshold=severity_threshold,
        store=store or get_default_store(),
        extension_context=extension_context,
    )


def scan_script(
    path: str | Path,
    *,
    workspace_root: str | Path | None = None,
    policy: str = "block-invalid",
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> ScanResult:
    """Scan a single script or documentation file inside a workspace root.

    Raises ``ValueError`` for path traversal, symlink escapes, sensitive files,
    oversized files and unsupported formats.
    """
    return scan_script_file(
        path,
        workspace_root=workspace_root,
        policy=policy,
        target_version=target_version,
        store=store or get_default_store(),
    )


def scan_text(
    text: str,
    *,
    filename: str = "README.md",
    policy: str = "warn",
    target_version: str | None = None,
    include_builtins: bool = False,
    severity_threshold: str = "info",
    store: SpecStore | None = None,
    extension_context: bool | None = None,
) -> ScanResult:
    """Scan in-memory documentation or script text without touching the disk.

    ``filename`` selects the extractor by extension (``README.md``, ``ci.yml``,
    ``setup.sh`` ...). Nothing is executed; the text is only read as data.
    """
    return _scan_text(
        text,
        filename=filename,
        policy=policy,
        target_version=target_version,
        include_builtins=include_builtins,
        severity_threshold=severity_threshold,
        store=store,
        extension_context=extension_context,
    )

def plan_command(
    command: str,
    *,
    shell: str = "posix",
    harness: str | None = None,
    context: str | Path | None = None,
    target_version: str | None = None,
    extension_context: bool = False,
    store: SpecStore | None = None,
) -> PreflightResult:
    """Static execution preflight profile for an AI coding harness.

    Separates command validity from execution compatibility (lifecycle,
    interaction, output, recommended mode, completion strategy and cleanup).
    Never executes the command or project scripts. See :mod:`cmdproof.preflight`.
    """
    from cmdproof.preflight import plan_command as _plan_command

    return _plan_command(
        command,
        shell=shell,
        harness=harness,
        context=context,
        target_version=target_version,
        extension_context=extension_context,
        store=store,
    )


def list_supported_commands(store: SpecStore | None = None) -> list[SupportedCommand]:
    """List executables covered by a verified specification."""
    return (store or get_default_store()).list_supported()


def explain_finding(
    code: str | FindingCode,
    *,
    command: str | None = None,
    argv: Sequence[str] | None = None,
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> Explanation:
    """Explain a finding code, optionally with findings from a specific command."""
    explanation = explain_finding_code(code)
    if command is not None and argv is not None:
        raise ValueError("pass either command or argv, not both")
    findings: list[Finding] = []
    if command is not None or argv is not None:
        result = validate_argv(list(argv), target_version=target_version, store=store) if argv is not None else validate_command(
            command or "", target_version=target_version, store=store
        )
        findings = [f for f in result.findings if f.code == explanation.code]
    explanation.findings = findings
    return explanation


__all__ = [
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


def _unused(_: Any) -> None:  # pragma: no cover
    pass
