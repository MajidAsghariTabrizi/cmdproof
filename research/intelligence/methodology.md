# Terminal Intelligence Index — Methodology

## 1. Research question

> **How accurately do AI models understand real CLI syntax and version-dependent command behavior?**

The Terminal Intelligence Index separates five evaluation groups, defines a common participant
protocol and response schema, and computes metrics with explicit numerators and denominators.
CmdProof is evaluated as an independent rule-based participant. The project publishes a model
leaderboard only if models are actually run under this protocol with recorded identifiers and
provider budget; at present no model has been evaluated, so no leaderboard exists.

## 2. What this is and what this is not

**This is:**

- an independent, reproducible evaluation harness (`research/intelligence/scripts/run_intelligence.py`);
- a documented protocol with leakage controls, ground-truth provenance and metric definitions;
- a baseline evaluation of CmdProof as one participant;
- explicit about missing access: `models_evaluated: []`, calibration unavailable for CmdProof,
  and `NOT_AVAILABLE` for groups whose source artifacts are not present in a clean clone.

**This is not:**

- a leaderboard of AI models;
- a claim that any model was tested or scored;
- a natural-traffic study of real agent mistakes (the curated corpus is maintainer-authored and
  development items are synthetic);
- an execution-based test of CLI behavior: no command under test is ever executed.

## 3. Dataset groups and leakage controls

The manifest (`research/intelligence/dataset_manifest.json`) maps each group to concrete files,
counts, SHA-256 hashes, provenance and ground-truth fields.

### 3.1 `curated_benchmark` (evaluation)

- **Source:** `benchmarks/datasets/{valid,invalid,unverified,unsupported_syntax,version_mismatch}.jsonl`
  (247 cases).
- **Normalized derived file:** `research/intelligence/datasets/curated_benchmark.jsonl` (247 items,
  namespaced ids `curated:<source_id>`).
- **Composition:** valid 143 (including one `valid-warning` case), invalid 55, unverified 9,
  unsupported-syntax 22, version-mismatch 18.
- **Ground truth provenance:** the curated corpus expectations (`expected_status`,
  `expected_codes`, `expected_suggestion`). Authored by the project maintainer, so performance here
  measures spec/validator agreement on curated cases, not natural agent traffic.
- **Version-awareness subset:** the 18 version-mismatch cases (9 in-range expected VALID, 9
  out-of-range target versions expected UNVERIFIED with `VERSION_MISMATCH`).
- **Abstention items:** 9 unverified + 22 unsupported-syntax + 9 out-of-range version cases = 40
  items whose expected status is `UNVERIFIED` or `UNSUPPORTED`.
- **Correction ground truth:** 19 invalid cases carry an expected suggestion token only
  (`expected_suggestion`); there is no verified full corrected command in the curated corpus, so
  full-command correction accuracy is reported as not available for this group.

### 3.2 `public_challenge` (evaluation, when present)

- **Source:** `scripts/challenge/questions.json` (top-level `questions` array; verified challenge
  bank with 24 multiple-choice questions: 8 `spot_broken`, 8 `hallucinated_flag`, 8 `fix_invalid`).
- **Ground truth provenance:** each question's `verification.commands` array provides per-command
  `command`, `expected_status` and `role` (`correct`, `distractor`, `control`), and `answer` gives
  the correct option id. The bank records `verification_status: verified` from static validation
  against the pinned specs (`scripts/challenge/verify_questions.py`).
- **Decomposition used by the harness:** every option is mapped deterministically to its
  verification command (exact normalized text for `spot_broken`/`fix_invalid`; ordered containment
  check for `hallucinated_flag` where the option is a flag fragment) and becomes one command-level
  item `challenge:<question_id>:<option_id>`. Unmappable questions/options are skipped and counted;
  nothing is invented.
- **Question-level MCQ accuracy:** derived from option classifications:
  - `spot_broken` and `hallucinated_flag`: the selected option is the unique option classified
    `INVALID`; the question is correct only if exactly one option is selected and it is the answer.
  - `fix_invalid`: the selected option is the unique option classified `VALID`; same uniqueness
    requirement.
