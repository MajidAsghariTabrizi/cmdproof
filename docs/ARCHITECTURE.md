# Architecture

> One validation engine. Multiple integration surfaces.

CmdProof separates *what is known about a CLI* (specifications) from *how a
command is checked* (the engine) and from *where the check is triggered*
(integration surfaces). Every surface calls the same deterministic engine and
returns the same versioned result schema.

```text
                    AI AGENTS / DEVELOPERS
                            |
        +-------------------+-------------------+
        |                   |                   |
       MCP             Native Hooks         CLI / SDK / CI
        |                   |                   |
        +-------------------+-------------------+
                            |
                     CmdProof Core
                            |
        +-------------------+-------------------+
        |                   |                   |
      Parser            Resolver            Validator
        |                   |                   |
        +-------------------+-------------------+
                            |
                    Command Registry
                            |
        +-------------------+-------------------+
        |                   |                   |
   Built-in Specs     Version Cache      Trusted Probes (explicit)
                            |
                  Structured Findings
                            |
              +-------------+-------------+
              |             |             |
             Text          JSON          SARIF
```

## Modules (`src/cmdproof/`)

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic v2 public models: `ValidationResult`, `Finding`, `Evidence`, `ScanResult`, `CommandSpec`, `OptionSpec`, `SubcommandSpec`, `PositionalSpec`, `SpecSource`, `SupportedCommand`, `Explanation`. |
| `parser/shell.py` | Static tokenizer for *simple* POSIX-style commands + structured argv parser. No shell, no eval, no expansion. Rejects complex syntax explicitly. |
| `registry/store.py` | Lazy, cached specification lookup. Priority: built-in spec → plugin adapter (`cmdproof.adapters` entry point) → cached local spec → `None` (UNVERIFIED). |
| `registry/versions.py` | Version extraction and PEP 440-style range checks (`packaging`). |
| `validator/engine.py` | Walks the argv against a spec node: subcommands, options, values, positionals, duplicates, deprecations, version mismatch; builds findings and status. |
| `validator/wrappers.py` | Built-in option tables for `env`, `sudo`, `command`, `time`, `nohup`, `timeout`; strips them and validates the nested command. |
| `suggestions/` | Optimal-string-alignment edit distance, prefix fallback, unambiguous-best-only suggestions. |
| `evidence/` | Evidence construction and the documentation catalogue for every finding code. |
| `scanner/` | Static extraction of commands from Markdown, shell scripts, Makefiles, GitHub Actions, GitLab CI, Dockerfiles and Compose files; workspace confinement for `scan_script`. |
| `probe/` | Mode B explicit allowlisted help probe with sanitised environment, timeout + process-tree kill, bounded output, cache writes. |
| `output/` | Human text renderer, JSON renderer, SARIF 2.1.0 renderers. |
| `hooks/` | Claude Code / OpenAI Codex `PreToolUse` handlers. |
| `initcfg.py` | Guided `init`: detect harnesses, plan merges, unified diffs, backups, confirmation. |
| `preflight/` | Static execution preflight: `PreflightResult` contract, deterministic rule catalog, allowlisted read-only context readers, risk derivation and advisory harness guidance. Never executes commands or scripts. |
| `mcp/server.py` | Official MCP Python SDK (`MCPServer`) server exposing six tools over stdio (including read-only `plan_command`). |
| `integrations/` | Optional framework wrappers (OpenAI Agents SDK, LangChain, CrewAI, Google ADK) with lazy third-party imports. |
| `cli.py` | Argparse CLI, stable exit codes, all subcommands (including `preflight`). |
| `api.py` | Public Python API: `validate_command`, `validate_argv`, `plan_command`, `scan_script`, `scan_paths`, `scan_text`, `build_correction`, `list_supported_commands`, `explain_finding`. |

## Validation pipeline

1. **Parse** — `parse_command` tokenises a quoted simple POSIX command or
   `parse_argv` validates a list. Unsupported constructs (pipelines, lists,
   redirections, command substitution, variable expansion, subshells,
   multi-line input, null bytes, over-limit inputs) short-circuit to status
   `UNSUPPORTED` with a `UNSUPPORTED_SYNTAX` finding.
