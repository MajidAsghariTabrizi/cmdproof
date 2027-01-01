# Static execution preflight — classification report

**Scope.** Measure how the static preflight classifier behaves on a curated
deterministic regression corpus (154 rows, 13 categories) built to cover the
execution shapes that break agent harnesses: persistent servers, background
children, inherited output handles, interactive TUI, stdin prompts, streaming
output, verbose builds, recursive scans, shell pipelines, timeout ambiguity and
process-tree cleanup, plus bounded controls and explicit abstention rows. After
an independent internal review, 18 adversarial regression rows were added
(wrapper option values matching the inner executable, `--flag=false`,
`-owide`, `-itd`, `-am`, any-drive Windows roots, `--version` position,
watch-mode test runners, `make -j 4`, loglevel parsing, prompt-capable HTTPS git).

**What was not done.** No corpus command was executed. The evaluator calls
`cmdproof.preflight.plan_command` only, which is verified by the test suite to
spawn no subprocesses (`tests/unit/test_preflight.py::test_preflight_never_executes_commands_or_scripts`).
The corpus is curated by the same author as the rule catalog; its metrics are a
regression signal, not an independent generalization estimate, and this report
makes no universal-detection claim.

## Corpus composition

| Category | Rows | Expected abstentions |
| --- | ---: | ---: |
| bounded_controls | 12 | 0 |
| persistent_servers | 22 | 0 |
| background_children | 8 | 0 |
| inherited_output_handles | 7 | 0 |
| interactive_tui | 18 | 0 |
| stdin_prompts | 11 | 2 |
| streaming_output | 11 | 0 |
| verbose_builds | 13 | 0 |
| recursive_scans | 15 | 0 |
| shell_pipelines | 7 | 7 |
| timeout_ambiguity | 7 | 1 |
| process_tree_cleanup | 8 | 0 |
| abstention | 15 | 15 |
| **Total** | **154** | **25 (16.23%)** |

Expected validity spans VALID (77), UNVERIFIED (68), INVALID (1) and
UNSUPPORTED (8) — validity is embedded unchanged and asserted separately from
the execution profile. 44 rows assert an expected confidence level (33 MEDIUM,
10 HIGH, 1 LOW).

## Measured results (`results.json`)

| Metric | Result |
| --- | --- |
| Exact 6-dimension profile matches | 154 / 154 (100.00%, `profile_accuracy` 1.0) |
| Command validity agreement | 154 / 154 (100.00%) |
| Confidence agreement (rows that assert it) | 44 / 44 |
| Risk-finding rows clean (required present, forbidden absent) | 154 / 154 |
| Required risk codes missing / forbidden codes present | 0 / 0 |
| Detection precision (non-abstain) | 1.0 (129 TP, 0 FP) |
| Recall on classifiable rows | 1.0 (129 TP, 0 FN) |
| False positives on expected-abstention rows | 0 / 25 = 0.0% |
| False negatives on classifiable rows | 0 / 129 = 0.0% |
| Observed all-UNKNOWN row rate | 16.23% (25/154) vs expected 16.23% |
| Unknown dimension-cell rate (6 dims × 154 rows) | 20.35% |
| Rows with at least one risk finding | 142 / 154 |

Definitions used by `evaluate.py`: a row is *predicted positive* when at least
one of its six profile dimensions is not `UNKNOWN`; an *expected abstention*
row expects all six dimensions to be `UNKNOWN`. Precision/recall/FP/FN are
computed on that detection split; exact profile accuracy is reported
separately. `unknown_rate` counts all-UNKNOWN rows only; the 20.35% cell rate
also captures partially known profiles such as `sudo apt-get update`
(interaction and mode known, the rest unknown).

## Cross-platform consistency

