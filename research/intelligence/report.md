# Terminal Intelligence Index

> Independent evaluation harness and baseline for how accurately AI systems understand real CLI syntax and version-dependent command behavior.

Generated: 2026-12-31T21:03:35Z · Harness v1.0.0 · Participant: `cmdproof` 0.3.1 (rule_based)

## Research question

How accurately do AI models understand real CLI syntax and version-dependent command behavior?

## What this is — and what it is not

This is a reproducible evaluation harness and an honest baseline run. It evaluates **CmdProof as an independent participant** (rule-based) on clearly separated dataset groups. It is **not** an AI model leaderboard: no AI model was run because no authorized model API accounts or budget were available in this mission. No model outputs, scores or rankings were fabricated.

Full protocol, metric definitions and threats to validity: [methodology.md](https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/intelligence/methodology.md).

## Methodology summary

- **Groups are separated and disjoint by item id and command string where per-item data exists.** Development is derived from synthetic mutations and is excluded from headline evaluation.
- **Ground truth is authoritative and traceable:** curated case expectations, challenge answers when present, manual review outcomes for historical regressions, and recorded manual-review aggregates for the independent holdout.
- **Same protocol for every participant:** identical prompts and a required JSON schema with `classification`, `corrected_command`, `confidence` and `explanation`. Malformed responses are counted as non-compliant and incorrect; they are never silently repaired.
- **No hidden retries, no execution of validated commands, no tuning on holdout.**
- **Every metric is printed with explicit numerators and denominators.**

## Dataset groups

| Group | Role | Items / scope | Provenance | Status |
|---|---|---:|---|---|
| `curated_benchmark` | Evaluation | 247 cases | `benchmarks/datasets/*.jsonl` (curated corpus) | available |
| `public_challenge` | Evaluation | 23/24 questions scored, 91 option items (5 overlap items excluded) | `scripts/challenge/questions.json` | available |
| `historical_regressions` | Evaluation (conditional local) | 95 evaluated / 123 source rows | `.handoff/growth/mission-04/FALSE_ALERT_REGRESSION.csv` (gitignored) | available_local |
| `development` | Development only | 26 synthetic mutations | `research/results/synthetic_mutations.jsonl` (every 8th row) | available |
| `independent_holdout` | Holdout | 36 repositories, 6,786 files (recorded aggregates) | `research/reliability/v0.2.0.json`, `v0.3.0.json` | available |

Disjointness check (ids and normalized command strings): **no overlap found** across all checked per-item groups.

Leakage control applied to `public_challenge`: 5 option items whose commands also appear in `curated_benchmark` were excluded from challenge scoring (`git commit -m`, `kubectl get pods --namespace`, `pnpm dlx create-vite`, `pytest --maxfail`, `pytest --verbsoe`). 1 question(s) were affected at question-level, including 1 whose answer option was excluded; those questions are omitted from question-level scoring while their non-overlapping options remain in option-level scoring. 3 of the excluded items belong to `fix_invalid` questions, reducing the full-command correction denominator accordingly.

## CmdProof as an independent participant

Participant identity: `cmdproof` version `0.3.1`, kind `rule_based`. Default strict mode, static validation, no repository extension context. Evaluation is in-process against the repository's pinned specifications.

### Classification and abstention

| Group | Items | Correct classification | False alarm rate (VALID→INVALID) | INVALID calls on non-INVALID | Expected-abstention recall | Structured-output compliance |
|---|---:|---:|---:|---:|---:|---:|
| `curated_benchmark` | 247 | 247/247 (100.0%) | 0/152 (0.0%) | 0/192 (0.0%) | 40/40 (100.0%) | 247/247 (100.0%) |
| `public_challenge` | 91 | 91/91 (100.0%) | 0/55 (0.0%) | 0/57 (0.0%) | 2/2 (100.0%) | 91/91 (100.0%) |
| `historical_regressions` | 95 | 91/95 (95.8%) | 0/59 (0.0%) | 4/90 (4.4%) | 27/31 (87.1%) | 95/95 (100.0%) |
| `development (not headline)` | 26 | 17/26 (65.4%) | N/A (no VALID items) | N/A (0/0) | N/A (no abstention items) | 26/26 (100.0%) |

