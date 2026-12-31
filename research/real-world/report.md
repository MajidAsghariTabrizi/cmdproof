# State of CLI Command Reliability in Open Source

**A pinned-snapshot field study of documentation commands with CmdProof 0.2.0**  
Study date: 2026-12-31 (UTC) · CmdProof 0.2.0 · Real-world arm of CmdProof research (Mission 03, Phase C)

> **Ownership disclosure.** This study is authored and maintained by the CmdProof maintainer. It evaluates CmdProof on third-party documentation and reports negative results about CmdProof as prominently as positive ones. Nothing was posted, opened, or modified in any scanned repository for this study; the two docker/cli fixes referenced below were submitted separately as public PRs before this study was assembled.

## Executive summary

- **30 open-source repositories** were pinned to a single commit SHA (the HEAD observed on 2026-12-31 UTC) and their documentation trees were scanned statically with CmdProof 0.2.0. All 14,086 scanned files and **28,386 extracted command occurrences** (18,924 unique normalized commands) were observed; no extracted command was executed.
- Raw CmdProof statuses: **5,643 VALID**, **122 INVALID**, **14,575 UNVERIFIED**, **8,046 skipped as unsupported syntax**. Under the transparent classifier: VALID 5,643 · INVALID 109 · UNVERIFIED 565 · UNSUPPORTED 8,046 · PLACEHOLDER 8 · VERSION_DEPENDENT 5 · OUT_OF_SCOPE 14,010.
- **Every one of the 122 INVALID occurrences was manually reviewed.** Only **4 (3.28%) were genuine documentation errors**; **118 (96.72%) were false positives** caused mainly by CmdProof specification gaps, parser limitations and scanner extraction artifacts.
- Including one genuine error that CmdProof only surfaced as UNVERIFIED, the study verifies **5 erroneous command occurrences in 3 files across 2 repositories** (3 distinct documentation fixes). Two fixes are public docker/cli PRs (#7670, #7671); one (kubernetes/website) was source-verified but is not submitted because a prior PR was closed.
- CmdProof emitted a suggestion on 32 of 122 INVALID occurrences; among the 4 confirmed INVALID occurrences, 3 carried the correct suggestion (`plugin`) and 1 did not.
- Scanning is cheap: mean 0.702 s per repository (median 0.494 s, p95 1.805 s) on this machine; the bottleneck is **spec precision, not runtime**.

**Bottom line for people who never install CmdProof:** real documentation errors exist and are findable statically, but a `--help`-derived CLI validator run over real documentation produces a large majority of false alarms. Treat INVALID as a lead to verify, never as proof, and do not infer an error rate for open-source documentation from this non-random sample.

## What this study is — and what it is not

CmdProof is a local-first type checker for terminal commands: it validates a command against version-aware CLI specifications without executing it. This report is the **real-world, observational arm** of its evidence base, and is deliberately kept separate from the other two arms:

| Arm | Data | What it measures |
|---|---|---|
| Curated | 247 maintainer-written cases (`research/results/RESULTS.md`, Study 1) | Agreement with curated expectations (247/247 exact; 19/19 suggestions) — not real-world traffic |
| Synthetic | 205 deterministic typo mutations of curated valid commands (Study 2) | Sensitivity to adjacent-character typos in a controlled corpus — not naturally occurring errors |
| **Real-world (this report)** | **30 pinned open-source repositories, fenced docs scanned as-is** | **What happens when CmdProof meets unmodified third-party documentation** |

This study does **not** claim a universal documentation error rate, does not claim CmdProof is the first or only tool of its kind, and makes no claim about AI-generated commands. The sample is purposive and small; the maintainer is the only rater.

## Methodology (summary — full detail in [methodology.md](methodology.md))

1. **Sampling frame and selection.** Starting from the 206 repositories in `.handoff/growth/TARGET_REPOSITORIES.csv`, 30 docs-heavy repositories were selected with a mix of ecosystems (docker, kubernetes, git, npm, python, gh, AI developer tools). Repositories were pinned to the HEAD commit SHA observed on 2026-12-31 UTC. Clones were shallow, blob-filtered and sparse (docs trees only). `repos.json` records every SHA, date and scanned path.
2. **Static scanning.** Each pinned snapshot was scanned with `cmdproof scan --policy warn --format json --exclude tests/ --exclude vendor/ --exclude node_modules/` over its documentation paths. Extracted commands were never executed. 28 repositories were scanned natively. Two docs formats CmdProof cannot parse natively were converted locally with line-mapped adapters: pytest's reStructuredText code-blocks (38 files converted, shell-ish blocks only) and tldr's inline-code pages for supported CLIs (448 pages converted to fenced bash blocks).
3. **Deduplication.** Commands were normalized (whitespace collapsed) for unique-command counts across and within repositories; occurrence counts remain the primary unit because the same erroneous line repeated in several files is several documentation defects to fix.
4. **Classification.** `reproduce.py` classifies every occurrence as VALID, INVALID, UNVERIFIED, UNSUPPORTED, PLACEHOLDER, VERSION_DEPENDENT or OUT_OF_SCOPE using explicit rules (status + supported-executable + placeholder-in-rejected-token + version-drift table). UNVERIFIED occurrences whose executable is one of CmdProof's supported CLIs stay UNVERIFIED; unknown tools become OUT_OF_SCOPE.
5. **Verification.** Every raw INVALID occurrence was manually checked against upstream CLI help/source at the pinned commit (or an installed CLI of the same major version) and assigned one verdict: CONFIRMED_INVALID, SPEC_GAP, PARSER_LIMITATION, PLACEHOLDER, VERSION_DEPENDENT, OUT_OF_SCOPE, INTENTIONAL_EXAMPLE, or UNVERIFIED_NOT_DEFECT. Corrected commands for confirmed defects were re-validated with `cmdproof check` (static validation, never execution).
6. **Reporting ethics.** Negative and unverified findings are reported only in aggregate; repositories are named only for verified, constructive examples. The examples below were selected for clarity, not at random.

## Aggregate results

![Command classification across 30 pinned repositories](charts/command-classification.svg)

| Measure | Value |
|---|---:|
| Repositories sampled / pinned | 30 / 30 |
| Files scanned (sum over repos) | 14,086 |
| Commands extracted (occurrences) | 28,386 |
| Unique normalized commands | 18,924 |
| Raw CmdProof VALID / INVALID / UNVERIFIED / skipped | 5,643 / 122 / 14,575 / 8,046 |
| Classifier: VALID / INVALID / UNVERIFIED / UNSUPPORTED | 5,643 / 109 / 565 / 8,046 |
| Classifier: PLACEHOLDER / VERSION_DEPENDENT / OUT_OF_SCOPE | 8 / 5 / 14,010 |
| INVALID occurrences manually reviewed | 122 |
| → confirmed genuine documentation errors | 4 (3.28%) |
| → false positives | 118 (96.72%) |
| Additional genuine error found from UNVERIFIED output | 1 |
| Total verified erroneous command occurrences at pinned commits | 5 (3 files, 2 repos, 3 distinct fixes) |
| Scan time per repo (mean / median / p95 / max) | 0.702 s / 0.494 s / 1.805 s / 2.304 s |

### What the 122 INVALID hypotheses turned out to be

![Manual verification of CmdProof INVALID hypotheses](charts/invalid-verdicts.svg)

| Verdict | Occurrences | Share of INVALID | Meaning |
|---|---:|---:|---|
| SPEC_GAP | 54 | 44.3% | Valid command rejected because CmdProof's pinned spec omits a hidden/deprecated flag, alias, global/persistent flag, boolean `=value` form, or (for compose/uv) a valid subcommand option. |
| OUT_OF_SCOPE | 25 | 20.5% | Context-dependent command outside the built-in spec: third-party git subcommands, gh extensions, project pytest plugin options, PowerShell syntax. |
| PARSER_LIMITATION | 17 | 13.9% | Scanner or parser artifact: console output lines parsed as commands, SCP-like URL mis-parse, dash-prefixed option value. |
| PLACEHOLDER | 8 | 6.6% | Rejected token is a documentation template token (`{{...}}`). |
| INTENTIONAL_EXAMPLE | 8 | 6.6% | pytest docs define the option in an accompanying example `conftest.py`; valid in context. |
| VERSION_DEPENDENT | 5 | 4.1% | Option exists in a newer CLI than CmdProof's spec (pytest `--max-warnings`), or command was removed in the pinned CLI but the page flags it deprecated (npm `hook`). |
| CONFIRMED_INVALID | 4 | 3.3% | Genuine documentation error verified against upstream source. |
| UNVERIFIED_NOT_DEFECT | 1 | 0.8% | Ambiguous editorial usage (bare `docker inspect` as a 'display help' example); not counted as a defect. |

A practical reading: the dominant failure mode is **specification incompleteness** (54 occurrences, 44.3% of INVALID), followed by **contexts CmdProof cannot know** (25, 20.5%) and **scanner/parser artifacts** (17, 13.9%). Only 4 occurrences (3.3%) were genuine errors in the pinned snapshots.

### False positives and false negatives, stated honestly

- **Precision of INVALID on this sample:** 4/122 occurrences = **3.28%** (occurrence-weighted, all INVALID inspected). The complement, 96.72%, is the observed false-positive share of INVALID flags in this sample.
- **False negatives are not estimated.** CmdProof returned UNVERIFIED for most extracted commands (many are unsupported tools). An opportunistic review of docker/cli's UNVERIFIED output found the `image_rm.md` defect; UNVERIFIED output was not exhaustively reviewed, so recall is unknown and likely above zero.
- **Coverage limits:** 565 occurrences were commands for CmdProof's supported CLIs that it could not resolve (for example `git abort` / third-party git subcommands, `docker buildx`, `pnpm --filter` before a script, `kubectl create secret docker-registry` with unusual flag values, `gh event listen`). These are neither confirmed valid nor invalid and are the largest source of potential missed defects.

## Tool-by-tool breakdown

![Raw CmdProof status by supported CLI](charts/per-tool-status.svg)

Supported-CLI commands only (first token is one of CmdProof's nine spec'd executables). Counts are occurrences; INVALID includes spec-gap false positives.

| Tool | Occurrences | Unique | VALID | INVALID raw | UNVERIFIED | Skipped/unsupported | Verified genuine |
|---|---:|---:|---:|---:|---:|---:|---:|
| `git` | 1,341 | 1,165 | 644 | 18 | 351 | 328 | 0 |
| `docker` | 1,535 | 1,219 | 1,166 | 16 | 80 | 273 | 4 |
| `kubectl` | 2,272 | 1,874 | 1,831 | 14 | 37 | 390 | 1 |
| `gh` | 346 | 319 | 111 | 13 | 34 | 188 | 0 |
| `npm` | 996 | 643 | 813 | 15 | 12 | 156 | 0 |
| `pnpm` | 125 | 86 | 58 | 2 | 47 | 18 | 0 |
| `uv` | 669 | 537 | 606 | 19 | 0 | 44 | 0 |
| `pytest` | 272 | 209 | 246 | 19 | 0 | 7 | 0 |
| `python` | 201 | 168 | 153 | 0 | 4 | 44 | 0 |

Observations:

- `kubectl` and `docker` had the most supported-CLI commands; the only two repositories with confirmed errors were docker/cli and kubernetes/website. docker/cli's 18 INVALID occurrences break down as 3 confirmed defects, 9 spec gaps (hidden `--net` alias, `docker port` optional argument, `docker run --help`, boolean `--rm=false`) and 6 console-output artifacts (`Git commit:` lines).
- `kubectl` INVALID findings were dominated by boolean `=value` syntax (`--namespaced=true`, `--embed-certs=true`, `--watch=true`, `--show-events=true`) that CmdProof's spec rejects even though kubectl accepts it; one finding (`--cpu-percent=80%`) was genuine.
- `git` INVALID findings were spec gaps, parser limitations, placeholders, third-party subcommands, or one source-line artifact; none were genuine documentation errors.
- `gh` findings were dominated by the `gh aw` extension (8 occurrences) and `--repo`, a persistent flag that gh accepts after subcommands (4 occurrences).
- `pytest` findings were entirely docs-defined example plugin options, third-party plugin options, or one version-drift option; none were genuine errors.
- `uv`, `npm`, `pnpm` findings were templates, removed/deprecated commands, aliases/shorthands, hidden flags or console output; no genuine errors in those pinned documentation trees.

## Verified examples (selected for clarity)

All five verified erroneous command occurrences at the pinned commits are listed below. They are the complete set of genuine defects found, not a random sample.

### 1. `docker plugins set` → `docker plugin set` (docker/cli, 3 occurrences; CmdProof detected as INVALID)

- **Pinned commit:** `0fd480722286da80ac4d4210f56102c5b9100efe` (2026-12-30)
- **File:** `docs/reference/commandline/plugin_set.md` lines 97, 117, 137 (plus two blockquote notes at lines 105 and 126 that the scanner does not extract)
- **What the docs said:** `$ docker plugins set myplugin mymount.source=/bar` (and two similar examples).
- **Problem:** Docker has `docker plugin set` (singular); `docker plugins` is not a command, so all five examples fail to parse.
- **CmdProof 0.2.0 output:** `INVALID · UNKNOWN_SUBCOMMAND · unknown subcommand 'plugins' for 'docker' · suggestion: plugin (high confidence)`
- **Correction:** `docker plugin set myplugin mymount.source=/bar` — validated `VALID` by `cmdproof check`.
- **Evidence:** [pinned file](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/docs/reference/commandline/plugin_set.md#L97) · [plugin set command definition](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/cli/command/plugin/set.go) · [public PR #7670](https://github.com/docker/cli/pull/7670) (open as of 2026-12-31)

### 2. `docker image --platform ...` → `docker image rm --platform ...` (docker/cli, 1 occurrence; CmdProof status UNVERIFIED — partial detection)

- **Pinned commit:** `0fd480722286da80ac4d4210f56102c5b9100efe`
- **File:** `docs/reference/commandline/image_rm.md` line 157
- **What the docs said:** `$ docker image --platform=linux/amd64,linux/ppc64le --force alpine`, followed by `Deleted: sha256:...` output.
- **Problem:** The `rm` subcommand is missing; the parent `image` command accepts no arguments and defines no `--platform`/`--force` flags. Every other `--platform` example in the same section uses `docker image rm`.
- **CmdProof 0.2.0 output:** `UNVERIFIED` (UNVERIFIED_COMMAND), not INVALID. The defect was confirmed by manual review of UNVERIFIED output, then checked against source.
- **Correction:** `docker image rm --platform=linux/amd64,linux/ppc64le --force alpine` — validated `VALID` by `cmdproof check`.
- **Evidence:** [pinned file](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/docs/reference/commandline/image_rm.md#L157) · [parent image command](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/cli/command/image/cmd.go) · [public PR #7671](https://github.com/docker/cli/pull/7671) (open as of 2026-12-31)

### 3. `kubectl autoscale ... --cpu-percent=80%` → `--cpu=80%` (kubernetes/website, 1 occurrence; CmdProof detected as INVALID)

- **Pinned commit:** `0a7f2183b754f8252dbf1e2161837d6ecc1dd067`
- **File:** `content/en/docs/concepts/workloads/controllers/deployment.md` line 652
- **What the docs said:** `kubectl autoscale deployment/nginx-deployment --min=10 --max=15 --cpu-percent=80%`
- **Problem:** `kubectl autoscale` has no `--cpu-percent` flag; the target utilization option is `--cpu`.
- **CmdProof 0.2.0 output:** `INVALID · UNKNOWN_OPTION · unknown option '--cpu-percent' for 'kubectl autoscale'` (no suggestion).
- **Correction:** `kubectl autoscale deployment/nginx-deployment --min=10 --max=15 --cpu=80%` — validated `VALID` by `cmdproof check`.
- **Evidence:** [pinned file](https://github.com/kubernetes/website/blob/0a7f2183b754f8252dbf1e2161837d6ecc1dd067/content/en/docs/concepts/workloads/controllers/deployment.md#L652) · [kubectl autoscale flags](https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/autoscale/autoscale.go) · prior public PR [#56780](https://github.com/kubernetes/website/pull/56780) was closed unmerged; no new PR was opened for this study.

### Notable CmdProof gaps found along the way (internal follow-ups, not upstream bugs)

- **Hidden/deprecated flags and aliases:** `uv` `--preview`, `--preview-features`, `--no-editable`, `--upgrade-package`, `--constraint`/`--build-constraint`/`--override` (aliases), `--require-build-hashes`; `docker compose build --force-rm` (hidden, deprecated); `docker run --net` (hidden alias); `git ls-remote --heads`, `git gc --no-prune`, `git notes append --message`, `git notes add -f -m`; `kubectl proxy --accept-hosts`.
- **Global/persistent flags after subcommands:** `gh pr list --repo`, `gh pr create --repo`; `uv run --preview`; these are valid in current gh/uv but absent from CmdProof's subcommand specs.
- **Boolean `=value` syntax:** `kubectl api-resources --namespaced=true|false`, `kubectl config set-credentials --embed-certs=true`, `kubectl rollout status --watch=true`, `kubectl describe pods --show-events=true`, `docker build --rm=false`; these are valid pflag/argparse forms that CmdProof rejects.
- **Repeatable options / composite values:** `uv version --bump patch --bump dev=66463664` is documented in uv and exercised by uv's own tests, but CmdProof reports `INVALID_OPTION_VALUE` + `DUPLICATE_CONFLICT`.
- **Buildx flags on `docker build`:** `--progress plain` and `--load` are accepted by modern Docker's buildx-backed `docker build`; CmdProof's docker build spec reflects the legacy builder.
- **Scanner extraction of console output:** `Git commit:`, `npm ERR!`, `npm notice`, `Deleted: sha256:...`, table rows and provenance lines are parsed as commands (mostly UNVERIFIED, sometimes INVALID). This inflates UNVERIFIED noise and caused 15 of the 17 parser-artifact false positives.
- **UNVERIFIED noise for supported tools:** commands such as `git abort`, `docker buildx bake`, `pnpm --filter ... run`, `gh environment` return UNVERIFIED_COMMAND even though their first token is a supported tool; the spec resolver apparently cannot map them to a subcommand spec.

## Limitations

- Non-random, docs-heavy sample from a growth target list; results do not estimate a universal documentation error rate.
- CmdProof 0.2.0 specs are --help-derived and omit hidden/deprecated flags, aliases, global/persistent flags after subcommands, plugin/extension options, and boolean =value syntax; most INVALID findings are false positives from these gaps.
- Manual verification is occurrence-level and was done once by the maintainer (single rater, not blinded).
- False-negative rate is unknown; UNVERIFIED commands were not exhaustively reviewed.
- tldr and pytest use local, line-mapped format adapters because CmdProof does not natively parse inline-code pages or reStructuredText; adapted counts are not directly comparable to native Markdown scans.
- Repositories pinned at 2026-12-31 UTC HEAD; upstream docs and PR states can change after that date.
- The pinned docker/cli clone used for the final numbers is upstream master 0fd4807 (a previous local commit containing the image_rm fix was discarded during QA).

In particular: **do not read 3.3% as a precision estimate for CmdProof in general**. It is the observed result on a non-random, docs-heavy, 30-repository sample, using `--help`-derived 0.2.0 specifications and a single rater. It is, however, direct evidence that INVALID findings must be verified before being reported to maintainers.

## Attribution and non-shaming note

Documentation errors are normal wear in fast-moving open-source projects. Unverified and negative findings (the 118 false positives and the large UNVERIFIED bucket) are therefore reported only in aggregate, without naming the affected repositories; per-repository counts exist only in `results.json` and the internal findings ledger for auditability. The three verified examples are named because they were checked against source at the pinned commit and are presented constructively; CmdProof's own specification gaps are reported with equal prominence. No maintainer was contacted or publicly mentioned for the negative findings, and no PR or issue was opened for this study.

## Reproducing this study

```bash
# 1. Reuse existing cached clones (no network, never executes scanned commands)
python research/real-world/reproduce.py --from-cache

# 2. Fresh reproduction: fetch pinned SHAs into a work directory, then scan and rebuild everything
python research/real-world/reproduce.py --workdir /tmp/m03-realworld --out-dir research/real-world
```

- Pinned snapshots live in [`repos.json`](repos.json): 30 repositories, commit SHAs, commit dates, scanned documentation paths and adapter type. `tldr-pages/tldr` and `pytest-dev/pytest` are converted locally with line-mapped adapters because CmdProof 0.2.0 does not parse inline-code pages or `.rst`.
- The script uses Python's standard library plus `git` and a CmdProof 0.2.0 console executable (`--cmdproof PATH` or `CMDPROOF_BIN`); it regenerates `results.json`, `charts/*.svg`, `report.md`, `.handoff/growth/mission-03/REAL_WORLD_FINDINGS.csv` and the scan evidence under `.handoff/growth/mission-03/EVIDENCE/real-world/`.
- Fresh fetching requires GitHub network access; `--from-cache` uses pre-existing clones in `%TEMP%/opencode/m03-research/` and `%TEMP%/opencode/growth-contrib/` (or directories passed via `--cache-root`).
- **Safety:** reproduce.py never runs any command extracted from a scanned repository. It only invokes `git`, the CmdProof scanner/checker, and local file processing. The only commands CmdProof `check` validates are the corrected documentation commands for confirmed defects.
- Runtime with existing clones is under a minute on the study machine (30 repositories, mean scan time 0.702 s). Fresh cloning adds network time.

## Files and data

- [`results.json`](results.json) — machine-readable results: totals, classification counts, per-tool and per-repo summaries, latency, verification ledger summary, verified findings and limitations.
- [`methodology.md`](methodology.md) — selection criteria, classifier rules, verification protocol, biases and threats to validity.
- [`charts/command-classification.svg`](charts/command-classification.svg), [`charts/invalid-verdicts.svg`](charts/invalid-verdicts.svg), [`charts/per-tool-status.svg`](charts/per-tool-status.svg) — hand-generated SVG charts built from the measured data.
- `.handoff/growth/mission-03/REAL_WORLD_FINDINGS.csv` — one row per INVALID occurrence (all 122) plus the verified UNVERIFIED finding, with before/after validation, evidence URL, verdict and notes.
- `.handoff/growth/mission-03/EVIDENCE/real-world/` — raw per-repository scan JSON and scan metadata.

