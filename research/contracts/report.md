# Machine-readable CLI contracts: can CLI maintainers publish descriptions for AI agents?

**CmdProof research · Mission 07 (Section 14) · evidence snapshot 2026-12-31 (UTC) · CmdProof 0.3.1**

> **This is not a new standard.** This page studies whether CLI maintainers can
> publish a machine-readable description of their own CLI for AI agents. It
> surveys what already exists, identifies where the real gap is, and reports a
> small local proof of concept (`cli-contract-poc-v0.1`). The POC is an
> experiment, not a proposed standard: it has no adoption, no governance and no
> compatibility promise. Any durable answer should come from adopting and
> connecting existing ecosystems, not from declaring another schema.

## Executive summary

- **The gap is not another schema.** Formats and generators already exist:
  parser frameworks generate shell completions, man pages and Markdown docs;
  oclif ships a JSON manifest; Usage specifies CLIs in KDL; Carapace and
  Fig/Amazon Q maintain completion specs; MCP and agent SDKs describe tool
  arguments with JSON Schema. What is missing is **producer-published contracts
  with version ranges, deprecation/removal semantics, provenance and a
  validation/compatibility layer**.
- **Producer frameworks mostly emit consumer artifacts.** clap, Cobra, Click,
  Typer and argcomplete are strong at generating shell completions and docs.
  Cobra even publishes a guide for generating LLM-ready CLI docs — as Markdown,
  not as a typed contract. oclif is the closest to an exported manifest
  (`oclif.manifest.json`), but it is a plugin-loading manifest scoped to
  oclif's runtime, without a version range or evidence trail.
- **Completion-spec ecosystems are wide but fragile and completion-first.**
  Fig/autocomplete (now Amazon Q Developer CLI) covers many CLIs via
  third-party specs, but the repository was last pushed 2025-05-05 and the
  Amazon Q CLI README now says it is no longer actively maintained (successor
  Kiro CLI is closed-source). Carapace and its YAML spec are active but aim at
  completions. Usage is the closest active "specification for CLIs", yet it is
  a young single-project ecosystem (1,112 stars), not an industry standard.
- **Agent tool schemas describe the wrapper, not the CLI.** MCP `tools/list`
  returns `inputSchema` (JSON Schema), OpenAI function tools use `parameters`,
  Anthropic tools use `input_schema`, LangChain tools can use `args_schema`.
  They help an agent call a tool safely at runtime; they say nothing about
  which flags a CLI accepts in version 1.8 vs 1.9, what was deprecated, or how
  the knowledge was verified.
- **POC result.** Two real built-in CmdProof specs were exported to
  `cli-contract-poc-v0.1` (`uv pip`: 10 commands, 269 options, 10 deprecated
  options, 32 choice options, 15 evidence refs; `pytest`: 1 command, 116
  options, 14 choice options, 25 evidence refs) with provenance, version range
  and deprecation data fully preserved. A synthetic `acme-deploy` version
  change 1.0.0 -> 1.1.0 produced 3 breaking, 1 warning and 4 compatible changes
  (verdict: breaking). Transforming the POC contracts back into native
  CmdProof specs and validating probe commands with the real engine reproduced
  every class: an added flag invalid on 1.0.0 and valid on 1.1.0, a deprecated
  flag flagged with a warning, a removed choice, removed option and removed
  subcommand rejected after the change.
- **Recommendation.** Treat CmdProof as a **compatibility and validation layer
  between CLI producers and AI consumers**, and grow it incrementally: consume
  existing producer artifacts (oclif manifests, Usage specs, help snapshots,
  completions as hints), export a provenance-carrying contract only behind
  pilot demand, dogfood version diffs on CmdProof's own specs, and pursue one
  or two pilot CLI maintainers before proposing anything broader.

## Scope, method, and evidence

Every external link in this report was fetched on 2026-12-31 (UTC) — final
verification pass 20:56:21Z–20:59:13Z — with read-only HTTP GET requests. The
exact URLs, fetch timestamps, HTTP statuses, byte counts and what each page
verified are recorded in `research/contracts/sources.md`; GitHub star and
push-date numbers are point-in-time values from the GitHub REST API in the same
pass. Two pages (`usage.jdx.dev/spec/reference/` and `clig.dev`) returned HTTP
200 but timed out mid-transfer; only content that arrived was used, and both
rows are marked in `sources.md`.

