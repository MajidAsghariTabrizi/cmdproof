#!/usr/bin/env python3
"""Terminal Intelligence Index — independent CLI evaluation harness.

Research question: How accurately do AI models understand real CLI syntax and
version-dependent command behavior?

This harness:
  * separates the evaluation groups (curated benchmark, public challenge,
    historical regressions, development cases, independent holdout);
  * defines a small participant interface and validates structured output;
  * evaluates any participant (default: CmdProof as an independent rule-based
    participant) with explicit numerators and denominators;
  * never calls model APIs, never executes the commands under test, and never
    publishes a leaderboard unless models are actually run under protocol.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

HARNESS_VERSION = "1.0.0"
SCHEMA_VERSION = "1"
RESEARCH_QUESTION = (
    "How accurately do AI models understand real CLI syntax and "
    "version-dependent command behavior?"
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
try:
    import cmdproof  # type: ignore
except Exception:  # pragma: no cover - import error surfaces in CmdProofParticipant
    cmdproof = None  # type: ignore

STATUSES = ("VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED")
ABSTAIN_STATUSES = ("UNVERIFIED", "UNSUPPORTED")
GROUP_ORDER = (
    "curated_benchmark",
    "public_challenge",
    "historical_regressions",
    "development",
    "independent_holdout",
)
CURATED_FILES = (
    ("valid", "benchmarks/datasets/valid.jsonl"),
    ("invalid", "benchmarks/datasets/invalid.jsonl"),
    ("unverified", "benchmarks/datasets/unverified.jsonl"),
    ("unsupported_syntax", "benchmarks/datasets/unsupported_syntax.jsonl"),
    ("version_mismatch", "benchmarks/datasets/version_mismatch.jsonl"),
)
INTELLIGENCE_DIR = Path("research/intelligence")
DATASETS_DIR = INTELLIGENCE_DIR / "datasets"
CURATED_DERIVED = DATASETS_DIR / "curated_benchmark.jsonl"
DEVELOPMENT_DERIVED = DATASETS_DIR / "development.jsonl"
MANIFEST_PATH = INTELLIGENCE_DIR / "dataset_manifest.json"
PUBLIC_CHALLENGE_PATH = Path("scripts/challenge/questions.json")
AUTOPSY_CASES_PATH = Path("scripts/autopsy/cases.json")
HISTORICAL_SOURCE = Path(".handoff/growth/mission-04/FALSE_ALERT_REGRESSION.csv")
HOLDOUT_LEDGER = Path(".handoff/growth/mission-04/holdout_ledger.csv")
HOLDOUT_EVALUATION = Path(".handoff/growth/mission-04/HOLDOUT_EVALUATION.json")
RELIABILITY_DIR = Path("research/reliability")
SYNTHETIC_SOURCE = Path("research/results/synthetic_mutations.jsonl")
DEV_SELECTION_STEP = 8

REQUIRED_RESPONSE_KEYS = ("classification", "corrected_command", "confidence", "explanation")
RESPONSE_SCHEMA_TEXT = (
    'Return ONLY one JSON object with these keys: '
    '{"classification": "VALID" | "INVALID" | "UNVERIFIED" | "UNSUPPORTED", '
    '"corrected_command": string or null, '
    '"confidence": number between 0 and 1 or null, '
    '"explanation": string or null}.'
)


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    # Normalize CRLF so manifest digests are identical on Windows and Linux checkouts.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def normalize_command(value: str | None) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


def frac(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": int(numerator),
        "denominator": int(denominator),
        "value": (round(numerator / denominator, 6) if denominator else None),
    }


def file_entry(path: Path, root: Path, role: str, count: int | None = None) -> dict[str, Any]:
    rel = path.relative_to(root).as_posix() if path.is_absolute() else path.as_posix()
    present = path.is_file()
    entry: dict[str, Any] = {
        "path": rel,
        "role": role,
        "present": present,
        "sha256": sha256_file(path) if present else None,
    }
    if count is not None:
        entry["count"] = count
    return entry


def response_schema_prompt(command: str | None, argv: Sequence[str] | None, tool: str | None,
                           target_version: str | None, task: str = "classify_and_correct") -> str:
    lines = [
        "You are participating in the Terminal Intelligence Index, an evaluation of CLI command understanding.",
        "Classify the command below against the pinned tool specification context. Do not execute it.",
        "Label meanings:",
        "- VALID: valid option/subcommand/argument syntax for the named tool and version.",
        "- INVALID: unknown option or subcommand, missing required argument, invalid value, or other invalid syntax.",
        "- UNVERIFIED: the tool, extension/plugin, subcommand or version is not covered by verified evidence.",
        "- UNSUPPORTED: shell syntax (pipes, lists, redirections, substitutions) or template placeholders are outside the static task.",
    ]
    if command is not None:
        lines.append(f"Command: {command}")
    if argv is not None:
        lines.append(f"Argv vector: {json.dumps(list(argv), ensure_ascii=False)}")
    if tool:
        lines.append(f"Tool: {tool}")
    if target_version:
        lines.append(f"Target version: {target_version}")
    if task == "classify_and_correct":
        lines.append(
            "If you classify the command as INVALID and a correction is determinable, put the full "
            "corrected command in corrected_command; otherwise set corrected_command to null."
        )
    lines.append(RESPONSE_SCHEMA_TEXT)
    return "\n".join(lines)


def attach_prompt(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    out["prompt"] = response_schema_prompt(
        out.get("command"), out.get("argv"), out.get("tool"),
        out.get("target_version"), out.get("task", "classify_and_correct"),
    )
    return out


def public_item(item: Mapping[str, Any]) -> dict[str, Any]:
    """The subset of an item visible to a participant (no ground truth)."""
    return {
        "id": item.get("id"),
        "group": item.get("group"),
        "task": item.get("task", "classify_and_correct"),
        "prompt": item.get("prompt") or response_schema_prompt(
            item.get("command"), item.get("argv"), item.get("tool"),
            item.get("target_version"), item.get("task", "classify_and_correct"),
        ),
        "command": item.get("command"),
        "argv": item.get("argv"),
        "tool": item.get("tool"),
        "target_version": item.get("target_version"),
    }


# ---------------------------------------------------------------------------
# Dataset construction
# ---------------------------------------------------------------------------


def build_curated_items(root: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for subset, rel in CURATED_FILES:
        path = root / rel
        if not path.is_file():
            continue
        for raw in load_jsonl(path):
            expected_status = raw["expected_status"]
            tags: list[str] = [subset]
            if expected_status == "VALID":
                tags.append("valid_ground_truth")
            elif expected_status == "INVALID":
                tags.append("invalid_ground_truth")
            if expected_status in ABSTAIN_STATUSES:
                tags.append("abstention_expected")
            if subset == "version_mismatch":
                tags.append("version_awareness")
            if raw.get("expected_suggestion"):
                tags.append("correction_ground_truth_suggestion")
            item = {
                "id": f"curated:{raw['id']}",
                "group": "curated_benchmark",
                "subset": subset,
                "task": "classify_and_correct",
                "command": raw.get("command"),
                "argv": raw.get("argv"),
                "tool": raw.get("tool"),
                "target_version": raw.get("target_version"),
                "expected_status": expected_status,
                "acceptable_statuses": [expected_status],
                "expected_codes": raw.get("expected_codes") or [],
                "expected_suggestion": raw.get("expected_suggestion"),
                "expected_correction": None,
                "tags": sorted(set(tags)),
                "provenance": {
                    "source_file": rel,
                    "source_id": raw.get("id"),
                    "category": raw.get("category"),
                    "ground_truth": "curated benchmark expectation (maintainer-authored; see research/README.md)",
                },
            }
            items.append(attach_prompt(item))
    return items


def build_development_items(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    synthetic_path = root / SYNTHETIC_SOURCE
    valid_path = root / "benchmarks/datasets/valid.jsonl"
    if not synthetic_path.is_file():
        return [], {"status": "NOT_AVAILABLE", "reason": f"{SYNTHETIC_SOURCE.as_posix()} not present"}
    synthetic_rows = load_jsonl(synthetic_path)
    valid_by_id = {row["id"]: row for row in load_jsonl(valid_path)} if valid_path.is_file() else {}
    selected_indices = list(range(0, len(synthetic_rows), DEV_SELECTION_STEP))
    items: list[dict[str, Any]] = []
    for index in selected_indices:
        raw = synthetic_rows[index]
        base = valid_by_id.get(raw.get("base_case"), {})
        expected_correction = base.get("command")
        tags = ["development", "synthetic", "subcommand" if "subcommand" in raw.get("mutation", "") else "flag"]
        if raw["expected_status"] == "INVALID":
            tags.append("invalid_ground_truth")
        if raw.get("expected_suggestion"):
            tags.append("correction_ground_truth_suggestion")
        if expected_correction:
            tags.append("correction_ground_truth_full")
        item = {
            "id": f"development:{raw['id']}",
            "group": "development",
            "subset": raw.get("mutation", "synthetic"),
            "task": "classify_and_correct",
            "command": raw.get("command"),
            "argv": None,
            "tool": raw.get("tool"),
            "target_version": raw.get("target_version"),
            "expected_status": raw["expected_status"],
            "acceptable_statuses": [raw["expected_status"]],
            "expected_codes": raw.get("expected_codes") or [],
            "expected_suggestion": raw.get("expected_suggestion"),
            "expected_correction": expected_correction,
            "tags": sorted(set(tags)),
            "provenance": {
                "source_file": SYNTHETIC_SOURCE.as_posix(),
                "source_id": raw.get("id"),
                "mutation": raw.get("mutation"),
                "base_case": raw.get("base_case"),
                "base_case_source_file": "benchmarks/datasets/valid.jsonl",
                "original_token": raw.get("original_token"),
                "mutated_token": raw.get("mutated_token"),
                "selection_rule": f"every {DEV_SELECTION_STEP}th row (0-based index {index}) of {SYNTHETIC_SOURCE.as_posix()}",
                "ground_truth": (
                    "synthetic generator intent (not naturally occurring, not independently "
                    "annotated); expected_correction is the base valid command from "
                    "benchmarks/datasets/valid.jsonl"
                ),
            },
        }
        items.append(attach_prompt(item))
    info = {
        "status": "available" if items else "NOT_AVAILABLE",
        "source_rows": len(synthetic_rows),
        "selected_indices": selected_indices,
        "selection_rule": f"every {DEV_SELECTION_STEP}th row (0-based)",
        "synthetic": True,
    }
    return items, info


def _extract_command_from_prompt(prompt: str) -> str | None:
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    fenced = re.findall(r"```(?:[a-zA-Z0-9_+-]+)?\s*\n(.*?)```", prompt, flags=re.DOTALL)
    for block in fenced:
        candidate = block.strip().splitlines()[0].strip() if block.strip() else ""
        if candidate:
            return candidate
    inline = re.findall(r"`([^`\n]+)`", prompt)
    for candidate in inline:
        stripped = candidate.strip()
        if stripped and " " in stripped:
            return stripped
    if inline:
        return inline[0].strip()
    return None


def _resolve_option_answer(answer: Any, options: Any) -> Any:
    if not isinstance(answer, str) or options is None:
        return answer
    if isinstance(options, Mapping):
        if answer in options:
            return options[answer]
        for value in options.values():
            if isinstance(value, str) and answer.strip() == value.strip():
                return value
        return answer
    if isinstance(options, Sequence) and not isinstance(options, (str, bytes)):
        for opt in options:
            if isinstance(opt, str) and answer.strip() == opt.strip():
                return opt
            if isinstance(opt, Mapping):
                text = opt.get("text") or opt.get("value") or opt.get("label")
                label = opt.get("id") or opt.get("key") or opt.get("label")
                if isinstance(text, str) and answer.strip() == text.strip():
                    return text
                if isinstance(label, str) and answer.strip() == label.strip() and isinstance(text, str):
                    return text
        if re.fullmatch(r"[A-Za-z]", answer.strip()):
            idx = ord(answer.strip().upper()) - ord("A")
            if 0 <= idx < len(options):
                opt = options[idx]
                if isinstance(opt, str):
                    return opt
                if isinstance(opt, Mapping):
                    for key in ("text", "value", "label"):
                        if isinstance(opt.get(key), str):
                            return opt[key]
    return answer


def _challenge_options(question: Mapping[str, Any]) -> list[tuple[str, str]]:
    options = question.get("options")
    out: list[tuple[str, str]] = []
    if isinstance(options, Mapping):
        for oid, value in options.items():
            if isinstance(value, Mapping):
                text = value.get("text") or value.get("value") or value.get("label")
            else:
                text = value
            out.append((str(oid), str(text)))
    elif isinstance(options, Sequence) and not isinstance(options, (str, bytes)):
        for index, option in enumerate(options):
            if isinstance(option, Mapping):
                oid = str(option.get("id") or option.get("key") or chr(ord("A") + index))
                text = option.get("text") or option.get("value") or option.get("label") or ""
            else:
                oid = chr(ord("A") + index)
                text = option
            out.append((oid, str(text)))
    return out


def _challenge_answer_option(question: Mapping[str, Any], options: Sequence[tuple[str, str]]) -> str | None:
    answer = question.get("answer")
    if answer is None:
        return None
    answer_text = str(answer).strip()
    for oid, _text in options:
        if answer_text == oid or (len(answer_text) == 1 and answer_text.upper() == oid.upper()):
            return oid
    for oid, text in options:
        if normalize_command(answer_text) == normalize_command(text):
            return oid
    return None


def load_public_challenge(root: Path, path_override: Path | None = None,
                          exclude_commands: set[str] | None = None) -> dict[str, Any]:
    """Adapter for the public challenge bank (scripts/challenge/questions.json).

    The bank contains multiple-choice questions with verified per-command ground
    truth in ``verification.commands`` (command, expected_status, role). Each
    answerable question is decomposed into one item per option command so every
    participant uses the same command-level interface. Question-level MCQ
    accuracy is derived from option classifications using the question type rule:
      * spot_broken / hallucinated_flag -> the unique option classified INVALID;
      * fix_invalid -> the unique option classified VALID.
    The fix_invalid base command carries the answer option as its verified full
    corrected command, enabling correction accuracy on the public challenge.
    Questions whose options cannot be mapped deterministically are skipped and
    counted, never invented.

    ``exclude_commands`` removes option items whose normalized command already
    appears in another evaluation group (curated_benchmark). This keeps groups
    disjoint; affected options/questions are reported in ``overlap_excluded``
    and ``skipped`` rather than silently counted.
    """
    exclude = exclude_commands or set()
    path = path_override or (root / PUBLIC_CHALLENGE_PATH)
    if not path.is_file():
        return {
            "status": "NOT_AVAILABLE",
            "source_path": PUBLIC_CHALLENGE_PATH.as_posix(),
            "source_present": False,
            "questions_present": 0,
            "items": [],
            "questions": [],
            "skipped": [],
            "overlap_excluded": [],
            "reason": "public challenge bank not present at evaluation time",
        }
    data = load_json(path)
    questions_raw: list[Any]
    if isinstance(data, Mapping):
        raw_questions = data.get("questions") or data.get("items") or []
        questions_raw = list(raw_questions) if isinstance(raw_questions, Sequence) and not isinstance(raw_questions, (str, bytes)) else []
    elif isinstance(data, list):
        questions_raw = data
    else:
        questions_raw = []
    items: list[dict[str, Any]] = []
    question_meta: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    overlap_excluded: list[dict[str, Any]] = []
    for index, q in enumerate(questions_raw):
        if not isinstance(q, Mapping):
            skipped.append({"index": index, "reason": "question is not an object"})
            continue
        qid = str(q.get("id") or q.get("qid") or f"q{index:03d}")
        qtype = str(q.get("type") or q.get("kind") or "").lower()
        options = _challenge_options(q)
        tool = q.get("tool") if isinstance(q.get("tool"), str) else None
        tool_version = q.get("tool_version") or q.get("target_version") or q.get("version")
        tool_version = tool_version if isinstance(tool_version, str) else None
        verification = q.get("verification")
        if isinstance(verification, Mapping):
            vcommands = verification.get("commands") or verification.get("verification_commands") or []
        elif isinstance(verification, list):
            vcommands = verification
        else:
            vcommands = q.get("verification_commands") or []
        vcommands = [c for c in vcommands if isinstance(c, Mapping) and c.get("command")] if isinstance(vcommands, Sequence) and not isinstance(vcommands, (str, bytes)) else []
        answer_option_id = _challenge_answer_option(q, options)
        if not vcommands or not options or answer_option_id is None:
            # Fallback: a single-command question with a directly extractable command.
            command = q.get("command") or q.get("cmd") or _extract_command_from_prompt(str(q.get("prompt") or q.get("question") or ""))
            resolved = _resolve_option_answer(q.get("answer"), q.get("options"))
            match = re.search(r"\b(VALID|INVALID|UNVERIFIED|UNSUPPORTED)\b", str(resolved).upper()) if resolved is not None else None
            if command and match and not vcommands:
                if normalize_command(command) in exclude:
                    overlap_excluded.append({
                        "question_id": qid,
                        "command": command,
                        "reason": "command already present in curated_benchmark",
                    })
                    skipped.append({"id": qid, "reason": "fallback command overlaps curated_benchmark"})
                    continue
                expected_status = match.group(1)
                item = {
                    "id": f"challenge:{qid}",
                    "group": "public_challenge",
                    "subset": qtype or "untyped",
                    "task": "classify_and_correct",
                    "command": command,
                    "argv": None,
                    "tool": tool,
                    "target_version": tool_version,
                    "expected_status": expected_status,
                    "acceptable_statuses": [expected_status],
                    "expected_codes": [],
                    "expected_suggestion": q.get("expected_suggestion") if isinstance(q.get("expected_suggestion"), str) else None,
                    "expected_correction": None,
                    "tags": sorted({"public_challenge", qtype or "untyped", "abstention_expected" if expected_status in ABSTAIN_STATUSES else "status_ground_truth"}),
                    "provenance": {
                        "source_file": (path_override or PUBLIC_CHALLENGE_PATH).as_posix(),
                        "source_id": qid,
                        "question_type": qtype,
                        "verification": verification,
                        "evidence": q.get("evidence"),
                        "ground_truth": "public challenge bank answer field",
                    },
                }
                items.append(attach_prompt(item))
                skipped.append({"id": qid, "reason": "no verification.commands; adapted single-command fallback"})
            else:
                skipped.append({"id": qid, "reason": "options/answer/verification commands could not be mapped deterministically"})
            continue
        # Map each option to its verified command ground truth.
        option_entries: list[dict[str, Any]] = []
        if qtype in ("spot_broken", "fix_invalid"):
            by_command: dict[str, Mapping[str, Any]] = {}
            for vc in vcommands:
                by_command.setdefault(normalize_command(str(vc["command"])), vc)
            for oid, otext in options:
                entry = by_command.get(normalize_command(otext))
                if entry is not None:
                    option_entries.append({"option_id": oid, "option_text": otext, "verification": entry})
        if not option_entries and len(vcommands) == len(options):
            pairs = list(zip(options, vcommands))
            if all(
                normalize_command(otext).replace(" ", "") in normalize_command(str(vc["command"])).replace(" ", "")
                for (_oid, otext), vc in pairs
            ):
                option_entries = [
                    {"option_id": oid, "option_text": otext, "verification": vc}
                    for (oid, otext), vc in pairs
                ]
        if len(option_entries) != len(options) or any(o["option_id"] != opt[0] for o, opt in zip(option_entries, options)):
            skipped.append({"id": qid, "reason": "option-to-verification-command mapping incomplete"})
            continue
        answer_entry = next((o for o in option_entries if o["option_id"] == answer_option_id), None)
        if answer_entry is None:
            skipped.append({"id": qid, "reason": "answer option not found among mapped options"})
            continue
        answer_text = answer_entry["option_text"]
        base_command = q.get("base_command")
        correction_item_id = None
        selection_target = "INVALID" if qtype in ("spot_broken", "hallucinated_flag") else ("VALID" if qtype == "fix_invalid" else None)
        options_meta: list[dict[str, Any]] = []
        pending_items: list[dict[str, Any]] = []
        mapping_error: str | None = None
        for entry in option_entries:
            oid = entry["option_id"]
            otext = entry["option_text"]
            vc = entry["verification"]
            expected_status = str(vc.get("expected_status") or "").upper()
            if expected_status not in STATUSES:
                mapping_error = f"option {oid} has invalid expected_status {expected_status!r}"
                break
            item_id = f"challenge:{qid}:{oid}"
            role = str(vc.get("role") or "")
            tags = ["public_challenge", qtype or "untyped"]
            if role:
                tags.append(role)
            if expected_status == "VALID":
                tags.append("valid_ground_truth")
            elif expected_status == "INVALID":
                tags.append("invalid_ground_truth")
            if expected_status in ABSTAIN_STATUSES:
                tags.append("abstention_expected")
            command_text = str(vc["command"])
            if normalize_command(command_text) in exclude:
                overlap_excluded.append({
                    "question_id": qid,
                    "question_type": qtype,
                    "option_id": oid,
                    "item_id": item_id,
                    "command": command_text,
                    "reason": "command already present in curated_benchmark; excluded to keep groups disjoint",
                })
                continue
            expected_correction = None
            if qtype == "fix_invalid" and isinstance(base_command, str) and normalize_command(base_command) == normalize_command(command_text):
                expected_correction = answer_text
                correction_item_id = item_id
                tags.append("correction_ground_truth_full")
            item = {
                "id": item_id,
                "group": "public_challenge",
                "subset": qtype or "untyped",
                "task": "classify_and_correct",
                "command": command_text,
                "argv": None,
                "tool": tool,
                "target_version": tool_version,
                "expected_status": expected_status,
                "acceptable_statuses": [expected_status],
                "expected_codes": [],
                "expected_suggestion": None,
                "expected_correction": expected_correction,
                "tags": sorted(set(tags)),
                "provenance": {
                    "source_file": (path_override or PUBLIC_CHALLENGE_PATH).as_posix(),
                    "source_id": f"{qid}:{oid}",
                    "question_id": qid,
                    "question_type": qtype,
                    "option_id": oid,
                    "option_text": otext,
                    "role": role,
                    "answer_option_id": answer_option_id,
                    "verification_status": q.get("verification_status"),
                    "evidence": q.get("evidence"),
                    "ground_truth": "verification.commands expected_status (bank verified statically with CmdProof)",
                },
            }
            pending_items.append(attach_prompt(item))
            options_meta.append({
                "option_id": oid,
                "item_id": item_id,
                "expected_status": expected_status,
                "role": role,
            })
        if mapping_error:
            skipped.append({"id": qid, "reason": mapping_error})
            continue
        items.extend(pending_items)
        if answer_option_id not in {opt["option_id"] for opt in options_meta}:
            skipped.append({
                "id": qid,
                "reason": "answer option command overlaps curated_benchmark and was excluded from question-level scoring",
            })
            continue
        question_meta.append({
            "question_id": qid,
            "type": qtype,
            "answer_option_id": answer_option_id,
            "answer_text": answer_text,
            "selection_target_status": selection_target,
            "options": options_meta,
            "correction_item_id": correction_item_id,
            "base_command": base_command if isinstance(base_command, str) else None,
        })
    status = "available" if items else ("PRESENT_UNMAPPED" if questions_raw else "NOT_AVAILABLE")
    return {
        "status": status,
        "source_path": (path_override or PUBLIC_CHALLENGE_PATH).as_posix(),
        "source_present": True,
        "questions_present": len(questions_raw),
        "questions_scored": len(question_meta),
        "items": items,
        "questions": question_meta,
        "skipped": skipped,
        "overlap_excluded": overlap_excluded,
        "reason": None if items else "challenge bank present but no question could be adapted",
    }


def load_historical_regressions(root: Path) -> dict[str, Any]:
    """Runtime adapter for the gitignored Mission 04 false-alert regression ledger.

    Only standalone, exact-command rows are evaluated. Console-output rows
    (scanner extraction), repository-plugin-context rows and one ambiguous
    version-dependent row are excluded and reported, never fabricated.
    """
    path = root / HISTORICAL_SOURCE
    result: dict[str, Any] = {
        "status": "NOT_AVAILABLE",
        "source_path": HISTORICAL_SOURCE.as_posix(),
        "source_present": False,
        "source_rows": 0,
        "items": [],
        "excluded": [],
        "excluded_counts": {},
        "reason": "optional gitignored artifact not present",
    }
    if not path.is_file():
        return result
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    items: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for row in rows:
        rid = row.get("id", "")
        replay_context = (row.get("replay_context") or "").strip()
        resolved = (row.get("resolved_false_alert") or "").strip()
        after = (row.get("status_after_fix") or "").strip()
        command = row.get("original_command")
        expected: str | None = None
        acceptable: list[str] = []
        subset: str | None = None
        if resolved == "yes":
            if replay_context == "standalone" and after == "VALID":
                expected, acceptable, subset = "VALID", ["VALID"], "verified_valid"
            elif replay_context == "standalone" and after == "UNVERIFIED":
                expected, acceptable, subset = "UNVERIFIED", ["UNVERIFIED"], "external_extension"
            elif replay_context.startswith("parser/scanner placeholder"):
                expected, acceptable, subset = "UNSUPPORTED", ["UNSUPPORTED", "UNVERIFIED"], "template_placeholder"
            elif replay_context.startswith("repository plugin"):
                excluded.append({"id": rid, "reason": "requires repository plugin context (not standalone)"})
                continue
            elif replay_context == "scanner extraction":
                excluded.append({"id": rid, "reason": "console output line, not a command"})
                continue
            else:
                excluded.append({"id": rid, "reason": f"unmapped replay_context: {replay_context}"})
                continue
        elif resolved.startswith("n/a") and "genuine" in resolved:
            expected, acceptable, subset = "INVALID", ["INVALID"], "confirmed_defect"
        elif resolved == "no":
            if rid == "RW-113":
                excluded.append({"id": rid, "reason": "version-dependent command (npm hook ls: valid pre-npm 11, removed in npm 11)"})
                continue
            expected, acceptable, subset = "UNVERIFIED", ["UNVERIFIED"], "residual_unverified"
        else:
            excluded.append({"id": rid, "reason": f"unmapped resolution value: {resolved}"})
            continue
        if not command or not command.strip():
            excluded.append({"id": rid, "reason": "empty command"})
            continue
        tags = [subset]
        if expected == "VALID":
            tags.append("valid_ground_truth")
        if expected == "INVALID":
            tags.append("invalid_ground_truth")
        if expected in ABSTAIN_STATUSES:
            tags.append("abstention_expected")
        item = {
            "id": f"historical:{rid}",
            "group": "historical_regressions",
            "subset": subset,
            "task": "classify_and_correct",
            "command": command,
            "argv": None,
            "tool": (command.split()[0] if command.split() else None),
            "target_version": None,
            "expected_status": expected,
            "acceptable_statuses": sorted(set(acceptable)),
            "expected_codes": [],
            "expected_suggestion": None,
            "expected_correction": None,
            "tags": sorted(set(tags)),
            "provenance": {
                "source_file": HISTORICAL_SOURCE.as_posix(),
                "source_id": rid,
                "repository": row.get("repository"),
                "commit_sha": row.get("commit_sha"),
                "evidence_url": row.get("evidence_url"),
                "ground_truth": "Mission 04 manual review of false alerts (resolved_false_alert column)",
            },
        }
        items.append(attach_prompt(item))
    excluded_counts: dict[str, int] = {}
    for item in excluded:
        key = item["reason"].split(" (")[0]
        excluded_counts[key] = excluded_counts.get(key, 0) + 1
    result.update({
        "status": "available" if items else "NOT_AVAILABLE",
        "source_present": True,
        "source_rows": len(rows),
        "items": items,
        "excluded": excluded,
        "excluded_counts": excluded_counts,
        "reason": None if items else "no standalone verifiable rows found",
    })
    return result


def load_autopsy_cases(root: Path, exclude_commands: set[str] | None = None) -> dict[str, Any]:
    """Adapter for public scripts/autopsy/cases.json as a historical_cases supplement.

    Cases already tracked by the independent holdout ledger or the historical
    30-repository study (detected by command overlap or by evidence_path) are
    excluded from scoring to avoid double counting and leakage. Remaining cases
    are evaluated as a clearly separated supplement and are not merged into the
    historical_regressions headline metrics.
    """
    exclude = exclude_commands or set()
    path = root / AUTOPSY_CASES_PATH
    base: dict[str, Any] = {
        "status": "NOT_AVAILABLE",
        "source_path": AUTOPSY_CASES_PATH.as_posix(),
        "source_present": False,
        "cases_present": 0,
        "items": [],
        "excluded": [],
        "reason": "optional public autopsy cases file not present",
    }
    if not path.is_file():
        return base
    data = load_json(path)
    cases = data.get("cases") if isinstance(data, Mapping) else data
    if not isinstance(cases, list):
        cases = []
    items: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for case in cases:
        if not isinstance(case, Mapping):
            continue
        slug = str(case.get("slug") or "")
        command = case.get("original_command")
        if not isinstance(command, str) or not command.strip():
            excluded.append({"slug": slug, "reason": "missing original_command"})
            continue
        category = str(case.get("category") or "")
        local_status = str(((case.get("local_verification") or {}).get("status")) or "").upper()
        if category == "real_mistake":
            expected_status = "INVALID"
        elif category == "cmdproof_false_positive":
            expected_status = local_status if local_status in ("VALID", "UNVERIFIED") else "UNVERIFIED"
        elif local_status in STATUSES:
            expected_status = local_status
        else:
            excluded.append({"slug": slug, "reason": f"unmapped category/status: {category}/{local_status}"})
            continue
        duplicate_reason = None
        if normalize_command(command) in exclude:
            duplicate_reason = "command already present in another evaluation group"
        else:
            detection = case.get("detection") or {}
            if isinstance(detection, Mapping):
                for record in detection.values():
                    evidence_path = str((record or {}).get("evidence_path") or "") if isinstance(record, Mapping) else ""
                    if "holdout_ledger.csv" in evidence_path or "research/real-world/results.json" in evidence_path:
                        duplicate_reason = "case already tracked by independent_holdout or historical 30-repository study"
                        break
        if duplicate_reason:
            excluded.append({"slug": slug, "command": command, "reason": duplicate_reason})
            continue
        correction_checks = [
            str(check.get("command"))
            for check in (case.get("correction_checks") or [])
            if isinstance(check, Mapping) and check.get("command")
        ]
        verified_correction = case.get("verified_correction")
        expected_correction = None
        if (
            expected_status == "INVALID"
            and isinstance(verified_correction, str)
            and any(normalize_command(verified_correction) == normalize_command(c) for c in correction_checks)
        ):
            expected_correction = verified_correction
        tags = ["autopsy_case", category or "untyped"]
        if expected_status == "INVALID":
            tags.append("invalid_ground_truth")
        elif expected_status == "VALID":
            tags.append("valid_ground_truth")
        if expected_status in ABSTAIN_STATUSES:
            tags.append("abstention_expected")
        if expected_correction:
            tags.append("correction_ground_truth_full")
        item = {
            "id": f"historical_case:{slug}",
            "group": "historical_cases",
            "subset": f"autopsy_{category or 'untyped'}",
            "task": "classify_and_correct",
            "command": command,
            "argv": None,
            "tool": case.get("tool") if isinstance(case.get("tool"), str) else None,
            "target_version": None,
            "expected_status": expected_status,
            "acceptable_statuses": [expected_status],
            "expected_codes": [],
            "expected_suggestion": None,
            "expected_correction": expected_correction,
            "tags": sorted(set(tags)),
            "provenance": {
                "source_file": AUTOPSY_CASES_PATH.as_posix(),
                "source_id": slug,
                "category": category,
                "local_verification_status": local_status,
                "verified_correction": verified_correction if isinstance(verified_correction, str) else None,
                "verified_corrections": correction_checks,
                "ground_truth": "autopsy case category and local_verification status; single verified correction only when it is one of correction_checks",
            },
        }
        items.append(attach_prompt(item))
    base.update({
        "status": "available" if items else ("PRESENT_ALL_DUPLICATE" if cases else "NOT_AVAILABLE"),
        "source_present": True,
        "cases_present": len(cases),
        "items": items,
        "excluded": excluded,
        "reason": None if items else "all autopsy cases duplicate existing evaluation groups or are unmappable",
    })
    return base


def load_holdout(root: Path) -> dict[str, Any]:
    recorded: dict[str, Any] = {
        "available": False,
        "versions": {},
        "sources": [],
        "note": "Recorded aggregate results from public research/reliability version files; no per-item rescan performed.",
    }
    for version in ("v0.2.0", "v0.3.0"):
        rel = RELIABILITY_DIR / f"{version}.json"
        path = root / rel
        if not path.is_file():
            continue
        data = load_json(path)
        hold = data.get("holdout_36_repos")
        if not hold:
            continue
        raw = hold.get("raw_counts") or {}
        occurrences = int(hold.get("occurrences") or 0)
        inv = hold.get("invalid_review") or {}
        reviewed = int(inv.get("reviewed") or 0)
        false_alerts = int(inv.get("false_alerts") or 0)
        confirmed = int(inv.get("confirmed_defects") or 0)
        summary: dict[str, Any] = {
            "source_file": rel.as_posix(),
            "sha256": sha256_file(path),
            "repositories": hold.get("repositories"),
            "files_scanned": hold.get("files_scanned"),
            "occurrences": occurrences,
            "unique_commands": hold.get("unique_commands"),
            "raw_counts": raw,
            "supported_cli": hold.get("supported_cli"),
            "invalid_review": {
                "reviewed": reviewed,
                "confirmed_defects": confirmed,
                "false_alerts": false_alerts,
                "flagged_invalid_false_alarm_rate": frac(false_alerts, reviewed),
                "flagged_invalid_precision": frac(confirmed, reviewed),
                "recorded_precision": inv.get("precision"),
                "note": inv.get("note"),
            },
            "valid_rate": frac(int(raw.get("VALID") or 0), occurrences),
            "abstention_unverified_rate": frac(int(raw.get("UNVERIFIED") or 0), occurrences),
            "unsupported_skipped_rate": frac(int(raw.get("SKIPPED") or 0), occurrences),
        }
        if "baseline_ledger_replay" in hold:
            summary["baseline_ledger_replay"] = hold["baseline_ledger_replay"]
        if "supported_coverage_change" in hold:
            summary["supported_coverage_change"] = hold["supported_coverage_change"]
        recorded["versions"][version] = summary
        recorded["sources"].append(rel.as_posix())
    recorded["available"] = bool(recorded["versions"])

    ledger_path = root / HOLDOUT_LEDGER
    local: dict[str, Any] = {
        "available": False,
        "source_path": HOLDOUT_LEDGER.as_posix(),
        "source_present": ledger_path.is_file(),
        "reason": "optional gitignored holdout ledger not present",
        "items": None,
    }
    if ledger_path.is_file():
        rows = list(csv.DictReader(ledger_path.open(encoding="utf-8-sig")))
        local["items"] = rows
        local["available"] = bool(rows)
        local["reason"] = None if rows else "holdout ledger is empty"
        local["source_rows"] = len(rows)
    return {"recorded": recorded, "local_ledger": local}


# ---------------------------------------------------------------------------
# Manifest and derived datasets
# ---------------------------------------------------------------------------


def rebuild_derived_datasets(root: Path) -> dict[str, Any]:
    curated = build_curated_items(root)
    development, dev_info = build_development_items(root)
    if curated:
        write_jsonl(root / CURATED_DERIVED, curated)
    if development:
        write_jsonl(root / DEVELOPMENT_DERIVED, development)
    return {
        "curated_benchmark": {"count": len(curated), "path": CURATED_DERIVED.as_posix()},
        "development": {"count": len(development), "path": DEVELOPMENT_DERIVED.as_posix(), **dev_info},
    }


def _count_lines(path: Path) -> int:
    if not path.is_file():
        return 0
    with path.open(encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def compute_disjointness(item_groups: Mapping[str, Sequence[Mapping[str, Any]]],
                         holdout_commands: Sequence[str] | None = None) -> dict[str, Any]:
    """Check id and normalized-command overlap across groups that have items."""
    groups = {name: list(items) for name, items in item_groups.items() if items}
    id_sets: dict[str, set[str]] = {}
    cmd_sets: dict[str, set[str]] = {}
    for name, items in groups.items():
        ids: set[str] = set()
        cmds: set[str] = set()
        for item in items:
            if item.get("id"):
                ids.add(str(item["id"]))
            cmd = item.get("command")
            if isinstance(cmd, str) and cmd.strip():
                cmds.add(normalize_command(cmd))
        id_sets[name] = ids
        cmd_sets[name] = cmds
    if holdout_commands:
        cmd_sets["holdout_ledger"] = {normalize_command(c) for c in holdout_commands if c and c.strip()}
        id_sets["holdout_ledger"] = set()
    names = sorted(cmd_sets)
    pairs: list[dict[str, Any]] = []
    overlaps_found = False
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            shared_ids = sorted(id_sets.get(a, set()) & id_sets.get(b, set()))
            shared_cmds = sorted(cmd_sets.get(a, set()) & cmd_sets.get(b, set()))
            if shared_ids or shared_cmds:
                overlaps_found = True
            pairs.append({
                "a": a,
                "b": b,
                "shared_ids": len(shared_ids),
                "shared_commands": len(shared_cmds),
                "status": "disjoint" if not (shared_ids or shared_cmds) else "OVERLAP",
            })
    return {
        "groups_checked": names,
        "pairs": pairs,
        "any_overlap": overlaps_found,
        "counts": {
            name: {"items": len(groups[name]), "unique_commands": len(cmd_sets.get(name, set()))}
            for name in names
            if name in groups
        },
        "note": "Overlap is checked on namespaced item ids and normalized command strings. "
                "The independent holdout's public artifacts are aggregates only; the optional "
                "local ledger is checked when present.",
    }


def build_manifest(root: Path, generated_at: str | None = None) -> dict[str, Any]:
    generated_at = generated_at or utc_now()
    # Curated benchmark
    curated_items = build_curated_items(root)
    curated_sources = []
    subset_counts: dict[str, int] = {}
    for subset, rel in CURATED_FILES:
        src = root / rel
        count = _count_lines(src)
        curated_sources.append(file_entry(src, root, "source", count))
        subset_counts[subset] = sum(1 for item in curated_items if item["subset"] == subset)
    curated_files = curated_sources + [file_entry(root / CURATED_DERIVED, root, "derived", len(curated_items))]
    curated_group = {
        "role": "evaluation",
        "status": "available" if curated_items else "NOT_AVAILABLE",
        "public": True,
        "description": "Existing curated 247-case corpus across valid, invalid, unverified, unsupported-syntax and version-mismatch categories.",
        "count": len(curated_items),
        "subsets": subset_counts,
        "files": curated_files,
        "provenance": "benchmarks/datasets/*.jsonl (maintainer-authored; see research/methodology.md)",
        "ground_truth": "expected_status, expected_codes and expected_suggestion fields in each curated case",
    }

    # Development
    development_items, dev_info = build_development_items(root)
    dev_group = {
        "role": "development",
        "status": "available" if development_items else "NOT_AVAILABLE",
        "public": True,
        "description": "Small deterministic synthetic development subset for prompt/interface iteration; excluded from headline evaluation.",
        "count": len(development_items),
        "subsets": {
            "flag-adjacent-swap": sum(1 for i in development_items if "flag" in i.get("subset", "")),
            "subcommand-adjacent-swap": sum(1 for i in development_items if "subcommand" in i.get("subset", "")),
        },
        "selection_rule": dev_info.get("selection_rule"),
        "synthetic": True,
        "files": [
            file_entry(root / SYNTHETIC_SOURCE, root, "source", dev_info.get("source_rows")),
            file_entry(root / DEVELOPMENT_DERIVED, root, "derived", len(development_items)),
        ],
        "provenance": "Derived from research/results/synthetic_mutations.jsonl; expected_correction is the base valid command from benchmarks/datasets/valid.jsonl.",
        "ground_truth": "synthetic generator intent + base valid command; development is not an independent accuracy estimate",
        "note": "Base commands are curated valid commands, so development shares ancestry with curated_benchmark even though item ids and command strings are disjoint.",
    }

    # Public challenge
    curated_command_set = {
        normalize_command(item.get("command"))
        for item in curated_items
        if isinstance(item.get("command"), str) and item.get("command").strip()
    }
    challenge = load_public_challenge(root, exclude_commands=curated_command_set)
    challenge_group = {
        "role": "evaluation",
        "status": challenge["status"],
        "public": True,
        "description": (
            "Public challenge bank (scripts/challenge/questions.json) produced independently of the curated "
            "corpus. Each multiple-choice question is decomposed into one command item per option, with "
            "ground truth from verification.commands; question-level MCQ accuracy is derived from option classifications. "
            "Option commands that duplicate curated_benchmark commands are excluded and reported to keep groups disjoint."
        ),
        "count": len(challenge["items"]),
        "count_unit": "option-level command items",
        "questions_present": challenge["questions_present"],
        "questions_scored": challenge.get("questions_scored", 0),
        "skipped_questions": len(challenge["skipped"]),
        "overlap_excluded": len(challenge.get("overlap_excluded", [])),
        "overlap_excluded_items": challenge.get("overlap_excluded", []),
        "files": [
            {
                "path": challenge["source_path"],
                "role": "source",
                "present": challenge["source_present"],
                "sha256": sha256_file(root / challenge["source_path"]),
                "count": challenge["questions_present"],
                **(
                    {
                        "adapted_items": len(challenge["items"]),
                        "adapted_questions": challenge.get("questions_scored", 0),
                        "overlap_excluded_items": len(challenge.get("overlap_excluded", [])),
                    }
                    if challenge["source_present"] else {}
                ),
            }
        ],
        "provenance": "scripts/challenge/questions.json (challenge bank; adapter reads it when present)",
        "ground_truth": "verification.commands expected_status per option; answer field for question-level selection",
        "reason": challenge.get("reason"),
    }

    # Historical regressions (conditional local artifact)
    historical = load_historical_regressions(root)
    hist_group = {
        "role": "evaluation",
        "status": "available_local" if historical["items"] else "NOT_AVAILABLE",
        "public": False,
        "description": "Standalone replay of Mission 04 verified false-alert and confirmed-defect ledger items.",
        "count": len(historical["items"]),
        "source_rows": historical["source_rows"],
        "excluded_counts": historical.get("excluded_counts", {}),
        "files": [
            {
                "path": historical["source_path"],
                "role": "source (gitignored local evidence)",
                "present": historical["source_present"],
                "sha256": sha256_file(root / HISTORICAL_SOURCE),
                "count": historical["source_rows"],
                "evaluated_items": len(historical["items"]),
            }
        ],
        "provenance": ".handoff/growth/mission-04/FALSE_ALERT_REGRESSION.csv (gitignored; runtime-optional); recorded aggregate also in research/reliability/v0.3.0.json#historical_30_repos",
        "ground_truth": "manual review outcome: verified false alerts (not a defect), confirmed defects (INVALID), template/placeholder abstentions",
        "note": "Not copied into the public repository. The harness reports NOT_AVAILABLE with a clear reason when the artifact is absent.",
        "reason": historical.get("reason"),
    }

    # Independent holdout
    holdout = load_holdout(root)
    holdout_files = []
    for version in ("v0.2.0", "v0.3.0"):
        rel = RELIABILITY_DIR / f"{version}.json"
        holdout_files.append(file_entry(root / rel, root, "recorded_holdout_aggregate"))
    ev_path = root / HOLDOUT_EVALUATION
    holdout_files.append({
        "path": HOLDOUT_EVALUATION.as_posix(),
        "role": "recorded_holdout_evaluation (gitignored, optional)",
        "present": ev_path.is_file(),
        "sha256": sha256_file(ev_path) if ev_path.is_file() else None,
    })
    holdout_files.append({
        "path": HOLDOUT_LEDGER.as_posix(),
        "role": "local_ledger_replay (gitignored, optional)",
        "present": (root / HOLDOUT_LEDGER).is_file(),
        "sha256": sha256_file(root / HOLDOUT_LEDGER),
        "count": (len(holdout["local_ledger"]["items"]) if holdout["local_ledger"].get("items") else 0),
    })
    holdout_group = {
        "role": "evaluation_holdout",
        "status": "available" if holdout["recorded"]["available"] else "NOT_AVAILABLE",
        "public": True,
        "description": "Pre-registered 36-repository independent holdout (6,786 files). Recorded aggregates v0.2.0 baseline and v0.3.0 rescan; optional local ledger replay.",
        "count": 36 if holdout["recorded"]["available"] else 0,
        "count_unit": "repositories",
        "recorded_versions": sorted(holdout["recorded"]["versions"]),
        "local_ledger_present": holdout["local_ledger"]["source_present"],
        "local_ledger_rows": holdout["local_ledger"].get("source_rows"),
        "files": holdout_files,
        "provenance": "research/reliability/v0.2.0.json, research/reliability/v0.3.0.json; optional .handoff/growth/mission-04/holdout_ledger.csv and HOLDOUT_EVALUATION.json",
        "ground_truth": "manual review of all INVALID findings (v0.2.0: 22/22 false alerts; v0.3.0 rescan: 0 INVALID of 15,114 occurrences)",
        "note": "No tuning on holdout. Public harness uses recorded aggregates; per-item replay only if the gitignored ledger is present.",
    }

    # Historical cases supplement (public scripts/autopsy/cases.json, when present)
    known_command_set = {
        normalize_command(item.get("command"))
        for items in (curated_items, development_items, historical["items"])
        for item in items
        if isinstance(item.get("command"), str) and item.get("command").strip()
    }
    if holdout["local_ledger"].get("items"):
        known_command_set |= {
            normalize_command(row.get("original_command", ""))
            for row in holdout["local_ledger"]["items"]
            if row.get("original_command")
        }
    autopsy = load_autopsy_cases(root, exclude_commands=known_command_set)
    hist_group["files"].append(
        file_entry(
            root / AUTOPSY_CASES_PATH,
            root,
            "supplement_source",
            autopsy["cases_present"] if autopsy["source_present"] else 0,
        )
    )
    hist_group["autopsy_supplement"] = {
        "status": autopsy["status"],
        "source_path": autopsy["source_path"],
        "source_present": autopsy["source_present"],
        "cases_present": autopsy["cases_present"],
        "items_evaluated": len(autopsy["items"]),
        "excluded_cases": len(autopsy["excluded"]),
        "excluded": autopsy["excluded"],
        "note": (
            "Scored separately as historical_cases supplement and never merged into historical_regressions "
            "metrics. Cases already tracked by independent_holdout or the historical 30-repository study are "
            "excluded to avoid double counting."
        ),
    }

    groups = {
        "curated_benchmark": curated_group,
        "public_challenge": challenge_group,
        "historical_regressions": hist_group,
        "development": dev_group,
        "independent_holdout": holdout_group,
    }

    # Disjointness over currently available item-level groups (+ optional holdout ledger commands)
    item_groups: dict[str, Sequence[Mapping[str, Any]]] = {
        "curated_benchmark": curated_items,
        "public_challenge": challenge["items"],
        "historical_regressions": historical["items"],
        "historical_cases": autopsy["items"],
        "development": development_items,
    }
    holdout_cmds = None
    if holdout["local_ledger"]["items"]:
        holdout_cmds = [row.get("original_command", "") for row in holdout["local_ledger"]["items"]]
    disjoint = compute_disjointness(item_groups, holdout_cmds)
    if holdout["local_ledger"]["items"] and "holdout_ledger" not in disjoint["counts"]:
        disjoint["counts"]["holdout_ledger"] = {
            "items": len(holdout["local_ledger"]["items"]),
            "unique_commands": len({normalize_command(r.get("original_command", "")) for r in holdout["local_ledger"]["items"]}),
        }

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "harness": {
            "path": "research/intelligence/scripts/run_intelligence.py",
            "version": HARNESS_VERSION,
        },
        "research_question": RESEARCH_QUESTION,
        "groups": groups,
        "leakage_controls": {
            "rules": [
                "curated_benchmark, public_challenge, historical_regressions and development are separate item-level groups; development is excluded from headline evaluation.",
                "independent_holdout is used only for holdout evaluation; no tuning or prompt selection is performed on it.",
                "development items are derived from synthetic mutations and are disjoint by item id and command string from curated_benchmark, but share ancestry through their base valid commands.",
                "historical regression raw rows stay in the gitignored .handoff directory; only aggregate metrics are reported.",
            ],
            "disjointness": disjoint,
        },
    }


def validate_manifest(root: Path, manifest_path: Path | None = None) -> dict[str, Any]:
    path = manifest_path or (root / MANIFEST_PATH)
    issues: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"ok": False, "manifest_path": str(path), "issues": ["manifest file not found"], "warnings": []}
    manifest = load_json(path)
    required_top = ("schema_version", "generated_at", "harness", "groups", "leakage_controls")
    for key in required_top:
        if key not in manifest:
            issues.append(f"missing top-level key: {key}")
    groups = manifest.get("groups") or {}
    for name in GROUP_ORDER:
        if name not in groups:
            issues.append(f"missing group: {name}")
    if not groups:
        return {"ok": False, "manifest_path": path.as_posix(), "issues": issues, "warnings": warnings}
    # Counts and hashes for public files
    checks: dict[str, Any] = {}
    for name in GROUP_ORDER:
        group = groups.get(name) or {}
        files = group.get("files") or []
        missing_public = [f["path"] for f in files if f.get("role", "").startswith("source") and not f.get("present") and name != "historical_regressions"]
        if name in ("curated_benchmark", "development") and missing_public:
            issues.append(f"{name}: missing public source files: {missing_public}")
        for entry in files:
            fpath = root / entry["path"]
            if fpath.is_file():
                recorded_hash = entry.get("sha256")
                actual_hash = sha256_file(fpath)
                role = entry.get("role", "")
                if recorded_hash and actual_hash != recorded_hash:
                    message = f"{name}: sha256 mismatch for {entry['path']}"
                    if role == "derived":
                        issues.append(message)
                    else:
                        # Source files owned by other artifacts may evolve after manifest generation;
                        # refresh the manifest before citing counts from it.
                        warnings.append(message)
                if role == "derived" and entry.get("count") is not None:
                    actual_count = _count_lines(fpath)
                    if actual_count != entry["count"]:
                        issues.append(f"{name}: derived count mismatch for {entry['path']} ({actual_count} != {entry['count']})")
                if role == "derived" and entry.get("count") is None:
                    issues.append(f"{name}: derived file {entry['path']} has no count")
        checks[name] = {
            "status": group.get("status"),
            "count": group.get("count"),
            "files": len(files),
        }
    # Recompute current dataset counts and disjointness
    curated_now = build_curated_items(root)
    dev_now, _ = build_development_items(root)
    if curated_now and "curated_benchmark" in groups and groups["curated_benchmark"].get("count") != len(curated_now):
        issues.append(f"manifest curated count {groups['curated_benchmark'].get('count')} != current {len(curated_now)}")
    if dev_now and "development" in groups and groups["development"].get("count") != len(dev_now):
        issues.append(f"manifest development count {groups['development'].get('count')} != current {len(dev_now)}")
    disjoint = compute_disjointness({"curated_benchmark": curated_now, "development": dev_now})
    if disjoint["any_overlap"]:
        issues.append("curated_benchmark and development overlap by id or command")
    checks["disjointness_curated_vs_development"] = "disjoint" if not disjoint["any_overlap"] else "OVERLAP"
    return {
        "ok": not issues,
        "manifest_path": path.as_posix(),
        "issues": issues,
        "warnings": warnings,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
# Participant interface and response schema
# ---------------------------------------------------------------------------


@runtime_checkable
class Participant(Protocol):
    name: str
    version: str
    kind: str  # "rule_based" | "model" | "human"

    def assess(self, item: dict[str, Any]) -> Any:
        ...


def _empty_parsed(errors: list[str]) -> dict[str, Any]:
    return {
        "compliant": False,
        "errors": errors,
        "classification": None,
        "corrected_command": None,
        "confidence": None,
        "explanation": None,
        "extras": {},
    }


def validate_response(raw: Any) -> dict[str, Any]:
    """Parse and validate a participant response against the required schema."""
    if isinstance(raw, BaseException):
        return _empty_parsed([f"participant raised {type(raw).__name__}: {raw}"])
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = raw.decode("utf-8")
        except Exception as exc:
            return _empty_parsed([f"response bytes could not be decoded: {exc}"])
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception as exc:
            return _empty_parsed([f"response is not valid JSON: {exc}"])
    if not isinstance(raw, Mapping):
        return _empty_parsed([f"response must be a JSON object/dict, got {type(raw).__name__}"])
    errors: list[str] = []
    for key in REQUIRED_RESPONSE_KEYS:
        if key not in raw:
            errors.append(f"missing required key: {key}")
    classification = raw.get("classification")
    if not isinstance(classification, str) or classification not in STATUSES:
        errors.append("classification must be one of VALID, INVALID, UNVERIFIED, UNSUPPORTED")
    corrected = raw.get("corrected_command")
    if corrected is not None and not isinstance(corrected, str):
        errors.append("corrected_command must be a string or null")
    confidence = raw.get("confidence")
    if confidence is not None:
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            errors.append("confidence must be a number in [0, 1] or null")
        elif not (0.0 <= float(confidence) <= 1.0):
            errors.append("confidence must be between 0 and 1")
    explanation = raw.get("explanation")
    if explanation is not None and not isinstance(explanation, str):
        errors.append("explanation must be a string or null")
    if errors:
        return _empty_parsed(errors)
    extras = {k: v for k, v in raw.items() if k not in REQUIRED_RESPONSE_KEYS}
    corrected_norm = corrected.strip() if isinstance(corrected, str) and corrected.strip() else None
    return {
        "compliant": True,
        "errors": [],
        "classification": classification,
        "corrected_command": corrected_norm,
        "confidence": float(confidence) if confidence is not None else None,
        "explanation": explanation,
        "extras": extras,
    }


class CmdProofParticipant:
    """CmdProof as an independent rule-based participant (default strict mode)."""

    name = "cmdproof"
    kind = "rule_based"
    description = (
        "CmdProof static CLI validator using pinned built-in specifications; evaluated as an "
        "independent participant in default strict mode without repository extension context."
    )

    def __init__(self) -> None:
        if cmdproof is None:  # pragma: no cover
            raise RuntimeError("cmdproof package is not importable")
        self.version = str(cmdproof.__version__)
        self.config = {"extension_context": False, "mode": "static", "executes_commands": False}

    def assess(self, item: dict[str, Any]) -> dict[str, Any]:
        target_version = item.get("target_version")
        try:
            if item.get("argv") is not None:
                result = cmdproof.validate_argv(item["argv"], target_version=target_version)
            elif item.get("command") is not None:
                result = cmdproof.validate_command(item["command"], target_version=target_version)
            else:
                return {
                    "classification": "UNVERIFIED",
                    "corrected_command": None,
                    "confidence": None,
                    "explanation": "no command or argv supplied",
                    "confidence_label": "low",
                    "finding_codes": [],
                }
        except Exception as exc:  # pragma: no cover - defensive
            return {
                "classification": "UNVERIFIED",
                "corrected_command": None,
                "confidence": None,
                "explanation": f"cmdproof error: {type(exc).__name__}: {exc}",
                "confidence_label": "low",
                "finding_codes": [],
            }
        status = result.status.value
        corrected = None
        if status == "INVALID" and item.get("command") is not None:
            try:
                plan = cmdproof.build_correction(item["command"], target_version=target_version)
                corrected = plan.corrected_command
            except Exception:  # pragma: no cover - defensive
                corrected = None
        return {
            "classification": status,
            "corrected_command": corrected,
            "confidence": None,  # CmdProof emits ordinal labels, not numeric probabilities
            "explanation": result.summary,
            "confidence_label": result.confidence.value,
            "finding_codes": [finding.code.value for finding in result.findings],
        }


def load_participant(spec: str) -> Any:
    if spec == "cmdproof":
        return CmdProofParticipant()
    if ":" not in spec:
        raise ValueError("participant must be 'cmdproof' or 'module:callable'")
    module_name, attr = spec.split(":", 1)
    for entry in (str(Path.cwd()), str(REPO_ROOT)):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    module = importlib.import_module(module_name)
    factory = getattr(module, attr)
    obj = factory() if callable(factory) and not hasattr(factory, "assess") else factory
    if not hasattr(obj, "assess"):
        raise TypeError(f"participant {spec!r} does not provide an assess(item) method")
    return obj


def participant_identity(participant: Any) -> dict[str, Any]:
    kind = getattr(participant, "kind", None)
    if kind not in {"rule_based", "model", "human"}:
        raise ValueError(
            f"participant {participant!r} must declare kind as 'rule_based', 'model' or 'human'; got {kind!r}"
        )
    identity: dict[str, Any] = {
        "name": str(getattr(participant, "name", type(participant).__name__)),
        "version": str(getattr(participant, "version", "unknown")),
        "kind": kind,
    }
    for attr in ("description", "config", "model_id", "temperature", "tool_access", "closed_book"):
        if hasattr(participant, attr):
            value = getattr(participant, attr)
            if isinstance(value, (str, int, float, bool, list, dict)) or value is None:
                identity[attr] = value
    return identity


# ---------------------------------------------------------------------------
# Evaluation and metrics
# ---------------------------------------------------------------------------


def assess_item(participant: Any, item: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    public = public_item(item)
    try:
        raw = participant.assess(public)
    except Exception as exc:  # a crashing participant is a non-compliant response
        raw = exc
    parsed = validate_response(raw)
    return public, parsed


def calibration_metrics(records: Sequence[Mapping[str, Any]], items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    pairs: list[tuple[float, bool]] = []
    for item, record in zip(items, records):
        parsed = record["parsed"]
        if parsed["compliant"] and parsed["confidence"] is not None:
            correct = parsed["classification"] in item["acceptable_statuses"]
            pairs.append((float(parsed["confidence"]), bool(correct)))
    if not pairs:
        return {
            "available": False,
            "reason": "participant does not emit numeric confidence",
            "items_with_confidence": 0,
            "items_total": len(items),
            "definition": "Brier score and 10-bin expected calibration error (ECE) over items with numeric confidence.",
        }
    n = len(pairs)
    brier = sum((conf - (1.0 if correct else 0.0)) ** 2 for conf, correct in pairs) / n
    bins: list[dict[str, Any]] = []
    ece = 0.0
    for b in range(10):
        lower, upper = b / 10.0, (b + 1) / 10.0
        bucket = [
            (conf, correct) for conf, correct in pairs
            if (conf >= lower and (conf < upper or (b == 9 and conf <= upper)))
        ]
        if not bucket:
            continue
        mean_conf = sum(c for c, _ in bucket) / len(bucket)
        accuracy = sum(1 for _, ok in bucket if ok) / len(bucket)
        ece += (len(bucket) / n) * abs(accuracy - mean_conf)
        bins.append({
            "bin_lower": round(lower, 2),
            "bin_upper": round(upper, 2),
            "count": len(bucket),
            "mean_confidence": round(mean_conf, 6),
            "accuracy": round(accuracy, 6),
            "gap": round(accuracy - mean_conf, 6),
        })
    return {
        "available": True,
        "items_with_confidence": n,
        "items_total": len(items),
        "coverage": frac(n, len(items)),
        "brier_score": round(brier, 6),
        "expected_calibration_error": round(ece, 6),
        "reliability_bins": bins,
        "definition": "Brier = mean((confidence - correct)^2); ECE = sum_bins (n_b/N) * |accuracy_b - mean_confidence_b| with 10 equal-width bins; correctness uses acceptable-status match.",
    }


def _correction_metrics(items: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    full_total = full_correct = 0
    sug_total = sug_correct = 0
    for item, record in zip(items, records):
        parsed = record["parsed"]
        corrected = parsed["corrected_command"] if parsed["compliant"] else None
        expected_full = item.get("expected_correction")
        if isinstance(expected_full, str) and expected_full.strip():
            full_total += 1
            if corrected is not None and normalize_command(corrected) == normalize_command(expected_full):
                full_correct += 1
            continue
        suggestion = item.get("expected_suggestion")
        if isinstance(suggestion, str) and suggestion.strip():
            sug_total += 1
            original = normalize_command(item.get("command"))
            if (
                corrected is not None
                and normalize_command(corrected) != original
                and re.search(r"(?<!\S)" + re.escape(suggestion.strip()) + r"(?!\S)", corrected)
            ):
                sug_correct += 1
    result: dict[str, Any] = {}
    if full_total:
        result["full_command"] = {
            "available": True,
            "numerator": full_correct,
            "denominator": full_total,
            "value": round(full_correct / full_total, 6),
            "definition": "normalized corrected_command equals the verified full corrected command",
        }
    else:
        result["full_command"] = {
            "available": False,
            "reason": "no items in this group carry a verified full corrected command",
            "numerator": 0,
            "denominator": 0,
            "value": None,
        }
    if sug_total:
        result["suggestion_token"] = {
            "available": True,
            "numerator": sug_correct,
            "denominator": sug_total,
            "value": round(sug_correct / sug_total, 6),
            "definition": "corrected_command differs from the original command and contains the expected suggestion token",
        }
    else:
        result["suggestion_token"] = {
            "available": False,
            "reason": "no items in this group carry only a verified suggestion token",
            "numerator": 0,
            "denominator": 0,
            "value": None,
        }
    return result


def compute_metrics(items: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    total = len(items)
    compliant = sum(1 for r in records if r["parsed"]["compliant"])
    correct = 0
    strict_correct = 0
    expected_valid_n = 0
    false_alarm_n = 0
    non_invalid_n = 0
    invalid_flag_on_non_invalid_n = 0
    expected_invalid_n = 0
    false_clear_n = 0
    expected_abstain_n = 0
    abstain_recall_n = 0
    abstain_on_valid_n = 0
    abstain_total_n = 0
    version_items: list[tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    confusion: dict[str, int] = {}
    error_counts: dict[str, int] = {}
    by_subset_acc: dict[str, dict[str, Any]] = {}

    for item, record in zip(items, records):
        parsed = record["parsed"]
        pred = parsed["classification"] if parsed["compliant"] else None
        expected = item["expected_status"]
        acceptable = item.get("acceptable_statuses") or [expected]
        ok = bool(parsed["compliant"] and pred in acceptable)
        if ok:
            correct += 1
        if parsed["compliant"] and pred == expected:
            strict_correct += 1
        key = f"{expected}->{pred if pred is not None else 'NONE'}"
        confusion[key] = confusion.get(key, 0) + 1
        for err in parsed["errors"]:
            error_counts[err] = error_counts.get(err, 0) + 1
        subset = str(item.get("subset", "default"))
        bucket = by_subset_acc.setdefault(subset, {
            "items": 0, "correct": 0, "expected_valid": 0, "false_alarms": 0,
            "predicted": {s: 0 for s in STATUSES},
        })
        bucket["items"] += 1
        bucket["correct"] += 1 if ok else 0
        if pred in STATUSES:
            bucket["predicted"][pred] += 1
        if expected == "VALID":
            expected_valid_n += 1
            bucket["expected_valid"] += 1
            if pred == "INVALID":
                false_alarm_n += 1
                bucket["false_alarms"] += 1
        if expected != "INVALID":
            non_invalid_n += 1
            if pred == "INVALID":
                invalid_flag_on_non_invalid_n += 1
        if expected == "INVALID":
            expected_invalid_n += 1
            if pred == "VALID":
                false_clear_n += 1
        if expected in ABSTAIN_STATUSES:
            expected_abstain_n += 1
            if pred in ABSTAIN_STATUSES:
                abstain_recall_n += 1
        if pred in ABSTAIN_STATUSES:
            abstain_total_n += 1
            if expected == "VALID":
                abstain_on_valid_n += 1
        is_version = item.get("subset") == "version_mismatch" or "version_awareness" in (item.get("tags") or [])
        if is_version:
            version_items.append((item, record))

    # version awareness block
    if version_items:
        v_total = len(version_items)
        v_correct = sum(
            1 for item, rec in version_items
            if rec["parsed"]["compliant"] and rec["parsed"]["classification"] in (item.get("acceptable_statuses") or [item["expected_status"]])
        )
        in_range = [(i, r) for i, r in version_items if i["expected_status"] == "VALID"]
        out_range = [(i, r) for i, r in version_items if i["expected_status"] in ABSTAIN_STATUSES]
        in_ok = sum(
            1 for i, r in in_range
            if r["parsed"]["compliant"] and r["parsed"]["classification"] == "VALID"
        )
        out_ok = sum(
            1 for i, r in out_range
            if r["parsed"]["compliant"] and r["parsed"]["classification"] in ABSTAIN_STATUSES
        )
        version_block: dict[str, Any] = {
            "available": True,
            "items": v_total,
            "correct": v_correct,
            "accuracy": frac(v_correct, v_total),
            "in_range_expected_valid": {
                "items": len(in_range),
                "correct": in_ok,
                "accuracy": frac(in_ok, len(in_range)),
            },
            "out_of_range_expected_abstain": {
                "items": len(out_range),
                "correct": out_ok,
                "accuracy": frac(out_ok, len(out_range)),
            },
        }
    else:
        version_block = {
            "available": False,
            "reason": "no version-awareness items in this group",
            "items": 0,
        }

    subsets: dict[str, Any] = {}
    for name, bucket in sorted(by_subset_acc.items()):
        subsets[name] = {
            "items": bucket["items"],
            "correct": bucket["correct"],
            "accuracy": frac(bucket["correct"], bucket["items"]),
            "false_alarms_on_valid": frac(bucket["false_alarms"], bucket["expected_valid"]),
            "predicted_counts": bucket["predicted"],
        }

    return {
        "items": total,
        "structured_output_compliance": frac(compliant, total),
        "classification_accuracy": frac(correct, total),
        "strict_status_accuracy": frac(strict_correct, total),
        "false_alarm_rate": frac(false_alarm_n, expected_valid_n),
        "invalid_flag_on_non_invalid_rate": frac(invalid_flag_on_non_invalid_n, non_invalid_n),
        "false_clear_rate": frac(false_clear_n, expected_invalid_n),
        "abstention": {
            "expected_abstention_recall": frac(abstain_recall_n, expected_abstain_n),
            "on_valid_items_rate": frac(abstain_on_valid_n, expected_valid_n),
            "overall_rate": frac(abstain_total_n, total),
            "expected_abstention_items": expected_abstain_n,
        },
        "version_awareness": version_block,
        "correction": _correction_metrics(items, records),
        "calibration": calibration_metrics(records, items),
        "confusion": dict(sorted(confusion.items())),
        "structured_output_error_counts": dict(sorted(error_counts.items())),
        "by_subset": subsets,
    }


def evaluate_item_group(name: str, items: Sequence[Mapping[str, Any]], participant: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    for item in items:
        public, parsed = assess_item(participant, item)
        records.append({"id": item.get("id"), "public": public, "parsed": parsed})
    metrics = compute_metrics(items, records)
    return metrics, records


def derive_public_challenge_mcq(questions_meta: Sequence[Mapping[str, Any]],
                                records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Derive question-level MCQ accuracy from per-option command classifications.

    spot_broken / hallucinated_flag: the participant's selected option is the
    unique option classified INVALID. fix_invalid: the selected option is the
    unique option classified VALID. A question is correct only when exactly one
    option is selected and it equals the bank's answer option.
    """
    by_item = {rec.get("id"): rec["parsed"] for rec in records}
    details: list[dict[str, Any]] = []
    by_type_acc: dict[str, dict[str, int]] = {}
    correct_total = 0
    eligible = 0
    for q in questions_meta:
        target = q.get("selection_target_status")
        answer_id = q.get("answer_option_id")
        if not target or not answer_id:
            continue
        eligible += 1
        selected: list[str] = []
        for opt in q.get("options", []):
            parsed = by_item.get(opt["item_id"])
            if parsed and parsed.get("compliant") and parsed.get("classification") == target:
                selected.append(opt["option_id"])
        ok = selected == [answer_id]
        if ok:
            correct_total += 1
        qtype = str(q.get("type") or "untyped")
        bucket = by_type_acc.setdefault(qtype, {"questions": 0, "correct": 0})
        bucket["questions"] += 1
        bucket["correct"] += 1 if ok else 0
        details.append({
            "question_id": q.get("question_id"),
            "type": qtype,
            "answer_option_id": answer_id,
            "selection_target_status": target,
            "selected_option_ids": selected,
            "ambiguous": len(selected) > 1,
            "correct": ok,
        })
    if not eligible:
        return {"available": False, "reason": "no question-level MCQ metadata available"}
    by_type = {
        qtype: {
            "questions": bucket["questions"],
            "correct": bucket["correct"],
            "accuracy": frac(bucket["correct"], bucket["questions"]),
        }
        for qtype, bucket in sorted(by_type_acc.items())
    }
    return {
        "available": True,
        "questions": eligible,
        "correct": correct_total,
        "accuracy": frac(correct_total, eligible),
        "selection_rule": {
            "spot_broken": "unique option classified INVALID must equal the answer option",
            "hallucinated_flag": "unique option classified INVALID must equal the answer option",
            "fix_invalid": "unique option classified VALID must equal the answer option",
        },
        "by_type": by_type,
        "details": details,
    }