False alarm rate is the share of ground-truth VALID items classified INVALID. INVALID calls on non-INVALID is the share of all non-INVALID ground-truth items (VALID + abstention) classified INVALID. Full breakdowns by subset (including false-clear rate) are in `results.json`.

### Public challenge (question-level accuracy)

Each multiple-choice question was decomposed into one command item per option (ground truth from `verification.commands`). Question-level accuracy is derived from option classifications: `spot_broken` and `hallucinated_flag` require the unique INVALID option to equal the answer; `fix_invalid` requires the unique VALID option to equal the answer.

| Question type | Questions | Correct | Accuracy |
|---|---:|---:|---:|
| `fix_invalid` | 8 | 8 | 8/8 (100.0%) |
| `hallucinated_flag` | 8 | 8 | 8/8 (100.0%) |
| `spot_broken` | 7 | 7 | 7/7 (100.0%) |
| **All** | **23** | **23** | **23/23 (100.0%)** |

### Curated benchmark by subset

| Subset | Items | Correct | Accuracy | Predicted counts |
|---|---:|---:|---:|---|
| `valid` | 143 | 143 | 143/143 (100.0%) | VALID=143 |
| `invalid` | 55 | 55 | 55/55 (100.0%) | INVALID=55 |
| `unverified` | 9 | 9 | 9/9 (100.0%) | UNVERIFIED=9 |
| `unsupported_syntax` | 22 | 22 | 22/22 (100.0%) | UNSUPPORTED=22 |
| `version_mismatch` | 18 | 18 | 18/18 (100.0%) | VALID=9, UNVERIFIED=9 |

### Version awareness

- Curated version-mismatch subset: **18/18 correct**.
- In-range target versions expected VALID: **9/9**; out-of-range target versions expected abstention (VERSION_MISMATCH): **9/9**.

### Correction accuracy

| Group | Full-command correction (verified corrected command) | Suggestion-token correction |
|---|---:|---:|
| `curated_benchmark` | N/A (no ground truth) | 16/19 (84.2%) |
| `public_challenge` | 1/6 (16.7%) | N/A (no ground truth) |
| `historical_regressions` | N/A (no ground truth) | N/A (no ground truth) |
| `development (not headline)` | 13/26 (50.0%) | N/A (no ground truth) |

Full-command correction compares the participant's `corrected_command` with a verified corrected command (the answer option on `fix_invalid` challenge items and the base valid command on development items). Curated cases carry only an expected suggestion token; token correction requires the corrected command to differ from the original and contain the expected token. A missing or unchanged correction counts as incorrect.

### Confidence calibration

- **Not available for CmdProof:** participant does not emit numeric confidence. CmdProof returns ordinal confidence labels (`high`/`medium`/`low`), not calibrated probabilities. The harness computes Brier score, 10-bin ECE and reliability bins for any participant that emits numeric confidence.

### Structured output compliance

- `curated_benchmark`: **247/247 (100.0%)** responses parseable against the required schema.
- `public_challenge`: **91/91 (100.0%)** responses parseable against the required schema.
- `historical_regressions`: **95/95 (100.0%)** responses parseable against the required schema.
- `development (not headline)`: **26/26 (100.0%)** responses parseable against the required schema.
- `independent_holdout` local ledger replay: **22/22 (100.0%)** responses parseable.

## Independent holdout (recorded aggregates)

The pre-registered holdout covers 36 pinned repositories and 6,786 files. This harness does not rescan the repositories; it reports the recorded, manually reviewed aggregates.

