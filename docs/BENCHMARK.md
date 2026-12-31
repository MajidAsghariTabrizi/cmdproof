# Competitive and Technical Benchmark

*Research date: 2026-12-31. Facts about third-party projects were taken from
their public repositories/documentation on that date. CmdProof does not claim to
be the first tool in this space.*

## Why this document exists

CmdProof sits at the intersection of shell static analysis, CLI documentation
tooling and AI-agent guardrails. The goal of this benchmark is to understand
what each neighbouring project does well, where its boundary is, and what
CmdProof should learn — not to dismiss competitors.

## At a glance

| Project | Primary purpose | Input | Version-aware CLI contract validation? | Executes input? | License | What CmdProof learns |
|---|---|---|---|---|---|---|
| **ShellCheck** (`koalaman/shellcheck`) | Static analysis / lint for shell scripts (portability, quoting, pitfalls) | Shell script text | No (shell semantics, not per-CLI flags/subcommands) | No | GPL-3.0 | Stable rule IDs, clear diagnostics with fix hints, low false-positive discipline |
| **actionlint** (`rhysd/actionlint`) | Static checker for GitHub Actions workflow files | Workflow YAML | No (workflow schema/expressions; shellcheck integration for `run:`) | No | MIT | Structured diagnostics with file/line, SARIF-like machine output, CI ergonomics |
| **pre-commit** (`pre-commit/pre-commit`) | Multi-language git hook framework | Staged files | N/A (framework) | Yes (runs configured hooks) | MIT | `.pre-commit-hooks.yaml` contract, `entry`, `language: python`, `types_or`, `pass_filenames` |
| **MCP Python SDK** (`modelcontextprotocol/python-sdk`) | Official SDK for MCP servers/clients | JSON-RPC tools/resources | N/A (protocol layer) | N/A | MIT | Tool schemas, structured output, stdio transport, discovery contracts; in mcp 2.x `FastMCP` is `MCPServer` |
| **halp** (`orhun/halp`) | Finds the right help/version flag for a CLI and offers man/cheat sheet prompts | CLI name | Partially — checks a predefined list of common flags (`-h`, `--help`, `-V`, ...), not argument validation | Yes (runs the CLI with candidate flags) | MIT | Convenience of "what flag gives me help"; shows why executing arbitrary CLIs is common and why CmdProof separates explicit probing from validation |
| **Flagcheck** | Public search on GitHub finds no notable CLI-flag validation project under this name; the "flagchecker" repo is a CTF cheating-detection kernel module (unrelated) | — | — | — | — | Name collision checked; document that the name does not identify a competing product |
| **cli-schema-mcp** (`tosin2013/cli-schema-mcp`) | MCP server giving AI agents version-pinned CLI flag schemas for OpenShift/Kubernetes-family CLIs (`oc`, `kubectl`, `kustomize`, `podman`, `tkn`, `virtctl`, `helm`, `nmstatectl`) | MCP tool call | Yes — rejects flags missing from extracted schema for a CLI version | No (server never runs binaries; contributor tool extracts from release binaries) | Apache-2.0 | Closest adjacent project; validates CmdProof's core thesis. Differences below. |
| **mcp-shellcheck** (`Ev3lynx727/mcp-shellcheck`) | MCP wrapper exposing ShellCheck lint | MCP tool call | No (script linting) | No | — | MCP distribution of static analysis; complementary to CmdProof |
| **bash-completion / carapace / inshellisense** | Shell completion generators | Shell context | Completion lists only, not validation results | No | varies | Completion metadata is a possible future spec source |
| **argparse / clap / cobra / click** | CLI frameworks | Program definition | Produce help/completion, not cross-tool validation | N/A | MIT/Apache | Specs could be extracted from framework definitions (`uv`, `pnpm` are clap; `kubectl`, `gh`, `docker` are cobra/pflag) |
| **man / mandoc / tldr / navi** | Documentation readers/cheatsheets | Docs | No validation | No | varies | Docs are evidence, not contracts; CmdProof links findings to provenance |
| **bashlex / tree-sitter-bash / shlex** | Shell parsing libraries | Shell text | No CLI contract awareness | No | varies | Shlex is not a complete Bash parser — CmdProof uses a bounded simple-command parser and explicitly rejects complex syntax |

