"""Evidence helpers and the finding-code catalogue."""

from __future__ import annotations

from pathlib import Path

from cmdproof.models import (
    CommandSpec,
    Evidence,
    EvidenceSource,
    Explanation,
    FindingCatalogEntry,
    FindingCode,
    OptionSpec,
)

CATALOG: dict[FindingCode, FindingCatalogEntry] = {
    FindingCode.UNKNOWN_COMMAND: FindingCatalogEntry(
        code=FindingCode.UNKNOWN_COMMAND,
        title="Unknown command",
        summary=(
            "CmdProof has no verified specification for this executable, so it cannot confirm "
            "its options, subcommands or syntax. This does not mean the command is invalid."
        ),
        how_to_fix=(
            "Check the executable name for typos. If the tool is intentional, pass a structured "
            "argv vector or add a command specification adapter; CmdProof never guesses."
        ),
        # Unknown executables produce UNVERIFIED_COMMAND, not UNKNOWN_COMMAND.
        example_invalid=None,
        example_valid="docker ps",
    ),
    FindingCode.UNKNOWN_SUBCOMMAND: FindingCatalogEntry(
        code=FindingCode.UNKNOWN_SUBCOMMAND,
        title="Unknown subcommand",
        summary="The specification for this CLI does not define the given subcommand.",
        how_to_fix="Use the suggested subcommand or run the tool's own help to list valid subcommands.",
        example_invalid="git comit -m 'msg'",
        example_valid="git commit -m 'msg'",
    ),
    FindingCode.UNKNOWN_OPTION: FindingCatalogEntry(
        code=FindingCode.UNKNOWN_OPTION,
        title="Unknown option",
        summary=(
            "The option is not defined for this command or subcommand in the verified "
            "specification used for validation."
        ),
        how_to_fix="Fix the typo using the suggestion, or consult the CLI's help for the supported option.",
        example_invalid="pytest --verbsoe",
        example_valid="pytest --verbose",
    ),
    FindingCode.MISSING_OPTION_VALUE: FindingCatalogEntry(
        code=FindingCode.MISSING_OPTION_VALUE,
        title="Missing option value",
        summary="This option requires a value, but no value was provided.",
        how_to_fix="Pass the value directly after the option or with --option=value.",
        example_invalid="git commit -m",
        example_valid="git commit -m 'fix tests'",
    ),
    FindingCode.INVALID_OPTION_VALUE: FindingCatalogEntry(
        code=FindingCode.INVALID_OPTION_VALUE,
        title="Invalid option value",
        summary="The value supplied to this option is not one of the documented choices, or the option takes no value.",
        how_to_fix="Use one of the documented values for the option.",
        example_invalid="pytest --tb=wrong",
        example_valid="pytest --tb=short",
    ),
    FindingCode.INVALID_ARGUMENT_VALUE: FindingCatalogEntry(
        code=FindingCode.INVALID_ARGUMENT_VALUE,
        title="Invalid argument value",
        summary="A positional argument does not match the documented choices for this command.",
        how_to_fix="Use one of the documented values.",
        example_invalid="timeout abc docker ps",
        example_valid="timeout 5s docker ps",
    ),
    FindingCode.UNEXPECTED_ARGUMENT: FindingCatalogEntry(
        code=FindingCode.UNEXPECTED_ARGUMENT,
        title="Unexpected argument",
        summary="More positional arguments were supplied than this command accepts.",
        how_to_fix="Remove the extra argument or check the command's usage for the correct form.",
        example_invalid="docker pull alpine extra-arg",
        example_valid="docker pull alpine",
    ),
    FindingCode.MISSING_REQUIRED_ARGUMENT: FindingCatalogEntry(
        code=FindingCode.MISSING_REQUIRED_ARGUMENT,
        title="Missing required argument",
        summary="A required positional argument was not supplied.",
        how_to_fix="Add the missing argument described in the message.",
        example_invalid="docker run",
        example_valid="docker run alpine",
    ),
    FindingCode.DUPLICATE_CONFLICT: FindingCatalogEntry(
        code=FindingCode.DUPLICATE_CONFLICT,
        title="Conflicting duplicate option",
        summary="A non-repeatable option was supplied more than once with different values.",
        how_to_fix="Pass the option once. If the tool lets the last value win, remove the earlier value.",
        example_invalid="pytest --tb=short --tb=long",
        example_valid="pytest --tb=short",
    ),
    FindingCode.DEPRECATED_OPTION: FindingCatalogEntry(
        code=FindingCode.DEPRECATED_OPTION,
        title="Deprecated option",
        summary="The option is still accepted by the specification but is documented as deprecated.",
        how_to_fix="Use the replacement documented in the finding message.",
        example_invalid="uv run --index-url https://pypi.org/simple pytest -q",
        example_valid="uv run pytest -q",
    ),
    FindingCode.DEPRECATED_SUBCOMMAND: FindingCatalogEntry(
        code=FindingCode.DEPRECATED_SUBCOMMAND,
        title="Deprecated subcommand",
        summary="The subcommand is marked deprecated in the specification.",
        how_to_fix="Use the replacement subcommand when one is documented.",
        example_invalid='git stash save "msg"',
        example_valid='git stash push -m "msg"',
    ),
    FindingCode.UNSUPPORTED_SYNTAX: FindingCatalogEntry(
        code=FindingCode.UNSUPPORTED_SYNTAX,
        title="Unsupported shell syntax",
        summary=(
            "CmdProof v0.1 only validates simple POSIX-style commands and structured argv. "
            "Pipelines, lists, redirections, substitutions, expansions and multi-line input "
            "are explicitly rejected rather than silently ignored."
        ),
        how_to_fix="Validate each simple command separately, or pass a structured argv vector.",
        example_invalid="git status && git add .",
        example_valid="git status",
    ),
    FindingCode.VERSION_MISMATCH: FindingCatalogEntry(
        code=FindingCode.VERSION_MISMATCH,
        title="Version mismatch",
        summary=(
            "The specification used for validation was verified against a different CLI version "
            "than the target version, so its findings would not be reliable."
        ),
        how_to_fix="Install or refresh a specification for the installed CLI version.",
        example_invalid=None,
        example_valid=None,
    ),
    FindingCode.UNVERIFIED_COMMAND: FindingCatalogEntry(
        code=FindingCode.UNVERIFIED_COMMAND,
        title="Unverified command",
        summary=(
            "The executable is known but this particular construct (for example a plugin, alias "
            "or user-defined option) is outside the verified specification. CmdProof does not "
            "claim the command is valid or invalid."
        ),
        how_to_fix="Validate with an explicit specification, or inspect the tool's own help.",
        example_invalid="git my-custom-alias",
        example_valid="git status",
    ),
}


