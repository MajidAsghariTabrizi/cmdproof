# Command Specifications

CmdProof validates against evidence-backed, version-aware JSON specifications.
This page documents the schema, provenance rules, built-in coverage and how to
extend the registry.

## Schema (`schema_version: "1"`)

JSON Schema: [`schemas/command-spec.schema.json`](../schemas/command-spec.schema.json)
(generated from `cmdproof.models.CommandSpec`; equality is tested).

### `CommandSpec`

| Field | Type | Notes |
|---|---|---|
| `schema_version` | `"1"` | Fixed for v0.1 |
| `name` | string | Canonical tool name (e.g. `docker`) |
| `executable` | string | Executable basename |
| `aliases` | string[] | Alternative executable names (e.g. `python3`, `py.test`) |
| `description` | string | Human summary |
| `version_tested` | string | Version whose help output was captured |
| `version_range` | string | `packaging` specifier set (e.g. `>=8.0,<10`); `*` = any |
| `platforms` | string[] | Informational |
| `source` | `SpecSource` | Provenance (see below) |
| `confidence` | `high` / `medium` / `low` | Spec-level confidence |
| `adapter_version` | string | Schema/adapter generation |
| `global_options` | `OptionSpec[]` | Accepted at root and (unless shadowed) after subcommands |
| `subcommands` | map name → `SubcommandSpec` | Nested arbitrarily |
| `positionals` | `PositionalSpec[]` | Root positionals |
| `unknown_option_policy` | `closed` / `open` | Unknown option behaviour |
| `unknown_subcommand_policy` | `closed` / `open` | Unknown subcommand behaviour |
| `option_style` | `posix` / `npm` | npm enables `--no-X` and `--flag=true/false` |
| `opaque` | bool | Recognised command whose arguments are unverified |
| `notes` | string | Limitations & curation notes |

### `OptionSpec`

| Field | Notes |
|---|---|
| `long`, `short`, `aliases[]` | At least one name; long starts with `--`, short with `-` |
| `takes_value`, `value_optional`, `value_name`, `value_choices[]` | Value semantics. `value_optional` accepts `--opt` alone and `--opt=value` |
| `repeatable` | Same option may repeat |
| `deprecated`, `deprecated_message` | Emits `DEPRECATED_OPTION` warning |
| `negatable` | Boolean accepts `--no-<name>` |
| `accepts_bool_literal` | Boolean accepts `--flag=true|false` |
| `terminates_parsing` | Option value ends option parsing (`python -c`, `-m`) |
| `description`, `doc_ref`, `version_range` | Documentation & per-option version gating |

### `SubcommandSpec`

`name`, `description`, `aliases[]`, `options[]`, `subcommands{}`,
`positionals[]`, `version_range`, `deprecated`, `deprecated_message`,
`unknown_option_policy?`, `unknown_subcommand_policy?`, `option_style?`,
`opaque`, `doc_ref`.

### `PositionalSpec`

`name`, `min_count`, `max_count` (`null` = unlimited), `choices[]`,
`pass_through_rest` (everything after this slot belongs to a nested program),
`description`.

### `SpecSource`

| Field | Notes |
|---|---|
| `type` | `local-help-snapshot` (built-in), `verified-adapter`, `official-docs`, `trusted-help-probe` |
| `references[]` | Official documentation URLs |
| `snapshot` | Path to captured help text (e.g. `specs/git/help/_root.txt`) |
| `verified_at` | ISO date of verification |
| `verified_version` | Full version string reported by the tool (`Docker version 29.10.2`) |
| `notes` | Curation notes and known limits |

## Built-in coverage (v0.2.0)

| Tool | Tested version | Version range | Root subcommands | Option entries | Source |
|---|---|---|---|---|---|
| `git` | 2.49.0 (2.49.0.windows.1) | `>=2.30,<3` | 60 | 1430 | `git <cmd> -h` snapshots + curated `config`, `rev-parse`, `stash`/`remote` nested, global options; `worktree` nested captured |
| `docker` | 29.10.2 | `>=24.0,<30` | 58 (incl. `compose`, `buildx` opaque) | 1342 | `docker <cmd> --help` snapshots; `compose` tree from Docker Compose v5.8.1 (`docker-compose --help`) |
| `kubectl` | 1.38.0 | `>=1.28,<2` | 43 | 946 | `kubectl <cmd> --help` + `kubectl options` global flags; `top pod/node` resource aliases |
| `gh` | 2.96.0 | `>=2.40,<3` | 33 (194 leaf commands) | 1020 | `gh <cmd> <sub> --help` snapshots (FLAGS + INHERITED FLAGS) |
| `npm` | 11.21.3 | `>=9.0,<12` | 72 | 121 | `npm --help` command list + merged config options from `npm <cmd> --help`; short aliases `-D/-P/-O` curated from npm docs |
| `pnpm` | 12.19.0 | `>=9.0,<13` | 97 | 3828 | `pnpm --help` & `pnpm <cmd> --help` (clap) snapshots incl. aliases |
| `pytest` | 9.0.2 | `>=8.0,<10` | — | 91 | `pytest --help` snapshot; closed choices for `--tb`, `--color`, `--pastebin`, `--capture`, `--assert`, log levels |
| `uv` | 0.14.0 | `>=0.8,<1` | 23 (54 leaf commands) | 1290 | `uv --help` & nested `--help` snapshots |
| `python` | 3.14.3 | `>=3.10,<4` | — | 22 | curated from `python --help` snapshot |

