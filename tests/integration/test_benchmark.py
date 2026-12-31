"""Benchmark regression test: every dataset case must match its expectation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATASETS = REPO / "benchmarks" / "datasets"


def _load():
    cases = []
    for name in ("valid.jsonl", "invalid.jsonl", "unverified.jsonl", "version_mismatch.jsonl", "unsupported_syntax.jsonl"):
        for line in (DATASETS / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                cases.append((name, json.loads(line)))
    return cases


def test_benchmark_dataset_is_large_and_well_formed() -> None:
    cases = _load()
    assert len(cases) >= 200
    ids = [c["id"] for _, c in cases]
    assert len(ids) == len(set(ids))
    for name, case in cases:
        assert case["expected_status"] in ("VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED")
        assert ("command" in case) ^ ("argv" in case), case["id"]
        assert isinstance(case["expected_codes"], list)


def test_every_benchmark_case_matches_expectation(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(tmp_path / "cache"))
    sys.path.insert(0, str(REPO / "src"))
    from cmdproof import validate_argv, validate_command
    from cmdproof.registry import SpecStore

    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    failures = []
    for name, case in _load():
        tv = case.get("target_version")
        if "argv" in case:
            result = validate_argv(case["argv"], target_version=tv, store=store)
        else:
            result = validate_command(case["command"], target_version=tv, store=store)
        codes = sorted(f.code.value for f in result.findings)
        if result.status.value != case["expected_status"] or codes != sorted(case["expected_codes"]):
            failures.append((case["id"], case["command"] if "command" in case else case["argv"], case["expected_status"], result.status.value, case["expected_codes"], codes))
    assert failures == [], f"{len(failures)} benchmark cases no longer match their expectations"


def test_benchmark_report_exists_and_matches_dataset_size() -> None:
    report_path = REPO / "benchmarks" / "reports" / "report.json"
    assert report_path.is_file(), "run scripts/run_benchmarks.py to generate the report"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    cases = _load()
    assert report["metrics"]["total_cases"] == len(cases)
    # the report must expose the limitations honestly, not only aggregates
    assert "false_positives" in report and "false_negatives" in report
    assert "latency" in report and "in_process_warm" in report["latency"]
    assert "note" in report["latency"]["cache"]
