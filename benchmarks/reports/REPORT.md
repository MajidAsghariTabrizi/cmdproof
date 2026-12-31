# CmdProof benchmark report

- Generated: 2026-12-31T20:59:29+00:00
- CmdProof version: 0.3.1
- Environment: Python 3.14.3 on Windows-11-10.0.22631-SP0
- Dataset: 247 cases in `benchmarks/datasets/`

## Accuracy

| Metric | Value |
|---|---|
| status_accuracy_pct | 100.0 |
| exact_match_accuracy_pct | 100.0 |
| invalid_detection_precision_pct | 100.0 |
| invalid_detection_recall_pct | 100.0 |
| invalid_detection_f1_pct | 100.0 |
| false_positive_rate_pct | 0.0 |
| false_positive_count | 0 |
| false_negative_count | 0 |
| suggestion_accuracy_pct | 100.0 |

### By category

| Category | Total | Correct | Accuracy % |
|---|---|---|---|
| valid | 142 | 142 | 100.0 |
| valid-warning | 1 | 1 | 100.0 |
| invalid | 55 | 55 | 100.0 |
| unverified | 9 | 9 | 100.0 |
| version | 18 | 18 | 100.0 |
| unsupported-syntax | 22 | 22 | 100.0 |

## False positives / negatives

- False positives (not INVALID expected, INVALID returned): **0**
- False negatives (INVALID expected, not INVALID returned): **0**

## Latency

### In-process validation (warm store)

| mean ms | median ms | p95 ms | max ms | samples |
|---|---|---|---|---|
| 0.513 | 0.326 | 1.49 | 28.894 | 3705 |

Mean per tool (ms): docker=0.593, gh=0.379, git=0.448, kubectl=0.442, npm=0.716, pnpm=0.539, pytest=0.806, python=0.335, python3=0.337, shell=0.012, unknown=1.639, uv=0.532, wrapper=0.297

### Cache effect (fresh store vs warm store)

- Cold first validation mean: 9.683 ms
- Warm second validation mean: 0.671 ms
- Speedup: 14.4x

### CLI process wall time

- `cmdproof check` as a new Python process: mean 426.9 ms (min 350.0 ms over 5 runs). Python interpreter startup dominates this number.

### Repository scan

- Fixture `benchmarks/fixtures/sample_repo`: 49.35 ms, files scanned 7, counts {'occurrences': 22, 'valid': 9, 'invalid': 9, 'unverified': 0, 'skipped_sensitive': 1, 'skipped_unsupported_syntax': 4, 'skipped_builtin': 4}

## Interpretation

- The benchmark measures agreement with the curated expectations in `benchmarks/datasets/`, plus latency and cache behaviour. It does not prove correctness for CLIs or commands outside the dataset.
- False positives and false negatives are listed above rather than hidden behind a single aggregate number.
- No number in this report is hand-written; re-run `python scripts/run_benchmarks.py` to regenerate it.