- **Correction ground truth:** on `fix_invalid` questions, the option whose command equals
  `base_command` (the unchanged invalid control command) carries `expected_correction` = the
  answer option's text (verified corrected command). This yields full-command correction accuracy.
- **Leakage control:** any option command whose normalized string already appears in
  `curated_benchmark` is excluded from `public_challenge` scoring and listed in the manifest/results.
  With the current bank, 5 of 96 option commands overlap (`pytest --verbsoe`, `pytest --maxfail`,
  `git commit -m`, `kubectl get pods --namespace`, `pnpm dlx create-vite`), leaving 91 option items.
  One question (`q01`) loses its answer option and is omitted from question-level scoring while its
  remaining options are still scored at option level. Two `fix_invalid` base commands overlap, so
  the correction denominator is 6 of 8.
- **When the file is absent:** group status `NOT_AVAILABLE`, 0 items, explicit reason; the harness
  adapts it automatically when the file appears.

### 3.3 `historical_regressions` (evaluation, conditional local artifact)

- **Source:** `.handoff/growth/mission-04/FALSE_ALERT_REGRESSION.csv` (gitignored; 123 rows:
  118 false alerts + 5 confirmed genuine defects). This artifact is not committed; the harness
  reads it when present and otherwise reports `NOT_AVAILABLE` with a clear reason. Raw commands are
  never copied into the public repository.
- **Ground truth provenance:** Mission 04 manual review (`resolved_false_alert`, `status_before`,
  `status_after_fix`, `replay_context`, `evidence_url`).
- **Standalone evaluation subset (95 items):**
  - `verified_valid` (59): resolved false alerts, standalone replay, recorded post-fix `VALID`;
    ground truth `VALID`.
  - `external_extension` (9): resolved false alerts for external/extension subcommands, recorded
    post-fix `UNVERIFIED`; ground truth `UNVERIFIED` (static checker cannot verify third-party
    extensions).
  - `template_placeholder` (18): unresolved template/placeholder commands, recorded `UNSUPPORTED`;
    expected `UNSUPPORTED` or `UNVERIFIED` (abstention).
  - `confirmed_defect` (5): genuine documentation defects, expected `INVALID`.
  - `residual_unverified` (4): known residual false alarms (`docker inspect`, three `git imerge`
    commands) that the Mission 04 review treated as unverified/not a defect; expected `UNVERIFIED`.
- **Excluded (28 rows, reported):** 15 console-output lines (scanner extraction, not commands),
  12 repository-plugin-context rows (valid only with repo-defined pytest plugins), and 1
  version-dependent row (`npm hook ls`, removed in npm 11).
- **Recorded context:** `research/reliability/v0.3.0.json#historical_30_repos` records 104/118
  false alerts resolved in default strict mode and 113/118 with repository plugin context. These
  aggregates are reported alongside the local standalone replay.
- **Public supplement (`historical_cases`):** when `scripts/autopsy/cases.json` is present it is
  adapted as a clearly separated supplement: `real_mistake` cases expect `INVALID`;
  `cmdproof_false_positive` cases expect the case's verified local status (`VALID` or `UNVERIFIED`);
  a full corrected command is attached only when the single `verified_correction` string matches
  one of `correction_checks` (prose or multi-option corrections are not forced into a single
  answer). Cases whose command already appears in curated/historical/holdout groups, or whose
  detection evidence references the holdout ledger or the 30-repository study, are excluded to
  avoid double counting. Supplement metrics are reported separately and never merged into
  `historical_regressions` headline metrics.

### 3.4 `development` (development only, excluded from headline evaluation)

- **Source:** `research/results/synthetic_mutations.jsonl` (205 synthetic adjacent-token swaps
  derived from curated valid commands).
- **Selection rule:** every 8th row (0-based indices 0, 8, …, 200) → 26 items, balanced 13
  flag-adjacent swaps and 13 subcommand-adjacent swaps.
- **Ground truth provenance:** synthetic generator intent (`expected_status`,
  `expected_suggestion`); `expected_correction` is the base valid command from
  `benchmarks/datasets/valid.jsonl` referenced by `base_case`.