| Metric | v0.2.0 baseline | v0.3.0 rescan |
|---|---:|---:|
| Occurrences | 28909 | 15114 |
| INVALID findings | 22 | 0 |
| Reviewed INVALID / confirmed defects | 22 / 0 | 0 / 0 |
| Flagged-INVALID false-alarm rate (false alerts / reviewed INVALID) | 22/22 (100.0%) | N/A (0/0) |
| UNVERIFIED abstention rate (UNVERIFIED / occurrences) | 14461/28909 (50.0%) | 5844/15114 (38.7%) |
| Unsupported-syntax skipped rate (SKIPPED / occurrences) | 11096/28909 (38.4%) | 5929/15114 (39.2%) |
| Baseline 22-INVALID ledger replay transitions | — | VALID 18, UNVERIFIED 3, INVALID 1 (not extracted in rescan: 1) |

Local ledger replay (gitignored `.handoff` evidence, current participant): **22 rows**, 21 command rows + 1 prose row. Predicted counts: VALID=18, INVALID=1, UNVERIFIED=3. False-alarm rate on command rows: 0/21 (0.0%); on all ledger rows: 1/22 (4.5%); VALID on command rows: 18/21 (85.7%); recorded v0.3.0 ledger-transition match: yes.

## Historical regression evidence

Standalone replay of the retained local regression ledger: **95 evaluated items** (excluded: 28; details in `results.json`).

| Subset | Items | Correct | Accuracy |
|---|---:|---:|---:|
| `confirmed_defect` | 5 | 5 | 5/5 (100.0%) |
| `external_extension` | 9 | 9 | 9/9 (100.0%) |
| `residual_unverified` | 4 | 0 | 0/4 (0.0%) |
| `template_placeholder` | 18 | 18 | 18/18 (100.0%) |
| `verified_valid` | 59 | 59 | 59/59 (100.0%) |

Overall: correct **91/95 (95.8%)**; false-alarm rate on verified-VALID items **0/59 (0.0%)**; INVALID calls on non-INVALID items **4/90 (4.4%)**; expected-abstention recall **27/31 (87.1%)**.

The ledger source is gitignored local evidence; a clean public clone without it reports this group as NOT_AVAILABLE and relies on the recorded aggregate below.

Recorded aggregate (`research/reliability/v0.3.0.json`): 104/118 historical false alerts resolved in default strict mode (88.1%); 113/118 with repository plugin context (95.8%).

Public autopsy cases supplement (`scripts/autopsy/cases.json`): 8 cases present, 2 non-duplicate real-mistake case(s) evaluated, 6 excluded because they are already tracked by the holdout or historical 30-repository study. Classification accuracy on the supplement: **2/2 (100.0%)**; structured-output compliance 2/2 (100.0%). Supplement metrics are reported separately and are not merged into the headline historical_regressions totals.

## What could not be evaluated

- **AI models: NONE evaluated (0).** No authorized model API accounts or budget were available in this mission. No model calls were made and no model outputs were generated.
- **Leaderboard: none published.** A leaderboard would require running one or more models under this exact protocol with recorded model identifiers, configuration and provider budget.
- **Calibration for CmdProof: not computable** because CmdProof emits ordinal labels, not numeric probabilities.
- **Full 36-repository holdout rescan: not run here**; recorded aggregates are reported instead.

## Reproduction

```bash
python research/intelligence/scripts/run_intelligence.py \
  --participant cmdproof \
  --out research/intelligence/results.json \
  --report research/intelligence/report.md
```

Validate the manifest and dataset file hashes without running a participant:

```bash
python research/intelligence/scripts/run_intelligence.py --check
```

## Limitations

- No model API accounts or budget were authorized for this mission, so no AI models were evaluated and no leaderboard is published.
- curated_benchmark is maintainer-authored; 100% agreement measures spec/validator consistency on curated cases, not accuracy on natural agent traffic.
- development items are synthetic mutations derived from curated valid commands and are excluded from headline evaluation.
- public_challenge is included only when scripts/challenge/questions.json exists; otherwise it is reported NOT_AVAILABLE.
- historical_regressions reads a gitignored local evidence ledger when present; otherwise it is reported NOT_AVAILABLE (recorded aggregate context from research/reliability remains available).
- independent_holdout uses recorded aggregates from public research/reliability files; the full 36-repository rescan is not reproduced by this harness.
- CmdProof emits ordinal confidence labels (high/medium/low), not numeric probabilities, so calibration metrics are reported as not available for CmdProof.