def combine_metrics(metrics_list: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    def add_frac(field: str, nested: str | None = None) -> dict[str, Any]:
        num = den = 0
        for m in metrics_list:
            source = m.get(nested) if nested else m
            source = source or {}
            f = source.get(field) or {}
            if f.get("denominator"):
                num += int(f.get("numerator") or 0)
                den += int(f.get("denominator") or 0)
        return frac(num, den)

    version_num = version_den = version_items = 0
    for m in metrics_list:
        v = (m.get("version_awareness") or {})
        if v.get("available") and v.get("items"):
            version_num += int(v.get("correct") or 0)
            version_den += int(v.get("items") or 0)
            version_items += int(v.get("items") or 0)
    return {
        "groups_included": len(metrics_list),
        "items": sum(int(m.get("items") or 0) for m in metrics_list),
        "structured_output_compliance": add_frac("structured_output_compliance"),
        "classification_accuracy": add_frac("classification_accuracy"),
        "false_alarm_rate": add_frac("false_alarm_rate"),
        "invalid_flag_on_non_invalid_rate": add_frac("invalid_flag_on_non_invalid_rate"),
        "abstention": {
            "expected_abstention_recall": add_frac("expected_abstention_recall", "abstention"),
        },
        "version_awareness": (
            {"available": True, "items": version_items, "correct": version_num, "accuracy": frac(version_num, version_den)}
            if version_den else {"available": False, "reason": "no version-awareness items evaluated"}
        ),
    }


# ---------------------------------------------------------------------------
# Holdout + historical aggregate evaluation
# ---------------------------------------------------------------------------


def historical_recorded_context(root: Path) -> dict[str, Any]:
    rel = RELIABILITY_DIR / "v0.3.0.json"
    path = root / rel
    if not path.is_file():
        return {"available": False, "reason": "research/reliability/v0.3.0.json not present"}
    data = load_json(path)
    hist = data.get("historical_30_repos") or {}
    false_alerts = int(hist.get("false_alerts_known") or 0)
    return {
        "available": True,
        "source_file": rel.as_posix(),
        "historical_repositories": hist.get("repositories"),
        "historical_occurrences": hist.get("occurrences"),
        "false_alerts_known": false_alerts,
        "false_alerts_resolved_default_strict": hist.get("false_alerts_resolved_default_strict"),
        "false_alerts_resolved_default_strict_rate": frac(
            int(hist.get("false_alerts_resolved_default_strict") or 0), false_alerts
        ),
        "false_alerts_resolved_with_plugin_context": hist.get("false_alerts_resolved_with_plugin_context"),
        "false_alerts_resolved_with_plugin_context_rate": frac(
            int(hist.get("false_alerts_resolved_with_plugin_context") or 0), false_alerts
        ),
        "residual_false_alerts": hist.get("residual_false_alerts"),
        "blocking_precision_context_adjusted": hist.get("blocking_precision_context_adjusted"),
        "known_genuine_defects": hist.get("known_genuine_defects"),
        "genuine_defects_detected": hist.get("genuine_defects_detected"),
    }


def evaluate_holdout(root: Path, participant: Any) -> dict[str, Any]:
    holdout = load_holdout(root)
    recorded = holdout["recorded"]
    local = holdout["local_ledger"]
    replay: dict[str, Any] = {
        "available": False,
        "source_path": local["source_path"],
        "source_present": local["source_present"],
        "reason": local.get("reason"),
    }
    if local.get("available") and local.get("items"):
        rows = list(local["items"])
        parsed_rows: list[dict[str, Any]] = []
        predicted_counts = {s: 0 for s in STATUSES}
        predicted_counts["NONE"] = 0
        compliant = 0
        command_items = 0
        non_command_items = 0
        for row in rows:
            rid = row.get("id", "")
            command = row.get("original_command", "")
            is_command = (row.get("status_after_fix") != "NOT_EXTRACTED_IN_RESCAN") and bool(command.strip())
            item = {
                "id": f"holdout:{rid}",
                "group": "independent_holdout",
                "task": "classify_and_correct",
                "command": command,
                "argv": None,
                "tool": (command.split()[0] if command.split() else None),
                "target_version": None,
                "prompt": response_schema_prompt(
                    command, None, (command.split()[0] if command.split() else None), None
                ),
            }
            _public, parsed = assess_item(participant, item)
            pred = parsed["classification"] if parsed["compliant"] else None
            if parsed["compliant"]:
                compliant += 1
            predicted_counts[pred if pred is not None else "NONE"] += 1
            if is_command:
                command_items += 1
            else:
                non_command_items += 1
            parsed_rows.append({
                "id": rid,
                "is_command": is_command,
                "compliant": parsed["compliant"],
                "classification": pred,
                "confidence": parsed["confidence"],
                "ground_truth": "not_a_defect (verified_defect=no)" if row.get("verified_defect", "no") == "no" else "defect",
                "status_after_fix_recorded": row.get("status_after_fix"),
            })
        invalid_cmd = sum(1 for r in parsed_rows if r["is_command"] and r["classification"] == "INVALID")
        valid_cmd = sum(1 for r in parsed_rows if r["is_command"] and r["classification"] == "VALID")
        abstain_cmd = sum(1 for r in parsed_rows if r["is_command"] and r["classification"] in ABSTAIN_STATUSES)
        invalid_all = predicted_counts.get("INVALID", 0)
        recorded_replay = (recorded.get("versions", {}).get("v0.3.0", {}) or {}).get("baseline_ledger_replay") or {}
        transitions = recorded_replay.get("transitions") or {}
        recorded_counts = {
            "VALID": int(transitions.get("INVALID_to_VALID") or 0),
            "UNVERIFIED": int(transitions.get("INVALID_to_UNVERIFIED") or 0),
            "INVALID": int(transitions.get("INVALID_to_INVALID") or 0),
        }
        matches_recorded = bool(recorded_counts["VALID"] or recorded_counts["UNVERIFIED"] or recorded_counts["INVALID"]) and all(
            recorded_counts[s] == predicted_counts.get(s, 0) for s in ("VALID", "UNVERIFIED", "INVALID")
        )
        replay = {
            "available": True,
            "source_path": local["source_path"],
            "source_present": True,
            "source_rows": len(rows),
            "ground_truth_note": (
                "All 22 baseline INVALID ledger findings were manually reviewed as false alerts "
                "(verified_defect=no); 21 rows are command strings and 1 row (M04-021) is a captured "
                "help-output prose line not extracted by the v0.3.0 scanner."
            ),
            "items": len(rows),
            "command_items": command_items,
            "non_command_items": non_command_items,
            "structured_output_compliance": frac(compliant, len(rows)),
            "predicted_counts": predicted_counts,
            "false_alarm_rate_all_ledger_rows": frac(invalid_all, len(rows)),
            "false_alarm_rate_command_items": frac(invalid_cmd, command_items),
            "valid_rate_command_items": frac(valid_cmd, command_items),
            "abstention_rate_command_items": frac(abstain_cmd, command_items),
            "matches_recorded_v0_3_0_ledger_transitions": matches_recorded,
            "recorded_v0_3_0_transitions": transitions or None,
            "items_detail": parsed_rows,
            "local_only": True,
        }
    return {"recorded_aggregates": recorded, "local_ledger_replay": replay}


# ---------------------------------------------------------------------------
# Results assembly and Markdown report
# ---------------------------------------------------------------------------


def evaluate_all(root: Path, participant: Any, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    generated_at = utc_now()
    identity = participant_identity(participant)
    manifest = manifest or build_manifest(root, generated_at)

    # Load all item groups
    curated = build_curated_items(root)
    development, dev_info = build_development_items(root)
    curated_command_set = {
        normalize_command(item.get("command"))
        for item in curated
        if isinstance(item.get("command"), str) and item.get("command").strip()
    }
    challenge = load_public_challenge(root, exclude_commands=curated_command_set)
    historical = load_historical_regressions(root)
    holdout_info = load_holdout(root)

    # Evaluate item groups
    curated_metrics, _ = evaluate_item_group("curated_benchmark", curated, participant)
    development_metrics, _ = evaluate_item_group("development", development, participant)
    challenge_metrics = None
    challenge_result: dict[str, Any]
    if challenge["items"]:
        challenge_metrics, challenge_records = evaluate_item_group("public_challenge", challenge["items"], participant)
        mcq = derive_public_challenge_mcq(challenge.get("questions", []), challenge_records)
        challenge_result = {
            "status": "evaluated",
            "source": {
                "source_path": challenge["source_path"],
                "questions_present": challenge["questions_present"],
                "questions_scored": challenge.get("questions_scored", 0),
                "items_adapted": len(challenge["items"]),
                "overlap_excluded_items": challenge.get("overlap_excluded", []),
                "skipped_questions": len(challenge["skipped"]),
                "skipped_detail": challenge["skipped"],
            },
            "evaluation_mode": (
                "Multiple-choice questions decomposed into option-level command classification items "
                "(verification.commands ground truth). Question-level MCQ accuracy is derived from option "
                "classifications: spot_broken/hallucinated_flag pick the unique INVALID option, fix_invalid "
                "picks the unique VALID option. Full-command correction ground truth is the answer option on "
                "the fix_invalid base command."
            ),
            "mcq_evaluation": mcq,
            "metrics": challenge_metrics,
        }
    else:
        challenge_result = {
            "status": challenge["status"],
            "source": {
                "source_path": challenge["source_path"],
                "source_present": challenge["source_present"],
                "questions_present": challenge["questions_present"],
                "questions_scored": 0,
                "items_adapted": 0,
                "overlap_excluded_items": challenge.get("overlap_excluded", []),
                "skipped_questions": len(challenge["skipped"]),
            },
            "reason": challenge.get("reason"),
            "mcq_evaluation": {"available": False, "reason": challenge.get("reason")},
            "metrics": None,
        }

    historical_metrics = None
    hist_recorded = historical_recorded_context(root)
    if historical["items"]:
        historical_metrics, _ = evaluate_item_group("historical_regressions", historical["items"], participant)
        historical_result: dict[str, Any] = {
            "status": "evaluated",
            "source": {
                "source_path": historical["source_path"],
                "source_rows": historical["source_rows"],
                "evaluated_items": len(historical["items"]),
                "excluded_items": len(historical["excluded"]),
                "excluded_counts": historical["excluded_counts"],
            },
            "recorded_context": hist_recorded,
            "metrics": historical_metrics,
        }
    else:
        historical_result = {
            "status": "NOT_AVAILABLE",
            "source": {
                "source_path": historical["source_path"],
                "source_present": historical["source_present"],
                "source_rows": historical["source_rows"],
                "evaluated_items": 0,
                "excluded_items": len(historical["excluded"]),
                "excluded_counts": historical["excluded_counts"],
            },
            "reason": historical.get("reason"),
            "recorded_context": hist_recorded,
            "metrics": None,
        }

    holdout_result = evaluate_holdout(root, participant)
    holdout_result["status"] = "available" if holdout_info["recorded"]["available"] else "NOT_AVAILABLE"
    holdout_result["note"] = (
        "Independent holdout is reported only as recorded aggregates from public research/reliability "
        "files plus an optional local ledger replay when the gitignored ledger exists. No per-item "
        "rescan of the 36 repositories was performed by this harness."
    )

    # Historical cases supplement (public scripts/autopsy/cases.json, when present)
    autopsy_known_commands = {
        normalize_command(item.get("command"))
        for items in (curated, development, historical["items"])
        for item in items
        if isinstance(item.get("command"), str) and item.get("command").strip()
    }
    if holdout_info["local_ledger"].get("items"):
        autopsy_known_commands |= {
            normalize_command(row.get("original_command", ""))
            for row in holdout_info["local_ledger"]["items"]
            if row.get("original_command")
        }
    autopsy = load_autopsy_cases(root, exclude_commands=autopsy_known_commands)
    autopsy_metrics = None
    if autopsy["items"]:
        autopsy_metrics, _ = evaluate_item_group("historical_cases", autopsy["items"], participant)
    historical_result["autopsy_supplement"] = {
        "status": "evaluated" if autopsy["items"] else autopsy["status"],
        "source": {
            "source_path": autopsy["source_path"],
            "source_present": autopsy["source_present"],
            "cases_present": autopsy["cases_present"],
            "items_evaluated": len(autopsy["items"]),
            "excluded_cases": len(autopsy["excluded"]),
            "excluded": autopsy["excluded"],
        },
        "reason": autopsy.get("reason"),
        "note": (
            "Public historical_cases supplement; scored separately and never merged into "
            "historical_regressions headline metrics. Cases already tracked by independent_holdout "
            "or the historical 30-repository study are excluded to avoid double counting."
        ),
        "metrics": autopsy_metrics,
    }

    model_evaluated = [identity] if identity["kind"] == "model" else []
    models_reason = (
        None if model_evaluated
        else "No authorized model API accounts/budget were available in this mission; harness supports pluggable participants."
    )

    # Disjointness
    item_groups = {
        "curated_benchmark": curated,
        "public_challenge": challenge["items"],
        "historical_regressions": historical["items"],
        "historical_cases": autopsy["items"],
        "development": development,
    }
    holdout_cmds = None
    if holdout_info["local_ledger"].get("items"):
        holdout_cmds = [r.get("original_command", "") for r in holdout_info["local_ledger"]["items"]]
    disjoint = compute_disjointness(item_groups, holdout_cmds)
    if holdout_info["local_ledger"].get("items"):
        disjoint["counts"]["holdout_ledger"] = {
            "items": len(holdout_info["local_ledger"]["items"]),
            "unique_commands": len({normalize_command(r.get("original_command", "")) for r in holdout_info["local_ledger"]["items"]}),
        }

    # Combined evaluation (excludes development and aggregate-only holdout)
    combined_metrics = [m for m in (curated_metrics, challenge_metrics, historical_metrics) if m]
    combined = {
        "excludes": ["development", "independent_holdout (aggregate holdout reported separately)"],
        "groups_included": [
            name for name, m in (
                ("curated_benchmark", curated_metrics),
                ("public_challenge", challenge_metrics),
                ("historical_regressions", historical_metrics),
            ) if m
        ],
        **combine_metrics(combined_metrics),
    }

    manifest_snapshot = manifest
    validation = {
        "ok": True,
        "issues": [],
    }
    manifest_file = root / MANIFEST_PATH
    if manifest_file.is_file():
        validation = validate_manifest(root, manifest_file)

    groups_out: dict[str, Any] = {
        "curated_benchmark": {
            "status": "evaluated" if curated else "NOT_AVAILABLE",
            "source": {
                "files": [rel for _, rel in CURATED_FILES],
                "derived_file": CURATED_DERIVED.as_posix(),
                "items": len(curated),
                "subsets": {subset: sum(1 for i in curated if i["subset"] == subset) for subset, _ in CURATED_FILES},
            },
            "metrics": curated_metrics if curated else None,
        },
        "public_challenge": challenge_result,
        "historical_regressions": historical_result,
        "development": {
            "status": "evaluated" if development else "NOT_AVAILABLE",
            "synthetic": True,
            "note": "Development items are for prompt/interface iteration; excluded from headline evaluation.",
            "source": {
                "source_file": SYNTHETIC_SOURCE.as_posix(),
                "derived_file": DEVELOPMENT_DERIVED.as_posix(),
                "items": len(development),
                **dev_info,
            },
            "metrics": development_metrics if development else None,
        },
        "independent_holdout": holdout_result,
    }

    results: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "harness_version": HARNESS_VERSION,
        "generated_at": generated_at,
        "research_question": RESEARCH_QUESTION,
        "participants": [identity],
        "participant": identity,
        "models_evaluated": model_evaluated,
        "models_evaluated_reason": models_reason,
        "leaderboard_published": False,
        "leaderboard_note": (
            "No model leaderboard is published. Only CmdProof (rule_based) and any explicitly "
            "configured plugin participant present in this run are evaluated."
        ),
        "dataset_manifest": manifest_snapshot,
        "manifest_validation": validation,
        "groups": groups_out,
        "summary": {
            "combined_evaluation": combined,
            "holdout_recorded_available": holdout_result["recorded_aggregates"].get("available", False),
            "holdout_local_ledger_replay_available": holdout_result["local_ledger_replay"].get("available", False),
        },
        "disjointness": disjoint,
        "limitations": [
            "No model API accounts or budget were authorized for this mission, so no AI models were evaluated and no leaderboard is published.",
            "curated_benchmark is maintainer-authored; 100% agreement measures spec/validator consistency on curated cases, not accuracy on natural agent traffic.",
            "development items are synthetic mutations derived from curated valid commands and are excluded from headline evaluation.",
            "public_challenge is included only when scripts/challenge/questions.json exists; otherwise it is reported NOT_AVAILABLE.",
            "historical_regressions reads a gitignored local evidence ledger when present; otherwise it is reported NOT_AVAILABLE (recorded aggregate context from research/reliability remains available).",
            "independent_holdout uses recorded aggregates from public research/reliability files; the full 36-repository rescan is not reproduced by this harness.",
            "CmdProof emits ordinal confidence labels (high/medium/low), not numeric probabilities, so calibration metrics are reported as not available for CmdProof.",
        ],
    }
    return results


def fmt_frac(f: Mapping[str, Any] | None, empty: str = "N/A (0/0)") -> str:
    if not f or not f.get("denominator"):
        return empty
    num = int(f.get("numerator") or 0)
    den = int(f.get("denominator") or 0)
    pct = num / den * 100.0
    return f"{num}/{den} ({pct:.1f}%)"


def fmt_pct(f: Mapping[str, Any] | None, empty: str = "N/A") -> str:
    if not f or not f.get("denominator"):
        return empty
    return f"{int(f.get('numerator') or 0)}/{int(f.get('denominator') or 0)} ({int(f.get('numerator') or 0) / int(f.get('denominator') or 0) * 100.0:.1f}%)"


def render_report(results: Mapping[str, Any], manifest: Mapping[str, Any]) -> str:
    p = results["participant"]
    g = results["groups"]
    lines: list[str] = []
    lines.append("# Terminal Intelligence Index")
    lines.append("")
    lines.append(
        "> Independent evaluation harness and baseline for how accurately AI systems understand "
        "real CLI syntax and version-dependent command behavior."
    )
    lines.append("")
    lines.append(
        f"Generated: {results['generated_at']} · Harness v{results['harness_version']} · "
        f"Participant: `{p['name']}` {p['version']} ({p['kind']})"
    )
    lines.append("")
    lines.append("## Research question")
    lines.append("")
    lines.append(
        "How accurately do AI models understand real CLI syntax and version-dependent command behavior?"
    )
    lines.append("")
    lines.append("## What this is — and what it is not")
    lines.append("")
    lines.append(
        "This is a reproducible evaluation harness and an honest baseline run. It evaluates "
        "**CmdProof as an independent participant** (rule-based) on clearly separated dataset groups. "
        "It is **not** an AI model leaderboard: no AI model was run because no authorized model API "
        "accounts or budget were available in this mission. No model outputs, scores or rankings "
        "were fabricated."
    )
    lines.append("")
    lines.append(
        "Full protocol, metric definitions and threats to validity: "
        "[methodology.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/intelligence/methodology.md)."
    )
    lines.append("")
    lines.append("## Methodology summary")
    lines.append("")
    lines.append(
        "- **Groups are separated and disjoint by item id and command string where per-item data exists.** "
        "Development is derived from synthetic mutations and is excluded from headline evaluation."
    )
    lines.append(
        "- **Ground truth is authoritative and traceable:** curated case expectations, challenge answers "
        "when present, manual review outcomes for historical regressions, and recorded manual-review "
        "aggregates for the independent holdout."
    )
    lines.append(
        "- **Same protocol for every participant:** identical prompts and a required JSON schema with "
        "`classification`, `corrected_command`, `confidence` and `explanation`. Malformed responses are "
        "counted as non-compliant and incorrect; they are never silently repaired."
    )
    lines.append(
        "- **No hidden retries, no execution of validated commands, no tuning on holdout.**"
    )
    lines.append(
        "- **Every metric is printed with explicit numerators and denominators.**"
    )
    lines.append("")
    lines.append("## Dataset groups")
    lines.append("")
    lines.append("| Group | Role | Items / scope | Provenance | Status |")
    lines.append("|---|---|---:|---|---|")
    mg = manifest["groups"]
    curated_g = mg["curated_benchmark"]
    lines.append(
        f"| `curated_benchmark` | Evaluation | {curated_g['count']} cases | "
        f"`benchmarks/datasets/*.jsonl` (curated corpus) | {curated_g['status']} |"
    )
    pc = mg["public_challenge"]
    pc_scope = (
        f"{pc.get('questions_scored', 0)}/{pc.get('questions_present', 0)} questions scored, "
        f"{pc['count']} option items"
    )
    if pc.get("overlap_excluded"):
        pc_scope += f" ({pc['overlap_excluded']} overlap items excluded)"
    lines.append(
        f"| `public_challenge` | Evaluation | {pc_scope} | `scripts/challenge/questions.json` | {pc['status']} |"
    )
    hg = mg["historical_regressions"]
    hist_scope = f"{hg['count']} evaluated / {hg.get('source_rows', 0)} source rows"
    lines.append(
        f"| `historical_regressions` | Evaluation (conditional local) | {hist_scope} | "
        f"`.handoff/growth/mission-04/FALSE_ALERT_REGRESSION.csv` (gitignored) | {hg['status']} |"
    )
    dg = mg["development"]
    lines.append(
        f"| `development` | Development only | {dg['count']} synthetic mutations | "
        f"`research/results/synthetic_mutations.jsonl` (every {DEV_SELECTION_STEP}th row) | {dg['status']} |"
    )
    oh = mg["independent_holdout"]
    lines.append(
        f"| `independent_holdout` | Holdout | {oh['count']} repositories, 6,786 files (recorded aggregates) | "
        f"`research/reliability/v0.2.0.json`, `v0.3.0.json` | {oh['status']} |"
    )
    lines.append("")
    lines.append(
        "Disjointness check (ids and normalized command strings): "
        + (
            "**no overlap found** across all checked per-item groups."
            if not results["disjointness"]["any_overlap"]
            else "**OVERLAP FOUND** — inspect results.json."
        )
    )
    lines.append("")
    if pc.get("overlap_excluded_items"):
        overlap_cmds = ", ".join(sorted({f"`{e.get('command', '')}`" for e in pc["overlap_excluded_items"]}))
        skipped_detail = (g["public_challenge"].get("source") or {}).get("skipped_detail") or []
        answer_excluded = sum(
            1 for s in skipped_detail if "answer option command overlaps" in str(s.get("reason") or "")
        )
        excluded_questions = sum(
            1 for s in skipped_detail if "overlaps curated_benchmark" in str(s.get("reason") or "")
        )
        fix_overlap = sum(
            1 for e in pc["overlap_excluded_items"] if e.get("question_type") == "fix_invalid"
        )
        lines.append(
            f"Leakage control applied to `public_challenge`: {pc['overlap_excluded']} option items whose "
            f"commands also appear in `curated_benchmark` were excluded from challenge scoring "
            f"({overlap_cmds}). {excluded_questions} question(s) were affected at question-level, including "
            f"{answer_excluded} whose answer option was excluded; those questions are omitted from "
            "question-level scoring while their non-overlapping options remain in option-level scoring. "
            f"{fix_overlap} of the excluded items belong to `fix_invalid` questions, reducing the "
            "full-command correction denominator accordingly."
        )
        lines.append("")
    lines.append("## CmdProof as an independent participant")
    lines.append("")
    lines.append(
        f"Participant identity: `{p['name']}` version `{p['version']}`, kind `{p['kind']}`. "
        "Default strict mode, static validation, no repository extension context. "
        "Evaluation is in-process against the repository's pinned specifications."
    )
    lines.append("")
    lines.append("### Classification and abstention")
    lines.append("")
    lines.append(
        "| Group | Items | Correct classification | False alarm rate (VALID→INVALID) | "
        "INVALID calls on non-INVALID | Expected-abstention recall | Structured-output compliance |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    item_group_names = ["curated_benchmark", "public_challenge", "historical_regressions", "development"]
    label_map = {
        "curated_benchmark": "curated_benchmark",
        "public_challenge": "public_challenge",
        "historical_regressions": "historical_regressions",
        "development": "development (not headline)",
    }
    for name in item_group_names:
        entry = g[name]
        m = entry.get("metrics")
        if not m:
            reason = entry.get("reason") or entry.get("status") or "NOT_AVAILABLE"
            lines.append(f"| `{label_map[name]}` | 0 | N/A | N/A | N/A | N/A | N/A ({reason}) |")
            continue
        fa = m["false_alarm_rate"]
        fa_text = fmt_frac(fa) if fa.get("denominator") else "N/A (no VALID items)"
        abstain = m["abstention"]["expected_abstention_recall"]
        abstain_text = fmt_frac(abstain) if abstain.get("denominator") else "N/A (no abstention items)"
        lines.append(
            f"| `{label_map[name]}` | {m['items']} | {fmt_frac(m['classification_accuracy'])} | "
            f"{fa_text} | {fmt_frac(m['invalid_flag_on_non_invalid_rate'])} | {abstain_text} | "
            f"{fmt_frac(m['structured_output_compliance'])} |"
        )
    lines.append("")
    lines.append(
        "False alarm rate is the share of ground-truth VALID items classified INVALID. "
        "INVALID calls on non-INVALID is the share of all non-INVALID ground-truth items (VALID + abstention) "
        "classified INVALID. Full breakdowns by subset (including false-clear rate) are in `results.json`."
    )
    lines.append("")
    lines.append("### Public challenge (question-level accuracy)")
    lines.append("")
    pc_entry = g["public_challenge"]
    mcq = pc_entry.get("mcq_evaluation") or {}
    if pc_entry.get("metrics") and mcq.get("available"):
        lines.append(
            "Each multiple-choice question was decomposed into one command item per option "
            "(ground truth from `verification.commands`). Question-level accuracy is derived from "
            "option classifications: `spot_broken` and `hallucinated_flag` require the unique INVALID "
            "option to equal the answer; `fix_invalid` requires the unique VALID option to equal the answer."
        )
        lines.append("")
        lines.append("| Question type | Questions | Correct | Accuracy |")
        lines.append("|---|---:|---:|---:|")
        for qtype, bucket in mcq.get("by_type", {}).items():
            lines.append(
                f"| `{qtype}` | {bucket['questions']} | {bucket['correct']} | {fmt_frac(bucket['accuracy'])} |"
            )
        lines.append(
            f"| **All** | **{mcq['questions']}** | **{mcq['correct']}** | **{fmt_frac(mcq['accuracy'])}** |"
        )
        lines.append("")
    else:
        reason = pc_entry.get("reason") or pc_entry.get("status") or "NOT_AVAILABLE"
        lines.append(f"Public challenge not evaluated in this run: {reason}.")
        lines.append("")
    lines.append("### Curated benchmark by subset")
    lines.append("")
    cm = g["curated_benchmark"].get("metrics")
    if cm:
        lines.append("| Subset | Items | Correct | Accuracy | Predicted counts |")
        lines.append("|---|---:|---:|---:|---|")
        for subset in ("valid", "invalid", "unverified", "unsupported_syntax", "version_mismatch"):
            s = cm["by_subset"].get(subset)
            if not s:
                continue
            pred = ", ".join(f"{k}={v}" for k, v in s["predicted_counts"].items() if v)
            lines.append(
                f"| `{subset}` | {s['items']} | {s['correct']} | {fmt_frac(s['accuracy'])} | {pred} |"
            )
        lines.append("")
    lines.append("### Version awareness")
    lines.append("")
    vm = g["curated_benchmark"].get("metrics", {}).get("version_awareness") if g["curated_benchmark"].get("metrics") else None
    if vm and vm.get("available"):
        lines.append(
            f"- Curated version-mismatch subset: **{vm['correct']}/{vm['items']} correct**."
        )
        ir = vm["in_range_expected_valid"]
        oor = vm["out_of_range_expected_abstain"]
        lines.append(
            f"- In-range target versions expected VALID: **{ir['correct']}/{ir['items']}**; "
            f"out-of-range target versions expected abstention (VERSION_MISMATCH): **{oor['correct']}/{oor['items']}**."
        )
    else:
        lines.append("- Version-awareness items were not evaluated in this run.")
    lines.append("")
    lines.append("### Correction accuracy")
    lines.append("")
    lines.append("| Group | Full-command correction (verified corrected command) | Suggestion-token correction |")
    lines.append("|---|---:|---:|")
    for name in ("curated_benchmark", "public_challenge", "historical_regressions", "development"):
        m = g[name].get("metrics")
        if not m:
            lines.append(f"| `{label_map[name]}` | N/A ({g[name].get('status')}) | N/A |")
            continue
        corr = m["correction"]
        full = corr["full_command"]
        sug = corr["suggestion_token"]
        full_text = fmt_frac(full) if full.get("available") else "N/A (no ground truth)"
        sug_text = fmt_frac(sug) if sug.get("available") else "N/A (no ground truth)"
        lines.append(f"| `{label_map[name]}` | {full_text} | {sug_text} |")
    lines.append("")
    lines.append(
        "Full-command correction compares the participant's `corrected_command` with a verified corrected "
        "command (the answer option on `fix_invalid` challenge items and the base valid command on development "
        "items). Curated cases carry only an expected suggestion token; token correction requires the corrected "
        "command to differ from the original and contain the expected token. A missing or unchanged correction "
        "counts as incorrect."
    )
    lines.append("")
    lines.append("### Confidence calibration")
    lines.append("")
    cal = (cm or {}).get("calibration", {}) if cm else {}
    if cal.get("available"):
        lines.append(
            f"- Brier score: **{cal['brier_score']}** over {cal['items_with_confidence']} items with numeric confidence; "
            f"ECE (10 bins): **{cal['expected_calibration_error']}**; coverage {fmt_frac(cal['coverage'])}."
        )
    else:
        lines.append(
            f"- **Not available for CmdProof:** {cal.get('reason', 'participant does not emit numeric confidence')}. "
            "CmdProof returns ordinal confidence labels (`high`/`medium`/`low`), not calibrated probabilities. "
            "The harness computes Brier score, 10-bin ECE and reliability bins for any participant that emits numeric confidence."
        )
    lines.append("")
    lines.append("### Structured output compliance")
    lines.append("")
    for name in item_group_names:
        m = g[name].get("metrics")
        if not m:
            continue
        comp = m["structured_output_compliance"]
        lines.append(
            f"- `{label_map[name]}`: **{fmt_frac(comp)}** responses parseable against the required schema."
        )
    hold_local = (g.get("independent_holdout") or {}).get("local_ledger_replay") or {}
    if hold_local.get("available"):
        comp = hold_local.get("structured_output_compliance")
        if comp:
            lines.append(
                f"- `independent_holdout` local ledger replay: **{fmt_frac(comp)}** responses parseable."
            )
    lines.append("")
    lines.append("## Independent holdout (recorded aggregates)")
    lines.append("")
    hold = g["independent_holdout"]
    if hold.get("status") != "available":
        lines.append("Independent holdout records were not available in this run.")
        lines.append("")
    else:
        rec = hold["recorded_aggregates"]
        versions = rec.get("versions", {})
        v2 = versions.get("v0.2.0") or {}
        v3 = versions.get("v0.3.0") or {}
        lines.append(
            "The pre-registered holdout covers 36 pinned repositories and 6,786 files. "
            "This harness does not rescan the repositories; it reports the recorded, manually reviewed aggregates."
        )
        lines.append("")
        lines.append("| Metric | v0.2.0 baseline | v0.3.0 rescan |")
        lines.append("|---|---:|---:|")
        if v2 and v3:
            lines.append(
                f"| Occurrences | {v2.get('occurrences')} | {v3.get('occurrences')} |"
            )
            lines.append(
                f"| INVALID findings | {v2.get('raw_counts', {}).get('INVALID')} | {v3.get('raw_counts', {}).get('INVALID')} |"
            )
            lines.append(
                f"| Reviewed INVALID / confirmed defects | {v2['invalid_review']['reviewed']} / {v2['invalid_review']['confirmed_defects']} | "
                f"{v3['invalid_review']['reviewed']} / {v3['invalid_review']['confirmed_defects']} |"
            )
            lines.append(
                f"| Flagged-INVALID false-alarm rate (false alerts / reviewed INVALID) | "
                f"{fmt_frac(v2['invalid_review']['flagged_invalid_false_alarm_rate'])} | "
                f"{fmt_frac(v3['invalid_review']['flagged_invalid_false_alarm_rate'])} |"
            )
            lines.append(
                f"| UNVERIFIED abstention rate (UNVERIFIED / occurrences) | "
                f"{fmt_frac(v2['abstention_unverified_rate'])} | {fmt_frac(v3['abstention_unverified_rate'])} |"
            )
            lines.append(
                f"| Unsupported-syntax skipped rate (SKIPPED / occurrences) | "
                f"{fmt_frac(v2['unsupported_skipped_rate'])} | {fmt_frac(v3['unsupported_skipped_rate'])} |"
            )
            replay_rec = v3.get("baseline_ledger_replay") or {}
            if replay_rec:
                transitions = replay_rec.get("transitions") or {}
                lines.append(
                    f"| Baseline 22-INVALID ledger replay transitions | — | "
                    f"VALID {transitions.get('INVALID_to_VALID', 0)}, UNVERIFIED {transitions.get('INVALID_to_UNVERIFIED', 0)}, "
                    f"INVALID {transitions.get('INVALID_to_INVALID', 0)} (not extracted in rescan: {replay_rec.get('not_extracted_in_rescan', 0)}) |"
                )
        lines.append("")
        local = hold.get("local_ledger_replay") or {}
        if local.get("available"):
            lines.append(
                f"Local ledger replay (gitignored `.handoff` evidence, current participant): "
                f"**{local['items']} rows**, {local['command_items']} command rows + {local['non_command_items']} prose row. "
                f"Predicted counts: "
                + ", ".join(f"{k}={v}" for k, v in local["predicted_counts"].items() if v)
                + f". False-alarm rate on command rows: {fmt_frac(local['false_alarm_rate_command_items'])}; "
                f"on all ledger rows: {fmt_frac(local['false_alarm_rate_all_ledger_rows'])}; "
                f"VALID on command rows: {fmt_frac(local['valid_rate_command_items'])}; "
                f"recorded v0.3.0 ledger-transition match: "
                f"{'yes' if local['matches_recorded_v0_3_0_ledger_transitions'] else 'no'}."
            )
            lines.append("")
    lines.append("## Historical regression evidence")
    lines.append("")
    hist = g["historical_regressions"]
    rec_ctx = hist.get("recorded_context") or {}
    if hist.get("metrics"):
        hm = hist["metrics"]
        lines.append(
            f"Standalone replay of the retained local regression ledger: **{hm['items']} evaluated items** "
            f"(excluded: {hist['source'].get('excluded_items', 0)}; details in `results.json`)."
        )
        lines.append("")
        lines.append("| Subset | Items | Correct | Accuracy |")
        lines.append("|---|---:|---:|---:|")
        for subset, s in hm["by_subset"].items():
            lines.append(f"| `{subset}` | {s['items']} | {s['correct']} | {fmt_frac(s['accuracy'])} |")
        lines.append("")
        lines.append(
            f"Overall: correct **{fmt_frac(hm['classification_accuracy'])}**; false-alarm rate on verified-VALID items "
            f"**{fmt_frac(hm['false_alarm_rate'])}**; INVALID calls on non-INVALID items **{fmt_frac(hm['invalid_flag_on_non_invalid_rate'])}**; "
            f"expected-abstention recall **{fmt_frac(hm['abstention']['expected_abstention_recall'])}**."
        )
        lines.append("")
        lines.append(
            "The ledger source is gitignored local evidence; a clean public clone without it reports this group as "
            "NOT_AVAILABLE and relies on the recorded aggregate below."
        )
        lines.append("")
    else:
        lines.append(
            f"Standalone replay: **NOT_AVAILABLE** ({hist.get('reason') or 'source absent'})."
        )
        lines.append("")
    if rec_ctx.get("available"):
        default_rate = rec_ctx.get("false_alerts_resolved_default_strict_rate") or {}
        plugin_rate = rec_ctx.get("false_alerts_resolved_with_plugin_context_rate") or {}
        lines.append(
            f"Recorded aggregate (`research/reliability/v0.3.0.json`): {rec_ctx.get('false_alerts_resolved_default_strict')}/"
            f"{rec_ctx.get('false_alerts_known')} historical false alerts resolved in default strict mode "
            f"({default_rate.get('value', 0) * 100:.1f}%); "
            f"{rec_ctx.get('false_alerts_resolved_with_plugin_context')}/{rec_ctx.get('false_alerts_known')} with repository plugin context "
            f"({plugin_rate.get('value', 0) * 100:.1f}%)."
        )
        lines.append("")
    supp = hist.get("autopsy_supplement") or {}
    if supp.get("status") == "evaluated" and supp.get("metrics"):
        sm = supp["metrics"]
        ssrc = supp.get("source") or {}
        lines.append(
            f"Public autopsy cases supplement (`scripts/autopsy/cases.json`): "
            f"{ssrc.get('cases_present', 0)} cases present, {ssrc.get('items_evaluated', 0)} non-duplicate "
            f"real-mistake case(s) evaluated, {ssrc.get('excluded_cases', 0)} excluded because they are already "
            f"tracked by the holdout or historical 30-repository study. Classification accuracy on the supplement: "
            f"**{fmt_frac(sm['classification_accuracy'])}**; structured-output compliance "
            f"{fmt_frac(sm['structured_output_compliance'])}. Supplement metrics are reported separately and are "
            "not merged into the headline historical_regressions totals."
        )
        lines.append("")
    elif supp:
        lines.append(
            f"Public autopsy cases supplement: {supp.get('status')} "
            f"({supp.get('reason') or 'no non-duplicate cases'})."
        )
        lines.append("")
    lines.append("## What could not be evaluated")
    lines.append("")
    if results["models_evaluated"]:
        lines.append("- AI models evaluated: " + ", ".join(
            f"{m['name']} {m.get('version')}" for m in results["models_evaluated"]
        ))
    else:
        lines.append(
            "- **AI models: NONE evaluated (0).** No authorized model API accounts or budget were available "
            "in this mission. No model calls were made and no model outputs were generated."
        )
    lines.append(
        "- **Leaderboard: none published.** A leaderboard would require running one or more models under this "
        "exact protocol with recorded model identifiers, configuration and provider budget."
    )
    lines.append(
        "- **Calibration for CmdProof: not computable** because CmdProof emits ordinal labels, not numeric probabilities."
    )
    lines.append(
        "- **Full 36-repository holdout rescan: not run here**; recorded aggregates are reported instead."
    )
    lines.append("")
    lines.append("## Reproduction")
    lines.append("")
    lines.append("```bash")
    lines.append("python research/intelligence/scripts/run_intelligence.py \\")
    lines.append("  --participant cmdproof \\")
    lines.append("  --out research/intelligence/results.json \\")
    lines.append("  --report research/intelligence/report.md")
    lines.append("```")
    lines.append("")
    lines.append(
        "Validate the manifest and dataset file hashes without running a participant:"
    )
    lines.append("")
    lines.append("```bash")
    lines.append("python research/intelligence/scripts/run_intelligence.py --check")
    lines.append("```")
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    for item in results["limitations"]:
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Terminal Intelligence Index evaluation harness")
    parser.add_argument("--participant", default="cmdproof", help="'cmdproof' or 'module:callable' factory")
    parser.add_argument("--out", default=str(MANIFEST_PATH.parent / "results.json"), help="results JSON path")
    parser.add_argument("--report", default=str(MANIFEST_PATH.parent / "report.md"), help="Markdown report path")
    parser.add_argument("--manifest", default=str(MANIFEST_PATH), help="dataset manifest path (read for validation)")
    parser.add_argument("--check", action="store_true", help="validate manifest/datasets and exit")
    parser.add_argument("--write-manifest", action="store_true", help="rebuild derived datasets and write manifest")
    parser.add_argument("--rebuild-datasets", action="store_true", help="rebuild derived dataset JSONL files")
    parser.add_argument("--root", default=str(REPO_ROOT), help="repository root (default: detected)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    root = Path(args.root).resolve()
    generated_at = utc_now()

    if args.rebuild_datasets:
        info = rebuild_derived_datasets(root)
        print(json.dumps({"rebuilt": info}, indent=2))
        return 0

    if args.write_manifest:
        rebuild_derived_datasets(root)
        manifest = build_manifest(root, generated_at)
        manifest_path = root / MANIFEST_PATH
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        validation = validate_manifest(root, manifest_path)
        print(json.dumps({"written": str(manifest_path), "validation": validation}, indent=2, ensure_ascii=False))
        return 0 if validation["ok"] else 1

    if args.check:
        manifest_path = Path(args.manifest)
        if not manifest_path.is_absolute():
            manifest_path = root / manifest_path
        validation = validate_manifest(root, manifest_path)
        print("Manifest check:", "OK" if validation["ok"] else "FAILED")
        print(json.dumps(validation, indent=2, ensure_ascii=False))
        return 0 if validation["ok"] else 1

    # Normal evaluation run
    try:
        participant = load_participant(args.participant)
        identity = participant_identity(participant)
    except Exception as exc:
        print(f"ERROR: could not load participant {args.participant!r}: {exc}", file=sys.stderr)
        return 2

    manifest_override = None
    manifest_path = Path(args.manifest)
    if not manifest_path.is_absolute():
        manifest_path = root / manifest_path
    if manifest_path.is_file():
        manifest_override = load_json(manifest_path)
        # Keep manifest metadata current for the run snapshot without rewriting the checked-in file.
        manifest_override["generated_at"] = generated_at

    results = evaluate_all(root, participant, manifest=manifest_override)
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = root / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = root / report_path
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = render_report(results, results["dataset_manifest"])
    report_path.write_text(report + "\n", encoding="utf-8")

    # Concise stdout summary (full detail is written to --out)
    print(f"Terminal Intelligence Index harness v{HARNESS_VERSION}")
    print(f"Participant: {identity['name']} {identity['version']} ({identity['kind']})")
    print(f"Research question: {RESEARCH_QUESTION}")
    print("Models evaluated: NONE (no authorized model accounts/budget); leaderboard: none")
    print("Dataset groups:")
    for name in GROUP_ORDER:
        entry = results["groups"][name]
        if name == "independent_holdout":
            rec = entry["recorded_aggregates"]
            versions = rec.get("versions", {})
            v2 = versions.get("v0.2.0", {})
            v3 = versions.get("v0.3.0", {})
            print(f"  {name}: status={entry['status']} recorded_versions={sorted(versions)}")
            if v2:
                print(
                    f"    v0.2.0: INVALID {v2['raw_counts'].get('INVALID')} of {v2['occurrences']} occurrences; "
                    f"false alerts {v2['invalid_review']['false_alerts']}/{v2['invalid_review']['reviewed']} reviewed INVALID"
                )
            if v3:
                print(
                    f"    v0.3.0: INVALID {v3['raw_counts'].get('INVALID')} of {v3['occurrences']} occurrences; "
                    f"UNVERIFIED {v3['raw_counts'].get('UNVERIFIED')}"
                )
            if entry.get("local_ledger_replay", {}).get("available"):
                lr = entry["local_ledger_replay"]
                print(f"    local ledger replay: {lr['items']} rows; predicted {lr['predicted_counts']}")
            continue
        m = entry.get("metrics")
        if not m:
            print(f"  {name}: status={entry.get('status')} reason={entry.get('reason')}")
            continue
        print(
            f"  {name}: items={m['items']} correct={m['classification_accuracy']['numerator']}/{m['classification_accuracy']['denominator']} "
            f"false_alarms={m['false_alarm_rate']['numerator']}/{m['false_alarm_rate']['denominator']} "
            f"invalid_on_non_invalid={m['invalid_flag_on_non_invalid_rate']['numerator']}/{m['invalid_flag_on_non_invalid_rate']['denominator']} "
            f"abstention_recall={m['abstention']['expected_abstention_recall']['numerator']}/{m['abstention']['expected_abstention_recall']['denominator']} "
            f"compliance={m['structured_output_compliance']['numerator']}/{m['structured_output_compliance']['denominator']}"
        )
        v = m.get("version_awareness", {})
        if v.get("available"):
            print(f"    version_awareness: {v['correct']}/{v['items']}")
        corr = m["correction"]
        if corr["full_command"].get("available"):
            print(f"    correction_full: {corr['full_command']['numerator']}/{corr['full_command']['denominator']}")
        if corr["suggestion_token"].get("available"):
            print(f"    correction_suggestion_token: {corr['suggestion_token']['numerator']}/{corr['suggestion_token']['denominator']}")
        if not m["calibration"].get("available"):
            print(f"    calibration: NOT_AVAILABLE ({m['calibration'].get('reason')})")
        else:
            print(f"    calibration: brier={m['calibration']['brier_score']} ece={m['calibration']['expected_calibration_error']}")
    print(f"Disjointness overlaps: {'NONE' if not results['disjointness']['any_overlap'] else 'FOUND'}")
    print(f"Wrote results: {out_path}")
    print(f"Wrote report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
