# Static execution preflight corpus

This directory contains the deterministic regression corpus for CmdProof's
static execution-preflight layer (`cmdproof preflight` / MCP `plan_command`).

- `corpus.json` — canonical corpus (154 rows across 13 categories, including 18 adversarial review-regression rows). Each row
  holds an expected command-validity status (when asserted), the expected
  six-dimension execution profile, expected/forbidden risk codes and whether
  the profile is expected to abstain (`all-UNKNOWN`). Rows are curated static
  expectations authored alongside the rule catalog; they are **not** a random
  sample and support no universal-detection claim.
- `fixtures/` — small read-only context fixtures (`node-app/package.json`,
  `docker-app/docker-compose.yml`, `make-app/Makefile`, `python-app/pyproject.toml`).
  Nothing in them is executed or imported.
- `build_corpus.py` — regenerates `corpus.json` from its curated row list.
- `evaluate.py` — runs `cmdproof.preflight.plan_command` over every row
  (never executes a corpus command), compares expectations, checks
  cross-platform decision consistency and LF/CRLF context parsing, writes
  `results.json`, and optionally writes a CSV (`--write-csv`).
- `report.md` — methodology, measured results, threats to validity and
  limitations.
- `sources.md` — public issue reports and harness documentation used to
  ground the rules and guidance (accessed 2027-01-01).

Run from the repository root:

```bash
python research/execution/build_corpus.py
python research/execution/evaluate.py --write-csv execution_corpus.csv  # writes results.json; add --write-csv for CSV
```

The pytest regression gate is `tests/unit/test_preflight_corpus.py`.
