# Command intelligence knowledge base

CmdProof's `/knowledge/` page is a derived view of the verified command
specifications in `specs/` plus a small curated layer of evidence-verified common
mistakes in `knowledge/common_mistakes.json`. It demonstrates a
single-source-of-truth design: one verified spec entry can drive CLI validation,
MCP validation, GitHub Action reporting, playground examples, learning
challenges, public documentation, regression tests, error explanations,
agent-assisted correction and (by schema reuse) custom enterprise specifications.

The page is rendered by `scripts/knowledge/render.py` using only the Python
standard library. It reads JSON files directly and does not import `cmdproof`,
because the documentation build does not install the CmdProof package.

## One source of truth

`specs/*/spec.json` remain the authoritative contracts for the validator,
registry, MCP server, GitHub Action reporting, the browser playground wheel and
tests. The knowledge page does not add a second command-spec schema and does not
retype counts. At render time it derives, per tool:

- tool name, executable, aliases and `specs/index.json` keys;
- nested command paths and subcommand aliases;
- tested version, supported version range and confidence;
- global and subcommand options, required values and closed value choices;
- positional argument structure;
- deprecated options and subcommands;
- `plugin_capable`, `external_subcommands` and pinned option `doc_ref` extension
  profiles (currently pytest-xdist and pytest-cov for pytest);
- `source.type`, references, help snapshot, `verified_at` and verified version.

`knowledge/common_mistakes.json` is the only curated sidecar. Each entry
references `spec_path` and `tool`, records the invalid command, the verified
corrected command, the exact expected finding codes, a short technical
explanation, correction confidence, typed evidence and the surfaces it applies
to. Every entry sets `intent_claim: false`.

`tests/unit/test_knowledge_base.py` runs the real validator over every entry:
the invalid command must be `INVALID` with the listed codes and the corrected
command must be `VALID`. It also checks that a deterministic
`build_correction` match is declared in `surfaces` as `agent-correction`, and
that the renderer derives counts from `specs/` rather than hardcoding them.

## Surfaces

| Surface | Consumer | Evidence paths |
|---|---|---|
| CLI validation | validator engine and `cmdproof check` | `src/cmdproof/validator/engine.py`, `src/cmdproof/cli.py` |
| MCP validation | MCP tools `validate_command`, `validate_argv`, `scan_script`, `list_supported_commands`, `get_validation_explanation` | `src/cmdproof/mcp/server.py` |
| GitHub Action reporting | PR annotations, job summaries, opt-in PR comments | `src/cmdproof/github_report.py`, `action.yml` |
| Playground | real CmdProof wheel via Pyodide; fixed `?try=<preset-id>` links only for existing presets | `scripts/playground/content.html`, `scripts/playground/worker.js` |
| Learning challenges | question bank with validated commands | `scripts/challenge/questions.json` |
| Public documentation | this page and `/supported-commands/` | `scripts/knowledge/render.py`, `docs/COMMAND_SPECIFICATIONS.md` |
| Regression tests | knowledge, validator, correction and benchmark suites | `tests/unit/test_knowledge_base.py`, `tests/unit/test_validator_cases.py`, `benchmarks/datasets/invalid.jsonl` |
| Error explanations | finding-code catalog and explain API | `src/cmdproof/evidence/__init__.py`, `src/cmdproof/api.py` |
| Agent-assisted correction | deterministic `build_correction` (high-confidence suggestions only; review-only otherwise) | `src/cmdproof/corrections.py`, `src/cmdproof/suggestions/__init__.py` |
| Custom enterprise specifications | shared `CommandSpec` schema and registry adapter path; no private-knowledge loader ships today | `schemas/command-spec.schema.json`, `src/cmdproof/models.py`, `src/cmdproof/registry/store.py` |

The knowledge layer adds no fields to the published Python API or result schemas
and does not change `validate_command`, `validate_argv`, `scan_text`,
`build_correction` or MCP tool outputs.

## Common mistakes layer

Schema per entry (top-level JSON array in `knowledge/common_mistakes.json`):

- `id`: unique `mistake-<tool>-<slug>`;
- `tool`, `tool_version`, `spec_path`: must match the built-in spec;
- `command_invalid`, `command_corrected`: simple commands verified by tests;
- `finding_codes`: exact set of finding codes produced by the invalid command;
- `why`: original explanation of the technical defect;
- `correction_confidence`: `high` (follows directly from the verified spec or a
  human-verified public fix) or `medium` (invalid form is definite, corrected
  literal is one illustrative valid completion among alternatives);
- `evidence`: `{type, reference, url?, note}` where `type` is `verified-spec`,
  `docs-example` or `public-issue` and `reference` is a repository path;
- `surfaces`: consumers from the list above (entry-level; the ten-surface matrix
  also evaluates custom enterprise specs);
- `intent_claim`: always `false`.

No entry claims inferred user intent. No entry claims real-world error frequency;
the layer is a curated, evidence-verified set of examples, not telemetry or a
random sample. Findings marked `UNVERIFIED` are abstentions, not proofs of
validity.

## Confidence and intentional gaps

Specifications describe the static CLI surface captured from help snapshots and
curated public sources. They do not model runtime behavior, authentication,
network or filesystem effects, configuration files (pytest `addopts`, `.npmrc`,
git aliases), general plugin dependency resolution, free-form version change
logs, or user intent. `VALID` is not execution approval and CmdProof never
executes validated commands. Version-specific information is limited to the
spec-level tested version and range, deprecated markers and the optional
per-node `version_range` field (currently unused in built-in specs).

## Contributing

- Add or extend a CLI spec with the [Adding a CLI specification](ADDING_A_SPEC.md)
  guide (site page `/adding-a-spec/`).
- Add a verified mistake by editing `knowledge/common_mistakes.json` and running
  `python -m pytest -q tests/unit/test_knowledge_base.py`. Use an existing
  evidence path or public source; do not add flags or corrections from memory.
- The repository uses the existing specification request and false-positive issue
  forms; no separate issue template is required for common mistakes.
- Maintainer notes and the full contribution contract are in
  `scripts/knowledge/README.md`.
