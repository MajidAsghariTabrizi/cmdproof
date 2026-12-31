"""Stable public Python API for CmdProof."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from cmdproof.evidence import explain_finding_code
from cmdproof.models import Explanation, Finding, FindingCode, ScanResult, SupportedCommand, ValidationResult
from cmdproof.registry import SpecStore, get_default_store
from cmdproof.scanner import scan_paths as _scan_paths
from cmdproof.scanner import scan_script_file
from cmdproof.validator import validate_argv_vector, validate_command_text


def validate_command(
    command: str,
    *,
    shell: str = "posix",
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> ValidationResult:
    """Validate a simple POSIX-style command string without executing it.

    ``shell`` currently supports ``"posix"`` only. Pipelines, lists,
    redirections, substitutions and expansions return ``UNSUPPORTED``.
    """
    return validate_command_text(command, shell=shell, target_version=target_version, store=store or get_default_store())


def validate_argv(
    argv: Sequence[str],
    *,
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> ValidationResult:
    """Validate a structured argv vector (preferred over shell strings)."""
    if isinstance(argv, (str, bytes)):
        # Route through the parser so the user gets the structured UNSUPPORTED result.
        return validate_argv_vector(list(argv), target_version=target_version, store=store or get_default_store())  # type: ignore[arg-type]
    return validate_argv_vector(list(argv), target_version=target_version, store=store or get_default_store())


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
) -> ScanResult:
    """Scan files or directories for CLI commands. Nothing is executed.

    Optional ``exclude`` globs, ``diff_lines`` (from
    :func:`cmdproof.changed.parse_added_lines`) and ``severity_threshold``
    support pull request validation workflows.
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
    "explain_finding",
    "list_supported_commands",
    "scan_paths",
    "scan_script",
    "validate_argv",
    "validate_command",
]


def _unused(_: Any) -> None:  # pragma: no cover
    pass