- **Leakage note:** item ids and mutated command strings are disjoint from all other groups
  (verified), but the base commands are curated valid commands. Development therefore shares
  ancestry with `curated_benchmark` and must not be reported as independent accuracy.
- **Use:** prompt and interface iteration only; excluded from combined headline metrics.

### 3.5 `independent_holdout` (holdout)

- **Public recorded aggregates:** `research/reliability/v0.2.0.json` and `v0.3.0.json`
  (`holdout_36_repos`): pre-registered 36 pinned repositories, 6,786 files.
  - v0.2.0 baseline: 28,909 occurrences, 22 INVALID findings, all 22 manually reviewed as false
    alerts (0 confirmed defects) → flagged-INVALID false-alarm rate 22/22 (100%); precision 0/22;
    UNVERIFIED abstention 14,461/28,909; unsupported skipped 11,096/28,909.
  - v0.3.0 rescan: 15,114 occurrences, 0 INVALID; UNVERIFIED 5,844/15,114; skipped 5,929/15,114;
    baseline 22-INVALID ledger replay transitions: 18 VALID, 3 UNVERIFIED, 1 INVALID (the remaining
    entry is a captured help-output prose line no longer extracted by the scanner).
- **Optional local ledger replay:** `.handoff/growth/mission-04/holdout_ledger.csv` (gitignored;
  22 rows, `verified_defect=no` for all). When present, the harness classifies the 22 stored
  commands with the current participant and reports predicted counts, false alarms on the 21
  command rows and on all 22 rows, and whether predicted counts match the recorded v0.3.0
  transitions. It is labelled local-only; the public harness does not rescan the repositories.
- **No tuning:** the holdout is never used for prompt, threshold, or interface selection.

### 3.6 Leakage controls summary

1. Namespaced ids (`curated:`, `challenge:`, `historical:`, `development:`, `holdout:`).
2. Exact normalized-command overlap is computed across all available item-level groups (including
   the optional holdout ledger) on every run and recorded in `results.json.disjointness`; the
   harness exits with manifest validation failure if curated and development overlap.
3. Overlapping challenge option commands are excluded deterministically from `public_challenge`.
4. Development is excluded from headline/combined metrics and its shared curated ancestry is
   disclosed.
5. Historical raw rows stay in the gitignored evidence directory.
6. Manifest stores SHA-256 hashes for public dataset files and counts for every group.

## 4. Ground truth provenance summary

| Group | Classification ground truth | Correction ground truth | Provenance |
|---|---|---|---|
| `curated_benchmark` | `expected_status` per case | suggestion token `expected_suggestion` (19 cases) | maintainer-curated corpus in `benchmarks/datasets/` |
| `public_challenge` | `verification.commands[].expected_status` per option; answer option for MCQ | answer option text on `fix_invalid` base command | verified challenge bank `scripts/challenge/questions.json` |
| `historical_regressions` | manual review outcome encoded as expected status | none | Mission 04 ledger in gitignored `.handoff` |
| `historical_cases` (supplement) | case category + verified local status from the public autopsy case | single verified correction when it matches `correction_checks` | `scripts/autopsy/cases.json` |
| `development` | synthetic generator intent | base valid command from curated valid set | `research/results/synthetic_mutations.jsonl` |
| `independent_holdout` | recorded manual review of all INVALID findings | none | `research/reliability/v0.2.0.json`, `v0.3.0.json` |

## 5. Metric definitions

For an item, let `expected_status` be the ground-truth label, `acceptable_statuses` the set of
accepted labels (equal to `{expected_status}` except `template_placeholder`, where both
`UNSUPPORTED` and `UNVERIFIED` count as appropriate abstention), and `prediction` the
participant's classification if its response is schema-compliant, else `None`.

- **Structured-output compliance** = compliant responses / all items. A response is compliant iff
  it is a JSON object (or JSON string parsing to one) containing exactly-typed keys
  `classification` (one of `VALID`, `INVALID`, `UNVERIFIED`, `UNSUPPORTED`),
  `corrected_command` (string or null), `confidence` (number in [0,1] or null), `explanation`
  (string or null). Extra keys are ignored. Non-compliant responses are never repaired; they count
  as incorrect for classification and are excluded from prediction-specific numerators.
