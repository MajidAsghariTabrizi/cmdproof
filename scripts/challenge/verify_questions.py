#!/usr/bin/env python3
"""Verify the CmdProof challenge question bank.

Checks the JSON schema, option/answer invariants, type coverage, and runs the
installed CmdProof validator (``cmdproof.validate_command``) on every
verification command, asserting the recorded expected status. Nothing in the
question bank is executed; validation is static.

Usage (from the repository root):

    python scripts/challenge/verify_questions.py

Exits 0 only when every schema check and every validation assertion passes.
"""

from __future__ import annotations

import json
import shlex
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BANK_PATH = Path(__file__).resolve().parent / "questions.json"

QUESTION_TYPES = ("spot_broken", "hallucinated_flag", "fix_invalid")
DIFFICULTIES = ("easy", "medium", "hard")
STATUSES = ("VALID", "INVALID", "UNVERIFIED")
ROLES = ("correct", "distractor", "control")
OPTION_IDS = ("A", "B", "C", "D")
REQUIRED_FIELDS = (
    "id",
    "type",
    "tool",
    "tool_version",
    "prompt",
    "options",
    "answer",
    "explanation",
    "evidence",
    "verification",
    "verification_status",
    "difficulty",
)


def load_bank(path: Path = BANK_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _tokens(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return command.split()


def _option_matches(question: dict[str, Any], option: dict[str, Any]) -> list[dict[str, Any]]:
    """Verification command entries that probe a given option."""
    commands = question["verification"]["commands"]
    text = option["text"]
    if question["type"] == "hallucinated_flag":
        return [entry for entry in commands if text in _tokens(entry["command"])]
    return [entry for entry in commands if entry["command"] == text]


def validate_schema(bank: dict[str, Any], repo_root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []

    def err(msg: str) -> None:
        errors.append(msg)

    if not isinstance(bank, dict):
        return ["questions.json root must be a JSON object"]
    questions = bank.get("questions")
    if not isinstance(questions, list):
        return ["questions.json must contain a 'questions' array"]
    if len(questions) < 24:
        err(f"expected at least 24 questions, found {len(questions)}")
    if "question_count" in bank and bank["question_count"] != len(questions):
        err(f"question_count {bank['question_count']} does not match {len(questions)} questions")

    seen_ids: set[str] = set()
    type_counts: Counter[str] = Counter()
    tool_counts: Counter[str] = Counter()

    for index, q in enumerate(questions):
        label = f"questions[{index}]"
        if not isinstance(q, dict):
            err(f"{label}: must be an object")
            continue
        qid = q.get("id")
        label = qid if isinstance(qid, str) and qid else label
        for field in REQUIRED_FIELDS:
            if field not in q:
                err(f"{label}: missing required field '{field}'")
        if not isinstance(qid, str) or not qid:
            err(f"{label}: id must be a non-empty string")
        elif not qid.startswith("q") or not qid[1:].isdigit():
            err(f"{label}: id must look like 'q01'")
        elif qid in seen_ids:
            err(f"{label}: duplicate id")
        else:
            seen_ids.add(qid)

        qtype = q.get("type")
        if qtype not in QUESTION_TYPES:
            err(f"{label}: type must be one of {QUESTION_TYPES}, got {qtype!r}")
        else:
            type_counts[qtype] += 1

        tool = q.get("tool")
        tool_version = q.get("tool_version")
        if not isinstance(tool, str) or not tool:
            err(f"{label}: tool must be a non-empty string")
        else:
            tool_counts[tool] += 1
        if not isinstance(tool_version, str) or not tool_version:
            err(f"{label}: tool_version must be a non-empty string")
        if not isinstance(q.get("prompt"), str) or not q["prompt"].strip():
            err(f"{label}: prompt must be a non-empty string")
        if not isinstance(q.get("explanation"), str) or not q["explanation"].strip():
            err(f"{label}: explanation must be a non-empty string")
        if q.get("difficulty") not in DIFFICULTIES:
            err(f"{label}: difficulty must be one of {DIFFICULTIES}")
        if q.get("verification_status") != "verified":
            err(f"{label}: verification_status must be 'verified'")

        # Options ---------------------------------------------------------
        options = q.get("options")
        option_ids: list[str] = []
        option_texts: list[str] = []
        if not isinstance(options, list) or len(options) != 4:
            err(f"{label}: options must be a list of exactly 4 options")
            options = []
        for opt in options:
            if not isinstance(opt, dict):
                err(f"{label}: each option must be an object")
                continue
            oid, text = opt.get("id"), opt.get("text")
            if oid not in OPTION_IDS:
                err(f"{label}: option id {oid!r} is not one of A-D")
            if not isinstance(text, str) or not text.strip():
                err(f"{label}: option {oid!r} text must be non-empty")
            option_ids.append(oid if isinstance(oid, str) else "")
            option_texts.append(text if isinstance(text, str) else "")
        if len(option_ids) != 4 or sorted(option_ids) != list(OPTION_IDS) or len(set(option_ids)) != 4:
            err(f"{label}: option ids must be exactly A, B, C, D")
        if len(set(option_texts)) != len(option_texts):
            err(f"{label}: option texts must be unique")
        answer = q.get("answer")
        if answer not in option_ids:
            err(f"{label}: answer {answer!r} must match one of the option ids")
        if qtype == "fix_invalid":
            if not isinstance(q.get("base_command"), str) or not q["base_command"].strip():
                err(f"{label}: fix_invalid questions need a base_command")
        elif "base_command" in q and q["base_command"] is not None:
            err(f"{label}: base_command is only expected for fix_invalid questions")

        # Evidence --------------------------------------------------------
        evidence = q.get("evidence")
        if not isinstance(evidence, dict):
            err(f"{label}: evidence must be an object")
        else:
            for key in ("spec_path", "reference", "verified_version", "note"):
                if not isinstance(evidence.get(key), str) or not evidence[key].strip():
                    err(f"{label}: evidence.{key} must be a non-empty string")
            spec_path = evidence.get("spec_path", "")
            if isinstance(spec_path, str) and spec_path:
                if isinstance(tool, str) and spec_path != f"specs/{tool}/spec.json":
                    err(f"{label}: evidence.spec_path {spec_path!r} does not match tool {tool!r}")
                if not (repo_root / spec_path).is_file():
                    err(f"{label}: evidence.spec_path does not exist: {spec_path}")
            ref = evidence.get("reference", "")
            if isinstance(ref, str) and not ref.startswith("https://"):
                err(f"{label}: evidence.reference must be an https URL")
            if evidence.get("verified_version") != tool_version:
                err(f"{label}: evidence.verified_version does not match tool_version")

        # Verification block ---------------------------------------------
        verification = q.get("verification")
        if not isinstance(verification, dict) or not isinstance(verification.get("commands"), list):
            err(f"{label}: verification.commands must be a list")
            continue
        commands = verification["commands"]
        if len(commands) < 4:
            err(f"{label}: expected at least 4 verification commands, found {len(commands)}")
        for ci, entry in enumerate(commands):
            if not isinstance(entry, dict):
                err(f"{label}: verification.commands[{ci}] must be an object")
                continue
            cmd = entry.get("command")
            status = entry.get("expected_status")
            role = entry.get("role")
            if not isinstance(cmd, str) or not cmd.strip():
                err(f"{label}: verification.commands[{ci}].command must be non-empty")
            if status not in STATUSES:
                err(f"{label}: verification.commands[{ci}].expected_status {status!r} not in {STATUSES}")
            if role not in ROLES:
                err(f"{label}: verification.commands[{ci}].role {role!r} not in {ROLES}")
        if any(not isinstance(e, dict) for e in commands) or not options:
            continue

        # Type-specific option/answer invariants --------------------------
        if qtype in QUESTION_TYPES and answer in option_ids:
            for opt in options:
                oid = opt.get("id")
                if not isinstance(oid, str) or not isinstance(opt.get("text"), str):
                    continue
                matches = _option_matches(q, opt)
                if not matches:
                    err(f"{label}: option {oid} has no verification command probing it")
                    continue
                is_answer = oid == answer
                if qtype == "spot_broken":
                    if is_answer:
                        if not any(m.get("expected_status") == "INVALID" and m.get("role") == "correct" for m in matches):
                            err(f"{label}: spot_broken answer option {oid} must have an INVALID 'correct' probe")
                    else:
                        if not any(m.get("expected_status") == "VALID" and m.get("role") == "distractor" for m in matches):
                            err(f"{label}: spot_broken distractor option {oid} must have a VALID 'distractor' probe")
                elif qtype == "hallucinated_flag":
                    if is_answer:
                        if not any(m.get("expected_status") == "INVALID" and m.get("role") == "correct" for m in matches):
                            err(f"{label}: hallucinated_flag answer option {oid} must have an INVALID 'correct' probe")
                    else:
                        if not any(m.get("expected_status") == "VALID" and m.get("role") == "distractor" for m in matches):
                            err(f"{label}: hallucinated_flag real option {oid} must have a VALID 'distractor' probe")
                elif qtype == "fix_invalid":
                    if is_answer:
                        if not any(m.get("expected_status") == "VALID" and m.get("role") == "correct" for m in matches):
                            err(f"{label}: fix_invalid answer option {oid} must have a VALID 'correct' probe")
                    else:
                        if not any(
                            m.get("expected_status") in ("INVALID", "UNVERIFIED") and m.get("role") == "distractor"
                            for m in matches
                        ):
                            err(f"{label}: fix_invalid distractor option {oid} must have an INVALID/UNVERIFIED 'distractor' probe")
            # Exactly one correct-role command expected for each type.
            correct_commands = [e for e in commands if e.get("role") == "correct"]
            if len(correct_commands) != 1:
                err(f"{label}: expected exactly one verification command with role 'correct', found {len(correct_commands)}")
            if qtype == "fix_invalid":
                base = q.get("base_command")
                if not any(
                    e.get("command") == base and e.get("role") == "control" and e.get("expected_status") == "INVALID"
                    for e in commands
                ):
                    err(f"{label}: fix_invalid base_command must be verified INVALID with role 'control'")
            # The expected status of the correct option must be unique among options.
            status_of = {}
            for opt in options:
                matches = _option_matches(q, opt)
                oid = opt.get("id")
                if oid == answer:
                    status_of[oid] = next(
                        (m["expected_status"] for m in matches if m.get("role") == "correct"), None
                    )
                else:
                    status_of[oid] = next(
                        (m["expected_status"] for m in matches if m.get("role") == "distractor"), None
                    )
            if qtype == "spot_broken":
                invalid_options = [oid for oid, st in status_of.items() if st == "INVALID"]
                if invalid_options != [answer]:
                    err(f"{label}: exactly one option must be INVALID and it must be the answer (got {invalid_options})")
            elif qtype == "fix_invalid":
                valid_options = [oid for oid, st in status_of.items() if st == "VALID"]
                if valid_options != [answer]:
                    err(f"{label}: exactly one option must be VALID and it must be the answer (got {valid_options})")

    for t in QUESTION_TYPES:
        if type_counts[t] == 0:
            err(f"bank has no questions of type {t!r}")
    if len(tool_counts) < 5:
        err(f"bank must cover at least 5 tools, found {len(tool_counts)}")
    return errors


def verify_bank(
    bank: dict[str, Any],
    repo_root: Path = REPO_ROOT,
    *,
    run_validation: bool = True,
) -> tuple[list[str], dict[str, Any]]:
    """Validate schema and run CmdProof over every verification command."""
    errors = validate_schema(bank, repo_root)
    questions = bank.get("questions", []) if isinstance(bank, dict) else []
    type_counts: Counter[str] = Counter()
    tool_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    command_count = 0
    per_question: list[tuple[str, int, int]] = []

    validator = None
    if run_validation:
        try:
            from cmdproof import validate_command
        except Exception as exc:  # pragma: no cover - environment failure
            errors.append(f"could not import cmdproof.validate_command: {exc}")
            validate_command = None  # type: ignore[assignment]
        else:
            validator = validate_command

    for q in questions:
        if not isinstance(q, dict):
            continue
        qid = str(q.get("id", "?"))
        qtype = str(q.get("type", "?"))
        tool = str(q.get("tool", "?"))
        type_counts[qtype] += 1
        tool_counts[tool] += 1
        commands = (q.get("verification") or {}).get("commands") or []
        checked = 0
        mismatches = 0
        for entry in commands:
            if not isinstance(entry, dict):
                continue
            cmd = entry.get("command")
            expected = entry.get("expected_status")
            if not isinstance(cmd, str) or not cmd:
                continue
            checked += 1
            command_count += 1
            if validator is not None:
                result = validator(cmd)
                actual = result.status.value
                status_counts[actual] += 1
                if actual != expected:
                    mismatches += 1
                    errors.append(
                        f"{qid}: verification command {cmd!r} returned {actual}, expected {expected}"
                    )
        per_question.append((qid, checked, mismatches))

    summary = {
        "question_count": len(questions),
        "type_counts": dict(type_counts),
        "tool_counts": dict(tool_counts),
        "command_count": command_count,
        "status_counts": dict(status_counts),
        "per_question": per_question,
        "tool_version": getattr(__import__("cmdproof"), "__version__", "unknown") if validator else "not-run",
    }
    return errors, summary


def main() -> int:
    try:
        bank = load_bank()
    except FileNotFoundError:
        print(f"error: question bank not found: {BANK_PATH}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON in {BANK_PATH}: {exc}", file=sys.stderr)
        return 1

    errors, summary = verify_bank(bank)
    for qid, checked, mismatches in summary["per_question"]:
        state = "OK" if mismatches == 0 else "MISMATCH"
        print(f"  {qid}: {state} ({checked} commands checked)")
    type_counts = summary["type_counts"]
    tool_counts = summary["tool_counts"]
    status_counts = summary["status_counts"]
    print(
        "questions: {n} | types: {types} | tools: {tools}".format(
            n=summary["question_count"],
            types=", ".join(f"{k}={type_counts.get(k, 0)}" for k in QUESTION_TYPES),
            tools=", ".join(f"{k}={tool_counts[k]}" for k in sorted(tool_counts)),
        )
    )
    print(
        "verification commands: {n} checked against CmdProof {v} | actual statuses: {st}".format(
            n=summary["command_count"],
            v=summary["tool_version"],
            st=", ".join(f"{k}={status_counts.get(k, 0)}" for k in sorted(status_counts)),
        )
    )
    if errors:
        print(f"FAILED with {len(errors)} error(s):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("OK: schema valid, all expected statuses matched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
