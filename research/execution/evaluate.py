"""Evaluate the execution-preflight regression corpus without executing anything.

Usage (from the repository root):

    python research/execution/evaluate.py
    python research/execution/evaluate.py --write-csv execution_corpus.csv

The evaluator calls :func:`cmdproof.preflight.plan_command` only. It never runs
a corpus command, never starts a process and writes deterministic JSON.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cmdproof.preflight import plan_command  # noqa: E402

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "corpus.json"
FIXTURES = HERE / "fixtures"
RESULTS = HERE / "results.json"
CSV_COLUMNS = [
    "id",
    "category",
    "command",
    "shell",
    "context",
    "platform",
    "description",
    "expected_validity",
    "actual_validity",
    "validity_match",
    "expected_lifecycle",
    "actual_lifecycle",
    "expected_interaction",
    "actual_interaction",
    "expected_output",
    "actual_output",
    "expected_recommended_mode",
    "actual_recommended_mode",
    "expected_completion_strategy",
    "actual_completion_strategy",
    "expected_cleanup_requirement",
    "actual_cleanup_requirement",
    "expected_confidence",
    "actual_confidence",
    "profile_match",
    "expected_risks",
    "actual_risks",
    "forbidden_risks",
    "risk_match",
    "abstain_expected",
    "abstain_actual",
    "source_type",
    "source_ref",
]
DECISION_DIMS = ("lifecycle", "output", "recommended_mode", "completion_strategy")
PROFILE_DIMS = (
    "lifecycle",
    "interaction",
    "output",
    "recommended_mode",
    "completion_strategy",
    "cleanup_requirement",
)


def _all_unknown(profile: dict[str, str]) -> bool:
    return all(profile[dim] == "UNKNOWN" for dim in PROFILE_DIMS)


def _context_path(name: str) -> Path | None:
    return FIXTURES / name if name else None


def _lf_crlf_consistency() -> dict:
    """Context parsing must give identical profiles for LF and CRLF files."""
    commands = ["npm run dev", "npm start", "npm run watch", "npm run typecheck"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        lf_dir = tmp_path / "lf"
        crlf_dir = tmp_path / "crlf"
        lf_dir.mkdir()
        crlf_dir.mkdir()
        source = FIXTURES / "node-app"
        for f in source.iterdir():
            if not f.is_file():
                continue
            raw = f.read_bytes()
            (lf_dir / f.name).write_bytes(raw.replace(b"\r\n", b"\n"))
            (crlf_dir / f.name).write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        matches = 0
        details = []
        for cmd in commands:
            a = plan_command(cmd, context=lf_dir).model_dump(mode="json")
            b = plan_command(cmd, context=crlf_dir).model_dump(mode="json")
            ok = a == b
            matches += int(ok)
            details.append({"command": cmd, "lf_equals_crlf": ok})
        return {
            "commands_checked": len(commands),
            "matches": matches,
            "consistent": matches == len(commands),
            "details": details,
        }


def _cross_platform_consistency(rows: list[dict], actual: dict[str, dict]) -> dict:
    """Compare semantic decisions for equivalent POSIX and Windows commands."""

    def decision(profile: dict[str, str]) -> dict[str, str]:
        return {dim: profile[dim] for dim in DECISION_DIMS}

    broad = [
        r for r in rows
        if r["category"] == "recursive_scans"
        and r["expected_profile"]["output"] == "UNBOUNDED"
    ]
    local = [
        r for r in rows
        if r["category"] == "recursive_scans"
        and r["expected_profile"]["output"] == "HIGH_VOLUME"
    ]
    broad_decisions = {json.dumps(actual[r["id"]]["decision"], sort_keys=True) for r in broad}
    local_decisions = {json.dumps(actual[r["id"]]["decision"], sort_keys=True) for r in local}

    broad_match = sum(1 for r in broad if actual[r["id"]]["decision"] == actual[r["id"]]["expected_decision"])
    local_match = sum(1 for r in local if actual[r["id"]]["decision"] == actual[r["id"]]["expected_decision"])
    platforms = sorted({r["platform"] for r in broad})
    return {
        "decision_dims": list(DECISION_DIMS),
        "broad_scan_rows": len(broad),
        "broad_scan_rows_matching_decision": broad_match,
        "broad_scan_distinct_decision_shapes": len(broad_decisions),
        "broad_scan_consistent_across_platforms": len(broad_decisions) == 1 and broad_match == len(broad),
        "broad_scan_platforms": platforms,
        "local_scan_rows": len(local),
        "local_scan_rows_matching_decision": local_match,
        "local_scan_distinct_decision_shapes": len(local_decisions),
        "local_scan_consistent_across_platforms": len(local_decisions) == 1 and local_match == len(local),
        "note": (
            "cleanup_requirement intentionally differs by platform (PROCESS_TREE for Windows shell "
            "descendants, PROCESS_GROUP for POSIX find/grep/rg) and is excluded from the cross-platform "
            "decision comparison; it is asserted per row separately."
        ),
    }


def evaluate(*, write_csv: str | None = None, write_results: bool = False) -> dict:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    rows = corpus["rows"]
    csv_rows: list[dict] = []
    actual: dict[str, dict] = {}

    counts = {
        "total": len(rows),
        "profile_matches": 0,
        "validity_checked": 0,
        "validity_matches": 0,
        "confidence_checked": 0,
        "confidence_matches": 0,
        "risk_rows_clean": 0,
        "risk_required_missing": 0,
        "risk_forbidden_violations": 0,
        "expected_positive": 0,
        "expected_abstain": 0,
        "predicted_positive": 0,
        "predicted_abstain": 0,
        "tp_detect": 0,
        "fp_detect": 0,
        "fn_detect": 0,
        "tn_detect": 0,
        "unknown_dimension_cells": 0,
        "dimension_cells": 0,
    }
    categories: dict[str, dict] = {}
    failures: list[dict] = []

    for row in rows:
        ctx_name = row["context"]
        ctx_path = _context_path(ctx_name)
        result = plan_command(row["command"], shell=row["shell"], context=ctx_path)
        payload = result.model_dump(mode="json")
        profile = {dim: payload["execution_profile"][dim] for dim in PROFILE_DIMS}
        confidence = payload["execution_profile"]["confidence"]
        validity = payload["command_validity"]["status"]
        risks = [r["code"] for r in payload["risk_findings"]]

        expected_profile = row["expected_profile"]
        profile_match = profile == expected_profile
        validity_match = (not row["expected_validity"]) or validity == row["expected_validity"]
        confidence_match = (
            not row.get("expected_confidence") or confidence == row["expected_confidence"]
        )
        required_missing = [r for r in row["expected_risks"] if r not in risks]
        forbidden_present = [r for r in row["forbidden_risks"] if r in risks]
        risk_match = not required_missing and not forbidden_present
        abstain_actual = _all_unknown(profile)
        abstain_expected = bool(row["abstain"])

        counts["profile_matches"] += int(profile_match)
        if row["expected_validity"]:
            counts["validity_checked"] += 1
            counts["validity_matches"] += int(validity_match)
        if row.get("expected_confidence"):
            counts["confidence_checked"] += 1
            counts["confidence_matches"] += int(confidence_match)
        counts["risk_rows_clean"] += int(risk_match)
        counts["risk_required_missing"] += len(required_missing)
        counts["risk_forbidden_violations"] += len(forbidden_present)
        counts["expected_positive"] += int(not abstain_expected)
        counts["expected_abstain"] += int(abstain_expected)
        counts["predicted_positive"] += int(not abstain_actual)
        counts["predicted_abstain"] += int(abstain_actual)
        counts["tp_detect"] += int((not abstain_expected) and (not abstain_actual))
        counts["fp_detect"] += int(abstain_expected and (not abstain_actual))
        counts["fn_detect"] += int((not abstain_expected) and abstain_actual)
        counts["tn_detect"] += int(abstain_expected and abstain_actual)
        counts["dimension_cells"] += len(PROFILE_DIMS)
        counts["unknown_dimension_cells"] += sum(1 for v in profile.values() if v == "UNKNOWN")

        cat = categories.setdefault(
            row["category"],
            {"rows": 0, "profile_matches": 0, "risk_rows_clean": 0, "validity_matches": 0, "validity_checked": 0, "abstain_rows": 0},
        )
        cat["rows"] += 1
        cat["profile_matches"] += int(profile_match)
        cat["risk_rows_clean"] += int(risk_match)
        cat["abstain_rows"] += int(abstain_expected)
        if row["expected_validity"]:
            cat["validity_checked"] += 1
            cat["validity_matches"] += int(validity_match)

        actual[row["id"]] = {
            "profile": profile,
            "validity": validity,
            "risks": risks,
            "abstain": abstain_actual,
            "decision": {dim: profile[dim] for dim in DECISION_DIMS},
            "expected_decision": {dim: expected_profile[dim] for dim in DECISION_DIMS},
        }

        if not (profile_match and validity_match and confidence_match and risk_match):
            failures.append(
                {
                    "id": row["id"],
                    "command": row["command"],
                    "context": ctx_name,
                    "profile_match": profile_match,
                    "expected_profile": expected_profile,
                    "actual_profile": profile,
                    "validity_match": validity_match,
                    "expected_validity": row["expected_validity"],
                    "actual_validity": validity,
                    "confidence_match": confidence_match,
                    "expected_confidence": row.get("expected_confidence"),
                    "actual_confidence": confidence,
                    "required_risks_missing": required_missing,
                    "forbidden_risks_present": forbidden_present,
                    "actual_risks": risks,
                }
            )

        csv_rows.append(
            {
                "id": row["id"],
                "category": row["category"],
                "command": row["command"],
                "shell": row["shell"],
                "context": ctx_name,
                "platform": row["platform"],
                "description": row["description"],
                "expected_validity": row["expected_validity"],
                "actual_validity": validity,
                "validity_match": str(validity_match).lower(),
                "expected_lifecycle": expected_profile["lifecycle"],
                "actual_lifecycle": profile["lifecycle"],
                "expected_interaction": expected_profile["interaction"],
                "actual_interaction": profile["interaction"],
                "expected_output": expected_profile["output"],
                "actual_output": profile["output"],
                "expected_recommended_mode": expected_profile["recommended_mode"],
                "actual_recommended_mode": profile["recommended_mode"],
                "expected_completion_strategy": expected_profile["completion_strategy"],
                "actual_completion_strategy": profile["completion_strategy"],
                "expected_cleanup_requirement": expected_profile["cleanup_requirement"],
                "actual_cleanup_requirement": profile["cleanup_requirement"],
                "expected_confidence": row.get("expected_confidence") or "",
                "actual_confidence": confidence,
                "profile_match": str(profile_match).lower(),
                "expected_risks": ";".join(row["expected_risks"]),
                "actual_risks": ";".join(risks),
                "forbidden_risks": ";".join(row["forbidden_risks"]),
                "risk_match": str(risk_match).lower(),
                "abstain_expected": str(abstain_expected).lower(),
                "abstain_actual": str(abstain_actual).lower(),
                "source_type": row["source_type"],
                "source_ref": row["source_ref"],
            }
        )

    total = counts["total"]
    tp, fp, fn, tn = counts["tp_detect"], counts["fp_detect"], counts["fn_detect"], counts["tn_detect"]
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    fp_rate = fp / (fp + tn) if (fp + tn) else 0.0
    fn_rate = fn / (tp + fn) if (tp + fn) else 0.0

    cross = _cross_platform_consistency(rows, actual)
    lf_crlf = _lf_crlf_consistency()

    results = {
        "corpus_version": corpus["corpus_version"],
        "corpus_file": "research/execution/corpus.json",
        "evaluator": "research/execution/evaluate.py",
        "execution": "static only; no corpus command was executed; plan_command never spawns processes",
        "corpus_type": (
            "curated deterministic regression corpus (not a random sample; no universal-detection claim)"
        ),
        "summary": {
            "total_rows": total,
            "profile_exact_matches": counts["profile_matches"],
            "profile_accuracy": round(counts["profile_matches"] / total, 4),
            "validity_checked": counts["validity_checked"],
            "validity_matches": counts["validity_matches"],
            "validity_accuracy": round(counts["validity_matches"] / counts["validity_checked"], 4)
            if counts["validity_checked"]
            else None,
            "confidence_checked": counts["confidence_checked"],
            "confidence_matches": counts["confidence_matches"],
            "risk_rows_clean": counts["risk_rows_clean"],
            "risk_required_codes_missing": counts["risk_required_missing"],
            "risk_forbidden_codes_present": counts["risk_forbidden_violations"],
            "expected_positive_rows": counts["expected_positive"],
            "expected_abstain_rows": counts["expected_abstain"],
            "predicted_positive_rows": counts["predicted_positive"],
            "predicted_abstain_rows": counts["predicted_abstain"],
            "detection_tp": tp,
            "detection_fp": fp,
            "detection_fn": fn,
            "detection_tn": tn,
            "precision": round(precision, 4),
            "recall_non_abstain": round(recall, 4),
            "false_positive_rate_on_abstention_rows": round(fp_rate, 4),
            "false_negative_rate_on_classified_rows": round(fn_rate, 4),
            "unknown_rate_observed": round(counts["predicted_abstain"] / total, 4),
            "unknown_rate_expected": round(counts["expected_abstain"] / total, 4),
            "unknown_dimension_cell_rate": round(
                counts["unknown_dimension_cells"] / counts["dimension_cells"], 4
            ),
            "rows_with_any_risk": sum(1 for r in csv_rows if r["actual_risks"]),
        },
        "per_category": {
            key: {
                **value,
                "profile_accuracy": round(value["profile_matches"] / value["rows"], 4),
                "risk_clean_rate": round(value["risk_rows_clean"] / value["rows"], 4),
                "validity_accuracy": round(value["validity_matches"] / value["validity_checked"], 4)
                if value["validity_checked"]
                else None,
            }
            for key, value in categories.items()
        },
        "cross_platform_consistency": cross,
        "context_line_ending_consistency": lf_crlf,
        "failures": failures,
    }

    if write_results:
        RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if write_csv:
        out = Path(write_csv)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(csv_rows)
        results["csv_written"] = str(out)
        print(f"wrote CSV {out} ({len(csv_rows)} rows)")

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-csv", default=None, help="also write the evaluator CSV to this path")
    args = parser.parse_args(argv)
    results = evaluate(write_csv=args.write_csv, write_results=True)
    summary = results["summary"]
    print(
        "rows={total_rows} profile_accuracy={profile_accuracy} validity_accuracy={validity_accuracy} "
        "precision={precision} recall={recall_non_abstain} fp_rate={false_positive_rate_on_abstention_rows} "
        "fn_rate={false_negative_rate_on_classified_rows} unknown_rate={unknown_rate_observed}".format(**summary)
    )
    print(
        "risk_missing={risk_required_codes_missing} risk_forbidden={risk_forbidden_codes_present} "
        "cross_platform_broad={broad} cross_platform_local={local} lf_crlf={lf}".format(
            broad=results["cross_platform_consistency"]["broad_scan_consistent_across_platforms"],
            local=results["cross_platform_consistency"]["local_scan_consistent_across_platforms"],
            lf=results["context_line_ending_consistency"]["consistent"],
            **summary,
        )
    )
    failures = results["failures"]
    if failures:
        print(f"FAILURES: {len(failures)}")
        for failure in failures[:10]:
            print(" -", failure["id"], failure["command"])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
