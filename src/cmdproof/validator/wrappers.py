"""Known command-wrapper handling (env, sudo, command, time, nohup, timeout).

Wrappers are parsed with built-in, hand-audited wrapper specifications. After a
wrapper's own options, the remaining tokens are validated as a nested command
using the normal registry. Wrapper options are never executed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from cmdproof.models import Confidence, EvidenceSource, Finding, FindingCode, OptionSpec, Severity
from cmdproof.suggestions import closest_match
from cmdproof.validator.messages import finding_evidence

_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_DURATION_RE = re.compile(r"^\d+(\.\d+)?[smhd]?$")


def _opt(long: str | None = None, short: str | None = None, *, value: bool = False, value_name: str | None = None) -> OptionSpec:
    return OptionSpec(
        long=long,
        short=short,
        takes_value=value,
        value_name=value_name,
        description="builtin wrapper option",
    )


WRAPPER_OPTIONS: dict[str, list[OptionSpec]] = {
    "env": [
        _opt("--ignore-environment", "-i"),
        _opt("--unset", "-u", value=True, value_name="NAME"),
        _opt("--chdir", "-C", value=True, value_name="DIR"),
        _opt("--split-string", "-S", value=True, value_name="STRING"),
        _opt("--null", "-0"),
        _opt("--debug", "-v"),
        _opt("--help"),
        _opt("--version"),
    ],
    "sudo": [
        _opt("--user", "-u", value=True, value_name="USER"),
        _opt("--group", "-g", value=True, value_name="GROUP"),
        _opt("--host", "-h", value=True, value_name="HOST"),
        _opt("--prompt", "-p", value=True, value_name="PROMPT"),
        _opt("--close-from", "-C", value=True, value_name="NUM"),
        _opt("--chdir", "-D", value=True, value_name="DIR"),
        _opt("--role", "-r", value=True, value_name="ROLE"),
        _opt("--type", "-t", value=True, value_name="TYPE"),
        _opt("--command-timeout", "-T", value=True, value_name="TIMEOUT"),
        _opt("--other-user", "-U", value=True, value_name="USER"),
        _opt("--preserve-env", "-E"),
        _opt("--set-home", "-H"),
        _opt("--non-interactive", "-n"),
        _opt("--stdin", "-S"),
        _opt("--login", "-i"),
        _opt("--shell", "-s"),
        _opt("--edit", "-e"),
        _opt("--reset-timestamp", "-k"),
        _opt("--validate", "-v"),
        _opt("--list", "-l"),
        _opt("--remove-timestamp", "-K"),
        _opt("--help"),
        _opt("--version", "-V"),
    ],
    "command": [
        _opt(None, "-p"),
        _opt(None, "-v"),
        _opt(None, "-V"),
        _opt("--help"),
    ],
    "time": [
        _opt("--portability", "-p"),
        _opt("--verbose", "-v"),
        _opt("--append", "-a"),
        _opt("--output", "-o", value=True, value_name="FILE"),
        _opt("--format", "-f", value=True, value_name="FORMAT"),
        _opt("--help"),
        _opt("--version", "-V"),
    ],
    "nohup": [_opt("--help"), _opt("--version")],
    "timeout": [
        _opt("--signal", "-s", value=True, value_name="SIGNAL"),
        _opt("--kill-after", "-k", value=True, value_name="DURATION"),
        _opt("--preserve-status"),
        _opt("--foreground"),
        _opt("--verbose", "-v"),
        _opt("--help"),
        _opt("--version"),
    ],
}


@dataclass
class WrapperParse:
    chain: list[str] = field(default_factory=list)
    inner: list[str] | None = None
    findings: list[Finding] = field(default_factory=list)
    unverifiable_reason: str | None = None
    standalone_executable: str | None = None


def _wrapper_finding(
    code: FindingCode,
    severity: Severity,
    message: str,
    *,
    token: str | None = None,
    suggestion: str | None = None,
    option: str | None = None,
) -> Finding:
    return Finding(
        code=code,
        severity=severity,
        message=message,
        token=token,
        option=option,
        suggestion=suggestion,
        suggestion_confidence=Confidence.HIGH if suggestion else None,
        confidence=Confidence.HIGH,
        definitive=True,
        evidence=finding_evidence(EvidenceSource.BUILTIN_WRAPPER, "cmdproof:builtin-wrappers", "Built-in wrapper specification"),
    )


def _lookup(options: list[OptionSpec], name: str) -> OptionSpec | None:
    for opt in options:
        if name in (opt.long, opt.short) or name in opt.aliases:
            return opt
    return None


def _opt_names(options: list[OptionSpec]) -> list[str]:
    names: list[str] = []
    for o in options:
        for n in (o.long, o.short, *o.aliases):
            if n:
                names.append(n)
    return names


def strip_wrappers(argv: list[str]) -> WrapperParse:
    """Strip leading known wrappers from ``argv``.

    Returns the wrapper chain and the remaining inner command. When the input is
    only a wrapper invocation (e.g. ``sudo -l``) ``inner`` is ``None``.
    """
    result = WrapperParse()
    remaining = list(argv)
    while remaining:
        head = remaining[0]
        name = head.replace("\\", "/").rsplit("/", 1)[-1].lower()
        for suffix in (".exe", ".cmd", ".bat"):
            if name.endswith(suffix):
                name = name[: -len(suffix)]
                break
        if name not in WRAPPER_OPTIONS:
            break
        result.chain.append(name)
        options = WRAPPER_OPTIONS[name]
        names = _opt_names(options)
        i = 1
        describe_only = False
        used_split_string = False
        positional: list[str] = []
        after_dd = False
        while i < len(remaining):
            tok = remaining[i]
            if after_dd:
                positional = remaining[i:]
                break
            if tok == "--":
                after_dd = True
                i += 1
                continue
            if name in ("env", "sudo") and _ASSIGNMENT_RE.match(tok):
                i += 1
                continue
            if tok.startswith("--"):
                nm, sep, _val = tok.partition("=")
                opt = _lookup(options, nm)
                if opt is None:
                    sugg, _ = closest_match(nm, names, options=True)
                    result.findings.append(
                        _wrapper_finding(
                            FindingCode.UNKNOWN_OPTION,
                            Severity.ERROR,
                            f"unknown option '{nm}' for wrapper '{name}'",
                            token=nm,
                            option=nm,
                            suggestion=sugg,
                        )
                    )
                    i += 1
                    continue
                if opt.takes_value and not sep:
                    if i + 1 >= len(remaining):
                        result.findings.append(
                            _wrapper_finding(
                                FindingCode.MISSING_OPTION_VALUE,
                                Severity.ERROR,
                                f"option '{nm}' for wrapper '{name}' requires a value",
                                token=nm,
                                option=nm,
                            )
                        )
                        i += 1
                        continue
                    if nm == "--split-string":
                        used_split_string = True
                    i += 2
                    continue
                if nm == "--split-string":
                    used_split_string = True
                i += 1
                continue
            if tok.startswith("-") and len(tok) > 1:
                j = 1
                consumed_next = False
                while j < len(tok):
                    nm = "-" + tok[j]
                    opt = _lookup(options, nm)
                    if opt is None:
                        result.findings.append(
                            _wrapper_finding(
                                FindingCode.UNKNOWN_OPTION,
                                Severity.ERROR,
                                f"unknown option '{nm}' for wrapper '{name}'",
                                token=nm,
                                option=nm,
                            )
                        )
                        j += 1
                        continue
                    if opt.takes_value:
                        rest = tok[j + 1 :]
                        if not rest:
                            if i + 1 >= len(remaining):
                                result.findings.append(
                                    _wrapper_finding(
                                        FindingCode.MISSING_OPTION_VALUE,
                                        Severity.ERROR,
                                        f"option '{nm}' for wrapper '{name}' requires a value",
                                        token=nm,
                                        option=nm,
                                    )
                                )
                            else:
                                consumed_next = True
                        if nm == "-S" and name == "env":
                            used_split_string = True
                        break
                    if name == "command" and nm in ("-v", "-V"):
                        describe_only = True
                    j += 1
                i += 2 if consumed_next else 1
                continue
            positional = remaining[i:]
            break

        if used_split_string:
            result.unverifiable_reason = (
                f"'{name} -S' splits a string into a command line at runtime; CmdProof does not evaluate it"
            )
            return result
        if name == "command" and describe_only:
            result.standalone_executable = name
            result.inner = None
            return result
        if name == "timeout":
            if not positional:
                result.findings.append(
                    _wrapper_finding(
                        FindingCode.MISSING_REQUIRED_ARGUMENT,
                        Severity.ERROR,
                        "timeout requires a DURATION and a COMMAND",
                        token="timeout",
                    )
                )
                result.inner = None
                return result
            duration = positional[0]
            if not _DURATION_RE.match(duration):
                result.findings.append(
                    _wrapper_finding(
                        FindingCode.INVALID_ARGUMENT_VALUE,
                        Severity.ERROR,
                        f"invalid timeout duration '{duration}' (expected a number with optional s/m/h/d suffix)",
                        token=duration,
                    )
                )
            if len(positional) < 2:
                result.findings.append(
                    _wrapper_finding(
                        FindingCode.MISSING_REQUIRED_ARGUMENT,
                        Severity.ERROR,
                        "timeout requires a COMMAND after DURATION",
                        token="timeout",
                    )
                )
                result.inner = None
                return result
            remaining = positional[1:]
            continue
        if name == "nohup" and not positional:
            result.findings.append(
                _wrapper_finding(
                    FindingCode.MISSING_REQUIRED_ARGUMENT,
                    Severity.ERROR,
                    "nohup requires a COMMAND",
                    token="nohup",
                )
            )
            result.inner = None
            return result
        if not positional:
            result.standalone_executable = name
            result.inner = None
            return result
        remaining = positional

    result.inner = remaining
    return result
