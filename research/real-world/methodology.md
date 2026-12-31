# Methodology — State of CLI Command Reliability in Open Source

Study date: 2026-12-31 (UTC) · CmdProof 0.2.0 · Real-world arm of Mission 03 (Phase C)
Companion files: [`report.md`](report.md), [`results.json`](results.json), [`reproduce.py`](reproduce.py), [`repos.json`](repos.json)

## 1. Research questions

1. When CmdProof 0.2.0 is run statically over unmodified documentation from real open-source projects, what commands does it extract and how do they classify (VALID / INVALID / UNVERIFIED / UNSUPPORTED / PLACEHOLDER / VERSION_DEPENDENT / OUT_OF_SCOPE)?
2. What share of CmdProof `INVALID` findings are genuine documentation errors after checking against authoritative CLI source/help at the repo's pinned commit, and what kinds of false positives dominate?
3. What concrete documentation errors, if any, can be verified and corrected with evidence, and how should they be reported constructively?
4. What does the exercise reveal about CmdProof's own specification and scanner limitations?

This is an observational, diagnostic study of one tool on real documentation. It is **not** a random-sample prevalence estimate of documentation errors, and it makes no claim about AI-generated agent traffic (that is a separate, protocol-only arm of the research programme).

## 2. Sampling

**Frame.** All 206 repositories in `.handoff/growth/TARGET_REPOSITORIES.csv` (growth mission target list). The frame itself is purposive (developer-tool, AI-agent and CLI-centric open-source projects), not a random sample of GitHub.

**Selection criteria (in order):**

1. Repository appears in `TARGET_REPOSITORIES.csv`.
2. Publicly cloneable and has a substantive documentation tree (docs-heavy) after sparse checkout — in practice at least ~13 Markdown/MDX documentation files, or a high-density CLI corpus requiring a documented format adapter (`tldr-pages/tldr` pages, `pytest-dev/pytest` RST docs).
3. Documentation is plausibly about one or more CLIs supported by CmdProof 0.2.0 (`git`, `docker`, `kubectl`, `gh`, `npm`, `pnpm`, `uv`, `pytest`, `python`), and/or includes fenced shell/console examples that CmdProof can extract.
4. README-only repositories and repositories with very large versioned doc trees (e.g. 50k+ MDX files, ~700 MB) were excluded to keep runtime bounded; caveat: this favors smaller doc trees.

**Result:** 30 repositories (28 native Markdown/MDX trees + 2 adapted corpora). Thirteen were pre-existing clones from the earlier contributions sweep (reused cache); 17 were newly cloned for this study. The sample mixes container/kubernetes/infrastructure docs (`docker/cli`, `docker/compose`, `kubernetes/website`, `aquasecurity/trivy`), package/build tools (`npm/cli`, `astral-sh/uv`, `go-task/task`, `supabase/cli`), git/GitHub tooling (`cli/cli`, `goreleaser/goreleaser`, `renovatebot/renovate`, `SWE-bench`, `SWE-agent/*`), Python tooling (`pytest`, `huggingface/*`, `pydantic-ai`, `docling`, `vllm`), CLI cheatsheets (`tldr`), and AI coding-agent documentation (`cline`, `gemini-cli`, `qwen-code`, `goose`, `openai/codex`).

