# `cli-contract-poc-v0.1` — POC CLI contract format

> **Status: proof-of-concept artifact.** This format was written for CmdProof
> Mission 07 to test one question: can a CLI producer publish a small,
> version-aware, provenance-carrying contract that an AI agent or a validator
> can consume? It is **not a proposed standard**, has **no external adoption**,
> and may change or be deleted without notice. It deliberately borrows existing
> conventions (JSON Schema, OpenAPI-style deprecation metadata, shell
> completion spec trees) instead of inventing new ones.

The structural definition is
[`cli-contract-poc-v0.1.schema.json`](cli-contract-poc-v0.1.schema.json)
(JSON Schema draft 2020-12). The generator is
[`export_contract.py`](export_contract.py), the diff classifier is
[`check_compatibility.py`](check_compatibility.py), and the bridge back into
CmdProof's native spec engine is [`bridge.py`](bridge.py).

## Why this shape

| Need | Field(s) in the POC contract |
|---|---|
| Which CLI and release this describes | `tool.name`, `tool.executable`, `release.version` |
| Which CLI versions the contract claims to cover | `release.version_range` (PEP 440-style range string inherited from the CmdProof spec) |
| Is this the whole CLI or a slice? | `scope.kind` (`full` / `subtree`), `scope.path` |
| Where the knowledge came from and how far to trust it | `provenance.source_type`, `references`, `snapshot`, `verified_version`, `verified_at`, `confidence`, `notes`, `spec_notes`, `limitations` |
| Command tree | `root` with nested `subcommands`, `options`, `positionals`, aliases |
| Value constraints | `option.choices`, `option.takes_value`, `option.value_optional`, `option.value_name`, `option.repeatable` |
| Deprecations | `deprecated` + `deprecated_message` on options and command nodes |
| Per-option evidence | `option.evidence` (URL or doc reference; mapped from CmdProof `doc_ref`) |
| Unknown-token tolerance | `tool.unknown_option_policy`, `tool.unknown_subcommand_policy`, optional node overrides |

## Top-level structure

```json
{
  "contract_version": "cli-contract-poc-v0.1",
  "status": "proof-of-concept",
  "notice": "…declares that this is a POC, not a standard…",
  "tool": {
    "name": "acme-deploy",
    "executable": "acme-deploy",
    "aliases": [],
    "description": "…",
    "platforms": ["cross-platform"],
    "option_style": "posix",
    "unknown_option_policy": "closed",
    "unknown_subcommand_policy": "closed",
    "plugin_capable": false
  },
  "release": {"version": "1.0.0", "version_range": ">=1.0.0,<2.0.0"},
  "scope": {"kind": "full", "path": []},
  "provenance": {
    "source_type": "synthetic-fixture",
    "references": [],
    "verified_version": "acme-deploy 1.0.0 (synthetic)",
    "verified_at": "2026-12-31",
    "confidence": "synthetic",
    "adapter_version": "0",
    "notes": "…",
    "limitations": ["…"]
  },
  "root": {
    "name": "acme-deploy",
    "description": "…",
    "aliases": [],
    "deprecated": false,
    "options": [],
    "positionals": [],
    "subcommands": {}
  }
}
```

### Field notes

- **`release.version`** is the exact CLI version the underlying spec was verified
  against (`version_tested`). **`release.version_range`** is the range the spec
  claims to cover. The POC does not prove coverage; it only records the claim.
- **`provenance.source_type`** is one of `local-help-snapshot`,
  `verified-adapter`, `official-docs`, `trusted-help-probe` (the four native
  CmdProof source types) or `synthetic-fixture` for hand-authored POC fixtures.
- **`provenance.confidence`** is `high`, `medium`, `low` or `synthetic`.
- **`provenance.limitations`** is mandatory (at least one item). The exporter
  fills it with concrete caveats (help-snapshot gaps, subtree scope,
  plugin-provided options, syntax-only coverage, omitted parser flags).
- **`scope.kind == "subtree"`** means the contract describes only the command
  node at `scope.path` (for example `["pip"]` under `uv`). Sibling commands and
  tool-level global options are outside the contract.
- **`deprecated`** is a boolean on every option and command node;
  `deprecated_message` is included when the source spec records one. Absence of
  a deprecation message is not evidence that no migration path exists.

### Option object

Required: `takes_value` (bool), `deprecated` (bool), `description` (string), and
at least one of `long`, `short`, or a non-empty `aliases` list.

Optional: `long`, `short`, `aliases`, `value_optional`, `value_name`,
`choices`, `repeatable`, `deprecated_message`, `version_range` (option-level
range inherited from the CmdProof spec), `evidence`.

- `choices` lists the closed set of accepted values when the source spec
  declares one. Options without `choices` may accept arbitrary values (or the
  source spec may simply not have captured a constraint).
- `evidence` is a documentation or source reference pinned to the verified
  version where available.

### Positional object

Required: `name`, `min_count`, `description`. Optional: `max_count`,
`choices`.

### Command node

Required: `name`, `description`, `aliases`, `deprecated`, `options`,
`positionals`, `subcommands`. Optional: `deprecated_message`,
`unknown_option_policy`, `unknown_subcommand_policy`, `evidence`.

## What the POC contract deliberately does not carry

- Runtime semantics, side effects, permissions, security requirements, exit
  codes or output formats.
- Parser-mechanics flags from the native CmdProof spec: `negatable`,
  `accepts_bool_literal`, `terminates_parsing`, `value_may_start_with_dash`,
  `pass_through_rest`, plus node flags `external_subcommands`, `opaque`,
  per-node `option_style`, and node `version_range`.
- Global options and sibling commands when exporting a subtree.
- Default values, environment-variable bindings or config-file behaviour.
- Signatures, hashes or signatures over the contract file. A producer wanting
  to attest to a published contract would need a separate signing/distribution
  mechanism, which is out of scope for this POC.

## Compatibility rules (POC)

`check_compatibility.py` compares an older and a newer contract and labels each
change:

| Severity | Meaning | Examples |
|---|---|---|
| `compatible` | Old commands remain valid; additive change. | option added, subcommand added, value choice added, repeatability added, value constraint relaxed |
| `warning` | Old commands remain valid, but something is deprecated. | option deprecated, subcommand deprecated |
| `breaking` | A command valid under the old contract may now be rejected or change meaning. | option/subcommand removed, option arity changed, repeatability removed, value choice removed, value constraint added, positional removed/required count increased/max count decreased |

The verdict is `breaking` if any breaking change exists,
`compatible-with-warnings` if only warnings exist, else `compatible`. The diff
is directional (callers written against the old contract) and heuristic; it does
not prove runtime behaviour.

## Validation

```bash
# from the repository root, with the dev environment installed (provides jsonschema)
.venv/Scripts/python.exe -c "import json, jsonschema, pathlib; s=json.loads(pathlib.Path('research/contracts/poc/cli-contract-poc-v0.1.schema.json').read_text(encoding='utf-8')); jsonschema.Draft202012Validator.check_schema(s); print('schema ok')"
```

`tests/unit/test_contracts_poc.py` validates the synthetic fixtures and the two
generated exports against this schema.
