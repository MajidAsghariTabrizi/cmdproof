"""Tests for the Terminal Intelligence Index evaluation harness (Mission 07)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "research" / "intelligence" / "scripts" / "run_intelligence.py"
MANIFEST_PATH = REPO_ROOT / "research" / "intelligence" / "dataset_manifest.json"
INTEL_DIR = REPO_ROOT / "research" / "intelligence"


def _load_harness():
    spec = importlib.util.spec_from_file_location("intelligence_harness_under_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


h = _load_harness()


def _item(item_id: str, expected: str, command: str, **extra):
    base = {
        "id": item_id,
        "group": "test",
        "subset": extra.pop("subset", "test"),
        "task": "classify_and_correct",
        "command": command,
        "argv": None,
        "tool": "pytest",
        "target_version": None,
        "expected_status": expected,
        "acceptable_statuses": [expected],
        "expected_codes": [],
        "expected_suggestion": None,
        "expected_correction": None,
        "tags": [],
    }
    base.update(extra)
    return h.attach_prompt(base)


def test_manifest_structure_counts_and_validation():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["harness"]["path"] == "research/intelligence/scripts/run_intelligence.py"
    groups = manifest["groups"]
    for name in h.GROUP_ORDER:
        assert name in groups
        assert "files" in groups[name]
        assert groups[name]["status"]
    assert groups["curated_benchmark"]["count"] == 247
    assert groups["development"]["count"] == 26
    assert groups["curated_benchmark"]["subsets"] == {
        "valid": 143,
        "invalid": 55,
        "unverified": 9,
        "unsupported_syntax": 22,
        "version_mismatch": 18,
    }
    validation = h.validate_manifest(REPO_ROOT, MANIFEST_PATH)
    assert validation["ok"], validation["issues"]
    # Derived datasets line counts must match manifest counts
    for group_name, rel in (
        ("curated_benchmark", "datasets/curated_benchmark.jsonl"),
        ("development", "datasets/development.jsonl"),
    ):
        path = INTEL_DIR / rel
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(lines) == groups[group_name]["count"]


def test_groups_are_disjoint_and_challenge_overlap_is_excluded():
    curated = h.build_curated_items(REPO_ROOT)
    development, _ = h.build_development_items(REPO_ROOT)
    curated_cmds = {h.normalize_command(i["command"]) for i in curated if isinstance(i.get("command"), str) and i["command"].strip()}
    challenge = h.load_public_challenge(REPO_ROOT, exclude_commands=curated_cmds)
    assert challenge["questions_present"] >= 24

    groups = {
        "curated_benchmark": curated,
        "development": development,
        "public_challenge": challenge["items"],
    }
    historical = h.load_historical_regressions(REPO_ROOT)
    if historical["items"]:
        groups["historical_regressions"] = historical["items"]
    holdout_cmds = None
    holdout_path = REPO_ROOT / h.HOLDOUT_LEDGER
    if holdout_path.is_file():
        holdout_cmds = [
            row.get("original_command", "")
            for row in h.load_holdout(REPO_ROOT)["local_ledger"]["items"]
        ]
        assert not ({h.normalize_command(c) for c in holdout_cmds} & {h.normalize_command(i["command"]) for i in development})
    disjoint = h.compute_disjointness(groups, holdout_cmds)
    assert not disjoint["any_overlap"], [p for p in disjoint["pairs"] if p["status"] != "disjoint"]
    assert disjoint["counts"]["curated_benchmark"]["items"] == 247
    assert disjoint["counts"]["development"]["items"] == 26
    # Without exclusion the real challenge bank overlaps curated; the adapter removes those items.
    raw_challenge = h.load_public_challenge(REPO_ROOT)
    raw_cmds = {h.normalize_command(i["command"]) for i in raw_challenge["items"]}
    assert raw_cmds & curated_cmds, "expected known curated/challenge overlap to exercise the leakage control"
    assert not ({h.normalize_command(i["command"]) for i in challenge["items"]} & curated_cmds)
    assert len(challenge["overlap_excluded"]) == len(raw_challenge["items"]) - len(challenge["items"])


def test_cmdproof_participant_on_sample_items():
    participant = h.CmdProofParticipant()
    identity = h.participant_identity(participant)
    assert identity["name"] == "cmdproof"
    assert identity["kind"] == "rule_based"
    assert identity["version"]

    valid = participant.assess(h.public_item(_item("t:valid", "VALID", "pytest --verbose")))
    assert h.validate_response(valid)["compliant"] is True
    assert valid["classification"] == "VALID"
    assert valid["corrected_command"] is None
    assert valid["confidence"] is None

    invalid = participant.assess(h.public_item(_item("t:invalid", "INVALID", "pytest --verbsoe")))
    parsed = h.validate_response(invalid)
    assert parsed["compliant"] is True
    assert invalid["classification"] == "INVALID"
    assert invalid["corrected_command"] == "pytest --verbose"
    assert invalid["confidence"] is None
    assert invalid.get("confidence_label") in {"high", "medium", "low"}

    versioned = participant.assess(h.public_item(
        _item("t:version", "UNVERIFIED", "pytest --verbose", target_version="10.1.0")
    ))
    assert versioned["classification"] == "UNVERIFIED"

    unsupported = participant.assess(h.public_item(
        _item("t:unsupported", "UNSUPPORTED", "git status && git add .")
    ))
    assert unsupported["classification"] == "UNSUPPORTED"

    # Empty command string must still be validated (UNSUPPORTED), not short-circuited as missing.
    empty = participant.assess(h.public_item(_item("t:empty", "UNSUPPORTED", "")))
    assert empty["classification"] == "UNSUPPORTED"


def test_malformed_participant_responses_are_not_repaired():
    assert h.validate_response("not json")["compliant"] is False
    assert h.validate_response({"classification": "MAYBE", "corrected_command": None, "confidence": None, "explanation": None})["compliant"] is False
    assert h.validate_response({"classification": "VALID"})["compliant"] is False
    assert h.validate_response({"classification": "VALID", "corrected_command": None, "confidence": True, "explanation": None})["compliant"] is False
    assert h.validate_response({"classification": "VALID", "corrected_command": None, "confidence": 1.5, "explanation": None})["compliant"] is False
    valid_json = json.dumps({"classification": "VALID", "corrected_command": None, "confidence": 0.8, "explanation": "ok"})
    parsed = h.validate_response(valid_json)
    assert parsed["compliant"] is True and parsed["confidence"] == 0.8

    class BrokenParticipant:
        name = "broken"
        version = "0"
        kind = "model"

        def __init__(self):
            self.calls = 0

        def assess(self, item):
            self.calls += 1
            if self.calls == 1:
                return "not json at all"
            if self.calls == 2:
                return {"classification": "INVALID"}  # missing required keys
            raise RuntimeError("adapter crashed")

    items = [
        _item("t:1", "VALID", "pytest --verbose"),
        _item("t:2", "INVALID", "pytest --verbsoe"),
        _item("t:3", "VALID", "pytest -q"),
    ]
    metrics, records = h.evaluate_item_group("test", items, BrokenParticipant())
    assert all(not record["parsed"]["compliant"] for record in records)
    assert metrics["structured_output_compliance"] == {"numerator": 0, "denominator": 3, "value": 0.0}
    assert metrics["classification_accuracy"]["numerator"] == 0
    assert metrics["classification_accuracy"]["denominator"] == 3
    assert metrics["false_alarm_rate"]["numerator"] == 0
    assert metrics["false_alarm_rate"]["denominator"] == 2
    assert metrics["calibration"]["available"] is False
    assert metrics["calibration"]["reason"] == "participant does not emit numeric confidence"


def test_false_alarm_and_calibration_metrics_are_exact():
    class NumericParticipant:
        name = "numeric-dummy"
        version = "1.0"
        kind = "model"

        def __init__(self, responses):
            self.responses = list(responses)

        def assess(self, item):
            return self.responses.pop(0)

    items = [
        _item("t:a", "VALID", "pytest --verbose"),
        _item("t:b", "VALID", "pytest -q"),
    ]
    responses = [
        {"classification": "VALID", "corrected_command": None, "confidence": 0.9, "explanation": None},
        {"classification": "INVALID", "corrected_command": "pytest --verbose", "confidence": 0.2, "explanation": None},
    ]
    metrics, _ = h.evaluate_item_group("test", items, NumericParticipant(responses))
    assert metrics["classification_accuracy"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert metrics["false_alarm_rate"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert metrics["invalid_flag_on_non_invalid_rate"]["numerator"] == 1
    cal = metrics["calibration"]
    assert cal["available"] is True
    assert cal["items_with_confidence"] == 2
    assert cal["brier_score"] == pytest.approx(0.025)
    assert cal["expected_calibration_error"] == pytest.approx(0.15)
    bins = {round(b["bin_lower"], 1): b for b in cal["reliability_bins"]}
    assert bins[0.2]["count"] == 1 and bins[0.2]["accuracy"] == 0.0
    assert bins[0.9]["count"] == 1 and bins[0.9]["accuracy"] == 1.0


def test_correction_metrics_full_and_token_ground_truth():
    class CorrectionParticipant:
        name = "correction-dummy"
        version = "1.0"
        kind = "rule_based"

        def __init__(self, mapping):
            self.mapping = mapping

        def assess(self, item):
            return {
                "classification": "INVALID",
                "corrected_command": self.mapping.get(item["id"]),
                "confidence": None,
                "explanation": None,
            }

    items = [
        _item("t:full-ok", "INVALID", "pytest --verbsoe", expected_correction="pytest --verbose"),
        _item("t:full-bad", "INVALID", "git comit -m x", expected_correction="git commit -m x"),
        _item("t:tok-ok", "INVALID", "pytest --verbsoe", expected_suggestion="--verbose"),
        _item("t:tok-bad", "INVALID", "pytest --verbsoe", expected_suggestion="--verbose"),
    ]
    participant = CorrectionParticipant({
        "t:full-ok": "pytest  --verbose",
        "t:full-bad": "git comit -m x",  # unchanged correction does not count
        "t:tok-ok": "pytest --verbose",
        "t:tok-bad": "pytest --verbsoe",  # unchanged correction does not count
    })
    metrics, _ = h.evaluate_item_group("test", items, participant)
    corr = metrics["correction"]
    assert corr["full_command"]["available"] is True
    assert corr["full_command"]["numerator"] == 1
    assert corr["full_command"]["denominator"] == 2
    assert corr["suggestion_token"]["available"] is True
    assert corr["suggestion_token"]["numerator"] == 1
    assert corr["suggestion_token"]["denominator"] == 2


def test_public_challenge_adapter_schema_with_temp_bank(tmp_path):
    bank = {
        "schema_version": "test-v1",
        "questions": [
            {
                "id": "t1",
                "type": "spot_broken",
                "tool": "pytest",
                "tool_version": "9.0.2",
                "prompt": "Which pytest command is broken?",
                "options": [
                    {"id": "A", "text": "pytest -q"},
                    {"id": "B", "text": "pytest --verbsoe"},
                ],
                "answer": "B",
                "verification": {"commands": [
                    {"command": "pytest -q", "expected_status": "VALID", "role": "distractor"},
                    {"command": "pytest --verbsoe", "expected_status": "INVALID", "role": "correct"},
                ]},
            },
            {
                "id": "t2",
                "type": "fix_invalid",
                "tool": "pytest",
                "tool_version": "9.0.2",
                "prompt": "Which correction is valid?",
                "base_command": "pytest --maxfail",
                "options": [
                    {"id": "A", "text": "pytest --maxfail=1"},
                    {"id": "B", "text": "pytest --maxfail"},
                ],
                "answer": "A",
                "verification": {"commands": [
                    {"command": "pytest --maxfail", "expected_status": "INVALID", "role": "control"},
                    {"command": "pytest --maxfail=1", "expected_status": "VALID", "role": "correct"},
                    {"command": "pytest --maxfail", "expected_status": "INVALID", "role": "distractor"},
                ]},
            },
        ],
    }
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    loaded = h.load_public_challenge(REPO_ROOT, path_override=path)
    assert loaded["status"] == "available"
    assert loaded["questions_present"] == 2
    assert loaded["questions_scored"] == 2
    assert len(loaded["items"]) == 4
    assert loaded["skipped"] == []
    fix_control = [i for i in loaded["items"] if i["id"] == "challenge:t2:B"][0]
    assert fix_control["expected_correction"] == "pytest --maxfail=1"

    metrics, records = h.evaluate_item_group("public_challenge", loaded["items"], h.CmdProofParticipant())
    assert metrics["items"] == 4
    assert metrics["correction"]["full_command"]["denominator"] == 1
    mcq = h.derive_public_challenge_mcq(loaded["questions"], records)
    assert mcq["available"] is True
    assert mcq["questions"] == 2
    assert mcq["correct"] == 2

    # Exclusion removes the overlapping command and the question whose answer was excluded.
    excluded = h.load_public_challenge(
        REPO_ROOT, path_override=path,
        exclude_commands={h.normalize_command("pytest --verbsoe")},
    )
    assert len(excluded["items"]) == 3
    assert excluded["questions_scored"] == 1
    assert len(excluded["overlap_excluded"]) == 1
    assert any("answer option command overlaps" in s["reason"] for s in excluded["skipped"])
    # Excluding the fix_invalid base command too removes its correction ground truth.
    excluded_more = h.load_public_challenge(
        REPO_ROOT, path_override=path,
        exclude_commands={h.normalize_command("pytest --verbsoe"), h.normalize_command("pytest --maxfail")},
    )
    assert len(excluded_more["items"]) == 2
    assert excluded_more["questions_scored"] == 1
    assert len(excluded_more["overlap_excluded"]) == 2
    full_corr = [i for i in excluded_more["items"] if i.get("expected_correction")]
    assert full_corr == []


def test_plugin_participant_loader(tmp_path):
    module_path = tmp_path / "dummy_intel_participant.py"
    module_path.write_text(
        "class Dummy:\n"
        "    name = 'dummy'\n"
        "    version = '1.2.3'\n"
        "    kind = 'human'\n"
        "    def assess(self, item):\n"
        "        return {'classification': 'VALID', 'corrected_command': None, 'confidence': 0.5, 'explanation': None}\n"
        "def make():\n"
        "    return Dummy()\n",
        encoding="utf-8",
    )
    sys.path.insert(0, str(tmp_path))
    try:
        participant = h.load_participant("dummy_intel_participant:make")
        identity = h.participant_identity(participant)
        assert identity == {"name": "dummy", "version": "1.2.3", "kind": "human"}
        parsed = h.validate_response(participant.assess({}))
        assert parsed["compliant"] is True
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop("dummy_intel_participant", None)


def test_autopsy_cases_supplement_is_disjoint():
    autopsy_path = REPO_ROOT / "scripts" / "autopsy" / "cases.json"
    if not autopsy_path.is_file():
        pytest.skip("scripts/autopsy/cases.json not present")
    curated = h.build_curated_items(REPO_ROOT)
    development, _ = h.build_development_items(REPO_ROOT)
    historical = h.load_historical_regressions(REPO_ROOT)
    holdout = h.load_holdout(REPO_ROOT)
    known = {
        h.normalize_command(item.get("command"))
        for items in (curated, development, historical["items"])
        for item in items
        if isinstance(item.get("command"), str) and item.get("command").strip()
    }
    if holdout["local_ledger"].get("items"):
        known |= {
            h.normalize_command(row.get("original_command", ""))
            for row in holdout["local_ledger"]["items"]
            if row.get("original_command")
        }
    supplement = h.load_autopsy_cases(REPO_ROOT, exclude_commands=known)
    assert supplement["source_present"] is True
    assert supplement["cases_present"] >= 8
    assert len(supplement["items"]) + len(supplement["excluded"]) == supplement["cases_present"]
    for item in supplement["items"]:
        assert h.normalize_command(item["command"]) not in known
    assert all(item["expected_status"] in h.STATUSES for item in supplement["items"])
    if supplement["items"]:
        metrics, _ = h.evaluate_item_group("historical_cases", supplement["items"], h.CmdProofParticipant())
        assert metrics["items"] == len(supplement["items"])


def test_cli_out_report_and_check(tmp_path):
    out_path = tmp_path / "results.json"
    report_path = tmp_path / "report.md"
    proc = subprocess.run(
        [
            sys.executable, str(SCRIPT_PATH),
            "--participant", "cmdproof",
            "--out", str(out_path),
            "--report", str(report_path),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_path.is_file() and report_path.is_file()
    results = json.loads(out_path.read_text(encoding="utf-8"))
    assert results["research_question"].startswith("How accurately do AI models")
    assert results["harness_version"] == h.HARNESS_VERSION
    assert results["participant"]["name"] == "cmdproof"
    assert results["participant"]["version"]
    assert results["models_evaluated"] == []
    assert "No authorized model API accounts/budget" in results["models_evaluated_reason"]
    assert results["leaderboard_published"] is False
    assert set(results["groups"]) == set(h.GROUP_ORDER)
    assert results["dataset_manifest"]["groups"]["curated_benchmark"]["count"] == 247
    curated_metrics = results["groups"]["curated_benchmark"]["metrics"]
    assert curated_metrics["classification_accuracy"]["denominator"] == 247
    assert curated_metrics["false_alarm_rate"]["denominator"] == 152
    assert curated_metrics["version_awareness"]["items"] == 18
    assert curated_metrics["calibration"]["available"] is False
    assert results["groups"]["development"]["metrics"]["items"] == 26
    assert results["groups"]["independent_holdout"]["recorded_aggregates"]["versions"]["v0.2.0"]["occurrences"] == 28909
    assert results["groups"]["independent_holdout"]["recorded_aggregates"]["versions"]["v0.3.0"]["occurrences"] == 15114
    assert results["disjointness"]["any_overlap"] is False
    assert results["summary"]["combined_evaluation"]["groups_included"] >= 2
    # Counts must be internally consistent: numerator <= denominator and rates match
    for name in ("curated_benchmark", "development"):
        acc = results["groups"][name]["metrics"]["classification_accuracy"]
        assert acc["numerator"] <= acc["denominator"] == results["groups"][name]["metrics"]["items"]

    report = report_path.read_text(encoding="utf-8")
    assert report.startswith("# Terminal Intelligence Index\n")
    assert "## Research question" in report
    assert "## Dataset groups" in report
    assert "## What could not be evaluated" in report
    assert "## Reproduction" in report
    assert "AI models: NONE evaluated (0)" in report
    assert "https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/intelligence/methodology.md" in report
    assert "No model" in report or "no AI model" in report.lower()

    check = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert check.returncode == 0, check.stdout + check.stderr
    assert "Manifest check: OK" in check.stdout
