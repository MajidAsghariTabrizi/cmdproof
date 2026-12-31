"""Core validation engine.

Turns a parsed argv into a :class:`ValidationResult` using verified command
specifications. The engine never executes, evaluates or expands anything.
"""

from __future__ import annotations

from dataclasses import dataclass

from cmdproof._version import __version__
from cmdproof.evidence import relative_spec_path, spec_evidence
from cmdproof.models import (
    CommandSpec,
    Confidence,
    Evidence,
    EvidenceSource,
    Finding,
    FindingCode,
    OptionSpec,
    PositionalSpec,
    Severity,
    SpecInfo,
    Status,
    SubcommandSpec,
    ValidationResult,
)
from cmdproof.parser import ParsedCommand, parse_argv, parse_command
from cmdproof.registry import SpecStore, get_default_store, normalize_executable
from cmdproof.registry.versions import version_in_range
from cmdproof.suggestions import closest_match, suggest_value
from cmdproof.validator.wrappers import _wrapper_finding, strip_wrappers


def _is_negative_number(tok: str) -> bool:
    if not tok.startswith("-") or len(tok) < 2:
        return False
    body = tok[1:]
    try:
        float(body)
    except ValueError:
        return False
    return True


def _is_option_token(tok: str) -> bool:
    return tok.startswith("-") and len(tok) > 1 and not _is_negative_number(tok)


@dataclass
class _Node:
    label: str
    lookup: dict[str, OptionSpec]
    subcommands: dict[str, tuple[str, SubcommandSpec]]
    subcommand_names: list[str]
    positionals: list[PositionalSpec]
    unknown_option_policy: str
    unknown_subcommand_policy: str
    option_style: str
    external_subcommands: bool = False
    opaque: bool = False


def _option_names(opt: OptionSpec) -> list[str]:
    names = [opt.long, opt.short, *opt.aliases]
    return [n for n in names if n]


def _root_node(spec: CommandSpec) -> _Node:
    lookup: dict[str, OptionSpec] = {}
    for opt in spec.global_options:
        for n in _option_names(opt):
            lookup.setdefault(n, opt)
    return _Node(
        label=spec.name,
        lookup=lookup,
        subcommands=_subcommand_map(spec.subcommands),
        subcommand_names=_subcommand_names(spec.subcommands),
        positionals=list(spec.positionals),
        unknown_option_policy=spec.unknown_option_policy,
        unknown_subcommand_policy=spec.unknown_subcommand_policy,
        option_style=spec.option_style,
        external_subcommands=spec.external_subcommands,
        opaque=spec.opaque,
    )


def _subcommand_map(subs: dict[str, SubcommandSpec]) -> dict[str, tuple[str, SubcommandSpec]]:
    out: dict[str, tuple[str, SubcommandSpec]] = {}
    for name, sub in subs.items():
        out[name.lower()] = (name, sub)
        for alias in sub.aliases:
            out.setdefault(alias.lower(), (name, sub))
    return out


def _subcommand_names(subs: dict[str, SubcommandSpec]) -> list[str]:
    names: list[str] = []
    for name, sub in subs.items():
        names.append(name)
        names.extend(sub.aliases)
    return names


def _child_node(spec: CommandSpec, parent: _Node, sub: SubcommandSpec) -> _Node:
    # Options from ancestor commands (parent scope, its ancestors and the
    # root globals) remain available after a subcommand unless the subcommand
    # shadows the same name with its own option definition.
    lookup: dict[str, OptionSpec] = dict(parent.lookup)
    for opt in sub.options:
        for n in _option_names(opt):
            lookup[n] = opt
    return _Node(
        label=f"{parent.label} {sub.name}",
        lookup=lookup,
        subcommands=_subcommand_map(sub.subcommands),
        subcommand_names=_subcommand_names(sub.subcommands),
        positionals=list(sub.positionals),
        unknown_option_policy=sub.unknown_option_policy or parent.unknown_option_policy,
        unknown_subcommand_policy=sub.unknown_subcommand_policy or parent.unknown_subcommand_policy,
        option_style=sub.option_style or parent.option_style,
        external_subcommands=sub.external_subcommands,
        opaque=sub.opaque,
    )