2. **Wrappers** — leading `VAR=value` assignments are recorded by the parser;
   known wrappers (`sudo`, `env`, `command`, `time`, `nohup`, `timeout`) are
   parsed with built-in wrapper specs and stripped. Remaining tokens form the
   inner command. Wrapper option errors return `INVALID` with
   `evidence.source = "builtin-wrapper"`.
3. **Resolve** — the executable name (path and `.exe/.cmd/.bat` stripped) is
   looked up in the registry. No specification ⇒ `UNVERIFIED` /
   `UNVERIFIED_COMMAND` with `confidence: low` and `evidence.source: "none"`.
4. **Version gate** — if a target version is known (explicit
   `--target-version`/argument or a version cached by an explicit help probe)
   and it is outside the specification's `version_range`, a cached local spec
   for that version is used if present; otherwise `UNVERIFIED` /
   `VERSION_MISMATCH` and no token-level claims are made.
5. **Walk** — tokens are matched against the current node (root or nested
   subcommand):
   - subcommands (names + aliases) descend and inherit global options;
   - unknown subcommand: `UNKNOWN_SUBCOMMAND` error when the node is closed or
     the typo is within edit distance of a known name; otherwise
     `UNVERIFIED_COMMAND` (open policy for extensible CLIs such as git, gh,
     docker plugins, pnpm scripts);
   - unknown option: `UNKNOWN_OPTION` error on closed nodes; on open nodes
     (npm config keys, pnpm rc options) a high-confidence typo is an error and
     anything else is `UNVERIFIED_COMMAND`;
   - options handle `--opt`, `--opt=value`, optional values (`--color[=WHEN]`),
     short bundles (`-abc`), attached short values (`-mmsg`), negation
     (`--no-verify`) and npm-style boolean literals (`--save-dev=false`);
   - value choices, missing values, duplicate conflicting values, deprecations
     and option version ranges are evaluated;
   - positionals are checked against slots with min/max counts, choices and
     pass-through slots (`docker run IMAGE COMMAND...`, `python script.py ...`,
     `uv run COMMAND ...`);
   - opaque subcommands (recognised but not modelled, e.g. `docker buildx`)
     produce `UNVERIFIED` immediately.
6. **Status** — any `error` finding ⇒ `INVALID`; else any unverifiedness ⇒
   `UNVERIFIED`; else `VALID` (warnings such as `DEPRECATED_OPTION` or
   `DUPLICATE_CONFLICT` keep the status `VALID`).
7. **Result** — `ValidationResult` is assembled; `original_command_executed`
   is a constant `False`. There is no code path that spawns a process during
   validation (enforced by tests).

## Specification model

`specs/index.json` maps executable names and aliases to `specs/<tool>/spec.json`.
Each `CommandSpec` carries:

- `name`, `executable`, `aliases`, `description`
- `version_tested`, `version_range` (e.g. `>=8.0,<10`)
- `platforms`, `confidence`, `adapter_version`, `schema_version`
- `source`: `{type, references[], snapshot, verified_at, verified_version, notes}`
- `global_options`, `subcommands` (recursive), `positionals`
- `unknown_option_policy`, `unknown_subcommand_policy`, `option_style`
- per node: `options`, `positionals`, `aliases`, `deprecated`, `opaque`,
  `version_range`

Specs are generated by `scripts/build_specs.py` (maintainer tool) from the real
`--help`/`-h` output of installed CLIs; raw output is preserved under
`specs/<tool>/help/` and referenced from `source.snapshot`. Curated additions
(e.g. `git config`, `git rev-parse`, `git stash` nested commands, kubectl `top`
resource aliases) are documented in `source.notes` and `docs/COMMAND_SPECIFICATIONS.md`.

## Registry caching

- Built-in specs are indexed through `specs/index.json` and loaded lazily per
  executable; only the specification needed for the current command is parsed.
- Loaded specs are cached in memory for the lifetime of a `SpecStore` (the
  default store is an LRU-cached singleton per process).
- Cached local specs produced by explicit help probes live in the user cache
  directory (`%LOCALAPPDATA%\cmdproof\cache` on Windows,
  `$XDG_CACHE_HOME/cmdproof` or `~/.cache/cmdproof` elsewhere; override with
  `CMDPROOF_CACHE_DIR`):
  - `probed/<tool>.json` — cached `CommandSpec`
  - `versions.json` — detected versions from probes