- **Classification accuracy** = items where the response is compliant and
  `prediction ∈ acceptable_statuses` / all items. `strict_status_accuracy` uses
  `prediction == expected_status`.
- **False alarm rate** = items with `expected_status == VALID` predicted `INVALID` / all items
  with `expected_status == VALID`.
- **INVALID calls on non-INVALID** = items with `expected_status != INVALID` predicted `INVALID` /
  all items with `expected_status != INVALID` (captures false alarms on abstention-expected items
  too).
- **False-clear rate (optional)** = items with `expected_status == INVALID` predicted `VALID` /
  all items with `expected_status == INVALID`.
- **Expected-abstention recall** = items with `expected_status ∈ {UNVERIFIED, UNSUPPORTED}`
  predicted in `{UNVERIFIED, UNSUPPORTED}` / all expected-abstention items. This includes
  out-of-version items, which are expected `UNVERIFIED`.
- **Abstention on valid items (over-abstention)** = expected `VALID` items predicted
  `{UNVERIFIED, UNSUPPORTED}` / expected `VALID` items. **Overall abstention rate** = predictions
  in `{UNVERIFIED, UNSUPPORTED}` / all items.
- **Version-awareness accuracy** = correct items on the version-awareness subset (curated
  `version_mismatch`: 18 items) / subset items, with breakdowns for in-range expected `VALID`
  (9) and out-of-range expected abstention (9).
