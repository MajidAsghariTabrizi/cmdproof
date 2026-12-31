# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.2.x (latest) | Yes (alpha) |
| < 0.2.0 | No (superseded) |

## Reporting a vulnerability

Please do **not** open a public issue for security problems.

Report privately through GitHub's [private vulnerability reporting](https://github.com/MajidAsghariTabrizi/cmdproof/security/advisories/new)
(Security tab → Report a vulnerability). If that is unavailable, open a minimal
issue asking the maintainer for a private channel without disclosing details.

Include, when possible:

- affected version (`cmdproof --version`) and platform;
- a minimal reproduction (command input, hook JSON, or MCP tool call);
- impact and any proof-of-concept that does not harm third parties;
- whether the issue involves the optional Mode B help probe, the MCP server,
  `scan_script`, or another surface.

## What CmdProof does and does not guarantee

CmdProof is a **validator**, not a security boundary. Do not describe it as a
sandbox or security control.

### Default (Mode A, static) behaviour

- The command under validation is **never executed**, evaluated or expanded.
- No subprocess is spawned by the validator, parser, scanner, MCP tools, hooks,
  or framework wrappers. This is enforced by tests: fake executables placed on
  `PATH` must not create a sentinel file during validation, and package source
  must not contain `shell=True`, `os.system` or `os.popen`.
- No network access is performed.
- No telemetry is collected or sent.
- No API keys, LLMs or cloud services are required.
- `scan_script` / `scan_paths` only read files: paths must resolve inside the
  configured workspace root, symlinks are skipped/rejected, sensitive file
  names (`.env*`, `id_rsa*`, keys, credential files) are refused, files larger
  than 1 MiB are refused, and only supported documentation/script/config types
  are parsed.

### Mode B (explicit help probe)

`cmdproof specs refresh <tool> --allow-help-probe`:

- runs **only** when explicitly requested with the flag (the MCP server, hooks
  and CI integrations never trigger it);
- accepts only tool names on a built-in allowlist (`git`, `docker`, `kubectl`,
  `gh`, `npm`, `pnpm`, `pytest`, `uv`, `python`); arbitrary paths are rejected;
- executes `<tool> --version` and `<tool> --help` via argv arrays
  (`shell=False`), `stdin=DEVNULL`, a minimal sanitised environment, a temporary
  working directory, a short timeout (default 5 s) with process-tree kill on
  timeout, and bounded output (512 KiB). Up to 200 newly discovered top-level
  option names are accepted per probe and marked as provisional;
- records the probe timestamp and version in the cache and clearly labels the
  cached specification as `trusted-help-probe` / `confidence: medium`.

**Even a `--help` invocation is not an absolute security guarantee.** If the
binary on `PATH` is malicious or honours environment-influenced behaviour,
invoking it can have side effects. Only probe tools you trust and inspect the
binary path reported by the probe.

### Host approval systems

CmdProof never approves execution:

- Hooks return `permissionDecision: "deny"` for blocked commands and print
  **nothing** for allowed ones, so the host's normal permission/approval flow
  continues untouched.
- A `VALID` result is not a permission decision.
- MCP tool results and SDK wrappers are informational only.
- Hook handlers fail open on malformed input or internal errors (documented in
  `docs/THREAT_MODEL.md`) so a CmdProof crash cannot block the host; blocking
  decisions are only produced from a successful validation under the configured
  policy (`off`, `warn`, `block-invalid` default, `block-unverified`).

### Network surface

v0.1 ships only the local MCP **stdio** transport. No HTTP listener, no public
port, no authentication surface is exposed. If a remote transport is added
later it must implement authentication, Origin/Host validation and
DNS-rebinding protection before being documented as usable.

## Dependency and supply-chain notes

- Runtime dependencies: `pydantic`, `packaging`; optional `mcp` extra for the
  MCP server. Framework wrappers import their SDK lazily; none is required.
- CI pins actions to major versions and runs the full test suite plus security
  tests on Windows and Linux.
- Secrets are never printed or logged. `cmdproof` does not read `.env` files.
- No publish token is stored in the repository; package publication to PyPI is
  intentionally not automated in v0.1.

See [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md) for the full threat model and
the security test matrix under `tests/security/`.