def _base_result(
    *,
    parsed: ParsedCommand,
    original_command: str | None,
    shell: str,
    validation_mode: str,
) -> ValidationResult:
    return ValidationResult(
        tool_version=__version__,
        status=Status.VALID,
        summary="",
        original_command=original_command,
        argv=list(parsed.argv) if parsed.argv else None,
        shell=shell,  # type: ignore[arg-type]
        validation_mode=validation_mode,  # type: ignore[arg-type]
    )


def _unsupported_result(
    issue_message: str,
    *,
    token: str | None,
    parsed: ParsedCommand,
    original_command: str | None,
    shell: str,
    validation_mode: str,
) -> ValidationResult:
    finding = Finding(
        code=FindingCode.UNSUPPORTED_SYNTAX,
        severity=Severity.ERROR,
        message=issue_message,
        token=token,
        confidence=Confidence.HIGH,
        definitive=True,
        evidence=Evidence(
            source=EvidenceSource.NONE,
            reference="cmdproof:parser",
            explanation="Static POSIX command parser rejected the input before any validation.",
        ),
    )
    result = _base_result(parsed=parsed, original_command=original_command, shell=shell, validation_mode=validation_mode)
    result.status = Status.UNSUPPORTED
    result.findings = [finding]
    result.confidence = Confidence.HIGH
    result.summary = f"UNSUPPORTED: {issue_message}"
    return result


def validate_parsed(
    parsed: ParsedCommand,
    *,
    original_command: str | None = None,
    shell: str | None = None,
    target_version: str | None = None,
    store: SpecStore | None = None,
    validation_mode: str = "static",
    extension_context: bool = False,
) -> ValidationResult:
    """Validate an already parsed command against the registry."""
    shell_name = shell or parsed.mode
    if not parsed.ok:
        issue = parsed.issues[0]
        return _unsupported_result(
            issue.message,
            token=issue.token,
            parsed=parsed,
            original_command=original_command,
            shell=shell_name,
            validation_mode=validation_mode,
        )

    store = store or get_default_store()
    wrapped = strip_wrappers(parsed.argv)

    if wrapped.unverifiable_reason:
        finding = _wrapper_finding(
            FindingCode.UNVERIFIED_COMMAND,
            Severity.WARNING,
            wrapped.unverifiable_reason,
            token=wrapped.chain[0] if wrapped.chain else None,
        )
        result = _base_result(parsed=parsed, original_command=original_command, shell=shell_name, validation_mode=validation_mode)
        result.status = Status.UNVERIFIED
        result.executable = wrapped.chain[0] if wrapped.chain else None
        result.wrapper_chain = list(wrapped.chain)
        result.findings = [finding]
        result.confidence = Confidence.MEDIUM
        result.summary = f"UNVERIFIED: {wrapped.unverifiable_reason}"
        return result

    if wrapped.findings:
        result = _base_result(parsed=parsed, original_command=original_command, shell=shell_name, validation_mode=validation_mode)
        result.status = Status.INVALID if any(f.severity == Severity.ERROR for f in wrapped.findings) else Status.VALID
        result.executable = wrapped.chain[0] if wrapped.chain else None
        result.wrapper_chain = list(wrapped.chain)
        result.findings = list(wrapped.findings)
        result.confidence = Confidence.HIGH
        result.summary = f"{result.status.value}: wrapper invocation is invalid."
        return result

    if wrapped.inner is None:
        wrapper_name = wrapped.chain[0] if wrapped.chain else None
        result = _base_result(parsed=parsed, original_command=original_command, shell=shell_name, validation_mode=validation_mode)
        result.status = Status.VALID
        result.executable = wrapper_name
        result.wrapper_chain = list(wrapped.chain)
        result.confidence = Confidence.HIGH
        result.summary = f"VALID: wrapper invocation '{' '.join(wrapped.chain)}' is structurally valid."
        return result

    result = _validate_inner(
        inner=wrapped.inner,
        parsed=parsed,
        original_command=original_command,
        shell_name=shell_name,
        target_version=target_version,
        store=store,
        validation_mode=validation_mode,
        extension_context=extension_context,
    )
    result.wrapper_chain = list(wrapped.chain)
    return result


