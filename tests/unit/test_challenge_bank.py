"""Validation tests for the CmdProof challenge question bank.

Loads scripts/challenge/questions.json, checks schema invariants (24 questions,
4 unique options each, unique IDs, answer present, all three question types and
at least five tools), and runs the real CmdProof validator over every recorded
verification command to assert its expected status.
"""

from __future__ import annotations

import importlib.util
import json
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BANK_PATH = REPO_ROOT / "scripts" / "challenge" / "questions.json"
VERIFY_SCRIPT = REPO_ROOT / "scripts" / "challenge" / "verify_questions.py"


def _load_verify_module():
    spec = importlib.util.spec_from_file_location("challenge_verify_questions", VERIFY_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_bank() -> dict:
    assert BANK_PATH.is_file(), f"missing question bank: {BANK_PATH}"
    return json.loads(BANK_PATH.read_text(encoding="utf-8"))


def test_challenge_bank_schema_and_choices() -> None:
    bank = _load_bank()
    questions = bank["questions"]
    assert len(questions) >= 24
    assert bank.get("question_count") == len(questions)
    ids = [q["id"] for q in questions]
    assert len(ids) == len(set(ids)), "question IDs must be unique"
    types = Counter(q["type"] for q in questions)
    assert set(types) == {"spot_broken", "hallucinated_flag", "fix_invalid"}
    assert all(count >= 4 for count in types.values())
    tools = {q["tool"] for q in questions}
    assert len(tools) >= 5
    for q in questions:
        options = q["options"]
        assert len(options) == 4, q["id"]
        option_ids = [o["id"] for o in options]
        assert sorted(option_ids) == ["A", "B", "C", "D"], q["id"]
        texts = [o["text"] for o in options]
        assert len(set(texts)) == 4, f"{q['id']} must have unique option texts"
        assert q["answer"] in option_ids, q["id"]
        assert q["verification_status"] == "verified"
        evidence = q["evidence"]
        assert (REPO_ROOT / evidence["spec_path"]).is_file(), q["id"]
        assert evidence["reference"].startswith("https://")
        assert q["verification"]["commands"], q["id"]


def test_challenge_bank_verification_commands_match_cmdproof() -> None:
    bank = _load_bank()
    verify = _load_verify_module()
    errors, summary = verify.verify_bank(bank, REPO_ROOT, run_validation=True)
    assert errors == [], "challenge bank verification failed:\n" + "\n".join(errors)
    assert summary["question_count"] == len(bank["questions"])
    assert summary["command_count"] >= 4 * len(bank["questions"])
    assert summary["tool_version"], "CmdProof validator version should be reported"
    # Every verification command was actually checked and produced a real status.
    assert sum(summary["status_counts"].values()) == summary["command_count"]
