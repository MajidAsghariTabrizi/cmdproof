# Sources and provenance

This evaluation project uses repository-local evidence only. No external benchmark numbers or
community submissions are cited, and no external URLs are referenced in the report. All numbers
in `results.json`, `report.md` and `README.md` are computed by
`research/intelligence/scripts/run_intelligence.py` from the files below.

## Internal data sources

| Source path | Used for | Notes |
|---|---|---|
| `benchmarks/datasets/valid.jsonl` | `curated_benchmark` (143 cases) | Maintainer-authored curated corpus |
| `benchmarks/datasets/invalid.jsonl` | `curated_benchmark` (55 cases; 19 suggestion tokens) | Maintainer-authored curated corpus |
| `benchmarks/datasets/unverified.jsonl` | `curated_benchmark` (9 cases) | Maintainer-authored curated corpus |
| `benchmarks/datasets/unsupported_syntax.jsonl` | `curated_benchmark` (22 cases) | Maintainer-authored curated corpus |
| `benchmarks/datasets/version_mismatch.jsonl` | `curated_benchmark` (18 cases) | Version-awareness subset with `target_version` |
| `scripts/challenge/questions.json` | `public_challenge` | Verified challenge bank (24 multiple-choice questions; option ground truth in `verification.commands`) |
| `scripts/autopsy/cases.json` | `historical_cases` supplement | Public verified command autopsy cases; duplicate cases already tracked by other groups are excluded from scoring |
| `scripts/challenge/verify_questions.py` | Challenge bank verification | Static verification script shipped by the challenge-bank author |
| `research/results/synthetic_mutations.jsonl` | `development` (every 8th row → 26 items) | Synthetic adjacent-token swaps; not natural traffic |
| `research/results/synthetic_results.json` | Context for synthetic study | Historical CmdProof 0.2.0 synthetic study results |
| `.handoff/growth/mission-04/FALSE_ALERT_REGRESSION.csv` | `historical_regressions` (runtime-optional) | Gitignored local evidence; 123 reviewed rows; raw rows are never copied into the public repository |
| `.handoff/growth/mission-04/holdout_ledger.csv` | `independent_holdout` optional local ledger replay | Gitignored local evidence; 22 reviewed false-alert rows |
| `.handoff/growth/mission-04/HOLDOUT_EVALUATION.json` | Reference metadata for holdout | Gitignored; preregistration and recorded evaluation |
| `research/reliability/v0.2.0.json` | Holdout baseline + historical aggregate context | Public recorded reliability metrics |
| `research/reliability/v0.3.0.json` | Holdout rescan + historical aggregate context | Public recorded reliability metrics |
| `research/real-world/results.json` | Background real-world study reference | Public Mission 03 study results |

## Derived files written by the harness

| Derived path | Built from | Count |
|---|---|---:|
| `research/intelligence/datasets/curated_benchmark.jsonl` | `benchmarks/datasets/*.jsonl` | 247 |
| `research/intelligence/datasets/development.jsonl` | `research/results/synthetic_mutations.jsonl` (indices 0, 8, …, 200) | 26 |
| `research/intelligence/dataset_manifest.json` | All groups | 5 groups |
| `research/intelligence/results.json` | Harness run | per-participant metrics |
| `research/intelligence/report.md` | Rendered from `results.json` | public page |

## External sources

None cited. No external standards, papers, leaderboards, or community submissions are referenced
or represented as controlled evaluation results. The holdout repository list and upstream evidence
URLs originate from the repository's own prior studies and are not re-fetched by this harness.