All help snapshots are stored under `specs/<tool>/help/`. `specs/index.json`
maps names and aliases to spec files.

### Policies and honesty

- **Open subcommands**: `git` (aliases, external `git-<cmd>`), `gh`
  (extensions, aliases), `docker` root + `compose` (plugins), `pnpm` (package
  scripts via `pnpm <script>`). Unknown names are `UNVERIFIED` unless they are
  a close typo of a known name (edit distance 1, or ≤2 for longer names), which
  is a definitive `UNKNOWN_SUBCOMMAND`.
- **Open options**: `npm` (config keys as `--key=value`), `pnpm` (rc options).
  Unknown options are `UNVERIFIED` unless they are a high-confidence typo.
- **Opaque nodes**: `docker buildx` — `UNVERIFIED` with an explicit finding.
- **Pass-through**: `docker run/create IMAGE [COMMAND...]`, `docker exec`,
  `docker compose exec/run`, `python -c/-m`, `python script.py ...`,
  `uv run COMMAND ...`, `uv tool run COMMAND ...`, `npm run/test ... -- ...`,
  `pnpm run/test/exec/dlx ...` — arguments after the pass-through point are
  not validated and are documented as a limitation.
- **Wrappers**: `env`, `sudo`, `command`, `time`, `nohup`, `timeout` are
  parsed with built-in tables (`evidence.source = "builtin-wrapper"`); `env -S`
  is left `UNVERIFIED` because CmdProof refuses to split/evaluate strings.

## Rebuilding built-in specs

`scripts/build_specs.py` (maintainer tool, not part of runtime) captures help
from installed tools and writes snapshots + `spec.json` + `index.json`. Tool
binaries are located from `PATH` or `CMDPROOF_TOOLS_DIR` (default:
`<temp>/opencode/cmdproof-tools`, where `kubectl.exe`, `docker/docker.exe`,
`docker-compose.exe`, and a `pytest-venv` lived on the build machine). Reuse
existing snapshots with `CMDPROOF_REUSE_SNAPSHOTS=1`.

Requirement: never add a flag from memory. If a flag is added to a curated
list, cite the official documentation URL in the spec's `source.references` or
`notes`, and add dataset/test cases.

## Plugin adapters

Third-party packages register specs via the `cmdproof.adapters` entry point.
Try the [installable Hello CLI example](../examples/adapters/hello-cli/README.md)
for a complete package, real parser, provenance and offline validation commands.

```toml
[project.entry-points."cmdproof.adapters"]
mycli = "my_pkg.adapters"
```

```python
# my_pkg/adapters.py
def load_specs() -> list[dict]:
    return [{...}]  # validated with CommandSpec.model_validate
```

The entry point can name a module (`my_pkg.adapters`) or an object within a
module (`my_pkg.adapters:adapter`), as long as the loaded target exposes a
callable, no-argument `load_specs()`. It can return `CommandSpec` instances or
dictionaries accepted by `CommandSpec.model_validate`. Do not point the entry
point at the loader function itself: CmdProof looks for its `load_specs`
attribute. Installing any third-party adapter imports its Python code; only
install adapters you trust.

Resolution priority: built-in spec → plugin adapter → cached local spec (from
an explicit help probe) → `None` (`UNVERIFIED`). A broken plugin is ignored and
never crashes resolution. `source.type: "verified-adapter"` should be used with
references and `verified_version`.

## Trusted help probe (Mode B) and cached specs

`cmdproof specs refresh <tool> --allow-help-probe` runs only for the allowlist
(`git`, `docker`, `kubectl`, `gh`, `npm`, `pnpm`, `pytest`, `uv`, `python`):

1. resolves the executable from `PATH` (no paths accepted);
2. runs `--version` and `--help` with argv arrays, `shell=False`, minimal env,
   temp cwd, `stdin=DEVNULL`, timeout (default 5 s; process tree killed on
   timeout), output capped at 512 KiB;
3. extracts the version and newly seen top-level `--long` option names (max
   200), preserving existing option metadata and adding new names with
   provisional value semantics (`takes_value: true, value_optional: true`);
4. writes `probe/<tool>.json` in the cache directory and records the version in
   `versions.json`;
5. marks the cached spec `source.type: "trusted-help-probe"`,
   `confidence: medium`, with timestamp.

When a target version is known (explicit `--target-version` or the cached
probe version), CmdProof:
- validates with the built-in spec if the version is inside `version_range`;
- switches to the cached local spec if it matches the version better;
- returns `UNVERIFIED` + `VERSION_MISMATCH` otherwise (no token-level claims).

Nothing in the probe path ever executes the user's command. A help invocation
is still executing the tool's binary and is documented as not an absolute
security guarantee.
