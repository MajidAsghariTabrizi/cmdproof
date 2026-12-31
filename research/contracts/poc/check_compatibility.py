"""Classify compatibility changes between two ``cli-contract-poc-v0.1`` contracts.

POC ONLY. This is a deliberately small, rule-based diff used to test whether a
machine-readable CLI contract can carry enough semantics for a compatibility
check. It is not a standard and does not claim to capture every behavioural
change a CLI can make.

Severity model (relative to callers written against the *old* contract):

* ``compatible`` - old commands remain valid; new capability is additive.
* ``warning``    - old commands remain valid, but something is deprecated.
* ``breaking``   - a command that was valid under the old contract may now be
                   rejected or change meaning.

Change kinds:

* subcommand: added (compatible), removed (breaking), deprecated (warning)
* option: added (compatible), removed (breaking), deprecated (warning),
  arity changed (breaking), repeatability added (compatible) / removed (breaking)
* value choices: choice added (compatible), choice removed (breaking),
  constraint relaxed to any value (compatible), constraint added where none
  existed (breaking)
* positionals: added (compatible), removed (breaking), min_count increased
  (breaking), max_count decreased (breaking), choice added/removed
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "cli-contract-poc-v0.1"
BREAKING = "breaking"
WARNING = "warning"
COMPATIBLE = "compatible"
VERDICT_BREAKING = "breaking"
VERDICT_WARNINGS = "compatible-with-warnings"
VERDICT_COMPATIBLE = "compatible"


def _change(
    kind: str,
    severity: str,
    command: str,
    subject: str,
    detail: str,
    *,
    before: Any = None,
    after: Any = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "kind": kind,
        "severity": severity,
        "command": command,
        "subject": subject,
        "detail": detail,
    }
    if before is not None:
        record["before"] = before
    if after is not None:
        record["after"] = after
    return record


def _option_key(opt: dict[str, Any]) -> str:
    key = opt.get("long") or opt.get("short")
    if key:
        return key
    aliases = opt.get("aliases") or []
    if aliases:
        return aliases[0]
    raise ValueError("option without long, short or alias")


def _option_label(opt: dict[str, Any]) -> str:
    return _option_key(opt)


def _positional_key(pos: dict[str, Any]) -> str:
    name = pos.get("name")
    if not name:
        raise ValueError("positional without name")
    return str(name)


def _choice_list(opt: dict[str, Any]) -> list[str]:
    return list(opt.get("choices") or [])


def _diff_choices(
    changes: list[dict[str, Any]],
    *,
    command: str,
    subject: str,
    old_choices: list[str],
    new_choices: list[str],
    kind_prefix: str,
) -> None:
    old_set = set(old_choices)
    new_set = set(new_choices)
    if old_choices and not new_choices:
        changes.append(
            _change(
                f"{kind_prefix}_constraint_relaxed",
                COMPATIBLE,
                command,
                subject,
                f"{subject}: value constraint relaxed from {sorted(old_set)} to any value",
                before=sorted(old_set),
            )
        )
        return
    if not old_choices and new_choices:
        changes.append(
            _change(
                f"{kind_prefix}_constraint_added",
                BREAKING,
                command,
                subject,
                f"{subject}: value constraint added (now {sorted(new_set)}); previously any value was accepted",
                after=sorted(new_set),
            )
        )
        return
    for choice in sorted(old_set - new_set):
        changes.append(
            _change(
                f"{kind_prefix}_choice_removed",
                BREAKING,
                command,
                f"{subject}={choice}",
                f"choice {choice!r} removed from {subject} (was {sorted(old_set)}; now {sorted(new_set)})",
                before=choice,
            )
        )
    for choice in sorted(new_set - old_set):
        changes.append(
            _change(
                f"{kind_prefix}_choice_added",
                COMPATIBLE,
                command,
                f"{subject}={choice}",
                f"choice {choice!r} added to {subject} (was {sorted(old_set)}; now {sorted(new_set)})",
                after=choice,
            )
        )


def _diff_options(
    changes: list[dict[str, Any]], command: str, old_opts: list[dict[str, Any]], new_opts: list[dict[str, Any]]
) -> None:
    old_map = {_option_key(o): o for o in old_opts}
    new_map = {_option_key(o): o for o in new_opts}

    for key in sorted(old_map.keys() - new_map.keys()):
        label = _option_label(old_map[key])
        changes.append(
            _change(
                "option_removed",
                BREAKING,
                command,
                label,
                f"option {label} removed from {command!r}; commands using it become invalid",
            )
        )
    for key in sorted(new_map.keys() - old_map.keys()):
        label = _option_label(new_map[key])
        changes.append(
            _change(
                "option_added",
                COMPATIBLE,
                command,
                label,
                f"option {label} added to {command!r}; additive, old commands stay valid",
            )
        )
    for key in sorted(old_map.keys() & new_map.keys()):
        old = old_map[key]
        new = new_map[key]
        label = _option_label(new)
        if new.get("deprecated") and not old.get("deprecated"):
            message = new.get("deprecated_message") or "(no deprecation message)"
            changes.append(
                _change(
                    "option_deprecated",
                    WARNING,
                    command,
                    label,
                    f"option {label} on {command!r} is deprecated: {message}",
                    after=message,
                )
            )
        if bool(old.get("takes_value")) != bool(new.get("takes_value")):
            changes.append(
                _change(
                    "option_arity_changed",
                    BREAKING,
                    command,
                    label,
                    f"option {label} changed arity on {command!r}: takes_value "
                    f"{bool(old.get('takes_value'))} -> {bool(new.get('takes_value'))}",
                    before=bool(old.get("takes_value")),
                    after=bool(new.get("takes_value")),
                )
            )
        if bool(old.get("repeatable")) != bool(new.get("repeatable")):
            if new.get("repeatable"):
                changes.append(
                    _change(
                        "option_repeatability_added",
                        COMPATIBLE,
                        command,
                        label,
                        f"option {label} on {command!r} is now repeatable",
                    )
                )
            else:
                changes.append(
                    _change(
                        "option_repeatability_removed",
                        BREAKING,
                        command,
                        label,
                        f"option {label} on {command!r} is no longer repeatable",
                    )
                )
        _diff_choices(
            changes,
            command=command,
            subject=label,
            old_choices=_choice_list(old),
            new_choices=_choice_list(new),
            kind_prefix="value",
        )


def _diff_positionals(
    changes: list[dict[str, Any]], command: str, old_pos: list[dict[str, Any]], new_pos: list[dict[str, Any]]
) -> None:
    old_map = {_positional_key(p): p for p in old_pos}
    new_map = {_positional_key(p): p for p in new_pos}
    for key in sorted(old_map.keys() - new_map.keys()):
        changes.append(
            _change(
                "positional_removed",
                BREAKING,
                command,
                key,
                f"positional argument {key!r} removed from {command!r}",
            )
        )
    for key in sorted(new_map.keys() - old_map.keys()):
        changes.append(
            _change(
                "positional_added",
                COMPATIBLE,
                command,
                key,
                f"positional argument {key!r} added to {command!r}",
            )
        )
    for key in sorted(old_map.keys() & new_map.keys()):
        old = old_map[key]
        new = new_map[key]
        old_min = int(old.get("min_count", 0))
        new_min = int(new.get("min_count", 0))
        if new_min > old_min:
            changes.append(
                _change(
                    "positional_min_count_increased",
                    BREAKING,
                    command,
                    key,
                    f"positional {key!r} on {command!r} now requires more values ({old_min} -> {new_min})",
                    before=old_min,
                    after=new_min,
                )
            )
        old_max = old.get("max_count")
        new_max = new.get("max_count")
        if old_max is None and new_max is not None:
            changes.append(
                _change(
                    "positional_max_count_decreased",
                    BREAKING,
                    command,
                    key,
                    f"positional {key!r} on {command!r} is now bounded to at most {new_max} value(s) (was unbounded)",
                    after=new_max,
                )
            )
        elif old_max is not None and new_max is not None and int(new_max) < int(old_max):
            changes.append(
                _change(
                    "positional_max_count_decreased",
                    BREAKING,
                    command,
                    key,
                    f"positional {key!r} on {command!r} max count decreased ({old_max} -> {new_max})",
                    before=int(old_max),
                    after=int(new_max),
                )
            )
        _diff_choices(
            changes,
            command=command,
            subject=f"positional {key}",
            old_choices=list(old.get("choices") or []),
            new_choices=list(new.get("choices") or []),
            kind_prefix="positional",
        )


def _diff_command(
    changes: list[dict[str, Any]],
    *,
    tool_label: str,
    path: list[str],
    old: dict[str, Any],
    new: dict[str, Any],
) -> None:
    command = " ".join([tool_label, *path]) if path else tool_label
    _diff_options(changes, command, list(old.get("options") or []), list(new.get("options") or []))
    _diff_positionals(changes, command, list(old.get("positionals") or []), list(new.get("positionals") or []))

    old_subs = old.get("subcommands") or {}
    new_subs = new.get("subcommands") or {}
    for name in sorted(old_subs.keys() - new_subs.keys()):
        sub_command = " ".join([tool_label, *path, name])
        changes.append(
            _change(
                "subcommand_removed",
                BREAKING,
                sub_command,
                name,
                f"subcommand {sub_command!r} removed; commands using it become invalid (nested options not enumerated)",
            )
        )
    for name in sorted(new_subs.keys() - old_subs.keys()):
        sub_command = " ".join([tool_label, *path, name])
        changes.append(
            _change(
                "subcommand_added",
                COMPATIBLE,
                sub_command,
                name,
                f"subcommand {sub_command!r} added; additive, old commands stay valid",
            )
        )
    for name in sorted(old_subs.keys() & new_subs.keys()):
        old_sub = old_subs[name]
        new_sub = new_subs[name]
        sub_command = " ".join([tool_label, *path, name])
        if new_sub.get("deprecated") and not old_sub.get("deprecated"):
            message = new_sub.get("deprecated_message") or "(no deprecation message)"
            changes.append(
                _change(
                    "subcommand_deprecated",
                    WARNING,
                    sub_command,
                    name,
                    f"subcommand {sub_command!r} is deprecated: {message}",
                    after=message,
                )
            )
        _diff_command(changes, tool_label=tool_label, path=[*path, name], old=old_sub, new=new_sub)


def check_compatibility(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Compare two POC contracts and classify every detected change."""
    for label, contract in (("old", old), ("new", new)):
        if contract.get("contract_version") != CONTRACT_VERSION:
            raise ValueError(
                f"{label} contract_version must be {CONTRACT_VERSION!r}, got {contract.get('contract_version')!r}"
            )
    old_tool = old.get("tool") or {}
    new_tool = new.get("tool") or {}
    if old_tool.get("executable") != new_tool.get("executable"):
        raise ValueError(
            f"contracts describe different executables: {old_tool.get('executable')!r} vs {new_tool.get('executable')!r}"
        )
    tool_label = str(old_tool.get("executable"))
    old_release = old.get("release") or {}
    new_release = new.get("release") or {}

    changes: list[dict[str, Any]] = []
    _diff_command(
        changes,
        tool_label=tool_label,
        path=[],
        old=old.get("root") or {},
        new=new.get("root") or {},
    )

    counts = {BREAKING: 0, WARNING: 0, COMPATIBLE: 0}
    for change in changes:
        counts[change["severity"]] += 1
    counts["total"] = len(changes)

    if counts[BREAKING]:
        verdict = VERDICT_BREAKING
        backward_compatible = False
    elif counts[WARNING]:
        verdict = VERDICT_WARNINGS
        backward_compatible = True
    else:
        verdict = VERDICT_COMPATIBLE
        backward_compatible = True

    summary = (
        f"{counts[BREAKING]} breaking, {counts[WARNING]} warning, {counts[COMPATIBLE]} compatible "
        f"change(s) from {old_release.get('version')} to {new_release.get('version')} for {tool_label}; "
        f"verdict: {verdict}."
    )
    return {
        "tool": tool_label,
        "contract_version": CONTRACT_VERSION,
        "from_version": old_release.get("version"),
        "to_version": new_release.get("version"),
        "backward_compatible": backward_compatible,
        "verdict": verdict,
        "summary": summary,
        "counts": counts,
        "changes": changes,
    }


def load_contract(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diff two cli-contract-poc-v0.1 contracts (POC).")
    parser.add_argument("old", help="Path to the older contract JSON")
    parser.add_argument("new", help="Path to the newer contract JSON")
    parser.add_argument("--out", default=None, help="Write JSON result to this path instead of stdout")
    parser.add_argument(
        "--fail-on-breaking",
        action="store_true",
        help="Exit with code 1 when the diff contains breaking changes (for CI-style use)",
    )
    args = parser.parse_args(argv)
    try:
        result = check_compatibility(load_contract(Path(args.old)), load_contract(Path(args.new)))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"compatibility error: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    if args.fail_on_breaking and not result["backward_compatible"]:
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