def spec_evidence(
    *,
    spec: CommandSpec | None,
    spec_path: str | None,
    source: EvidenceSource,
    explanation: str | None = None,
    option: OptionSpec | None = None,
) -> Evidence:
    refs = list(spec.source.references) if spec else []
    reference = spec_path or (refs[0] if refs else (spec.name if spec else "cmdproof"))
    return Evidence(
        source=source,
        reference=reference,
        docs=refs,
        spec_name=spec.name if spec else None,
        spec_version=spec.version_tested if spec else None,
        spec_confidence=spec.confidence if spec else None,
        explanation=explanation,
    )


def wrapper_evidence(explanation: str) -> Evidence:
    return Evidence(
        source=EvidenceSource.BUILTIN_WRAPPER,
        reference="cmdproof:builtin-wrappers",
        docs=[],
        explanation=explanation,
    )


def explain_finding_code(code: str | FindingCode) -> Explanation:
    """Return the documented explanation for a finding code."""
    try:
        parsed = code if isinstance(code, FindingCode) else FindingCode(str(code).upper())
    except ValueError as exc:
        valid = ", ".join(c.value for c in FindingCode)
        raise ValueError(f"unknown finding code {code!r}; valid codes: {valid}") from exc
    entry = CATALOG[parsed]
    return Explanation(
        code=entry.code,
        title=entry.title,
        summary=entry.summary,
        how_to_fix=entry.how_to_fix,
        example_invalid=entry.example_invalid,
        example_valid=entry.example_valid,
    )


def relative_spec_path(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except Exception:
        return path.as_posix()
