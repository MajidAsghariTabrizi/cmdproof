# Adding a supported CLI specification

This is the contributor path for adding support for one more CLI (or extending an
existing one). It is designed so that one person can go from "CmdProof does not
know this CLI" to a reviewable, evidence-backed PR without needing to guess how
the spec format works.

> **Rule zero:** every option, subcommand, alias and value in `specs/` must come
> from captured `--help` output or an official public source. Never add a flag
> because it "should" exist. A wrong `VALID` or a false `INVALID` is worse than
> reporting `UNVERIFIED`.

## Before you start

1. Check whether the CLI is already supported:
   - `specs/index.json` lists every executable/alias → spec file.
   - The [Supported commands](COMMAND_SPECIFICATIONS.md) page lists the nine
     built-in specs (git, docker, kubectl, gh, npm, pnpm, pytest, uv, python).
2. Open or claim an issue with the
   [New CLI specification request](https://github.com/MajidAsghariTabrizi/cmdproof/issues/new?template=spec_request.yml)
   template. Mention the exact version you will model.
3. Install the **exact** CLI version you are modelling. Keep it outside the
   repository (CmdProof never runs a target CLI at validation time; help capture
   is a maintainer/contributor tool only).

## The path in five steps

### 1. Capture provenance snapshots

Specs are generated, not hand-written. Snapshots live under
`specs/<tool>/help/` and are what reviewers check.

- If a builder already exists (`python scripts/build_specs.py --only <tool>`),
  use it unchanged and send the updated snapshots + `spec.json` together.
- For a new tool, add a `build_<tool>() -> CommandSpec` builder in
  `scripts/build_specs.py` and register it in `BUILDERS`:

```python
def build_mytool() -> CommandSpec:
    snap = Snap("mytool")
    root = snap.capture("_root", ["mytool", "--help"])
    # ... capture subcommand help too:
    sub = snap.capture("deploy", ["mytool", "deploy", "--help"])
    data = {
        "schema_version": "1",
        "name": "mytool",
        "executable": "mytool",
        "version_tested": "1.2.3",
        "version_range": ">=1.2,<2",
        "source": {
            "type": "local-help-snapshot",
            "snapshot": snap.rel("_root"),
            "verified_at": "YYYY-MM-DD",
            "verified_version": "mytool 1.2.3",
            "references": ["https://official.docs/mytool/cli"],
        },
        "confidence": "high",
        "global_options": [...],      # from root help / official docs
        "subcommands": {...},         # from `<tool> <sub> --help`
    }
    return CommandSpec.model_validate(data)
```

`Snap.capture()` writes `specs/<tool>/help/<name>.txt` using
`CMDPROOF_REUSE_SNAPSHOTS=1`-aware capture, and `build_specs.py` writes
`specs/<tool>/spec.json` plus updates `specs/index.json`.

### 2. Pick the closest option parser

Do not write a new parser from scratch if an existing one matches the CLI's help
format. `scripts/build_specs.py` already has parsers for common families:

| Help style | Helper |
|---|---|
| Python `argparse` (`usage: ...`, `options:` blocks) | `parse_argparse_options` |
| Go `pflag` / Cobra (`Flags:` with aligned columns) | `parse_pflag_lines` |
| `kubectl` style (colon sections, aliases lines) | `parse_kubectl_option_lines`, `parse_kubectl_aliases` |
| Rust `clap` (`Usage:`, `Commands:`, `Options:`) | `parse_clap_options`, `parse_clap_commands`, `parse_clap_sections` |
| git-style (`git <cmd> -h`) | `parse_git_options` |

If the output format is unusual, parse it inside your builder and keep the
snapshot as provenance. Curated entries that are not printed by `--help`
(hidden flags, aliases, documented deprecations) are allowed only with an
official source URL in `source.references` / `source.notes`.

### 3. Model the command contract honestly

- Subcommands with `--help` output become `SubcommandSpec` nodes; groups without
  options (for example a plain command family) should keep CmdProof's default
  closed/strict policy unless there is a documented plugin/alias mechanism.
- Unknown constructs must stay `UNVERIFIED` where CmdProof cannot know them —
  mark open policies only with evidence (see `docs/COMMAND_SPECIFICATIONS.md` for
  `unknown_option_policy`, `unknown_subcommand_policy`, `external_subcommands`,
  `plugin_capable`, `accepts_bool_literal`, `value_may_start_with_dash`).
- Arity matters: optional positionals, repeatable options, `min_count`/`max_count`
  and `value_choices` are part of the spec, not guesses.

### 4. Add tests and benchmark cases

- Put focused validator cases in `tests/unit/test_validator_cases.py`:
  - valid example(s) from the real help/docs,
  - invalid example(s) (typo'd flag/subcommand, wrong value, missing argument),
  - unknown/plugin case that must stay `UNVERIFIED` when applicable.
- Add dataset entries under `benchmarks/datasets/` (valid + invalid + expected
  finding codes). Keep the existing cases unchanged.
- Run:

```bash
python -m pytest -q
python scripts/run_benchmarks.py
python scripts/generate_schemas.py   # only if models changed
```

### 5. Open the PR

Use a single small PR with a single CLI scope (one spec per PR). Include:

- `specs/<tool>/spec.json`, new `specs/<tool>/help/*.txt`, `specs/index.json`
- `scripts/build_specs.py` builder/parser changes
- tests + benchmark cases
- a `source.references` entry for every curated (non-help) fact

Reviewers check: provenance links, no flags from memory, unchanged benchmark
cases, and that `python -m pytest -q` and `python scripts/run_benchmarks.py` pass.

## Alternative: adapter package (no core change)

If the CLI is private or you want to ship support without touching `specs/`,
publish a package exposing the `cmdproof.adapters` entry point and return a
`CommandSpec` from `load_specs()`. See [Contributing](CONTRIBUTING.md#adding-an-adapter)
for the entry-point contract. Adapter specs must use
`source.type: "verified-adapter"` and include references + a verified version.

## Good first contribution ideas

- Extend an existing spec with a documented subcommand/flag family you use
  (capture the help snapshot + add two test cases).
- Add the official documentation URL to a curated entry that lacks one.
- Add a request in the issue template if you want a maintainer to confirm the
  CLI format before you start.
