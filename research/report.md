# How often do AI coding agents generate invalid CLI commands?

> **Scope note.** We could not ethically or technically collect natural agent
> transcripts without model API access and user consent, so this report does **not**
> claim a rate of real-world agent mistakes. It publishes two reproducible local
> studies — a curated corpus analysis and a synthetic typo study — and a protocol
> for measuring natural agent outputs in future work. See `methodology.md`.

Generated: 2026-12-31T15:06:19+00:00 · CmdProof 0.2.0 · Python 3.14.3 on Windows-11-10.0.22631-SP0

## Study 1 — Curated corpus (247 cases)

The corpus in `benchmarks/datasets/` was written by the project maintainer, so
it measures agreement with curated expectations rather than accuracy on natural
agent traffic. Evaluation is deterministic; every case is re-run by
`research/scripts/run_research.py`.

- Exact agreement (status + finding codes): **247/247 (100.0%)**
- Suggestion accuracy where an expected correction exists: **19/19 (100.0%)**
- In-process validation latency: mean **0.925 ms**, median 0.339 ms, p95 2.652 ms

### By category

| Category | Cases | Exact matches | Accuracy % |
|---|---:|---:|---:|
| invalid | 55 | 55 | 100.0 |
| unsupported-syntax | 22 | 22 | 100.0 |
| unverified | 9 | 9 | 100.0 |
| valid | 142 | 142 | 100.0 |
| valid-warning | 1 | 1 | 100.0 |
| version | 18 | 18 | 100.0 |

### By tool

| Tool | Cases | Exact matches | Accuracy % |
|---|---:|---:|---:|
| `docker` | 33 | 33 | 100.0 |
| `gh` | 24 | 24 | 100.0 |
| `git` | 29 | 29 | 100.0 |
| `kubectl` | 29 | 29 | 100.0 |
| `npm` | 20 | 20 | 100.0 |
| `pnpm` | 18 | 18 | 100.0 |
| `pytest` | 18 | 18 | 100.0 |
| `python` | 11 | 11 | 100.0 |
| `python3` | 1 | 1 | 100.0 |
| `shell` | 22 | 22 | 100.0 |
| `unknown` | 9 | 9 | 100.0 |
| `uv` | 21 | 21 | 100.0 |
| `wrapper` | 12 | 12 | 100.0 |

## Study 2 — Synthetic flag and subcommand typos

Starting from valid commands in the curated corpus, the generator applies
deterministic adjacent-character swaps to long options (`--verbose` →
`--vrebose`) and subcommands (`status` → `stastu`) only when the mutated token
is **not** a known option/subcommand/alias in the pinned specification. Ground
truth is the generator's intent (synthetic, not naturally occurring, not
independently human-annotated).

- Generated mutations: **205** (skipped during generation: 0)
- Detected (expected `INVALID` + expected finding code): **188/205 (91.71%)**
- Returned `VALID` for a mutated (unknown) token: **4 (1.95%)**
- Returned any suggestion: 188/201 (93.53%)
- Suggested exactly the original token: **188/205 (91.71%)**
- In-process validation latency: mean **1.008 ms**, median 0.784 ms, p95 2.247 ms

### By mutation kind

| Mutation | Cases | Detected | Detection % | Exact suggestion % | False VALID |
|---|---:|---:|---:|---:|---:|
| flag-adjacent-swap | 90 | 81 | 90.0 | 92.22 | 4 |
| subcommand-adjacent-swap | 115 | 107 | 93.04 | 91.3 | 0 |

### By tool

| Tool | Mutations | Detected | Detection % | Exact suggestion % | False VALID |
|---|---:|---:|---:|---:|---:|
| `docker` | 30 | 28 | 93.33 | 96.67 | 0 |
| `gh` | 37 | 32 | 86.49 | 86.49 | 0 |
| `git` | 34 | 34 | 100.0 | 100.0 | 0 |
| `kubectl` | 28 | 28 | 100.0 | 100.0 | 0 |
| `npm` | 24 | 19 | 79.17 | 70.83 | 2 |
| `pnpm` | 16 | 12 | 75.0 | 81.25 | 1 |
| `pytest` | 10 | 10 | 100.0 | 100.0 | 0 |
| `python` | 2 | 1 | 50.0 | 50.0 | 1 |
| `uv` | 24 | 24 | 100.0 | 100.0 | 0 |

Failure or suggestion mismatches: **19** (first 25 recorded in `results/synthetic_results.json`).
Of these, **4** returned `VALID`, **11** returned `UNVERIFIED` (conservative, not confirmed), and **4** returned `INVALID` with a different code or suggestion.

### Reading the mismatches honestly

The generator assumes every mutated token lives in a closed scope. Several
mismatches are cases where the generator's assumption does not match CmdProof's
documented scope rules, not cases where an unknown token was silently accepted:

- **Returned `VALID`** — these mutations landed in pass-through regions where
  the token belongs to another program, not to the CLI being validated:
  - `python -c 'print(1)' --naything-after` (python, mutated `--anything-after`)
  - `npm test -- --awtch` (npm, mutated `--watch`)
  - `npm run build -- --omde production` (npm, mutated `--mode`)
  - `pnpm test -- --awtch` (pnpm, mutated `--watch`)
- **Returned `UNVERIFIED`** — unknown tokens under open/opaque policies (for
  example unknown `gh` extensions or `pnpm` scripts/options) are reported as
  unverified rather than definitively invalid. CmdProof never claims these are
  valid, but they are not exact matches to the generator's `INVALID` intent.
- **Suggestion mismatches** — commands with multiple findings or open scopes
  may omit a suggestion or suggest a different token; the full list is in
  `results/synthetic_results.json`.

## What this does and does not tell us

- On this synthetic set, 188/205 mutations
  (91.71%) matched the generator's expected `INVALID`
  status and finding code, and 188/205
  received exactly the original token as the suggestion. It is **not** 100% and
  must not be quoted as a real-world agent error rate.
- Detection of clean adjacent-swap typos is the easiest case for an
  edit-distance-based validator. It says nothing about natural agent errors
  such as hallucinated-but-plausible flags, wrong semantics, version drift
  without `--target-version`, or multi-command shell syntax.
- Both studies are local, free and reproducible: run
  `python research/scripts/run_research.py`. No paid API credits were used.

## Next: a protocol for natural agent outputs

See `methodology.md` for the pre-registered sampling protocol (models,
prompts, seeds, ground-truth review, consent) to measure naturally occurring
mistakes when API budget and owner authorization are available.