## Detailed notes

### ShellCheck

- **Purpose:** catches shell-language bugs (quoting, word splitting, POSIX
  portability, common pitfalls) in shell scripts.
- **Environments:** Linux, macOS, Windows; Haskell binary; packages in many
  distros; online playground; editor integrations; CI via action.
- **Input/output:** shell script → diagnostics with rule IDs (`SCxxxx`),
  severity and optional fixes; several output formats (tty, gcc, json, checkstyle).
- **Validation capabilities:** deep shell-semantics analysis; no knowledge of
  whether `docker run --foo` or `pytest --verbsoe` is a real option.
- **Limitations for our problem:** it validates the *shell*, not the *CLI
  contract*; a syntactically perfect script calling a nonexistent flag is clean
  to ShellCheck.
- **What CmdProof learns:** numeric/stable finding codes, suggestion quality,
  suppression/severity design.
- **Must not duplicate:** shell-language linting. CmdProof should compose with
  ShellCheck (e.g. actionlint runs ShellCheck on `run:` blocks), not replace it.

### actionlint

- **Purpose:** static checker for GitHub Actions workflow files: syntax, schema,
  expressions, shellcheck/pyflakes integration.
- **Architecture:** Go, single binary, rule-based diagnostics, `-format` options
  including SARIF-like output.
- **What CmdProof learns:** CI-first diagnostics with `file:line`, machine
  output and action packaging; workflows are a first-class scan target.
- **Must not duplicate:** YAML workflow schema validation; CmdProof only
  extracts `run:` commands for CLI-contract validation.

### pre-commit

- **Purpose:** framework to manage and run multi-language git hooks.
- **Contract:** `.pre-commit-hooks.yaml` in the hook repo declares `id`, `name`,
  `entry`, `language`, `types_or`, `files`, `pass_filenames`, `require_serial`.
- **What CmdProof learns:** ship root `.pre-commit-hooks.yaml` with
  `language: python`, let pre-commit pass filenames to `cmdproof scan`.
- **Must not duplicate:** hook orchestration, environment isolation.

### MCP Python SDK

- **Purpose:** official Python SDK for MCP servers and clients.
- **Facts (as of mcp 2.4.1):** server API is `MCPServer` in
  `mcp.server.mcpserver` (`FastMCP` was renamed in 2.x); `.tool()` registers
  typed tools with structured output; `server.run(transport="stdio")` serves
  local stdio.
- **What CmdProof learns:** typed tools with strict schemas, explicit
  descriptions, structured content, deterministic outputs, request size limits.
- **Must not duplicate:** protocol implementation. CmdProof uses the official
  SDK and pins `mcp>=2.4,<3`.

### halp

- **Purpose:** helps users find which flags a CLI uses for help/version and
  opens man pages or cheat sheets.
- **Architecture:** Rust CLI (crates.io `halp`), runs candidate flags against the
  target command, optional LLM/man integration in its feature set.
- **Limitation:** it does not validate a proposed command's arguments against a
  version-specific contract; it discovers how to ask for help.
- **What CmdProof learns:** developer UX around "I don't remember the flag".
  CmdProof offers `specs refresh --allow-help-probe` as an *explicit*,
  sandboxed-ish (arg-array, minimal env, timeout) probing mode instead of
  silently executing arbitrary binaries during validation.

### Flagcheck

- GitHub search on 2026-12-31 finds no general CLI flag-validation tool named
  "Flagcheck"; repositories with that name are unrelated (e.g. a CTF security
  kernel module). Naming check for "cmdproof" found no existing GitHub repo,
  PyPI package, or npm package (see Phase 0 notes in the repository history).

### cli-schema-mcp (closest adjacent project)

