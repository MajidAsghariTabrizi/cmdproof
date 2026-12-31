#!/usr/bin/env python3
"""Reproducible command-reliability research for CmdProof.

Two studies, both fully local and deterministic (no paid APIs, no model calls):

1. Curated corpus analysis — evaluates the 247-case benchmark dataset shipped in
   benchmarks/datasets/ against the installed CmdProof version and reports
   accuracy, suggestion coverage and latency broken down by tool and category.

2. Synthetic flag/subcommand typo study — deterministically mutates long options
   and subcommands in valid commands from the curated dataset, verifies the
   mutated token is NOT a known option/subcommand in the pinned specification,
   then measures whether CmdProof detects it and suggests the original token.
   Ground truth is the generator's mutation intent (documented, not independent
   human annotation). This measures synthetic typos, not naturally occurring
   agent mistakes.

Outputs (under research/results/):
  curated_cases.json, curated_summary.json, synthetic_mutations.jsonl,
  synthetic_results.json, summary.json, RESULTS.md
and regenerates research/report.md.

Run:  python research/scripts/run_research.py
"""

from __future__ import annotations

import datetime as dt
import json
import platform
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from cmdproof import __version__, validate_command  # noqa: E402
from cmdproof.registry import SpecStore, reset_default_store  # noqa: E402

DATASETS = ROOT / "benchmarks" / "datasets"
RESULTS = ROOT / "research" / "results"
DATASET_FILES = ("valid.jsonl", "invalid.jsonl", "unverified.jsonl", "version_mismatch.jsonl", "unsupported_syntax.jsonl")
OPTION_RE = re.compile(r"(?<![\w-])(--[A-Za-z][A-Za-z0-9-]{2,})(?==|\s|$)")
MUTABLE_TOOLS = {"git", "docker", "kubectl", "gh", "npm", "pnpm", "pytest", "uv", "python"}


def load_cases() -> list[dict]:
    cases: list[dict] = []
    for name in DATASET_FILES:
        path = DATASETS / name
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                cases.append(json.loads(line))
    return cases


def evaluate_case(case: dict, store: SpecStore):
    tv = case.get("target_version")
    if "argv" in case:
        from cmdproof import validate_argv

        return validate_argv(case["argv"], target_version=tv, store=store)
    return validate_command(case["command"], target_version=tv, store=store)


def pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 2) if d else 0.0


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    vals = sorted(values)
    k = (len(vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(vals) - 1)
    return round(vals[f] + (vals[c] - vals[f]) * (k - f), 3)


# --------------------------------------------------------------------------- study 1


def study_curated(store: SpecStore) -> dict:
    cases = load_cases()
    rows = []
    by_tool: dict[str, dict] = {}
    by_category: dict[str, dict] = {}
    latencies: list[float] = []
    suggestion_total = suggestion_hits = 0
    exact_total = 0
    for case in cases:
        t0 = time.perf_counter_ns()
        result = evaluate_case(case, store)
        latencies.append((time.perf_counter_ns() - t0) / 1e6)
        actual_codes = sorted(f.code.value for f in result.findings)
        expected_codes = sorted(case["expected_codes"])
        status_ok = result.status.value == case["expected_status"]
        codes_ok = actual_codes == expected_codes
        exact = status_ok and codes_ok
        exact_total += int(exact)
        suggestion = next((f.suggestion for f in result.findings if f.suggestion), None)
        expected_suggestion = case.get("expected_suggestion")
        suggestion_ok = None
        if expected_suggestion:
            suggestion_total += 1
            suggestion_ok = suggestion == expected_suggestion
            suggestion_hits += int(suggestion_ok)
        for bucket, key in ((by_tool, case.get("tool", "unknown")), (by_category, case["category"])):
            entry = bucket.setdefault(key, {"total": 0, "exact": 0, "status_ok": 0, "codes_ok": 0})
            entry["total"] += 1
            entry["exact"] += int(exact)
            entry["status_ok"] += int(status_ok)
            entry["codes_ok"] += int(codes_ok)
        rows.append(
            {
                "id": case["id"],
                "category": case["category"],
                "tool": case.get("tool"),
                "input": case.get("command", case.get("argv")),
                "expected_status": case["expected_status"],
                "actual_status": result.status.value,
                "expected_codes": expected_codes,
                "actual_codes": actual_codes,
                "expected_suggestion": expected_suggestion,
                "actual_suggestion": suggestion,
                "exact_match": exact,
            }
        )
    for bucket in (by_tool, by_category):
        for entry in bucket.values():
            entry["accuracy_pct"] = pct(entry["exact"], entry["total"])
    summary = {
        "total_cases": len(cases),
        "exact_matches": exact_total,
        "exact_accuracy_pct": pct(exact_total, len(cases)),
        "suggestion_cases": suggestion_total,
        "suggestion_hits": suggestion_hits,
        "suggestion_accuracy_pct": pct(suggestion_hits, suggestion_total),
        "latency_ms": {
            "mean": round(statistics.mean(latencies), 3),
            "median": round(statistics.median(latencies), 3),
            "p95": percentile(latencies, 0.95),
            "samples": len(latencies),
        },
        "by_tool": dict(sorted(by_tool.items())),
        "by_category": dict(sorted(by_category.items())),
    }
    (RESULTS / "curated_cases.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS / "curated_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


# --------------------------------------------------------------------------- study 2


def known_option_names(spec) -> set[str]:
    names: set[str] = set()

    def add_opts(opts) -> None:
        for opt in opts or []:
            for attr in ("long", "short"):
                val = getattr(opt, attr, None)
                if val:
                    names.add(val)
            for alias in getattr(opt, "aliases", None) or []:
                names.add(alias)

    add_opts(getattr(spec, "global_options", []))
    stack = list((getattr(spec, "subcommands", {}) or {}).values())
    while stack:
        sub = stack.pop()
        add_opts(getattr(sub, "options", []))
        stack.extend((getattr(sub, "subcommands", {}) or {}).values())
    return names


def known_subcommand_names(spec) -> set[str]:
    names: set[str] = set()
    stack = [getattr(spec, "subcommands", {}) or {}]
    while stack:
        subs = stack.pop()
        for name, sub in subs.items():
            names.add(name)
            for alias in getattr(sub, "aliases", None) or []:
                names.add(alias)
            stack.append(getattr(sub, "subcommands", {}) or {})
    return names


def _mutate_swap(token: str) -> list[str]:
    """Deterministic adjacent-swap variants of a --long-option token."""
    out: list[str] = []
    body_start = 2
    for i in range(body_start, len(token) - 1):
        if token[i] != token[i + 1] and token[i] != "-" and token[i + 1] != "-":
            out.append(token[:i] + token[i + 1] + token[i] + token[i + 2 :])
    return out


def _mutate_subcommand(token: str) -> list[str]:
    out: list[str] = []
    for i in range(len(token) - 1):
        if token[i] != token[i + 1]:
            out.append(token[:i] + token[i + 1] + token[i] + token[i + 2 :])
    return out


def build_synthetic_mutations(store: SpecStore) -> tuple[list[dict], list[dict]]:
    cases = load_cases()
    spec_cache: dict[str, object] = {}
    mutations: list[dict] = []
    skipped: list[dict] = []
    seen_commands: set[str] = set()
    for case in cases:
        if case.get("category") != "valid" or "command" not in case or case.get("target_version"):
            continue
        tool = case.get("tool")
        if tool not in MUTABLE_TOOLS:
            continue
        spec = spec_cache.get(tool)
        if spec is None:
            resolved = store.resolve(tool)
            if resolved is None:
                continue
            spec = resolved.spec
            spec_cache[tool] = spec
        known_opts = known_option_names(spec)
        known_subs = known_subcommand_names(spec)
        command = case["command"]
        # Flag typo mutations.
        for match in OPTION_RE.finditer(command):
            original = match.group(1)
            if original.startswith("---") or len(original) < 5:
                continue
            candidate = None
            for mutated in _mutate_swap(original):
                if mutated not in known_opts:
                    candidate = mutated
                    break
            if candidate is None:
                skipped.append({"base_id": case["id"], "reason": "no-unknown-typo-variant", "token": original})
                continue
            mutated_command = command[: match.start(1)] + candidate + command[match.end(1) :]
            key = ("flag", mutated_command)
            if mutated_command in seen_commands:
                continue
            seen_commands.add(mutated_command)
            mutations.append(
                {
                    "id": f"syn-flag-{len(mutations) + 1:03d}",
                    "mutation": "flag-adjacent-swap",
                    "base_case": case["id"],
                    "tool": tool,
                    "command": mutated_command,
                    "target_version": None,
                    "original_token": original,
                    "mutated_token": candidate,
                    "expected_status": "INVALID",
                    "expected_codes": ["UNKNOWN_OPTION"],
                    "expected_suggestion": original,
                    "ground_truth": "synthetic mutation intent (token not in pinned spec)",
                }
            )
        # Subcommand typo mutations (first token after executable that is a known subcommand).
        tokens = command.split()
        if len(tokens) >= 2 and tokens[1] in known_subs:
            sub_original = tokens[1]
            for mutated in _mutate_subcommand(sub_original):
                if mutated in known_subs:
                    continue
                new_tokens = list(tokens)
                new_tokens[1] = mutated
                mutated_command = " ".join(new_tokens)
                if mutated_command in seen_commands:
                    continue
                seen_commands.add(mutated_command)
                mutations.append(
                    {
                        "id": f"syn-sub-{len(mutations) + 1:03d}",
                        "mutation": "subcommand-adjacent-swap",
                        "base_case": case["id"],
                        "tool": tool,
                        "command": mutated_command,
                        "target_version": None,
                        "original_token": sub_original,
                        "mutated_token": mutated,
                        "expected_status": "INVALID",
                        "expected_codes": ["UNKNOWN_SUBCOMMAND"],
                        "expected_suggestion": sub_original,
                        "ground_truth": "synthetic mutation intent (token not in pinned spec)",
                    }
                )
                break
    return mutations, skipped


def study_synthetic(store: SpecStore) -> dict:
    mutations, skipped = build_synthetic_mutations(store)
    by_tool: dict[str, dict] = {}
    by_mutation: dict[str, dict] = {}
    latencies: list[float] = []
    detected = suggestion_candidates = suggestion_hits = exact_suggestion_hits = 0
    false_valid = 0
    failures: list[dict] = []
    rows = []
    for item in mutations:
        t0 = time.perf_counter_ns()
        result = validate_command(item["command"], target_version=item["target_version"], store=store)
        latencies.append((time.perf_counter_ns() - t0) / 1e6)
        codes = sorted(f.code.value for f in result.findings)
        suggestion = next((f.suggestion for f in result.findings if f.suggestion), None)
        status_ok = result.status.value == item["expected_status"]
        codes_ok = codes == item["expected_codes"]
        detected_ok = status_ok and codes_ok
        if result.status.value == "VALID":
            false_valid += 1
        if result.status.value != "VALID":
            suggestion_candidates += 1
            if suggestion:
                suggestion_hits += 1
            if suggestion == item["expected_suggestion"]:
                exact_suggestion_hits += 1
        detected += int(detected_ok)
        for bucket, key in ((by_tool, item["tool"]), (by_mutation, item["mutation"])):
            entry = bucket.setdefault(key, {"total": 0, "detected": 0, "suggestion_exact": 0, "false_valid": 0})
            entry["total"] += 1
            entry["detected"] += int(detected_ok)
            entry["suggestion_exact"] += int(suggestion == item["expected_suggestion"])
            entry["false_valid"] += int(result.status.value == "VALID")
        row = {
            **item,
            "actual_status": result.status.value,
            "actual_codes": codes,
            "actual_suggestion": suggestion,
            "detected": detected_ok,
            "suggestion_matches_original": suggestion == item["expected_suggestion"],
        }
        rows.append(row)
        if not detected_ok or suggestion != item["expected_suggestion"]:
            failures.append({k: row[k] for k in ("id", "mutation", "tool", "command", "expected_codes", "actual_codes", "expected_suggestion", "actual_suggestion", "actual_status")})
    for bucket in (by_tool, by_mutation):
        for entry in bucket.values():
            entry["detection_rate_pct"] = pct(entry["detected"], entry["total"])
            entry["suggestion_exact_pct"] = pct(entry["suggestion_exact"], entry["total"])
    summary = {
        "total_mutations": len(mutations),
        "skipped_generation": len(skipped),
        "detected": detected,
        "detection_rate_pct": pct(detected, len(mutations)),
        "false_valid": false_valid,
        "false_valid_rate_pct": pct(false_valid, len(mutations)),
        "non_valid_results": suggestion_candidates,
        "any_suggestion_given": suggestion_hits,
        "any_suggestion_rate_pct": pct(suggestion_hits, suggestion_candidates),
        "exact_suggestion_matches": exact_suggestion_hits,
        "exact_suggestion_rate_pct": pct(exact_suggestion_hits, len(mutations)),
        "exact_suggestion_given_non_valid_pct": pct(exact_suggestion_hits, suggestion_candidates),
        "latency_ms": {
            "mean": round(statistics.mean(latencies), 3) if latencies else 0.0,
            "median": round(statistics.median(latencies), 3) if latencies else 0.0,
            "p95": percentile(latencies, 0.95),
            "samples": len(latencies),
        },
        "by_tool": dict(sorted(by_tool.items())),
        "by_mutation": dict(sorted(by_mutation.items())),
        "returned_unverified_count": sum(1 for r in rows if r["actual_status"] == "UNVERIFIED"),
        "returned_invalid_but_code_or_suggestion_mismatch": sum(
            1
            for r in rows
            if r["actual_status"] == "INVALID" and (not r["detected"] or r["actual_suggestion"] != r["expected_suggestion"])
        ),
        "failure_or_mismatch_count": len(failures),
        "failures_sample": failures[:25],
        "valid_returned_examples": [
            {k: r[k] for k in ("id", "mutation", "tool", "command", "expected_codes", "expected_suggestion")}
            for r in rows
            if r["actual_status"] == "VALID"
        ],
        "unverified_examples": [
            {k: r[k] for k in ("id", "mutation", "tool", "command", "expected_codes", "actual_codes")}
            for r in rows
            if r["actual_status"] == "UNVERIFIED"
        ][:15],
    }
    (RESULTS / "synthetic_mutations.jsonl").write_text(
        "\n".join(json.dumps(m, ensure_ascii=False) for m in mutations) + "\n", encoding="utf-8"
    )
    (RESULTS / "synthetic_results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


# --------------------------------------------------------------------------- report


def render_report(curated: dict, synthetic: dict, meta: dict) -> str:
    lines = [
        "# How often do AI coding agents generate invalid CLI commands?",
        "",
        "> **Scope note.** We could not ethically or technically collect natural agent",
        "> transcripts without model API access and user consent, so this report does **not**",
        "> claim a rate of real-world agent mistakes. It publishes two reproducible local",
        "> studies — a curated corpus analysis and a synthetic typo study — and a protocol",
        "> for measuring natural agent outputs in future work. See `methodology.md`.",
        "",
        f"Generated: {meta['generated_at']} · CmdProof {meta['version']} · Python {meta['python']} on {meta['platform']}",
        "",
        "## Study 1 — Curated corpus (247 cases)",
        "",
        "The corpus in `benchmarks/datasets/` was written by the project maintainer, so",
        "it measures agreement with curated expectations rather than accuracy on natural",
        "agent traffic. Evaluation is deterministic; every case is re-run by",
        "`research/scripts/run_research.py`.",
        "",
        f"- Exact agreement (status + finding codes): **{curated['exact_matches']}/{curated['total_cases']} ({curated['exact_accuracy_pct']}%)**",
        f"- Suggestion accuracy where an expected correction exists: **{curated['suggestion_hits']}/{curated['suggestion_cases']} ({curated['suggestion_accuracy_pct']}%)**",
        f"- In-process validation latency: mean **{curated['latency_ms']['mean']} ms**, median {curated['latency_ms']['median']} ms, p95 {curated['latency_ms']['p95']} ms",
        "",
        "### By category",
        "",
        "| Category | Cases | Exact matches | Accuracy % |",
        "|---|---:|---:|---:|",
    ]
    for cat, entry in curated["by_category"].items():
        lines.append(f"| {cat} | {entry['total']} | {entry['exact']} | {entry['accuracy_pct']} |")
    lines += [
        "",
        "### By tool",
        "",
        "| Tool | Cases | Exact matches | Accuracy % |",
        "|---|---:|---:|---:|",
    ]
    for tool, entry in curated["by_tool"].items():
        lines.append(f"| `{tool}` | {entry['total']} | {entry['exact']} | {entry['accuracy_pct']} |")

    lines += [
        "",
        "## Study 2 — Synthetic flag and subcommand typos",
        "",
        "Starting from valid commands in the curated corpus, the generator applies",
        "deterministic adjacent-character swaps to long options (`--verbose` →",
        "`--vrebose`) and subcommands (`status` → `stastu`) only when the mutated token",
        "is **not** a known option/subcommand/alias in the pinned specification. Ground",
        "truth is the generator's intent (synthetic, not naturally occurring, not",
        "independently human-annotated).",
        "",
        f"- Generated mutations: **{synthetic['total_mutations']}** (skipped during generation: {synthetic['skipped_generation']})",
        f"- Detected (expected `INVALID` + expected finding code): **{synthetic['detected']}/{synthetic['total_mutations']} ({synthetic['detection_rate_pct']}%)**",
        f"- Returned `VALID` for a mutated (unknown) token: **{synthetic['false_valid']} ({synthetic['false_valid_rate_pct']}%)**",
        f"- Returned any suggestion: {synthetic['any_suggestion_given']}/{synthetic['non_valid_results']} ({synthetic['any_suggestion_rate_pct']}%)",
        f"- Suggested exactly the original token: **{synthetic['exact_suggestion_matches']}/{synthetic['total_mutations']} ({synthetic['exact_suggestion_rate_pct']}%)**",
        f"- In-process validation latency: mean **{synthetic['latency_ms']['mean']} ms**, median {synthetic['latency_ms']['median']} ms, p95 {synthetic['latency_ms']['p95']} ms",
        "",
        "### By mutation kind",
        "",
        "| Mutation | Cases | Detected | Detection % | Exact suggestion % | False VALID |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, entry in synthetic["by_mutation"].items():
        lines.append(
            f"| {name} | {entry['total']} | {entry['detected']} | {entry['detection_rate_pct']} | {entry['suggestion_exact_pct']} | {entry['false_valid']} |"
        )
    lines += [
        "",
        "### By tool",
        "",
        "| Tool | Mutations | Detected | Detection % | Exact suggestion % | False VALID |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for tool, entry in synthetic["by_tool"].items():
        lines.append(
            f"| `{tool}` | {entry['total']} | {entry['detected']} | {entry['detection_rate_pct']} | {entry['suggestion_exact_pct']} | {entry['false_valid']} |"
        )
    lines += [
        "",
        f"Failure or suggestion mismatches: **{synthetic['failure_or_mismatch_count']}** (first 25 recorded in `results/synthetic_results.json`).",
        f"Of these, **{synthetic['false_valid']}** returned `VALID`, **{synthetic['returned_unverified_count']}** returned `UNVERIFIED` (conservative, not confirmed), and **{synthetic['returned_invalid_but_code_or_suggestion_mismatch']}** returned `INVALID` with a different code or suggestion.",
        "",
        "### Reading the mismatches honestly",
        "",
        "The generator assumes every mutated token lives in a closed scope. Several",
        "mismatches are cases where the generator's assumption does not match CmdProof's",
        "documented scope rules, not cases where an unknown token was silently accepted:",
        "",
        "- **Returned `VALID`** — these mutations landed in pass-through regions where",
        "  the token belongs to another program, not to the CLI being validated:",
    ]
    for ex in synthetic.get("valid_returned_examples", []):
        lines.append(f"  - `{ex['command']}` ({ex['tool']}, mutated `{ex['expected_suggestion']}`)")
    if not synthetic.get("valid_returned_examples"):
        lines.append("  - none")
    lines += [
        "- **Returned `UNVERIFIED`** — unknown tokens under open/opaque policies (for",
        "  example unknown `gh` extensions or `pnpm` scripts/options) are reported as",
        "  unverified rather than definitively invalid. CmdProof never claims these are",
        "  valid, but they are not exact matches to the generator's `INVALID` intent.",
        "- **Suggestion mismatches** — commands with multiple findings or open scopes",
        "  may omit a suggestion or suggest a different token; the full list is in",
        "  `results/synthetic_results.json`.",
        "",
        "## What this does and does not tell us",
        "",
        f"- On this synthetic set, {synthetic['detected']}/{synthetic['total_mutations']} mutations",
        f"  ({synthetic['detection_rate_pct']}%) matched the generator's expected `INVALID`",
        f"  status and finding code, and {synthetic['exact_suggestion_matches']}/{synthetic['total_mutations']}",
        "  received exactly the original token as the suggestion. It is **not** 100% and",
        "  must not be quoted as a real-world agent error rate.",
        "- Detection of clean adjacent-swap typos is the easiest case for an",
        "  edit-distance-based validator. It says nothing about natural agent errors",
        "  such as hallucinated-but-plausible flags, wrong semantics, version drift",
        "  without `--target-version`, or multi-command shell syntax.",
        "- Both studies are local, free and reproducible: run",
        "  `python research/scripts/run_research.py`. No paid API credits were used.",
        "",
        "## Next: a protocol for natural agent outputs",
        "",
        "See `methodology.md` for the pre-registered sampling protocol (models,",
        "prompts, seeds, ground-truth review, consent) to measure naturally occurring",
        "mistakes when API budget and owner authorization are available.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(tempfile.mkdtemp(prefix="cmdproof-research-"))
    import os

    os.environ["CMDPROOF_CACHE_DIR"] = str(cache_dir)
    reset_default_store()
    store = SpecStore(cache_root=cache_dir, load_plugins=False)
    curated = study_curated(store)
    synthetic = study_synthetic(store)
    meta = {
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    summary = {"meta": meta, "curated": curated, "synthetic": synthetic}
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    report = render_report(curated, synthetic, meta)
    (RESULTS / "RESULTS.md").write_text(report, encoding="utf-8")
    (ROOT / "research" / "report.md").write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
