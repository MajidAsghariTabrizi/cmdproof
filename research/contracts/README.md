# CLI contracts research (Mission 07, Section 14)

**Question:** can CLI maintainers publish a machine-readable description of
their own CLI for AI agents — and if so, what should CmdProof consume, what
should it export, and where is the real interoperability gap?

**Short answer:** formats and generator ecosystems already exist (framework
manifests, completion specs, KDL CLI specs, shell completions, MCP/agent tool
schemas). What is missing is not another schema but **producer-published,
version-aware, provenance-carrying contracts plus a validation/compatibility
layer** that agents and CI can trust. The POC in this directory tests that gap
at small scale.

> **This is not a new standard.** `cli-contract-poc-v0.1` is an internal
> proof-of-concept artifact. It has no adoption, no governance and no
> compatibility promise, and should not be pitched as a standard.

## Files

| Path | Purpose |
|---|---|
| [`report.md`](report.md) | Public report: landscape, gap, what CmdProof could consume/export, POC results, limitations, incremental recommendation |
| [`sources.md`](sources.md) | Every URL checked for the report/POC with fetch timestamp, HTTP status and what was verified |
| [`results.json`](results.json) | Machine-readable POC results (export summary, compatibility diff, bridge probes, timestamps, tool version) |
| [`poc/FORMAT.md`](poc/FORMAT.md) | Documented POC contract format (`cli-contract-poc-v0.1`), explicitly not a proposed standard |
| [`poc/cli-contract-poc-v0.1.schema.json`](poc/cli-contract-poc-v0.1.schema.json) | JSON Schema (draft 2020-12) for the POC contract |
| [`poc/export_contract.py`](poc/export_contract.py) | Exports a real built-in CmdProof spec (or subtree) to `cli-contract-poc-v0.1`, preserving provenance, version range, deprecations, choices and evidence |
| [`poc/check_compatibility.py`](poc/check_compatibility.py) | Diffs two contracts and classifies changes as `compatible`, `warning` or `breaking` |
| [`poc/bridge.py`](poc/bridge.py) | Transforms POC contracts back into native CmdProof `CommandSpec` dicts and validates probe commands with the real engine |
| [`poc/run_poc.py`](poc/run_poc.py) | Runs exports + synthetic compatibility diff + bridge and writes `results.json` and generated artifacts |
| [`poc/fixtures/acme-deploy-1.0.0.contract.json`](poc/fixtures/acme-deploy-1.0.0.contract.json) | Synthetic proprietary CLI fixture v1.0.0 (invented; not a real CLI) |
| [`poc/fixtures/acme-deploy-1.1.0.contract.json`](poc/fixtures/acme-deploy-1.1.0.contract.json) | Synthetic fixture v1.1.0: adds `--dry-run`/`--yes`, deprecates `--force`, removes `--legacy-auth`, removes choice `qa`/adds `preview`, renames `rollback` -> `revert` |
| [`poc/generated/`](poc/generated/) | Deterministic outputs: `uv-pip.contract.json`, `pytest.contract.json`, `acme-deploy-1.0.0-to-1.1.0.compatibility.json` |
| [`../../tests/unit/test_contracts_poc.py`](../../tests/unit/test_contracts_poc.py) | Unit tests covering export preservation, diff classification, schema validity, bridge validation, deterministic `results.json`, report/sources structure |

## Run the POC

From the repository root (`C:\Users\ma.asghari\cmdproof` on the authoring
machine), using the project virtualenv:

```powershell
# 1. Regenerate generated contracts, compatibility output and results.json
.\.venv\Scripts\python.exe research\contracts\poc\run_poc.py

# 2. Reproduce the export manually (uv pip subtree -> POC contract)
.\.venv\Scripts\python.exe research\contracts\poc\export_contract.py --tool uv --subtree pip --out research\contracts\poc\generated\uv-pip.contract.json

# 3. Reproduce the synthetic version-change diff (exit code 0 by default; add --fail-on-breaking for CI-style exit 1)
.\.venv\Scripts\python.exe research\contracts\poc\check_compatibility.py research\contracts\poc\fixtures\acme-deploy-1.0.0.contract.json research\contracts\poc\fixtures\acme-deploy-1.1.0.contract.json

# 4. Run the tests
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_contracts_poc.py
```

`run_poc.py --generated-at 2026-12-31T00:00:00Z` pins the timestamp for
byte-reproducible output; without it, `generated_at` records the current UTC
time. Everything is local: no network calls, no telemetry, no execution of the
CLIs being described.

## What the POC demonstrates

1. **Export preserves provenance.** `uv pip` (10 commands, 269 options, 10
   deprecated options, 32 choice options, 15 evidence references) and `pytest`
   (1 command, 116 options, 14 choice options, 25 evidence references) are
   exported from the real built-in specs with `source.references`,
   `verified_version` (`uv 0.14.0`, `pytest 9.0.2`), `verified_at`
   (`2026-12-31`), `snapshot`, `version_range` (`>=0.8,<1`, `>=8.0,<10`),
   deprecation flags/messages and per-option `doc_ref` evidence intact.
2. **Compatibility diff is explicit.** `acme-deploy` 1.0.0 -> 1.1.0 yields 8
   classified changes: 3 breaking (removed option `--legacy-auth`, removed value
   choice `--env=qa`, removed subcommand `rollback`), 1 warning (deprecated
   `--force`), 4 compatible (added `--dry-run`, added `--yes`, added
   `--env=preview`, added subcommand `revert`) => verdict `breaking`.
3. **Bridge validates with the real engine.** The synthetic contracts and the
   exported `uv pip` contract can be transformed back into native
   `CommandSpec` dicts and validated by CmdProof without executing anything. The
   synthetic probes show the contract diff and CmdProof results agree:
   `--dry-run` is INVALID (`UNKNOWN_OPTION`) under 1.0.0 and VALID under 1.1.0;
   `--force` becomes a `DEPRECATED_OPTION` warning under 1.1.0; `--env qa`
   becomes INVALID (`INVALID_OPTION_VALUE`); `--legacy-auth` becomes INVALID
   (`UNKNOWN_OPTION`); `rollback` becomes INVALID (`UNKNOWN_SUBCOMMAND`).
   Rebuilt from the exported `uv pip` contract, CmdProof flags
   `uv pip install --index-url ...` as VALID with a `DEPRECATED_OPTION` warning
   and `--resolution bogus` as INVALID (`INVALID_OPTION_VALUE`).

## Limits

- The synthetic `acme-deploy` CLI and contracts are invented for this POC.
- The POC contract is syntax-level only; it omits runtime semantics, defaults,
  env vars, parser-mechanics flags, signatures and distribution.
- Compatibility rules are a small directional heuristic, not a proof.
- No external CLI maintainer, registry or agent framework consumes
  `cli-contract-poc-v0.1`; the report's recommendation is to consume existing
  ecosystems first and only propose anything new after real pilot adoption.