- **Broad recursive scans** (10 rows across POSIX `find`/`grep`/`rg` and
  Windows `cmd /c where /r`, `cmd /c dir /s`, PowerShell `Get-ChildItem -Recurse`,
  including a `D:\` root) produce a single decision shape on the four decision
  dimensions (`lifecycle=UNKNOWN`, `output=UNBOUNDED`, `recommended_mode=UNKNOWN`,
  `completion_strategy=UNKNOWN`): 10/10 rows match.
- **Local recursive scans** (5 rows across POSIX and Windows) produce a single
  decision shape (`LONG_RUNNING`, `HIGH_VOLUME`, `FOREGROUND`, `EXIT_CODE`):
  5/5 rows match.
- `cleanup_requirement` intentionally differs by platform: Windows shell
  searches are `PROCESS_TREE` (shell + compatibility child processes), POSIX
  `find`/`grep`/`rg` are `PROCESS_GROUP`. It is excluded from the cross-platform
  decision comparison and asserted per row.
- **Context line endings**: `package.json` rewritten to LF and CRLF produces
  byte-identical JSON profiles for 4/4 commands (`npm run dev`, `npm start`,
  `npm run watch`, `npm run typecheck`).

**Documented platform limitation.** The command parser is POSIX simple-command
only. Windows `cmd`/PowerShell commands are classified when they arrive as
simple tokens (no pipelines/loops); backslash paths in unquoted POSIX parsing
are treated as escapes, so the corpus uses `C:/` or quoted `'C:/'` forms for
PowerShell and relies on raw command text for the broad-root check on
`cmd /c where /r C:\ ...` / `D:\ ...`. Runner environment for this evaluation:
Windows 11, CPython 3.14.3, CmdProof source tree at the Mission 09 working tree.

## Notable behaviors verified by the corpus

- **Validity is independent of execution compatibility.** `pnpm dev` is
  `UNVERIFIED` by the validator yet resolves through `package.json` to a
  `PERSISTENT` server; `git show HEAD --no-stat` is `INVALID` yet still gets a
  `BOUNDED` profile; `npm run dev` without context is `VALID` yet abstains as
  `UNKNOWN` with `UNRESOLVED_SCRIPT`.
- **Abstention is explicit.** Unknown tools (`mytool --fast`), unmodelled
  tools (`pip install requests`), compound scripts (`tsc -b && vite build`),
  cyclic scripts, missing targets, compound shell syntax and watch-mode test
  runners (`react-scripts test`, `ng test`) all yield all-UNKNOWN profiles with
  the appropriate INFO/MEDIUM risk codes. Compound shell syntax emits
  `UNSUPPORTED_SHELL_SYNTAX` and not `UNKNOWN_BEHAVIOR`.
- **Risk derivation is conservative.** Persistent tree-spawning commands get
  `INHERITED_OUTPUT_HANDLE`; single-process streams/servers do not (forbidden
  codes asserted). A timeout wrapper only adds `TIMEOUT_AMBIGUITY` when the
  inner command is not bounded. Network git operations carry `MAY_PROMPT`.
- **Context matters.** `docker compose up --wait` completes by
  `HEALTH_CHECK` only when a compose file with a healthcheck is supplied;
  otherwise completion is `EXIT_CODE`. `npm start` resolves recursively
  (`npm run dev` → `vite --host`); `make -j 4 dev` resolves the target `dev`.
- **Review-driven edge cases** are guarded: wrapper values equal to the inner
  executable, combined `sudo -En`, `--detach=false`, `-owide` vs `-Aw`,
  `-itd`, `-ft`, `git commit -am`, `vite/tsc --version`, `python app.py --version`,
  `node app.js --watch` and `npm install --loglevel error`.

## Threats to validity / limitations

1. **Curated corpus.** Expectations were written by the rule author; 100% on
   this corpus shows internal consistency and guards regressions, not
   real-world accuracy. A held-out corpus authored by someone else would be
   needed for an independent estimate. An independent internal review found
   nine real misclassification defects (e.g. wrapper inner-argv, `-owide`,
   `--flag=false`, version-flag positions); those were fixed and added as
   regression rows, and two overclaims (HTTPS git non-interactive, watch-mode
   runners) were corrected in the rules/expectations.
2. **Rules are heuristics.** New tools/flags require catalog updates; anything
   unmodeled abstains. There is no runtime observation.
3. **Coverage boundary.** Compound shell syntax is out of parser scope and
   abstains; Windows shell pipelines are therefore unsupported.
4. **Harness guidance** is not measured here; it is documentation-derived
   advice (`HARNESS_COMPATIBILITY.md`).