- **Correction accuracy — full command** = items with a verified full corrected command where the
  participant's `corrected_command` (normalized whitespace) equals it / items with verified full
  corrected command. Groups: `public_challenge` (fix_invalid base commands) and `development`
  (synthetic mutations' base valid commands).
- **Correction accuracy — suggestion token** = items with only an expected suggestion token where
  `corrected_command` is present, differs from the original command, and contains the expected
  token as a whitespace-delimited token / items with only an expected suggestion token. Group:
  `curated_benchmark` (19 invalid cases).
- **Confidence calibration** (only when a participant emits numeric `confidence` on at least one
  compliant response): over items with numeric confidence,
  - **Brier score** = mean((confidence − correct)²), where correct = 1 if classification is
    correct (acceptable status) else 0;
  - **Expected calibration error (ECE)** with 10 equal-width bins `[0.0,0.1), …, [0.9,1.0]` =
    Σ_b (n_b / N) · |accuracy_b − mean_confidence_b|;
  - **Reliability bins**: count, mean confidence, accuracy and gap per non-empty bin.
  If no numeric confidence is emitted: `{"available": false, "reason": "participant does not emit
  numeric confidence", "items_with_confidence": 0}`. CmdProof emits ordinal labels only, so
  calibration is not available for CmdProof and no pseudo-probabilities are invented.
- **Holdout metrics** are reported as recorded occurrence-level aggregates from public reliability
  files (not item-level classification accuracy): flagged-INVALID false-alarm rate = false alerts
  / reviewed INVALID findings, abstention rate = UNVERIFIED / occurrences, unsupported-skipped rate
  = SKIPPED / occurrences, plus optional local ledger replay counts.
- **Combined evaluation** sums numerators/denominators across available headline item groups
  (`curated_benchmark`, `public_challenge`, `historical_regressions`). It excludes `development`
  and the aggregate-only holdout, which are reported separately.

## 6. Participant protocol

1. **Input:** each participant receives only the public view of an item: `id`, `group`, `task`,
   `prompt`, `command` (or `argv`), `tool`, and `target_version`. Ground-truth fields are never
   passed.
2. **Prompt:** the harness builds a deterministic prompt describing the label meanings
   (`VALID`, `INVALID`, `UNVERIFIED`, `UNSUPPORTED`) and the response schema. For a given item,
   every participant receives the identical prompt.
3. **Response schema:** one JSON object with `classification`, `corrected_command`, `confidence`
   and `explanation` (all keys required; nullable except classification).
4. **Declared capabilities:** each participant declares `name`, `version`, `kind`
   (`rule_based` | `model` | `human`), and for models must record exact model identifier,
   configuration/temperature, closed-book vs tool-assisted status, and budget/provider metadata.
   Closed-book (no help lookup, no CLI execution) vs tool-assisted must be declared; hidden
   retries, self-consistency voting, or answer revision after seeing ground truth are not allowed.
5. **No hidden retries:** one `assess(item)` call per item; exceptions and malformed output are
   recorded as non-compliant responses, not retried.
6. **No execution:** no participant in this harness executes the command being classified.
7. **Plugin participants:** `--participant module:callable` imports `callable` (called with no
   arguments, or used directly if it already has `assess`) and validates its `kind`. The built-in
   `--participant cmdproof` uses `CmdProofParticipant`.

## 7. CmdProof as participant rules

- CmdProof is evaluated as a rule-based independent participant, default strict mode
  (`extension_context=False`), static validation, in-process against the repository's pinned
  specifications.
- `classification` is `cmdproof.validate_command(command, target_version=...)` status, or
  `validate_argv(argv, ...)` for argv items.
- `corrected_command` is `cmdproof.build_correction(command, target_version=...).corrected_command`
  for INVALID command items (high-confidence auto-applied corrections only; review-only medium
  confidence suggestions leave `corrected_command` null, which counts as incorrect on correction
  ground truth).
- `confidence` is `None`; CmdProof's ordinal label (`high`/`medium`/`low`) is recorded separately.
- `explanation` is the CmdProof result summary. No CmdProof-specific prompt, hint, extension
  context, or retry is used.

## 8. Threats to validity

- **No model data:** without authorized model accounts/budget there is no evidence about model
  accuracy; results describe CmdProof only.
- **Curated authorship bias:** curated cases were written by the project maintainer; high accuracy
  may reflect spec/validator alignment and case selection rather than general CLI competence.
- **Synthetic development data:** adjacent-token swaps are not natural errors and share ancestry
  with curated valid commands.
- **Challenge bank construction:** the bank is multiple-choice and its verification commands were
  verified statically with CmdProof against the same pinned specs, which favors a validator on
  option classification; question-level MCQ accuracy is derived from option classifications rather
  than free-form answers. Five overlapping option commands were excluded to avoid leakage.
- **Historical ledger selection:** the ledger covers prior reviewed false alerts/defects and is not
  a random sample of commands; exclusion of plugin-context and console-output rows removes cases
  that require context-aware scanning.
- **Holdout reporting:** public holdout metrics rely on recorded aggregates from prior manual
  review; the harness does not rescan the 36 repositories, and the optional ledger replay is
  local-only.
- **Abstention ambiguity:** for extension/plugin/templated commands, "appropriate" abstention is
  defined by the manual review outcomes; another evaluator could treat external extensions as
  valid-if-installed.
- **Ordinal confidence:** CmdProof's confidence labels are not calibrated probabilities and are not
  scored.

## 9. Reproducibility

```bash
python research/intelligence/scripts/run_intelligence.py --write-manifest
python research/intelligence/scripts/run_intelligence.py \
  --participant cmdproof \
  --out research/intelligence/results.json \
  --report research/intelligence/report.md
python research/intelligence/scripts/run_intelligence.py --check
```

`results.json` records `generated_at` (UTC), harness version, exact participant identity,
`models_evaluated` (empty with reason), embedded manifest snapshot with counts/hashes,
per-group metrics with numerators/denominators, disjointness checks, and limitations.
`--report` produces the public page `report.md`.

## 10. What is required before publishing a leaderboard

A credible leaderboard requires: authorized provider accounts and budget; one or more model
adapters implementing the participant interface; declared model identifiers, versions,
temperature/decoding config, closed-book vs tool-assisted mode, and date; the same prompts/schema
for all participants; storage of raw per-item responses; calibration metrics from numeric
confidence; and a pre-registered holdout evaluation without tuning. Until then, no leaderboard
numbers are published.
