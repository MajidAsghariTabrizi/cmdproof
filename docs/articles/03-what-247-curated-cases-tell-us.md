# What 247 curated cases (and 205 synthetic typos) tell us — and what they don't

"100% agreement" is the kind of number that should always arrive with its scope
attached. CmdProof's benchmark report does say **247/247** — and the next
paragraph says the cases were written by the maintainer and that this is not
universal accuracy. Here is what the repository's two studies measure,
including the mismatches, and why the distinction matters.

## Study 1: the curated corpus

The dataset lives in `benchmarks/datasets/` as JSONL files. It contains **247
cases**:

| Category | Cases | Covers |
|---|---:|---|
| `valid` | 142 | Valid invocations, wrappers (`sudo`, `env`, `timeout`, …) and argv cases |
| `valid-warning` | 1 | Valid command that should still carry a warning |
| `invalid` | 55 | Unknown flags/subcommands, missing or invalid values, missing required positionals, wrapper errors |
| `unverified` | 9 | Unknown executables, opaque plugin subcommands, open config keys, git aliases |
| `version` | 18 | In-range and out-of-range target versions |
| `unsupported-syntax` | 22 | Pipelines, lists, redirections, substitutions, expansions, multi-line, unterminated quotes |
| **Total** | **247** | |

Each case declares the input, expected status and exact set of expected finding
codes; some declare an expected suggestion and/or target version. The harness
compares actual status **and** sorted finding codes with the expectation, checks
declared suggestions, and times each call.

The latest recorded run (CmdProof 0.2.0, Python 3.14.3, Windows 11) reported:

| Metric | Result |
|---|---|
| Exact agreement (status + finding codes) | 247 / 247 (100%) |
| Invalid-detection precision / recall / F1 | 100% / 100% / 100% |
| False positives (not INVALID expected, INVALID returned) | 0 |
| False negatives (INVALID expected, not INVALID returned) | 0 |
| Suggestion accuracy (19 cases with an expected correction) | 19 / 19 (100%) |
| In-process validation, warm store | mean 0.447 ms, median 0.307 ms, p95 1.377 ms, max 7.889 ms |
| First validation, fresh store | mean 8.411 ms; warm second 0.588 ms; 14.3× speedup |
| `cmdproof check` as a new process | mean 333.5 ms (Python interpreter startup dominates) |
| Repository scan of benchmark fixture | 26.06 ms for 7 files / 22 commands |

False positives and negatives are listed individually; in this run both are
empty.

### Why this is weaker evidence than it looks

The corpus is **maintainer-authored**: a good regression suite and a statement of
intended behaviour, but not a random sample of real repository commands or agent
output. When someone asks "does CmdProof get real commands right?", this study
cannot tell you. It says that on 247 declared cases the implementation agrees
with the declarations, and the harness notices when a change breaks one.

## Study 2: 205 synthetic typos

The second study generates typos deterministically from valid commands in the
curated corpus (tool cases only, skipping argv/wrapper/python3-alias/target-version
entries): for long options (length ≥ 5) and known subcommands, swap adjacent
characters and take the first mutated token that is **not** a known
option/subcommand/alias in the pinned spec (de-duplicated; 0 skipped here).

Ground truth is the generator's intent: status `INVALID`, code `UNKNOWN_OPTION`
or `UNKNOWN_SUBCOMMAND`, and suggestion equal to the original token. It is
synthetic, not human annotation, and assumes a closed scope — untrue for
pass-through regions or open/opaque policies.

Results from the same release's research run:

| Metric | Result |
|---|---|
| Mutations generated | 205 |
| Detected with expected `INVALID` + finding code | 188 / 205 (91.71%) |
| Returned `VALID` for a mutated token | 4 (1.95%) |
| Returned any suggestion | 188 / 201 (93.53%) |
| Suggested exactly the original token | 188 / 205 (91.71%) |

By mutation kind:

| Mutation | Cases | Detected | Detection % | False `VALID` |
|---|---:|---:|---:|---:|
| Flag adjacent swap | 90 | 81 | 90.0% | 4 |
| Subcommand adjacent swap | 115 | 107 | 93.04% | 0 |

By tool, detection ranged from 50% (`python`, 1/2) and 75% (`pnpm`, 12/16)
through 79.17% (`npm`, 19/24) and 86.49% (`gh`, 32/37), to 100% for `git` (34),
`kubectl` (28), `pytest` (10) and `uv` (24); `docker` was 28/30. The 19
mismatches: **4 `VALID`**, **11 `UNVERIFIED`**, **4 `INVALID` with a different
code or suggestion**.

### The `VALID` misses are real, and documented

All four `VALID` results landed in pass-through regions where the mutated token
belongs to another program, not the CLI being validated:

- `python -c 'print(1)' --naything-after` (mutated `--anything-after`)
- `npm test -- --awtch` and `pnpm test -- --awtch` (mutated `--watch`)
- `npm run build -- --omde production` (mutated `--mode`)

After `--`, `npm`/`pnpm` pass arguments to the script, and arguments after
`python -c '...'` go to the program being run. CmdProof documents that it does
not validate those tokens, so the generator's expectation does not apply; the
report publishes the cases rather than excluding them. The 11 `UNVERIFIED`
results are unknown tokens under open or opaque policies (for example unknown
`gh` extensions or `pnpm` scripts/options): conservative, but not exact matches
to the `INVALID` intent. The remaining 4 were `INVALID` with a different code
or suggestion.

## What the two studies support — and what they do not

They support:

- On the 247 curated cases, status and finding codes match expectations exactly,
  and 19/19 declared suggestions match.
- On 205 clean adjacent-swap typos, 188 are flagged with the expected finding
  code and the suggestion is the original token in the same 188 cases.
- Misses behave as documented: `VALID` only in pass-through regions,
  `UNVERIFIED` under open policies, never silent acceptance.

They do **not** support:

- "CmdProof catches X% of real agent mistakes." No natural agent outputs were
  collected; the report's protocol for that study (blind reviewers, 95%
  confidence intervals) was **not executed** — it needs model API budget and
  owner authorization, and no paid APIs were used.
- "CmdProof is 100% accurate." The curated corpus is maintainer-written and
  small; the synthetic study is deliberately easy (single adjacent swap) and
  still detects 91.71%, not 100%.
- "Valid commands are safe." The studies check contract agreement, not command
  semantics, permissions or security.

Latency is environment-specific: the benchmark and research reports were
separate runs on the same machine with different in-process means (0.447 ms vs
0.925 ms); treat timings as orders of magnitude.

## Reproduce both studies

```bash
git clone https://github.com/MajidAsghariTabrizi/cmdproof
cd cmdproof
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python scripts/run_benchmarks.py
python research/scripts/run_research.py
```

Both scripts rewrite their reports and results locally against the pinned
specifications; no network or paid APIs are used.

## Install CmdProof

Python 3.11+; not on PyPI yet:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "pytest --verbsoe"
```

Reports: `benchmarks/reports/REPORT.md` and `research/report.md` in
<https://github.com/MajidAsghariTabrizi/cmdproof>. A failed case (with command,
CLI version, `--help` output and expected result) makes a useful issue.

---

*Disclosure: I maintain CmdProof (MIT) and was not paid to write this article.
All numbers above are quoted from the repository's regenerated
`benchmarks/reports/REPORT.md` (run 2026-12-31, CmdProof 0.2.0, Python 3.14.3,
Windows 11) and `research/report.md` / `research/methodology.md`; I did not run
any paid model APIs.*