This is a documentation-and-source survey of 17 entries, not an exhaustive
market census. Interviews with CLI maintainers were not part of this mission,
so statements about "what maintainers want" are inferences from published
artifacts, not measured demand. Where this report says a framework has no
manifest, it means no manifest was found in the fetched documentation or
source — not that it cannot exist.

## Landscape: what already exists

"Format exists" is different from "CLI maintainers publish contracts." The
table separates producer frameworks, completion-spec ecosystems, help tooling,
agent tool schemas and general schema standards.

| Name / ecosystem | What it describes | Machine-readable? | Adoption / provenance (snapshot 2026-12-31 UTC) | Gap for agent CLI safety |
|---|---|---|---|---|
| [clap](https://docs.rs/clap/latest/clap/) with [clap_complete](https://docs.rs/clap_complete/latest/clap_complete/) and [clap_mangen](https://docs.rs/clap_mangen/latest/clap_mangen/) (Rust) | CLI parser; companions generate shell completion scripts and ROFF man pages from a `clap::Command`. | Generated artifacts (shell scripts, ROFF); no built-in JSON contract on the fetched docs. | 17,083 stars, active (pushed 2026-12-27). | Completions/man pages are consumer renderings; no version range, deprecation migration data or provenance. |
| [Cobra](https://cobra.dev/docs/how-to-guides/shell-completion/) (Go) | Cobra commands/flags; built-in completion script generation for bash/zsh/fish/PowerShell and a [guide for LLM-ready CLI docs](https://cobra.dev/docs/how-to-guides/clis-for-llms/) using built-in Markdown/Man/ReST generators. | Completion scripts; Markdown/Man/ReST docs for LLMs; no typed JSON contract. | 45,002 stars, active (pushed 2026-12-19). | Markdown helps LLMs read docs, but choices, deprecation and version ranges remain prose; no machine-checkable compatibility. |
| [oclif](https://github.com/oclif/oclif) manifest (Salesforce) | `oclif manifest` generates [`oclif.manifest.json`](https://raw.githubusercontent.com/oclif/oclif/main/docs/manifest.md) describing cached commands: `id`, `aliases`, `args`, `flags`, `description`, `examples`, `hidden`, `state` (`beta`/`deprecated`), `deprecationOptions`, `summary`, `usage` ([types](https://raw.githubusercontent.com/oclif/core/main/src/command.ts), [`Manifest` shape](https://raw.githubusercontent.com/oclif/core/main/src/interfaces/manifest.ts)). | Yes — JSON manifest emitted by the framework. | 9,614 stars, active (pushed 2026-12-31); Salesforce-maintained. | Scoped to oclif's plugin runtime; no cross-framework contract, version range, per-option evidence or compatibility diff. |
| [Click](https://click.palletsprojects.com/en/stable/shell-completion/) / [Typer](https://typer.tiangolo.com/tutorial/options-autocompletion/) / [argcomplete](https://github.com/kislyuk/argcomplete) (Python) | Runtime shell completion for options, arguments and values (`shell_complete`, Typer `autocompletion`, argparse + argcomplete). | Completion protocol/scripts; no published manifest found in the fetched docs. | Mature, widely used Python tooling; individual project metrics not collected for this table. | Completion is interactive and shell-bound; agents need a static, versioned contract. |
| [Usage](https://github.com/jdx/usage) (jdx) | KDL "specification for CLIs" ([spec reference](https://usage.jdx.dev/spec/reference/)): commands, flags, arguments, completions, config, shared flags, argument groups, outputs and exit codes, Markdown docs, man pages and generated TypeScript/Python SDKs. | Yes — KDL spec file plus Rust framework/CLI. | 1,112 stars, active (pushed 2026-12-31); single-project ecosystem. | Closest existing CLI spec, but young and not a cross-ecosystem standard; not centered on compatibility diffing, verification evidence or agent validation. |
| [Carapace](https://github.com/carapace-sh/carapace) + [carapace-spec](https://github.com/carapace-sh/carapace-spec) | Multi-shell completion library and a YAML [completion spec](https://raw.githubusercontent.com/carapace-sh/carapace-spec/master/README.md) (`name`, `flags`, `persistentflags`, `completion`, `commands`). | YAML spec (completion-oriented). | 1,523 stars (carapace) and 37 stars (carapace-spec); active. | Completion-first, mostly community-authored; no version ranges, provenance or compatibility semantics. |
| [Fig / Amazon Q Developer CLI completion specs](https://github.com/withfig/autocomplete) | Declarative completion spec for a CLI's `subcommands`, `options` and `args` ([README](https://raw.githubusercontent.com/withfig/autocomplete/master/README.md)); [Amazon Q CLI](https://github.com/aws/amazon-q-developer-cli) was the successor runtime. | TypeScript/declarative completion specs (third-party authored). | 25,203 stars; last push 2025-05-05; Amazon Q repo README (1,984 stars) says no longer actively maintained, successor Kiro CLI is closed-source. | Third-party, not producer-published; product-coupled (Fig -> Amazon Q -> Kiro) and completion-first; illustrates the fragility of external specs. |
| [inshellisense](https://github.com/microsoft/inshellisense) (Microsoft) | Terminal-native runtime for Fig autocomplete with support for 600+ CLIs. | Consumer runtime, not a contract format. | 10,822 stars, active (pushed 2026-12-28). | Solves interactive completion, not versioned producer contracts or pre-execution validation. |
| [help2man](https://www.gnu.org/software/help2man/) | Generates manual pages from a command's `--help` and `--version` output. | Human-readable man pages, not structured. | GNU project, long-lived. | Man pages are prose; agents cannot reliably infer choices or deprecations from them. |
| [bash-completion](https://github.com/scop/bash-completion) | Programmable bash completion functions. | Shell functions/scripts. | Widely deployed; repository active. | Completion scripts encode shell logic, not a portable contract. |
| [MCP tools](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) (`tools/list`) | Tools exposed by an MCP server: `name`, `title`, `description`, `inputSchema` (JSON Schema), optional `outputSchema` (JSON Schema), annotations; called via `tools/call`. | Yes — JSON-RPC + JSON Schema. | MCP is an active protocol with broad client support. | Describes the MCP tool interface an agent calls, not the versioned grammar of an underlying CLI; does not tell an agent which flags exist in an installed CLI version. |
| [OpenAI function calling](https://platform.openai.com/docs/guides/function-calling) | Function tools defined by JSON Schema: `name`, `description`, `parameters`, `strict`. | Yes — JSON Schema for arguments. | Widely used OpenAI API feature. | Same gap: call-time argument schema for an application-defined function, not a CLI contract (and not the CLI's version history). |
| [Anthropic tool use](https://docs.anthropic.com/en/docs/build-with-claude/tool-use/overview) | Tools passed with `name`, `description` and `input_schema`; model returns `tool_use` blocks. | Yes — JSON Schema for inputs. | Widely used Claude API feature. | Same gap: describes a tool definition supplied by the application, not a producer-published CLI description. |
| [LangChain tools](https://docs.langchain.com/oss/python/langchain/tools) | Tools created with `@tool`; optional `args_schema` (Pydantic model or JSON schema) for structured arguments. | Yes — Python/JSON schema for arguments. | Widely used agent framework. | Same gap; framework-level tool description does not validate raw shell commands against a CLI version. |
| [JSON Schema](https://json-schema.org/) | Standard for describing and validating JSON data. | Yes — schema language. | Broad, cross-ecosystem standard underpinning MCP, OpenAI, Anthropic and LangChain tool schemas. | Not a CLI grammar; useful as the structural substrate for any contract. |
| [OpenAPI Specification](https://spec.openapis.org/oas/latest.html) | HTTP APIs (v3.2.1, 10 September 2026). | Yes — API description format. | Broad industry adoption for HTTP APIs. | Not applicable to CLI argument syntax; useful precedent for versioned, machine-readable production contracts (e.g., `deprecated` fields, component schemas). |
| [CLIG](https://clig.dev/) | Human-first command-line interface design guidelines. | No — prose guidance. | Community design guide. | Helpful philosophy, no machine-readable artifact. |

Two honest observations from the table:

1. **The ecosystems that scale are completion ecosystems, and they are mostly
   third-party.** Fig/autocomplete reached 25,203 stars by describing other
   people's CLIs from the outside; Amazon Q's maintenance notice shows the
   fragility of that arrangement. Carapace does the same for multi-shell
   completions. Neither gives a maintainer a canonical, version-aware artifact
   to publish with a release.
2. **Where producers do publish machine-readable data, it is framework-shaped.**
   oclif's manifest is the strongest example, and Usage shows the value of a
   single declarative spec. Neither is a cross-framework contract with
   provenance and version ranges, and neither claims to be an industry
   standard.

## What is missing

1. **Producer publication and discovery.** There is no common artifact a CLI
   maintainer publishes with a release that says "here is the machine-readable
   contract of this CLI for agents." oclif users get a manifest as a side
   effect of the plugin system; everyone else gets `--help`, completions, man
   pages or Markdown docs — or relies on third-party specs.
2. **Version coverage.** Contracts and docs usually describe a snapshot. They
   do not declare a version range with the same precision as CmdProof's
   `version_range` (for example `>=0.8,<1` for `uv 0.14.0`), so an agent
   cannot tell whether a flag exists on the CLI installed in the user's
   environment.
3. **Deprecation and removal semantics.** Deprecation exists in pockets
   (oclif `state: "deprecated"` and `deprecationOptions`, Usage `deprecated_env`,
   OpenAPI `deprecated`), but CLI contracts rarely pair "deprecated" with a
   replacement, a removal timeline and a compatibility classification that CI
   can enforce.
4. **Provenance and evidence.** Consumers cannot see which CLI version was
   verified, from which help snapshot or source, when, by whom, with what
   confidence, and with what known limitations. CmdProof's native specs carry
   this; completion specs and framework manifests generally do not.
5. **A validation and compatibility layer.** Nothing in the surveyed landscape
   takes a contract and (a) checks whether a concrete command is valid for the
   installed CLI version before an agent executes it, or (b) diffs two contract
   versions and classifies breaking vs compatible changes for callers.

## What CmdProof could consume

CmdProof already has the verification and validation engine; the opportunity is
to ingest producer-side artifacts instead of replacing them:

- **oclif manifests** (`oclif.manifest.json`) — commands, flags, args, aliases,
  `state` and `deprecationOptions` map naturally to candidates for a
  `CommandSpec` via an adapter. They still need verification of the version
  range and evidence fields.
- **Usage KDL specs** — commands, flags, arguments, choices and shared flags
  are structurally close to CmdProof's command tree; load them as a candidate
  spec source and record the spec file as the snapshot/evidence.
- **Help snapshots and official documentation** — CmdProof's existing baseline
  (`local-help-snapshot` and `official-docs` sources with `verified_at` and
  `verified_version`); continue to treat `--help` capture as authoritative
  evidence, not as a contract format.
- **Framework-generated completions/man pages/Markdown docs** (clap, Cobra,
  Click, Typer, help2man) — extraction hints only; completion scripts are
  code, not a contract.
- **Carapace / Fig completion specs** — useful low-confidence hints for value
  choices and argument positions. They are third-party and unversioned, so they
  should be marked as hints rather than authoritative evidence.
- **MCP tool schemas** — not a source of CLI grammar, but a distribution and
  description surface: MCP servers (including CmdProof's own) already declare
  agent-facing tool schemas and annotations.

## What CmdProof could export

The POC in `research/contracts/poc/` tests one export shape,
`cli-contract-poc-v0.1`, with these properties:

- **Command tree** with options, aliases, positionals, and value constraints
  (`takes_value`, `value_optional`, `choices`, `repeatable`).
- **Release coverage**: exact `release.version` plus `release.version_range`.
- **Deprecations**: `deprecated` and `deprecated_message` on options and
  commands, preserved verbatim from the spec (including `uv`'s
  `--index-url` / `--extra-index-url` messages).
- **Provenance**: `source_type`, `references` (documentation and pinned source
  links), `snapshot`, `verified_version`, `verified_at`, `confidence`,
  `adapter_version`, source notes, and a mandatory list of `limitations`.
- **Per-option evidence**: option `doc_ref` values (for example pinned
  `uv-cli` source lines) become `option.evidence`.
- **Scope**: full tool or a named subtree (`uv pip`), so consumers know what is
  intentionally omitted.
- **Explicit notice**: every artifact states that it is a proof of concept and
  not a proposed standard.

Potential future exports (not built in this POC): an agent-facing tool schema
fragment for MCP/OpenAI/Anthropic function definitions that includes contract
version and validation guidance, and a producer-side compatibility report for
CI. The POC deliberately does not claim these as standard proposals.

## Where the real interoperability opportunity is

The credible position is **a compatibility and validation layer between CLI
producers and AI consumers** — not another description format competing with
JSON Schema, OpenAPI, Usage or completion specs. Concretely:

1. **Producer publishes with the release.** A contract (in whatever format the
   producer's framework already emits, or a thin exported JSON) travels with
   the CLI release and states its version range, provenance and limitations.
2. **Validation layer normalizes and verifies.** CmdProof ingests that artifact
   into a verified native spec, checks it against captured help/evidence, and
   records the version range. Consumers get one validation path regardless of
   how the producer generated the artifact.
3. **Compatibility layer classifies release-to-release change.** A contract diff
   tells producers (CI gate) and consumers (agents/CI) which changes are
   breaking, warning or compatible. This is the piece that is genuinely missing
   from the surveyed ecosystems.
4. **Agents validate before executing.** MCP/agent tool wrappers point at the
   verified contract; a pre-execution check answers "is this command valid for
   the installed CLI version?" instead of the agent guessing from prose docs.
5. **Feedback loop.** Invalid-command findings and unresolved spec gaps become
   evidence for the producer's contract, improving the next release.

An honest business and ecosystem view: this only matters if producers feel the
pain and agents actually consume the contracts. Neither is proven yet.

## Proof of concept: files, format, and verified results

The POC lives under `research/contracts/poc/` (documented in
`research/contracts/README.md`, format notes in `poc/FORMAT.md`, structural
schema in `poc/cli-contract-poc-v0.1.schema.json`). It is local-only: it reads
`specs/` and runs CmdProof's validator; it never executes a CLI command and
makes no network calls.

### What was built

| Component | Path | What it does |
|---|---|---|
| POC contract format | `research/contracts/poc/FORMAT.md`, `cli-contract-poc-v0.1.schema.json` | Minimal JSON contract (draft 2020-12 schema), explicitly marked proof-of-concept. |
| Exporter | `research/contracts/poc/export_contract.py` | Exports a built-in spec or subtree, preserving provenance, version range, deprecations, choices and evidence. |
| Synthetic proprietary CLI | `research/contracts/poc/fixtures/acme-deploy-1.0.0.contract.json`, `acme-deploy-1.1.0.contract.json` | Invented CLI fixture (clearly marked synthetic) with two versions. |
| Compatibility checker | `research/contracts/poc/check_compatibility.py` | Diffs two contract versions; classifies changes as `compatible`, `warning` or `breaking`. |
| Bridge | `research/contracts/poc/bridge.py` | Converts POC contracts back to native `CommandSpec` dicts and validates probe commands with the real CmdProof engine. |
| Runner | `research/contracts/poc/run_poc.py` | Runs everything, writes `research/contracts/results.json` and deterministic generated files. |
| Tests | `tests/unit/test_contracts_poc.py` | Export preservation, diff classification, JSON Schema validity, bridge outcomes, deterministic `results.json`, report/sources structure. |

### Export results (real specs)

| Exported contract | Source spec | Scope | Release / version range | Commands | Options | Deprecated options | Choice options | Evidence refs | Preservation checks |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `uv-pip` | `specs/uv/spec.json` (sha256 recorded in `results.json`) | subtree `pip` | 0.14.0 / `>=0.8,<1` | 10 | 269 | 10 | 32 | 15 | 12/12 pass |
| `pytest` | `specs/pytest/spec.json` (sha256 recorded) | full | 9.0.2 / `>=8.0,<10` | 1 | 116 | 0 | 14 | 25 | 12/12 pass |

Preservation checks compare the exported contract against the source spec:
references, `verified_version`, `verified_at`, `snapshot`, release version,
`version_range`, source type, command count, option count, deprecated flags,
choice options and evidence references. Examples carried through verbatim:

- `uv pip install --index-url` keeps `deprecated: true` and
  `deprecated_message: "(Deprecated: use `--default-index` instead)"`.
- `uv pip install --resolution` keeps `choices: ["highest", "lowest",
  "lowest-direct"]`; `--reinstall` keeps alias `--force-reinstall` and its
  pinned `uv-cli` source URL as `evidence`.
- `pytest` keeps `plugin_capable: true` and the limitation that plugin-added
  options may exist beyond the contract.

### Synthetic version change: `acme-deploy` 1.0.0 -> 1.1.0

The synthetic fixture (authored for this POC; `acme-deploy` is not a real CLI)
changes between versions: adds `--dry-run` and `--yes` (`-y`), deprecates
`--force` with a message pointing to `--yes`, removes `--legacy-auth`, replaces
`--env` choice `qa` with `preview`, removes subcommand `rollback` and adds
`revert`.

Actual classifier output (also saved in
`research/contracts/poc/generated/acme-deploy-1.0.0-to-1.1.0.compatibility.json`):

| Severity | Kind | Command | Subject | Detail |
|---|---|---|---|---|
| breaking | `subcommand_removed` | `acme-deploy rollback` | `rollback` | removed; nested `--to-revision` collapsed into this change |
| compatible | `subcommand_added` | `acme-deploy revert` | `revert` | additive |
| breaking | `option_removed` | `acme-deploy deploy` | `--legacy-auth` | commands using it become invalid |
| compatible | `option_added` | `acme-deploy deploy` | `--dry-run` | additive |
| compatible | `option_added` | `acme-deploy deploy` | `--yes` | additive |
| breaking | `value_choice_removed` | `acme-deploy deploy` | `--env=qa` | removed from `--env` choices |
| compatible | `value_choice_added` | `acme-deploy deploy` | `--env=preview` | added to `--env` choices |
| warning | `option_deprecated` | `acme-deploy deploy` | `--force` | "Use --yes instead; --force will be removed in 2.0.0." |

Counts: **breaking 3, warning 1, compatible 4 (total 8)**; verdict **breaking**;
`backward_compatible: false`.

### Bridge: contract diff agrees with CmdProof native validation

The POC contracts were transformed back into native `CommandSpec` dicts and
validated with the real CmdProof engine (`cmdproof.api.validate_command`
against an isolated `SpecStore`). Synthetic probes:

| Command | Contract / CmdProof 1.0.0 | Contract / CmdProof 1.1.0 | Diff class |
|---|---|---|---|
| `acme-deploy deploy --env production --tag v1.4.0 --dry-run` | INVALID (`UNKNOWN_OPTION`) | VALID | `option_added` (compatible) |
| `acme-deploy deploy --env production --tag v1.4.0 --force` | VALID | VALID with `DEPRECATED_OPTION` warning | `option_deprecated` (warning) |
| `acme-deploy deploy --env qa --tag v1.4.0` | VALID | INVALID (`INVALID_OPTION_VALUE`) | `value_choice_removed` (breaking) |
| `acme-deploy deploy --env production --tag v1.4.0 --legacy-auth` | VALID | INVALID (`UNKNOWN_OPTION`) | `option_removed` (breaking) |
| `acme-deploy rollback --to-revision 3` | VALID | INVALID (`UNKNOWN_SUBCOMMAND`) | `subcommand_removed` (breaking) |

Round-trip of the exported `uv pip` contract (rebuilt from the POC contract,
not the original spec) also validates as a native `CommandSpec` (`uv 0.14.0`,
range `>=0.8,<1`) and produces:

- `uv pip install --index-url https://example.com/simple requests` -> VALID
  with a `DEPRECATED_OPTION` warning.
- `uv pip install --resolution bogus requests` -> INVALID
  (`INVALID_OPTION_VALUE`).
- `uv pip install --python-platform windows requests` -> VALID.
- `uv pip bogus` -> INVALID (`UNKNOWN_SUBCOMMAND`).

### Reproduce

```powershell
# From the repository root
.\.venv\Scripts\python.exe research\contracts\poc\run_poc.py

# Export one spec manually
.\.venv\Scripts\python.exe research\contracts\poc\export_contract.py --tool uv --subtree pip --out research\contracts\poc\generated\uv-pip.contract.json

# Diff the synthetic contract versions (add --fail-on-breaking for exit code 1)
.\.venv\Scripts\python.exe research\contracts\poc\check_compatibility.py research\contracts\poc\fixtures\acme-deploy-1.0.0.contract.json research\contracts\poc\fixtures\acme-deploy-1.1.0.contract.json

# Run the POC tests
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_contracts_poc.py
```

`results.json` records the source spec sha256, contract sha256, counts,
preservation checks, compatibility result, bridge probes, timestamp and
CmdProof version (0.3.1 at capture time). All four contract documents (two
synthetic fixtures and two generated exports) validate against the POC JSON
Schema.

## Limitations and what this is not

- **Not a standard, not even a proposal.** `cli-contract-poc-v0.1` is an
  internal POC artifact with zero external adoption. It should not be
  presented to maintainers or users as a standard, and it deliberately copies
  conventions from JSON Schema/OpenAPI/completion specs rather than claiming
  novelty.
- **No demand evidence.** No CLI maintainer was interviewed and no agent
  framework consumes the POC contract. The value hypothesis (producers care
  enough to publish, agents benefit enough to consume) is untested.
- **Synthetic demo.** `acme-deploy` is invented; the version change was
  designed to exercise the classifier. The exported real specs are verified
  against local `specs/` only, not against live installed CLIs in this pass.
- **Syntax-level and partial.** The POC contract omits runtime semantics,
  defaults, environment-variable bindings, config files, output formats,
  parser-mechanics flags (`negatable`, terminates-parsing behaviour, etc.),
  global options outside an exported subtree, and signatures/attestation.
- **Heuristic compatibility rules.** Classification is directional (old
  caller vs new contract) and does not detect behavioural breakage (changed
  defaults, output changes, different side effects). It is a starting point
  for a validation layer, not a proof of compatibility.
- **Snapshot and fetch caveats.** Star counts change; two source pages were
  fetched only partially due to transfer timeouts (noted in `sources.md`);
  the landscape table is a 17-entry survey, not a complete census. Absence of
  a manifest in a framework was concluded only from the fetched docs/source.
- **No external writes.** No issues, PRs, messages or registry submissions
  were created for this research.

## Recommendation: incremental next steps

1. **Do not propose a standard.** Keep `cli-contract-poc-v0.1` as a research
   artifact. Language matters: "compatibility and validation layer" is
   defensible today; "standard" is not.
2. **Consume first.** If this line is prioritized, add candidate adapters for
   oclif manifests and Usage KDL specs (plus existing help snapshots),
   normalize them into native `CommandSpec` with provenance, and treat
   Carapace/Fig specs as low-confidence hints only.
3. **Dogfood the compatibility diff.** Run the contract diff across CmdProof's
   own spec revisions (or generate a publishable contract per CmdProof spec
   release) so the rule set is exercised on real CLI evolution before
   generalizing.
4. **Pilot with one or two CLI maintainers.** Approach active projects that
   already show the pain (for example CLIs whose docs/commands changed
   recently, or oclif/Go/Rust CLIs with frequent releases) with a concrete
   offer: export a contract from their existing framework, add a CI compatibility
   diff, and validate agent commands against it. Measure whether they keep it
   updated; only adoption should drive format evolution.
5. **Strengthen the POC only on signal.** If a pilot succeeds, extend the
   format with what the pilot actually needs (more precise version-specific
   options, deprecation timelines, signing/distribution), and consider aligning
   with Usage or another existing spec instead of maintaining a parallel one.
6. **Revisit in a later mission.** Without pilot adoption or maintainer
   demand, stop at this research page and the tested POC rather than expanding
   the roadmap.

## Evidence index

- `research/contracts/sources.md` — URLs, fetch timestamps, HTTP statuses and
  verification notes for every claim in this report.
- `research/contracts/results.json` — machine-readable POC results (exports,
  compatibility diff, bridge probes, timestamps, tool version).
- `research/contracts/README.md` — how to run the POC and tests.
- `research/contracts/poc/` — format docs, JSON Schema, scripts, synthetic
  fixtures and generated contracts.
- `tests/unit/test_contracts_poc.py` — automated checks for the POC and this
  report's structure.
- Repository: [CmdProof](https://github.com/MajidAsghariTabrizi/cmdproof).