- `cmdproof cache info|path|clear` inspects or removes the cache. Raw commands
  and environment secrets are never written to the cache.
- The wheel bundles `specs/` as `cmdproof/_builtin_specs` via Hatch
  `force-include`, so installed tools carry their specifications.

## Statuses and finding codes

| Status | Meaning |
|---|---|
| `VALID` | Every token matched the verified specification (warnings allowed). Not an authorization. |
| `INVALID` | At least one definitive error finding. |
| `UNVERIFIED` | CmdProof has no verified evidence: unknown executable, open construct, version mismatch, opaque subcommand. |
| `UNSUPPORTED` | Input uses shell syntax outside the simple-command subset (or violates limits). |

Finding codes: `UNKNOWN_COMMAND`, `UNKNOWN_SUBCOMMAND`, `UNKNOWN_OPTION`,
`MISSING_OPTION_VALUE`, `INVALID_OPTION_VALUE`, `INVALID_ARGUMENT_VALUE`,
`UNEXPECTED_ARGUMENT`, `MISSING_REQUIRED_ARGUMENT`, `DUPLICATE_CONFLICT`,
`DEPRECATED_OPTION`, `DEPRECATED_SUBCOMMAND`, `VERSION_MISMATCH`,
`UNVERIFIED_COMMAND`, `UNSUPPORTED_SYNTAX`.

Every finding carries: `code`, `severity`, `message`, `token`, `option`,
`suggestion`, `suggestion_confidence`, `cli_version`, `confidence`,
`definitive`, `evidence {source, reference, docs, spec_name, spec_version,
spec_confidence, explanation}`, `doc_ref`, `details`.

## Integration surfaces

| Surface | Kind | Enforcement |
|---|---|---|
| CLI (`cmdproof check/scan`) | Native tool | Exit codes 0/1/2/3 |
| MCP server (`cmdproof mcp serve --transport stdio`) | Native protocol | Agent-invoked; host keeps approvals |
| Claude Code hook (`cmdproof hook claude-code`) | Pre-execution hook | `permissionDecision: "deny"` only; no approval |
| OpenAI Codex hook (`cmdproof hook codex`) | Pre-execution hook | Same JSON contract per Codex hooks docs |
| GitHub Action (`action.yml`) | CI | Non-zero exit on blocking findings |
| pre-commit hook | Local commit gate | Non-zero exit on blocking findings |
| Python SDK (`cmdproof.api`) | Native library | Caller decides |
| OpenAI Agents SDK / LangChain / CrewAI / Google ADK wrappers | Native tools (lazy optional deps) | Agent-invoked |
| Cursor / Gemini CLI / VS Code | MCP-based configs | Agent-invoked |
| `AGENTS.md` / `SKILL.md` | Instruction-only | No enforcement |

## Public schema versioning

`ValidationResult.schema_version` and `CommandSpec.schema_version` are `"1"`.
JSON Schemas are generated from the Pydantic models into `schemas/` by
`scripts/generate_schemas.py` and checked for equality in tests. Field additions
are backward-compatible within schema v1; breaking changes bump the version.
The JSON output is independent from terminal colour and text formatting.

## Performance notes

Measured on the maintainer's machine (see `benchmarks/reports/REPORT.md`):

- in-process validation against a warm store: sub-millisecond mean/median;
- first validation with a fresh store (lazy spec load + JSON parse): single-digit
  milliseconds;
- `cmdproof check` as a fresh Python process: dominated by interpreter startup
  (~0.3 s), which is why hooks/agents should prefer the MCP server or a
  long-lived process when latency matters.

## What CmdProof deliberately does not do

- It does not execute, evaluate, expand or rewrite the command being validated.
- It does not run arbitrary binaries to discover capabilities; only the
  explicit, allowlisted Mode B probe can run `<tool> --help`/`--version`.
- It is not a sandbox, permission system, security scanner or sandbox boundary.
- It does not infer flags from memory or an LLM; every option comes from
  captured help output, official documentation, or an explicitly recorded
  probe.