- **Purpose:** vendor-neutral MCP server exposing version-pinned CLI flag
  schemas so agents can reject hallucinated flags before suggesting them.
- **Coverage:** OpenShift/Kubernetes-family CLIs (`oc`, `kubectl`, `kustomize`,
  `podman`, `tkn`, `virtctl`, `helm`, `nmstatectl`), multiple pinned versions.
- **Architecture:** schema YAML per CLI/version, extraction at contribution
  time from release binaries (checksums verified), stored catalog served over
  MCP; HTTP transport plus OCI artifact distribution; `get_flags`,
  `list_subcommands`, `validate_command`, `detect_version`, `list_supported`,
  `get_download_info` tools.
- **Strengths:** broad version pinning for Kubernetes-family tools, automated
  catalog extraction in CI, air-gapped OCI distribution, schema-driven YAML
  onboarding.
- **What CmdProof does differently (implemented in v0.1):**
  - ships as one Python package with **CLI + Python SDK + MCP + native
    pre-execution hooks (Claude Code, Codex) + CI/pre-commit + framework
    wrappers**, not only an MCP server;
  - distinct statuses `VALID / INVALID / UNVERIFIED / UNSUPPORTED` with
    evidence, confidence, `definitive`, provenance snapshots and suggested
    corrections (edit distance + prefix), instead of accept/reject only;
  - **never runs the binaries during validation**; explicit, allowlisted Mode B
    probe caches specs and detected versions locally;
  - covers developer-workflow CLIs (git, docker+compose, kubectl, gh, npm,
    pnpm, pytest, uv, python) including wrappers (`sudo`, `env`, `timeout`),
    value choices, positional arity, deprecations and version ranges;
  - repo scanner and SARIF output for docs/CI files.
- **What CmdProof must not duplicate:** cli-schema-mcp's OCI artifact shipping
  and large multi-version catalogs. CmdProof instead records a verified range
  and lets an explicit probe refresh a local spec for the installed version.
  If the two projects converge on a JSON schema, sharing extracted specs would
  be a sensible collaboration.
- **What CmdProof can learn:** automated extraction of versioned catalogs from
  upstream release artifacts in CI (future work), YAML-driven adapter
  registration for simple CLIs.

## Newer/adjacent projects discovered

- `tosin2013/cli-schema-mcp` (2026, Apache-2.0, 0 stars at research time):
  see above.
- `Ev3lynx727/mcp-shellcheck`: MCP wrapper around ShellCheck; complementary.
- Various personal attempts at "validate shell commands before AI agents run
  them" exist as small repos; none of them offered a tested, packaged,
  multi-surface tool at the time of research. This is an observation about the
  projects found, not a claim of uniqueness.

## Differentiation implemented by CmdProof v0.1

1. **Evidence-backed, version-aware spec model** with per-node policies
   (`closed`/`open`/`opaque`) so unknown constructs become `UNVERIFIED` rather
   than false `INVALID`.
2. **One engine, many enforcement surfaces**, including native Claude Code and
   Codex `PreToolUse` handlers that follow the current documented hook schemas.
3. **Never execute during validation** and an opt-in allowlisted help probe
   with process-tree timeout kill and bounded output.
4. **Safe handling of unsupported syntax** — explicit `UNSUPPORTED` instead of
   silently ignoring pipelines/redirects.
5. **Suggested corrections with confidence**, never auto-applied.
6. **Deterministic, schema-versioned JSON + SARIF** outputs; stable exit codes.
7. **A reproducible benchmark** (`benchmarks/`) that publishes false positives
   and false negatives instead of a single accuracy marketing number.

## Explicit non-claims

- CmdProof is not the first command validator or MCP server; see
  `cli-schema-mcp`, `mcp-shellcheck` and the tools above.
- The name "cmdproof" was not found on GitHub, PyPI or npm at research time;
  this is not legal advice and does not claim global uniqueness or trademark
  protection.
- Benchmark numbers in `benchmarks/reports/REPORT.md` describe agreement with a
  curated dataset on one machine, not universal accuracy.