def _validate_inner(
    *,
    inner: list[str],
    parsed: ParsedCommand,
    original_command: str | None,
    shell_name: str,
    target_version: str | None,
    store: SpecStore,
    validation_mode: str,
    extension_context: bool = False,
) -> ValidationResult:
    result = _base_result(parsed=parsed, original_command=original_command, shell=shell_name, validation_mode=validation_mode)
    exe_token = inner[0]
    exe_name = normalize_executable(exe_token)
    resolved = store.resolve(exe_name)

    if resolved is None:
        finding = Finding(
            code=FindingCode.UNVERIFIED_COMMAND,
            severity=Severity.WARNING,
            message=(
                f"no verified specification is available for executable '{exe_name}'; "
                "CmdProof cannot confirm or reject its options, subcommands or syntax"
            ),
            token=exe_token,
            confidence=Confidence.HIGH,
            definitive=True,
            evidence=Evidence(
                source=EvidenceSource.NONE,
                reference="none",
                explanation="No built-in, plugin or cached local specification matched this executable.",
            ),
        )
        result.status = Status.UNVERIFIED
        result.executable = exe_name
        result.findings = [finding]
        result.confidence = Confidence.LOW
        result.summary = f"UNVERIFIED: no verified specification for executable '{exe_name}'."
        return result

    spec = resolved.spec
    evidence_source = (
        EvidenceSource.CACHED_LOCAL_SPEC
        if resolved.kind == "cached-local"
        else EvidenceSource.BUILTIN_SPEC
    )
    spec_path = relative_spec_path(resolved.path)

    effective_version = target_version or store.get_cached_version(exe_name)
    if effective_version and not version_in_range(effective_version, spec.version_range):
        cached = store.resolve_cached(exe_name)
        if cached is not None and (
            version_in_range(effective_version, cached.spec.version_range)
            or cached.spec.version_tested == effective_version
        ):
            resolved = cached
            spec = cached.spec
            evidence_source = EvidenceSource.CACHED_LOCAL_SPEC
            spec_path = relative_spec_path(cached.path)
        else:
            finding = Finding(
                code=FindingCode.VERSION_MISMATCH,
                severity=Severity.WARNING,
                message=(
                    f"detected {spec.name} version {effective_version} is outside the verified range "
                    f"'{spec.version_range}' (specification tested against {spec.version_tested}); "
                    f"run 'cmdproof specs refresh {spec.name} --allow-help-probe' to refresh evidence"
                ),
                token=exe_token,
                cli_version=effective_version,
                confidence=Confidence.HIGH,
                definitive=True,
                evidence=spec_evidence(
                    spec=spec,
                    spec_path=spec_path,
                    source=evidence_source,
                    explanation="The specification used for validation was verified against a different version.",
                ),
            )
            result.status = Status.UNVERIFIED
            result.executable = spec.executable
            result.findings = [finding]
            result.confidence = Confidence.MEDIUM
            result.spec = _spec_info(spec, resolved.kind, spec_path)
            result.summary = (
                f"UNVERIFIED: {spec.name} version {effective_version} is outside the verified "
                f"range of the available specification ({spec.version_tested})."
            )
            return result

    result.spec = _spec_info(spec, resolved.kind, spec_path)
    result.executable = spec.executable
    if exe_token != exe_name and ("/" in exe_token or "\\" in exe_token):
        result.executable_path = exe_token

    def ev(explanation: str | None = None) -> Evidence:
        return spec_evidence(
            spec=spec,
            spec_path=spec_path,
            source=evidence_source,
            explanation=explanation,
        )

    findings: list[Finding] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def add(finding: Finding) -> None:
        key = (finding.code.value, finding.token or "", finding.message)
        if key in seen_keys:
            return
        seen_keys.add(key)
        findings.append(finding)

    def make(
        code: FindingCode,
        severity: Severity,
        message: str,
        *,
        token: str | None = None,
        option: str | None = None,
        suggestion: str | None = None,
        suggestion_confidence: Confidence | None = None,
        confidence: Confidence = Confidence.HIGH,
        definitive: bool = True,
        doc_ref: str | None = None,
        details: dict | None = None,
        explanation: str | None = None,
    ) -> Finding:
        return Finding(
            code=code,
            severity=severity,
            message=message,
            token=token,
            option=option,
            suggestion=suggestion,
            suggestion_confidence=suggestion_confidence,
            cli_version=effective_version or spec.version_tested,
            confidence=confidence,
            definitive=definitive,
            evidence=ev(explanation),
            doc_ref=doc_ref or (spec.source.references[0] if spec.source.references else None),
            details=details or {},
        )

    root = _root_node(spec)
    node = root
    sub_path: list[str] = []
    pos_slot_idx = 0
    pos_count = 0
    seen_option_values: dict[str, list[str | None]] = {}
    deprecated_emitted: set[str] = set()
    unverified = False
    terminated = False
    after_dd = False
    help_requested = False
    i = 1  # inner[0] is the executable

    def reset_scope() -> None:
        nonlocal pos_slot_idx, pos_count, seen_option_values, deprecated_emitted
        pos_slot_idx = 0
        pos_count = 0
        seen_option_values = {}
        deprecated_emitted = set()

    def is_known_option_token(tok: str, *, exact_short_only: bool = False) -> bool:
        """True when ``tok`` names an option known at the current command node."""
        if tok == "--":
            return True
        if tok.startswith("--"):
            name = tok.partition("=")[0]
            if name in node.lookup:
                return True
            if name.startswith("--no-"):
                base = node.lookup.get("--" + name[5:])
                if base is not None and (not base.takes_value or base.value_optional) and base.negatable:
                    return True
            return False
        if tok.startswith("-") and len(tok) > 1:
            if exact_short_only:
                return tok in node.lookup
            return ("-" + tok[1]) in node.lookup
        return False

    def consume_value(opt: OptionSpec, used_name: str, sep: bool, inline: str | None, idx: int) -> tuple[str | None, int, bool]:
        if sep:
            return inline, idx + 1, False
        if opt.value_optional:
            return None, idx + 1, False
        if opt.terminates_parsing:
            if idx + 1 < len(inner):
                return inner[idx + 1], idx + 2, False
            return None, idx + 1, True
        nxt = inner[idx + 1] if idx + 1 < len(inner) else None
        if nxt is None:
            return None, idx + 1, True
        if _is_option_token(nxt):
            # Some parsers (e.g. git parse-options) consume the next token as
            # the value even when it starts with a dash (``--sort
            # -committerdate``). Only accept that when the token is not itself
            # a known option of the current command.
            if opt.value_may_start_with_dash and not is_known_option_token(nxt, exact_short_only=True):
                return nxt, idx + 2, False
            return None, idx + 1, True
        return nxt, idx + 2, False

    def apply_option(opt: OptionSpec, used_name: str, sep: bool, inline: str | None, negated: bool, idx: int) -> int:
        nonlocal terminated
        canonical = opt.long or opt.short or (opt.aliases[0] if opt.aliases else used_name)
        next_idx = idx + 1
        if opt.takes_value and not negated:
            value, next_idx, missing = consume_value(opt, used_name, sep, inline, idx)
            if opt.terminates_parsing:
                terminated = True
            if missing:
                add(
                    make(
                        FindingCode.MISSING_OPTION_VALUE,
                        Severity.ERROR,
                        f"option '{used_name}' requires a value" + (f" ({opt.value_name})" if opt.value_name else ""),
                        token=used_name,
                        option=canonical,
                    )
                )
            elif value is not None and opt.value_choices:
                if value not in opt.value_choices:
                    sugg_v, sconf_v = suggest_value(value, opt.value_choices)
                    add(
                        make(
                            FindingCode.INVALID_OPTION_VALUE,
                            Severity.ERROR,
                            f"invalid value '{value}' for option '{used_name}'; expected one of: {', '.join(opt.value_choices)}",
                            token=value,
                            option=canonical,
                            suggestion=sugg_v,
                            suggestion_confidence=sconf_v,
                            details={"choices": list(opt.value_choices)},
                        )
                    )
            if value is not None and not opt.repeatable:
                prev = seen_option_values.setdefault(canonical, [])
                if prev and prev[-1] is not None and prev[-1] != value:
                    add(
                        make(
                            FindingCode.DUPLICATE_CONFLICT,
                            Severity.WARNING,
                            f"option '{used_name}' was supplied more than once with different values ("
                            + ", ".join(repr(v) for v in [*prev, value] if v is not None)
                            + ")",
                            token=used_name,
                            option=canonical,
                            details={"values": [*prev, value]},
                        )
                    )
                prev.append(value)
            elif value is not None:
                seen_option_values.setdefault(canonical, []).append(value)
        else:
            if sep and not negated:
                if opt.accepts_bool_literal:
                    if inline is None or inline.lower() not in ("true", "false"):
                        add(
                            make(
                                FindingCode.INVALID_OPTION_VALUE,
                                Severity.ERROR,
                                f"option '{used_name}' accepts only true or false",
                                token=used_name,
                                option=canonical,
                            )
                        )
                elif opt.value_optional:
                    pass
                else:
                    add(
                        make(
                            FindingCode.INVALID_OPTION_VALUE,
                            Severity.ERROR,
                            f"option '{used_name}' does not take a value",
                            token=used_name,
                            option=canonical,
                        )
                    )
            seen_option_values.setdefault(canonical, []).append(None)

        if opt.deprecated and canonical not in deprecated_emitted:
            deprecated_emitted.add(canonical)
            add(
                make(
                    FindingCode.DEPRECATED_OPTION,
                    Severity.WARNING,
                    f"option '{used_name}' is deprecated"
                    + (f": {opt.deprecated_message}" if opt.deprecated_message else ""),
                    token=used_name,
                    option=canonical,
                )
            )
        if effective_version and opt.version_range and not version_in_range(effective_version, opt.version_range):
            add(
                make(
                    FindingCode.VERSION_MISMATCH,
                    Severity.WARNING,
                    f"option '{used_name}' is only available for versions '{opt.version_range}' "
                    f"and may not exist in {spec.name} {effective_version}",
                    token=used_name,
                    option=canonical,
                )
            )
        return next_idx

    def handle_positional(tok: str, idx: int) -> tuple[int, bool]:
        """Return (next index, stop)."""
        nonlocal node, pos_slot_idx, pos_count, terminated, unverified
        key = tok.lower()
        if node.subcommands and key in node.subcommands:
            canon, sub = node.subcommands[key]
            if sub.deprecated:
                add(
                    make(
                        FindingCode.DEPRECATED_SUBCOMMAND,
                        Severity.WARNING,
                        f"subcommand '{canon}' is deprecated"
                        + (f": {sub.deprecated_message}" if sub.deprecated_message else ""),
                        token=tok,
                        details={"subcommand": canon},
                    )
                )
            node = _child_node(spec, node, sub)
            sub_path.append(canon)
            reset_scope()
            if node.opaque:
                unverified = True
                add(
                    make(
                        FindingCode.UNVERIFIED_COMMAND,
                        Severity.WARNING,
                        f"subcommand '{node.label}' is recognised but its arguments are not covered by the "
                        "verified specification; CmdProof cannot verify the rest of this command",
                        token=tok,
                        confidence=Confidence.MEDIUM,
                        definitive=False,
                    )
                )
                return idx + 1, True
            return idx + 1, False

        if node.positionals:
            slot = node.positionals[pos_slot_idx] if pos_slot_idx < len(node.positionals) else None
            if slot is None:
                add(
                    make(
                        FindingCode.UNEXPECTED_ARGUMENT,
                        Severity.ERROR,
                        f"unexpected argument '{tok}' for '{node.label}'",
                        token=tok,
                    )
                )
                return idx + 1, False
            if slot.choices and tok not in slot.choices:
                sugg, sconf = suggest_value(tok, slot.choices)
                add(
                    make(
                        FindingCode.INVALID_ARGUMENT_VALUE,
                        Severity.ERROR,
                        f"invalid value '{tok}' for argument '{slot.name}'; expected one of: {', '.join(slot.choices)}",
                        token=tok,
                        suggestion=sugg,
                        suggestion_confidence=sconf,
                        details={"argument": slot.name, "choices": list(slot.choices)},
                    )
                )
            pos_count += 1
            if slot.max_count is not None and pos_count >= slot.max_count:
                pos_slot_idx += 1
                pos_count = 0
            if slot.pass_through_rest:
                terminated = True
                return idx + 1, True
            # Once a positional slot is complete and the next slot passes the
            # rest of the line through (e.g. `docker run IMAGE COMMAND...`),
            # stop option parsing now: the remaining tokens belong to the
            # nested command, not to this CLI.
            if pos_slot_idx < len(node.positionals) and node.positionals[pos_slot_idx].pass_through_rest:
                terminated = True
                return idx + 1, True
            return idx + 1, False

        if node.subcommands:
            sugg, sconf = closest_match(tok, node.subcommand_names)
            policy = node.unknown_subcommand_policy
            if not node.external_subcommands and (policy == "closed" or (sugg and sconf == Confidence.HIGH)):
                add(
                    make(
                        FindingCode.UNKNOWN_SUBCOMMAND,
                        Severity.ERROR,
                        f"unknown subcommand '{tok}' for '{node.label}'",
                        token=tok,
                        suggestion=sugg,
                        suggestion_confidence=sconf,
                        details={"subcommands": sorted(node.subcommands.keys())},
                    )
                )
            else:
                unverified = True
                add(
                    make(
                        FindingCode.UNVERIFIED_COMMAND,
                        Severity.WARNING,
                        f"'{tok}' is not a modelled subcommand of '{node.label}' (it may be a plugin, alias or "
                        "external subcommand); CmdProof cannot verify it or its arguments",
                        token=tok,
                        suggestion=sugg,
                        suggestion_confidence=sconf,
                        confidence=Confidence.MEDIUM,
                        definitive=False,
                    )
                )
            return idx + 1, True

        add(
            make(
                FindingCode.UNEXPECTED_ARGUMENT,
                Severity.ERROR,
                f"unexpected argument '{tok}' for '{node.label}'; this command accepts no positional arguments",
                token=tok,
            )
        )
        return idx + 1, False

    while i < len(inner) and not terminated:
        tok = inner[i]
        if not after_dd and tok == "--":
            after_dd = True
            i += 1
            continue
        if not after_dd and tok == "--help":
            # Help invocations short-circuit argument validation: required
            # positionals are not needed when the CLI will print usage.
            help_requested = True
            break
        if not after_dd and tok == "-h":
            helm = node.lookup.get("-h")
            if helm is None or not helm.takes_value:
                help_requested = True
                break
        if not after_dd and tok.startswith("--") and len(tok) > 2:
            name, sep, inline = tok.partition("=")
            opt = node.lookup.get(name)
            negated = False
            if opt is None and name.startswith("--no-"):
                base = node.lookup.get("--" + name[5:])
                if base is not None and (not base.takes_value or base.value_optional) and base.negatable:
                    opt = base
                    negated = True
            if opt is None:
                known_long = [n for n in node.lookup if n.startswith("--") and len(n) > 2]
                sugg, sconf = closest_match(name, known_long, options=True)
                details = {"raw": tok}
                plugin_aware = extension_context and spec.plugin_capable and node.unknown_option_policy == "closed"
                if plugin_aware:
                    details["plugin_context"] = True
                if not plugin_aware and (node.unknown_option_policy == "closed" or (sugg and sconf == Confidence.HIGH)):
                    add(
                        make(
                            FindingCode.UNKNOWN_OPTION,
                            Severity.ERROR,
                            f"unknown option '{name}' for '{node.label}'",
                            token=name,
                            option=name,
                            suggestion=sugg,
                            suggestion_confidence=sconf,
                            details=details,
                        )
                    )
                else:
                    unverified = True
                    if plugin_aware:
                        message = (
                            f"option '{name}' is not in the verified built-in specification for '{node.label}', but "
                            "this project declares plugin or extension options; CmdProof cannot verify it"
                        )
                    else:
                        message = (
                            f"option '{name}' is not in the verified specification for '{node.label}' and this "
                            "command accepts additional or user-defined options; CmdProof cannot verify it"
                        )
                    add(
                        make(
                            FindingCode.UNVERIFIED_COMMAND,
                            Severity.WARNING,
                            message,
                            token=name,
                            option=name,
                            suggestion=sugg,
                            suggestion_confidence=sconf,
                            confidence=Confidence.MEDIUM,
                            definitive=False,
                            details=details,
                        )
                    )
                i += 1
                continue
            i = apply_option(opt, name, sep, inline, negated, i)
            continue

        if not after_dd and tok.startswith("-") and len(tok) > 1 and not _is_negative_number(tok):
            body = tok[1:]
            j = 0
            next_i = i + 1
            while j < len(body):
                nm = "-" + body[j]
                opt = node.lookup.get(nm)
                if opt is None:
                    if extension_context and spec.plugin_capable and node.unknown_option_policy == "closed":
                        unverified = True
                        add(
                            make(
                                FindingCode.UNVERIFIED_COMMAND,
                                Severity.WARNING,
                                f"option '{nm}' in '{tok}' is not in the verified built-in specification for "
                                f"'{node.label}', but this project declares plugin or extension options; "
                                "CmdProof cannot verify it",
                                token=nm,
                                option=nm,
                                confidence=Confidence.MEDIUM,
                                definitive=False,
                                details={"raw": tok, "plugin_context": True},
                            )
                        )
                        j += 1
                        continue
                    if node.unknown_option_policy == "open":
                        unverified = True
                        add(
                            make(
                                FindingCode.UNVERIFIED_COMMAND,
                                Severity.WARNING,
                                f"option '{nm}' in '{tok}' is not in the verified specification for '{node.label}' and "
                                "this command accepts additional or user-defined options; CmdProof cannot verify it",
                                token=nm,
                                option=nm,
                                confidence=Confidence.MEDIUM,
                                definitive=False,
                                details={"raw": tok},
                            )
                        )
                        j += 1
                        continue
                    add(
                        make(
                            FindingCode.UNKNOWN_OPTION,
                            Severity.ERROR,
                            f"unknown option '{nm}' in '{tok}' for '{node.label}'",
                            token=nm,
                            option=nm,
                        )
                    )
                    j += 1
                    continue
                if opt.takes_value:
                    rest = body[j + 1 :]
                    if rest.startswith("="):
                        rest = rest[1:]
                    if rest:
                        next_i = apply_option(opt, nm, True, rest, False, i)
                    else:
                        next_i = apply_option(opt, nm, False, None, False, i)
                    break
                apply_option(opt, nm, False, None, False, i)
                j += 1
            i = next_i
            continue

        i, stop = handle_positional(tok, i)
        if stop:
            break

    if not terminated and not help_requested:
        for idx in range(pos_slot_idx, len(node.positionals)):
            slot = node.positionals[idx]
            already = pos_count if idx == pos_slot_idx else 0
            if already < slot.min_count:
                add(
                    make(
                        FindingCode.MISSING_REQUIRED_ARGUMENT,
                        Severity.ERROR,
                        f"missing required argument '{slot.name}' for '{node.label}'",
                        token=slot.name,
                        details={"argument": slot.name, "min_count": slot.min_count},
                    )
                )
                break

    result.findings = findings
    result.subcommand = sub_path
    has_error = any(f.severity == Severity.ERROR for f in findings)
    if has_error:
        result.status = Status.INVALID
        result.confidence = Confidence.HIGH
        n_err = sum(1 for f in findings if f.severity == Severity.ERROR)
        target = " ".join([spec.name, *sub_path]).strip()
        result.summary = f"INVALID: {n_err} error(s) found in '{target}'."
    elif help_requested:
        result.status = Status.VALID
        result.confidence = spec.confidence if not findings else Confidence.MEDIUM
        target = " ".join([spec.name, *sub_path]).strip()
        result.summary = f"VALID: help output requested for '{target}'."
    elif unverified:
        result.status = Status.UNVERIFIED
        result.confidence = Confidence.MEDIUM
        result.summary = (
            f"UNVERIFIED: {spec.name} is supported, but part of this command is outside the verified specification."
        )
    else:
        result.status = Status.VALID
        result.confidence = spec.confidence if not findings else Confidence.MEDIUM
        target = " ".join([spec.name, *sub_path]).strip()
        result.summary = f"VALID: matches the verified {target} {spec.version_tested} specification."

    return result


def _spec_info(spec: CommandSpec, kind: str, spec_path: str | None) -> SpecInfo:
    return SpecInfo(
        name=spec.name,
        version_tested=spec.version_tested,
        version_range=spec.version_range,
        source=kind,
        confidence=spec.confidence,
        adapter_version=spec.adapter_version,
        spec_path=spec_path,
    )


def validate_command_text(
    command: str,
    *,
    shell: str = "posix",
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> ValidationResult:
    parsed = parse_command(command, shell=shell)
    result = validate_parsed(
        parsed,
        original_command=command,
        shell=shell,
        target_version=target_version,
        store=store,
        extension_context=extension_context,
    )
    return result


def validate_argv_vector(
    argv: list[str] | tuple[str, ...],
    *,
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> ValidationResult:
    parsed = parse_argv(list(argv) if not isinstance(argv, str) else argv)  # type: ignore[arg-type]
    return validate_parsed(
        parsed,
        original_command=None,
        shell="argv",
        target_version=target_version,
        store=store,
        extension_context=extension_context,
    )
