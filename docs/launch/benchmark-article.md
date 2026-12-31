# Benchmark article draft — "How we measure a command validator without fooling ourselves"

Numbers move fast; methodology lasts. CmdProof ships a benchmark harness in
`benchmarks/` and regenerates `benchmarks/reports/REPORT.md` with
`python scripts/run_benchmarks.py`. This article explains what it does and does
not measure.

## The dataset

247 curated cases in `benchmarks/datasets/`:

| File | Count | What it tests |
|---|---|---|
| `valid.jsonl` | 142 (+1 warning-valid, argv case included) | Real valid invocations across the nine built-in CLIs, wrappers (`sudo`, `env`, `timeout`, ...) and one argv case |
| `invalid.jsonl` | 55 | Unknown flags/subcommands, missing/invalid values, missing required positionals, deprecation warnings, wrapper errors, expected suggestions |
| `unverified.jsonl` | 9 | Unknown executables, opaque plugin subcommands, open npm/pnpm config keys, `env -S`, git aliases |
| `version_mismatch.jsonl` | 18 | In-range and out-of-range target versions per tool |
| `unsupported_syntax.jsonl` | 22 | Pipelines, lists, redirections, substitutions, expansions, multi-line, unterminated quotes and limits |

Each case declares `expected_status`, `expected_codes`, optional
`expected_suggestion` and optional `target_version`. A case is *correct* only
when the status **and** the exact set of finding codes match.

## Metrics that can hurt us

The report publishes:

- exact-match accuracy (status + codes) and status accuracy;
- invalid-detection precision, recall, F1 (positive class = INVALID);
- **false positives** (valid command flagged INVALID) and **false negatives**
  (invalid command not flagged INVALID), listed individually;
- suggestion accuracy on cases with an expected correction;
- in-process latency (mean/median/p95/max, per-tool means), cold vs warm store,
  CLI process wall time, and scanner duration on a fixture repository.

There is no single headline "accuracy" without the FP/FN list next to it.

## What the v0.1.0 run said

On the maintainer's machine (Python 3.14.3, Windows, 15 iterations per case):

- 247/247 exact agreement on this curated corpus; suggestion accuracy 19/19.
- In-process warm validation: mean 0.47 ms, median 0.34 ms, p95 1.39 ms.
- First validation with a fresh store: 7.9 ms (lazy spec load + JSON parse);
  second validation in the same store: 0.59 ms (~13× faster).
- Fresh `cmdproof check` process: ~282 ms, dominated by Python interpreter
  startup — the reason hooks/agents should use MCP or a long-lived process for
  latency-sensitive loops.
- Fixture repository scan (7 files, 22 candidate commands): ~24 ms.

## Why 100% on this dataset is not "100% accurate"

The corpus is curated by the same maintainers who wrote the specs. It prevents
regressions and catches real bugs (during development it caught
`git config --type` choices, npm's `-D` alias, pytest brace choices, docker
tag zero-option handling, and more), but it cannot represent every flag of
every version of every CLI. Real-world false positives should be reported and
added to the dataset; coverage limits (pass-through points, open policies,
opaque subcommands) are documented in `docs/COMMAND_SPECIFICATIONS.md`.

## Reproduce it

```bash
git clone https://github.com/MajidAsghariTabrizi/cmdproof && cd cmdproof
python -m pip install -e ".[dev]"
python scripts/run_benchmarks.py
cat benchmarks/reports/REPORT.md
```

Re-run on your machine and compare — numbers depend on hardware and Python
version. If you find a case where the validator lies about a command, open an
issue with the CLI version and its `--help` output.
