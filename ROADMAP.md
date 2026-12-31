# Roadmap

This roadmap describes direction, not commitments. Items move to `CHANGELOG.md`
only when they are implemented, tested and documented.

## v0.1.x — hardening the core (current)

- Broaden the command-validation corpus and fix every reported false positive or
  false negative with a regression test.
- Expand spec coverage for the existing nine executables (more nested
  subcommands, documented value choices, deprecated flags with version ranges).
- Improve suggestion quality for abbreviations and alias collisions.
- Publish packaging metadata for PyPI (only after explicit maintainer approval;
  this release does not upload to PyPI or npm).

## v0.2 — more shells, more sources

- Dedicated parsers for PowerShell (`pwsh`) and Bash compound constructs
  (`;`, `&&`, `||`, pipelines) with per-segment validation instead of
  `UNSUPPORTED`.
- Parse `cmd /c` and `sh -c` strings as nested commands instead of treating them
  as unknown executables.
- Additional built-in specs driven by community contributions (e.g. `helm`,
  `terraform`, `aws`, `cargo`, `go`).
- Spec extraction helpers for clap, cobra/pflag and argparse outputs so new CLI
  versions can be regenerated reproducibly.
- Optional YAML-driven adapter format for community specs.

## v0.3 — deeper harness integrations

- Version-pinned help caches per project (`cmdproof.toml` workspace config).
- First-class hook packaging for additional agents whose documented hook APIs
  support pre-execution decisions.
- Remote MCP transport (Streamable HTTP) with authentication, Origin/Host
  validation and DNS-rebinding protection; never exposed unauthenticated.
- VS Code diagnostics extension surfacing scan findings in the Problems panel.

## v1.0 — stability

- Freeze the public result schema (v1 already versioned).
- Stable spec schema v2 with explicit coverage annotations per node.
- Performance budget regression tests in CI.
- Published package on PyPI (with explicit approval), signed releases,
  reproducible builds.

## Out of scope

- Executing, rewriting or approving commands.
- Acting as a sandbox, permission system or security scanner.
- Generating commands from natural language.
- Sending telemetry by default.
