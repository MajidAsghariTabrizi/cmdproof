"""Regression thresholds for the static execution-preflight corpus."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EVALUATOR = REPO / "research" / "execution" / "evaluate.py"
CORPUS = REPO / "research" / "execution" / "corpus.json"
RESULTS = REPO / "research" / "execution" / "results.json"

REQUIRED_CATEGORIES = {
    "persistent_servers",
    "background_children",
    "inherited_output_handles",
    "interactive_tui",
    "stdin_prompts",
    "streaming_output",
    "verbose_builds",
    "recursive_scans",
    "shell_pipelines",
    "timeout_ambiguity",
    "process_tree_cleanup",
}


def _load_evaluator():
    spec = importlib.util.spec_from_file_location("execution_evaluate", EVALUATOR)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_corpus_covers_required_categories_and_has_no_failures() -> None:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    categories = {row["category"] for row in corpus["rows"]}
    assert REQUIRED_CATEGORIES <= categories
    assert len(corpus["rows"]) >= 120

    evaluator = _load_evaluator()
    results = evaluator.evaluate()
    summary = results["summary"]

    assert results["failures"] == []
    assert summary["total_rows"] == len(corpus["rows"])
    # Regression thresholds: curated corpus expectations, not a universal-detection claim.
    assert summary["profile_accuracy"] >= 0.98
    assert summary["validity_accuracy"] >= 0.98
    assert summary["precision"] >= 0.98
    assert summary["recall_non_abstain"] >= 0.98
    assert summary["false_positive_rate_on_abstention_rows"] == 0.0
    assert summary["false_negative_rate_on_classified_rows"] <= 0.02
    assert summary["risk_forbidden_codes_present"] == 0
    # Abstention rows behave as abstentions, and fully-classified rows as classifications.
    assert summary["predicted_abstain_rows"] >= summary["expected_abstain_rows"]
    assert summary["unknown_rate_observed"] <= 0.25
    cross = results["cross_platform_consistency"]
    assert cross["broad_scan_consistent_across_platforms"] is True
    assert cross["local_scan_consistent_across_platforms"] is True
    assert results["context_line_ending_consistency"]["consistent"] is True


def test_committed_results_match_current_evaluator() -> None:
    committed = json.loads(RESULTS.read_text(encoding="utf-8"))
    evaluator = _load_evaluator()
    current = evaluator.evaluate()
    assert current["summary"] == committed["summary"]
    assert current["per_category"] == committed["per_category"]
    assert current["cross_platform_consistency"] == committed["cross_platform_consistency"]
    assert current["context_line_ending_consistency"] == committed["context_line_ending_consistency"]
    assert current["failures"] == []
