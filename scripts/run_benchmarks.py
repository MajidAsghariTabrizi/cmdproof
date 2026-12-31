#!/usr/bin/env python3
"""Run the CmdProof benchmark suite and write benchmarks/reports/report.{json,md}.

The benchmark never hides failures: false positives and false negatives are
listed explicitly in the report. Numbers reported here are whatever the run
produced on the machine performing it.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cmdproof import __version__, validate_argv, validate_command  # noqa: E402
from cmdproof.registry import SpecStore, reset_default_store  # noqa: E402
from cmdproof.scanner import scan_paths  # noqa: E402

DATASETS = ROOT / "benchmarks" / "datasets"
REPORTS = ROOT / "benchmarks" / "reports"
FIXTURE = ROOT / "benchmarks" / "fixtures" / "sample_repo"


def load_cases() -> list[dict]:
    cases: list[dict] = []
    for name in ("valid.jsonl", "invalid.jsonl", "unverified.jsonl", "version_mismatch.jsonl", "unsupported_syntax.jsonl"):
        path = DATASETS / name
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                cases.append(json.loads(line))
    return cases


def evaluate(case: dict, store: SpecStore):
    tv = case.get("target_version")
    if "argv" in case:
        return validate_argv(case["argv"], target_version=tv, store=store)
    return validate_command(case["command"], target_version=tv, store=store)


def pct(x: float) -> float:
    return round(x * 100, 2)


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * p
    f = int(k)
    c = min(f + 1, len(values) - 1)
    return values[f] + (values[c] - values[f]) * (k - f)


def measure_cli_wall(cwd: Path, cache: Path, runs: int = 5) -> dict:
    env = dict(os.environ)
    env["CMDPROOF_CACHE_DIR"] = str(cache)
    env["NO_COLOR"] = "1"
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        subprocess.run(
            [sys.executable, "-m", "cmdproof.cli", "check", "pytest --verbsoe"],
            cwd=str(cwd), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
        )
        times.append((time.perf_counter() - t0) * 1000)
    return {"runs": runs, "mean_ms": round(statistics.mean(times), 1), "min_ms": round(min(times), 1)}


def main() -> int:
    cases = load_cases()
    cache_dir = Path(tempfile.mkdtemp(prefix="cmdproof-bench-"))
    os.environ["CMDPROOF_CACHE_DIR"] = str(cache_dir)
    reset_default_store()
    store = SpecStore(cache_root=cache_dir, load_plugins=False)

    # ---- correctness --------------------------------------------------------
    mismatches = []
    false_positives = []
    false_negatives = []
    suggestion_total = suggestion_hits = 0
    status_correct = 0
    exact_correct = 0
    by_category: dict[str, dict] = {}

    for case in cases:
        result = evaluate(case, store)
        actual_status = result.status.value
        actual_codes = sorted(f.code.value for f in result.findings)
        expected_status = case["expected_status"]
        expected_codes = sorted(case["expected_codes"])
        status_ok = actual_status == expected_status
        codes_ok = actual_codes == expected_codes
        ok = status_ok and codes_ok
        if status_ok:
            status_correct += 1
        if ok:
            exact_correct += 1
        cat = by_category.setdefault(case["category"], {"total": 0, "correct": 0})
        cat["total"] += 1
        if ok:
            cat["correct"] += 1
        if expected_status == "INVALID" and actual_status != "INVALID":
            false_negatives.append({"id": case["id"], "command": case.get("command") or case.get("argv"), "expected": expected_status, "actual": actual_status, "codes": actual_codes})
        if expected_status != "INVALID" and actual_status == "INVALID":
            false_positives.append({"id": case["id"], "command": case.get("command") or case.get("argv"), "expected": expected_status, "actual": actual_status, "codes": actual_codes})
        if not ok:
            mismatches.append({"id": case["id"], "command": case.get("command") or case.get("argv"), "target_version": case.get("target_version"),
                               "expected_status": expected_status, "actual_status": actual_status, "expected_codes": expected_codes, "actual_codes": actual_codes})
        if case.get("expected_suggestion"):
            suggestion_total += 1
            sugg = next((f.suggestion for f in result.findings if f.suggestion), None)
            if sugg == case["expected_suggestion"]:
                suggestion_hits += 1

    total = len(cases)
    expected_invalid = sum(1 for c in cases if c["expected_status"] == "INVALID")
    predicted_invalid = sum(1 for c in cases if c["expected_status"] == "INVALID" and c["id"] not in {m["id"] for m in mismatches} or False)
    # recompute predicted invalid accurately
    predicted_invalid = 0
    tp = 0
    for case in cases:
        result = evaluate(case, store)
        if result.status.value == "INVALID":
            predicted_invalid += 1
            if case["expected_status"] == "INVALID":
                tp += 1
    fp = len(false_positives)
    fn = len(false_negatives)
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    metrics = {
        "total_cases": total,
        "status_accuracy_pct": pct(status_correct / total),
        "exact_match_accuracy_pct": pct(exact_correct / total),
        "invalid_detection_precision_pct": pct(precision),
        "invalid_detection_recall_pct": pct(recall),
        "invalid_detection_f1_pct": pct(f1),
        "false_positive_rate_pct": pct(fp / total),
        "false_positive_count": fp,
        "false_negative_count": fn,
        "suggestion_accuracy_pct": pct(suggestion_hits / suggestion_total) if suggestion_total else None,
        "suggestion_cases": suggestion_total,
        "by_category": {k: {"total": v["total"], "correct": v["correct"], "accuracy_pct": pct(v["correct"] / v["total"]) if v["total"] else 0.0} for k, v in by_category.items()},
    }

    # ---- latency (in-process, warm store) ------------------------------------
    all_times: list[float] = []
    tool_times: dict[str, list[float]] = {}
    repeats = 15
    for case in cases:
        times = []
        for _ in range(repeats):
            t0 = time.perf_counter()
            evaluate(case, store)
            times.append((time.perf_counter() - t0) * 1000)
        mean_t = statistics.mean(times)
        all_times.extend(times)
        tool_times.setdefault(case.get("tool") or "shell", []).append(mean_t)
    latency_warm = {
        "iterations_per_case": repeats,
        "samples": len(all_times),
        "mean_ms": round(statistics.mean(all_times), 3),
        "median_ms": round(statistics.median(all_times), 3),
        "p95_ms": round(percentile(all_times, 0.95), 3),
        "max_ms": round(max(all_times), 3),
        "by_tool_mean_ms": {k: round(statistics.mean(v), 3) for k, v in sorted(tool_times.items())},
    }

    # ---- cold vs warm store (cache effect) -----------------------------------
    cold_times = []
    warm_times = []
    for tool, command in (("pytest", "pytest --verbsoe"), ("docker", "docker compose up -d --build"), ("kubectl", "kubectl get pods -n prod"), ("git", "git commit -m x"), ("pnpm", "pnpm add -D typescript"), ("uv", "uv sync --frozen"), ("python", "python -m pytest"), ("gh", "gh pr create --fill"), ("npm", "npm install --save-dev x")):
        fresh = SpecStore(cache_root=cache_dir, load_plugins=False)
        t0 = time.perf_counter()
        validate_command(command, store=fresh)
        cold_times.append((time.perf_counter() - t0) * 1000)
        t1 = time.perf_counter()
        validate_command(command, store=fresh)
        warm_times.append((time.perf_counter() - t1) * 1000)
    cache_metrics = {
        "cold_first_validation_mean_ms": round(statistics.mean(cold_times), 3),
        "warm_second_validation_mean_ms": round(statistics.mean(warm_times), 3),
        "speedup_x": round(statistics.mean(cold_times) / max(statistics.mean(warm_times), 1e-9), 1),
        "note": "Cold = fresh in-process SpecStore (first spec load + validation). Warm = same store, cached spec.",
    }

    # ---- CLI process wall time ------------------------------------------------
    cli_wall = measure_cli_wall(ROOT, cache_dir)

    # ---- scanner timing ---------------------------------------------------------
    t0 = time.perf_counter()
    scan = scan_paths([FIXTURE], root=FIXTURE, policy="warn", store=store)
    scan_ms = (time.perf_counter() - t0) * 1000
    scan_metrics = {"fixture": "benchmarks/fixtures/sample_repo", "duration_ms": round(scan_ms, 2), "files_scanned": scan.files_scanned, "counts": scan.counts}

    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "cmdproof_version": __version__,
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.machine()},
        "metrics": metrics,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "mismatches": mismatches,
        "latency": {"in_process_warm": latency_warm, "cache": cache_metrics, "cli_process_wall": cli_wall, "scan": scan_metrics},
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---- markdown report --------------------------------------------------------
    lines = []
    lines.append("# CmdProof benchmark report")
    lines.append("")
    lines.append(f"- Generated: {report['generated_at']}")
    lines.append(f"- CmdProof version: {report['cmdproof_version']}")
    lines.append(f"- Environment: Python {platform.python_version()} on {platform.platform()}")
    lines.append(f"- Dataset: {total} cases in `benchmarks/datasets/`")
    lines.append("")
    lines.append("## Accuracy")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    for key in ("status_accuracy_pct", "exact_match_accuracy_pct", "invalid_detection_precision_pct", "invalid_detection_recall_pct", "invalid_detection_f1_pct", "false_positive_rate_pct", "false_positive_count", "false_negative_count", "suggestion_accuracy_pct"):
        lines.append(f"| {key} | {metrics[key]} |")
    lines.append("")
    lines.append("### By category")
    lines.append("")
    lines.append("| Category | Total | Correct | Accuracy % |")
    lines.append("|---|---|---|---|")
    for k, v in metrics["by_category"].items():
        lines.append(f"| {k} | {v['total']} | {v['correct']} | {v['accuracy_pct']} |")
    lines.append("")
    lines.append("## False positives / negatives")
    lines.append("")
    lines.append(f"- False positives (not INVALID expected, INVALID returned): **{fp}**")
    for m in false_positives:
        lines.append(f"  - `{m['command']}` expected {m['expected']} got {m['actual']} {m['codes']}")
    lines.append(f"- False negatives (INVALID expected, not INVALID returned): **{fn}**")
    for m in false_negatives:
        lines.append(f"  - `{m['command']}` expected {m['expected']} got {m['actual']} {m['codes']}")
    if mismatches:
        lines.append("")
        lines.append("### All mismatches")
        for m in mismatches:
            lines.append(f"- `{m['command']}` expected {m['expected_status']} {m['expected_codes']} got {m['actual_status']} {m['actual_codes']}")
    lines.append("")
    lines.append("## Latency")
    lines.append("")
    lines.append("### In-process validation (warm store)")
    lines.append("")
    lines.append("| mean ms | median ms | p95 ms | max ms | samples |")
    lines.append("|---|---|---|---|---|")
    lines.append(f"| {latency_warm['mean_ms']} | {latency_warm['median_ms']} | {latency_warm['p95_ms']} | {latency_warm['max_ms']} | {latency_warm['samples']} |")
    lines.append("")
    lines.append("Mean per tool (ms): " + ", ".join(f"{k}={v}" for k, v in latency_warm["by_tool_mean_ms"].items()))
    lines.append("")
    lines.append("### Cache effect (fresh store vs warm store)")
    lines.append("")
    lines.append(f"- Cold first validation mean: {cache_metrics['cold_first_validation_mean_ms']} ms")
    lines.append(f"- Warm second validation mean: {cache_metrics['warm_second_validation_mean_ms']} ms")
    lines.append(f"- Speedup: {cache_metrics['speedup_x']}x")
    lines.append("")
    lines.append("### CLI process wall time")
    lines.append("")
    lines.append(f"- `cmdproof check` as a new Python process: mean {cli_wall['mean_ms']} ms (min {cli_wall['min_ms']} ms over {cli_wall['runs']} runs). Python interpreter startup dominates this number.")
    lines.append("")
    lines.append("### Repository scan")
    lines.append("")
    lines.append(f"- Fixture `{scan_metrics['fixture']}`: {scan_metrics['duration_ms']} ms, files scanned {scan_metrics['files_scanned']}, counts {scan_metrics['counts']}")
    lines.append("")
    lines.append("## Interpretation")
    lines.append("")
    lines.append("- The benchmark measures agreement with the curated expectations in `benchmarks/datasets/`, plus latency and cache behaviour. It does not prove correctness for CLIs or commands outside the dataset.")
    lines.append("- False positives and false negatives are listed above rather than hidden behind a single aggregate number.")
    lines.append("- No number in this report is hand-written; re-run `python scripts/run_benchmarks.py` to regenerate it.")
    lines.append("")
    (REPORTS / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"accuracy: exact={metrics['exact_match_accuracy_pct']}% status={metrics['status_accuracy_pct']}%")
    print(f"invalid precision={metrics['invalid_detection_precision_pct']}% recall={metrics['invalid_detection_recall_pct']}%")
    print(f"FP={fp} FN={fn} mismatches={len(mismatches)}")
    for m in mismatches:
        print("MISMATCH", m)
    print(f"warm mean={latency_warm['mean_ms']} ms median={latency_warm['median_ms']} ms p95={latency_warm['p95_ms']} ms")
    print(f"cold={cache_metrics['cold_first_validation_mean_ms']} ms warm={cache_metrics['warm_second_validation_mean_ms']} ms")
    print(f"cli wall={cli_wall['mean_ms']} ms; scan={scan_metrics['duration_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