**Pinning.** Each repository was pinned to the HEAD commit SHA of its default branch at scan time on 2026-12-31 UTC. Clones are shallow (`--depth 1`), blob-filtered (`--filter=blob:none`) and sparse (docs paths only). `repos.json` records repository, URL, full SHA, commit date, scanned paths and adapter. One QA correction was applied: a local commit in the docker/cli working clone (an unpublished local application of PR #7671) was discarded and the clone reset to upstream `master` (`0fd48072…`), so all reported numbers use upstream snapshots only.

**Bias and representativeness.** The sample is not random, not stratified by language/ecosystem size, and over-represents repos already prioritized by the growth list. It deliberately over-samples docs-heavy projects where commands are plentiful. Results describe *this sample only*; they must not be presented as a universal error rate for open-source documentation or for CLI commands generally.

### Pinned repositories

| Repository | Commit SHA | Commit date | Scanned documentation scope |
|---|---|---|---|
| `aaif-goose/goose` | `250d77def390b48065d22aa8841e1404361b69d8` | 2026-12-24T16:35:10Z | `documentation`, `README.md`, `CONTRIBUTING.md` |
| `apache/superset` | `98690af7bfc274fe0a2254460cc0e40b0134202d` | 2026-12-31T06:31:12-08:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `aquasecurity/trivy` | `acbef9ad6efb213b8e1851a54dc71d1418af9c92` | 2026-12-30T10:00:07Z | `docs`, `README.md`, `CONTRIBUTING.md` |
| `astral-sh/uv` | `26bb5c78b06c26b55bf29f766eeb5ab703ad0f1d` | 2026-12-23T22:58:52-05:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `cli/cli` | `fea3a83c6647560cbab9245ac8c3056a7c78e646` | 2026-12-30T09:55:23-05:00 | `docs`, `README.md` |
| `cline/cline` | `9989d14323e87ca176c90916100e9437751b9129` | 2026-12-16T11:26:01-08:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `docker/cli` | `0fd480722286da80ac4d4210f56102c5b9100efe` | 2026-12-30T09:20:28+01:00 | `docs`, `man`, `README.md`, `CONTRIBUTING.md` |
| `docker/compose` | `051fa5e1c71ba3e3e97d99b890c2620ef40b4f0c` | 2026-12-18T14:56:47+01:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `docling-project/docling` | `543dd3db7955d24830fad382de9ccba7e4dfa36c` | 2026-12-31T15:44:17+01:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `go-task/task` | `4c185856d69ca9924e9d7340b9aa2489a62ee4fe` | 2026-12-25T16:36:43+01:00 | `website`, `README.md` |
| `google-gemini/gemini-cli` | `4b0312ccb8e66991d2d927894b1baf2eaf4c3268` | 2026-12-30T17:43:15-05:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `goreleaser/goreleaser` | `700336b7da3b063d596d6b7fd29ec7e128d1155a` | 2026-12-31T13:10:53Z | `www`, `README.md`, `CONTRIBUTING.md` |
| `huggingface/huggingface_hub` | `65088f072f2a8bffa1e95ede6918bcebbcd741de` | 2026-12-31T10:36:25+01:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `huggingface/smolagents` | `e31bf18292d54d7708759a6b026f88f7cf06b6cc` | 2026-12-24T09:07:40+01:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `kubernetes/website` | `0a7f2183b754f8252dbf1e2161837d6ecc1dd067` | 2026-12-31T15:04:22Z | `content/en/docs`, `README.md`, `CONTRIBUTING.md` |
| `langgenius/dify` | `fb80c51c13c98d4cfe8633a3cfaa1cd8967867dc` | 2026-12-31T05:11:08Z | `docs`, `README.md`, `CONTRIBUTING.md` |
| `npm/cli` | `7acc37758c66bd6c7fb04d80e21b61c2e886a71a` | 2026-12-16T17:32:12-08:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `pydantic/pydantic-ai` | `89b3fac60bb227f6222f7f096e770dbc0b277875` | 2026-12-31T09:55:09Z | `docs`, `README.md`, `CONTRIBUTING.md` |
| `QwenLM/qwen-code` | `2c2907a15cf9b97f0fe8e8f82cba9c55f3b423ae` | 2026-12-31T23:23:57+08:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `renovatebot/renovate` | `11cc7e46057e8f55bfcd8088864f6505c0a2fa2c` | 2026-12-31T15:24:34Z | `docs`, `README.md` |
| `starship/starship` | `b979ef7aacca527904716ebac3cc5fb047abbe9e` | 2026-12-31T16:15:07+01:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `supabase/cli` | `20733943da7f35ccafcc878981d01fbaf1c3455d` | 2026-12-31T08:33:53Z | `docs`, `README.md`, `CONTRIBUTING.md` |
| `SWE-agent/mini-swe-agent` | `eea7bc9f9c5eed05a176203c4eb8734c95d26e1e` | 2026-12-18T23:49:01+01:00 | `docs`, `README.md` |
| `SWE-agent/SWE-agent` | `3ea751c087f32b16e039a2233dd6eefecef325d5` | 2026-07-16T11:21:18-04:00 | `docs`, `README.md`, `CONTRIBUTING.md` |
| `SWE-bench/SWE-bench` | `02e7a74ffd0b707aab73d203fe87bdc7c76afc8e` | 2026-09-02T01:50:34Z | `docs`, `README.md` |
| `vllm-project/vllm` | `471a75da991d85a0beef836836b3bd62e3cb162c` | 2026-12-31T08:44:55-06:00 | `docs`, `README.md` |
| `openai/codex` | `cfbdbdcc4a6308425c91e70d30fca332f1bdd530` | 2026-12-28T16:19:28Z | `docs`, `README.md` |
| `EleutherAI/lm-evaluation-harness` | `65a25f43a712bceced763bcb2a1e31e16936253f` | 2026-12-21T19:44:08+05:00 | `docs`, `README.md` |
| `pytest-dev/pytest` | `653e9c293291b41b9681f814cdfd15bae43b9cfa` | 2026-12-29T18:39:11Z | `doc/en` (reStructuredText; local adapter) |
| `tldr-pages/tldr` | `da6387bb381128e914f2ac09100e2bc46d1a6970` | 2026-12-31T14:06:03+02:00 | `pages/` (inline-code pages; local adapter) |

## 3. Static scanning protocol

For each pinned clone, with the repository root as `--root`:

```
cmdproof scan --policy warn --format json \
  --exclude tests/ --exclude vendor/ --exclude node_modules/ \
  --root <clone> <docs paths...>
```

- Tool: CmdProof 0.2.0 console executable (installed in an isolated release venv; `--version` verified as `0.2.0` before the run).
- Included paths per repo are listed in `repos.json` (docs trees plus `README.md` / `CONTRIBUTING.md` when present).
- **No extracted command was executed, and no third-party script was run.** CmdProof is a static validator; only `git` (clone/fetch/sparse-checkout), `cmdproof scan`, `cmdproof check` (for the four corrected confirmed-INVALID commands), and local Python file processing were invoked.
- Raw per-repository scan outputs are stored at `.handoff/growth/mission-03/EVIDENCE/real-world/scans/<repo>.json`; timings and counts in `scan_meta.json`.

### Format adapters (disclosed preprocessing)

CmdProof 0.2.0 extracts only fenced code blocks from Markdown/MDX (plus shell, Dockerfile, Makefile/compose, GitHub Actions/GitLab CI files). Two selected corpora are not natively parseable:

- **tldr-pages/tldr**: pages encode commands as inline backtick lines. `reproduce.py` builds a local synthetic tree (`tldr-synth`): for each `pages/**/*.md` with at least one inline command whose executable is in CmdProof's supported set, all such commands are written into one fenced `bash` block, with a generated-line → original-line map. 448 pages → 2,077 occurrences produced. The pinned repository is not modified.
- **pytest-dev/pytest**: documentation is reStructuredText. `reproduce.py` walks `doc/en/**/*.rst`, extracts `.. code-block::` / `.. code::` / `.. sourcecode::` directives whose language is shell-like (`bash`, `sh`, `shell`, `zsh`, `console`, `shellsession`, `sh-session`, `terminal`) or text-like (`text`, `pytest`, `output`, empty → treated as `console`), emits fenced blocks with a line map, and skips non-shell blocks (Python/JSON/YAML/etc.). 38 RST files → 2,583 occurrences produced. This is an approximate adapter; counts are not directly comparable to native Markdown scans.

Adapted occurrences are labelled `"source": "markdown (tldr-adapter)"` / `"markdown (rst-adapter)"` and `adapted_source` in the scan JSON.

## 4. Deduplication and normalization

- "Occurrence" = one command extracted from one location (`file`, `line`) by the scanner. Occurrences are the primary unit for classification and verification because each repeated erroneous line is a separate place to fix.
- "Unique command" = whitespace-normalized command string (`\s+` → single space, trimmed). Unique counts are reported globally across all 30 repositories and per repository; repeats across repos are intentionally collapsed only in the unique view.
- Results: 28,386 occurrences, 18,924 unique normalized commands globally (14,086 scanned files; the sum of per-repo unique counts exceeds the global unique count by 340 cross-repo repeats).

## 5. Transparent classifier (implemented in `reproduce.py`)

Every occurrence receives exactly one class; the rules are ordered and deterministic:

| Order | Class | Rule |
|---:|---|---|
| 1 | `UNSUPPORTED` | Scanner skipped the occurrence (`status` null / `skipped_reason = unsupported-syntax`), e.g. usage templates (`docker run [OPTIONS] IMAGE`) or unsupported shell syntax. |
| 2 | `VALID` | CmdProof status `VALID`. |
| 3 | `UNVERIFIED` | CmdProof status `UNVERIFIED` and the first executable token is one of CmdProof's supported CLIs (`git`, `docker`, `kubectl`, `gh`, `npm`, `pnpm`, `uv`, `pytest`, `python`/`python3`). |
| 4 | `OUT_OF_SCOPE` | CmdProof status `UNVERIFIED` and the executable is outside the supported CLI set (e.g. `curl`, `echo`, `make`, `cargo`). |
| 5 | `PLACEHOLDER` | CmdProof status `INVALID` where `{...}` template syntax appears in the rejected token/message, in the value of an `INVALID_OPTION_VALUE` finding, or as the missing value for `MISSING_OPTION_VALUE`/`MISSING_REQUIRED_ARGUMENT`. |
| 6 | `VERSION_DEPENDENT` | CmdProof status `INVALID` and a transparent version-drift rule matches: pytest `--max-warnings` (present in pytest 9.2 dev docs vs CmdProof spec 9.0.2); tldr `npm hook` (removed in npm 11; page marks command deprecated / npm v10). |
| 7 | `INVALID` | All remaining CmdProof `INVALID` occurrences: a hypothesis that must be verified before being called a documentation error. |

Counts: 5,643 VALID · 109 INVALID hypotheses · 565 UNVERIFIED · 8,046 UNSUPPORTED · 8 PLACEHOLDER · 5 VERSION_DEPENDENT · 14,010 OUT_OF_SCOPE. Raw CmdProof statuses: VALID 5,643, INVALID 122, UNVERIFIED 14,575, skipped 8,046.

## 6. Manual verification protocol

Every raw CmdProof `INVALID` occurrence (122 occurrences; 112 unique normalized commands) was treated as a hypothesis and reviewed against authoritative sources at the pinned commit:

- upstream CLI source/command definitions in the scanned repository when the repo is the CLI itself (e.g. `docker/cli` Cobra commands, `uv` clap definitions, `npm/cli` docs/source, `pytest` source), or upstream docs for that CLI version;
- locally installed CLIs for spot checks where the installed version matches the pinned CLI generation (`git 2.49`, `gh 2.96`, `npm 11.21`);
- rendered official documentation / upstream issue and PR history via authenticated `gh` reads (read-only).

Verdict taxonomy (one per raw INVALID occurrence):

| Verdict | Definition |
|---|---|
| `CONFIRMED_INVALID` | Genuine documentation error: command as written is rejected by the upstream CLI at the pinned/current version, and source evidence confirms the correction. |
| `SPEC_GAP` | Command is valid; CmdProof's spec rejects it because the `--help`-derived spec omits a hidden/deprecated flag, alias, global/persistent flag placement, boolean `=value` form, repeatable option, or a valid subcommand option. |
| `PARSER_LIMITATION` | Scanner/parser artifact rather than a spec omission: console output parsed as a command, SCP-like URL mis-parse, dash-prefixed option value. |
| `PLACEHOLDER` | Template token (`{...}`) caused the rejection; not a concrete erroneous command. |
| `VERSION_DEPENDENT` | Valid in a CLI version different from CmdProof's spec (newer option; removed/deprecated command documented as such). |
| `OUT_OF_SCOPE` | Valid in context outside the built-in spec: third-party git subcommands, gh extensions, project/pytest plugin options, PowerShell syntax. |
| `INTENTIONAL_EXAMPLE` | Option defined by an example `conftest.py` in the same docs section; valid in that documented context. |
| `UNVERIFIED_NOT_DEFECT` | Ambiguous editorial example not counted as a defect (bare `docker inspect` used as "Display help"). |

Verdict counts (occurrences): CONFIRMED_INVALID 4, SPEC_GAP 54, PARSER_LIMITATION 17, PLACEHOLDER 8, VERSION_DEPENDENT 5, OUT_OF_SCOPE 25, INTENTIONAL_EXAMPLE 8, UNVERIFIED_NOT_DEFECT 1. All 122 occurrences were assigned a verdict; `reproduce.py` asserts the totals reconcile.

Additional discovery path: one genuine defect (`docker/cli` `image_rm.md:157`) was returned by CmdProof as `UNVERIFIED`, not `INVALID`. It was found during opportunistic manual review of UNVERIFIED `docker` output in `docker/cli` and verified the same way; it is recorded in the findings CSV and counted as one of the 5 verified genuine occurrences, but is **not** part of the 122 INVALID verdict counts.

### Corrected validation

For each `CONFIRMED_INVALID` occurrence, the suggested correction was validated statically with `cmdproof check --format json -- "<corrected command>"`. All four corrected INVALID commands return `VALID`; the corrected `image_rm` command also returns `VALID`. These four `check` invocations validate documentation corrections only — no command extracted from the scanned docs was executed.

## 7. Metrics definitions

- **INVALID precision (observed):** confirmed genuine INVALID occurrences ÷ all raw INVALID occurrences = 4/122 = 3.28%. **False-positive share:** 118/122 = 96.72%. Occurrence-weighted, not unique-command-weighted and not repository-weighted.
- **Verified genuine findings:** 5 command occurrences at pinned commits, in 3 files across 2 repositories, representing 3 distinct documentation fixes (3 INVALID-detected + 1 UNVERIFIED-detected).
- **False negatives:** **not estimated** (`null` in `results.json`). UNVERIFIED output was not exhaustively reviewed. The one `image_rm` finding came from an opportunistic review of `docker/cli` UNVERIFIED output; supported-CLI UNVERIFIED occurrences total 565, so recall is unknown and likely non-zero.
- **Coverage:** 30/206 frame repositories selected; 14,086 files scanned; 28,386 occurrences; supported-CLI unverified count 565; format coverage limited by CmdProof extraction (Markdown/MDX fenced blocks only; RST and inline code need adapters).
- **Suggestion availability:** 32/122 raw INVALID occurrences had any CmdProof suggestion; among the 4 confirmed INVALID occurrences, 3 carried the correct suggestion (`plugin` for `plugins`) and 1 (`--cpu-percent`) did not.
- **Latency:** wall-clock time of `cmdproof scan --format json` per repository, including Python startup, excluding clone/fetch and adapter construction. Total 21.05 s, mean 0.702 s, median 0.494 s, p95 1.805 s, min 0.366 s, max 2.304 s (n = 30).

## 8. Threats to validity and limitations

- **Selection bias:** purposive, docs-heavy sample from one growth target list; 13 repos were prior-sweep picks. Not representative of all open source. No universal error-rate claims.
- **Rater bias:** single rater (the maintainer), unblinded, working in one session. Edge cases (e.g. `docker inspect` bare, `npm hook` deprecation, buildx flags on `docker build`, `uv --bump` repeatability) were classified conservatively and documented in the ledger/CSV notes. A second independent rater would strengthen future editions.
- **Spec incompleteness dominates:** CmdProof 0.2.0 specs are derived from `--help` capture, which omits hidden/deprecated flags, aliases, global/persistent flags in subcommand position, plugin/extension commands, and boolean `=value` syntax. Most INVALID findings are therefore false positives; the observed precision (3.28%) is a property of this tool version and sample, not a law.
- **Scanner extraction:** console code blocks are extracted line-by-line; output lines are validated as commands (noise, sometimes INVALID). Usage templates and shell syntax outside the parser are skipped as UNSUPPORTED. `--exclude tests/ ...` applies to repo-relative paths; a few docs trees (e.g. versioned docs/vendored pages) are still scanned as docs if they live under docs paths.
- **Adapters:** tldr and pytest counts depend on the local adapter rules and are not directly comparable to native Markdown scans; both adapters are deterministic and implemented in `reproduce.py`.
- **Upstream drift:** all snapshots are pinned; PR states (`docker/cli#7670`, `#7671` open as of 2026-12-31) and upstream docs may change later. `docker/cli` PR #7671's patch is already present in a separately committed local branch but not in upstream master at the pinned SHA; we pinned upstream only.
- **No fabricated precision for UNVERIFIED:** the 565 supported-CLI UNVERIFIED occurrences were not reviewed one by one; false negatives are unquantified.

## 9. Reporting ethics, attribution, non-shaming

- Negative/unverified findings (false positives, UNVERIFIED noise) are reported only in aggregate; per-repository counts exist in `results.json` and the internal findings ledger for auditability. The public report names repositories only for the verified, constructive examples (already-public docker/cli PRs and the source-verified kubernetes/website example, clearly marked as not submitted).
- Examples were selected for clarity (verified + illustrative), not at random.
- Ownership disclosure: the study author maintains CmdProof. No external posts, issues, comments or PRs were created for this study; the two docker/cli PRs were submitted separately before this report.
- Synthetic, curated and real-world evidence are reported separately: curated 247-case corpus and 205-mutation synthetic study measure agreement with maintainer expectations and controlled typos respectively; this real-world study measures behaviour on unmodified third-party docs and does not supersede or equate to either.

## 10. Reproduction

```bash
# reuse existing cached clones (no network; still re-runs all scans and regenerates outputs)
python research/real-world/reproduce.py --from-cache

# fresh run: fetch pinned SHAs into workdir, then scan and regenerate everything
python research/real-world/reproduce.py --workdir /tmp/m03-realworld --out-dir research/real-world
```

- Requirements: Python 3.11+, `git`, network for fresh fetch, CmdProof 0.2.0 console executable (`--cmdproof` or `CMDPROOF_BIN`; auto-detects `cmdproof` on PATH, repo `.venv`, and the release temp venv path on this machine).
- Outputs: `results.json`, `report.md`, `charts/*.svg`, `.handoff/growth/mission-03/REAL_WORLD_FINDINGS.csv`, `.handoff/growth/mission-03/EVIDENCE/real-world/` (`scans/*.json`, `scan_meta.json`, `classification_summary.json`).
- Environment of record: Windows 11, Python 3.14.3 (repo `.venv`), CmdProof 0.2.0 (release venv at `%TEMP%/opencode/venv-release`), `gh 2.96.0`, `git 2.49.0.windows.1`. Runtime with cached clones on this machine: ~25 s for all scans; the full script completed well under 2 minutes. Fresh fetching on GitHub depends on network and on `git fetch origin <sha>` support; if SHA fetch is rejected the script falls back to a depth-1 default-branch fetch and fails loudly if HEAD does not match the pinned SHA.
- **Never-execute guarantee:** `reproduce.py` contains no call that executes a command extracted from a scanned repository; it only invokes `git`, the CmdProof CLI, and local file processing.
