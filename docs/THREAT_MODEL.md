# Threat Model

This document describes what CmdProof defends against, what it explicitly does
not defend against, and how each surface is hardened. CmdProof is a command
*validator* — not a sandbox, permission system or security scanner.

## Assets

| Asset | Why it matters |
|---|---|
| Host machine / repositories | Must not be modified by validating, scanning or probing |
| User credentials & environment secrets | Must not leak into probes, cache, logs or reports |
| Agent workflow integrity | A validator bug must not silently approve or rewrite commands |
| Evidence integrity | Findings must trace to real help output / documentation |
| File system boundaries | `scan_script` must stay inside the configured workspace root |

## Actors

| Actor | Capability | Trust level |
|---|---|---|
| AI agent / LLM | Submits arbitrary command strings, argv, file paths to MCP tools | Untrusted input |
| Malicious repository content | Markdown, CI YAML, Dockerfiles, scripts being scanned | Untrusted data |
| Malicious executable on `PATH` | Only reachable in Mode B help probe | Untrusted unless allowlisted tool is trusted |
| Local user | Runs CLI, enables `--allow-help-probe`, edits configs | Trusted |

## Threats and mitigations

### T1 — Validation executes the command or expands shell syntax
**Mitigation.** The validator never spawns processes. The parser (pure Python)
tokenises simple POSIX commands and rejects any construct that would change
execution semantics: `|`, `||`, `&`, `&&`, `;`, redirections (`<`, `>`),
subshells `( )`, command substitution (`$( )`, backticks), parameter expansion
(`$VAR`, `${...}`), multi-line input, control characters, null bytes.
Subprocess use exists only in `cmdproof.probe`, behind an explicit CLI flag.
**Evidence.** `tests/security/test_security.py` places fake executables on
`PATH` that would write a sentinel file if run; validation, scanning, hooks and
MCP tests assert the sentinel never appears. A source grep test asserts no
`shell=True`, `os.system` or `os.popen` and that `subprocess` appears only in
the probe module.

### T2 — Command injection through the command string or argv
**Mitigation.** No shell is ever invoked for validation; strings are treated as
data. argv mode never parses shell text. Hook handlers never execute the
command they deny/allow; they only emit a deny JSON decision. Shell injection
attempts land in `UNSUPPORTED_SYNTAX` (tested).

### T3 — Path traversal / symlink escape / sensitive file read via `scan_script`
**Mitigation.** `scan_script_file` resolves the path (`strict=True`), requires
it to be a regular file inside the configured workspace root, rejects symlinks
themselves, rejects sensitive names (`.env*`, `id_rsa*`, `*.pem`, `*.key`,
`.npmrc`, `.pypirc`, `.netrc`, `credentials*`, `secrets.*`), rejects unsupported
extensions, enforces a 1 MiB file limit and is restricted to supported
documentation/script/CI types. `scan_paths` additionally skips symlinked files
and directories, prunes sensitive files, and refuses paths that resolve outside
the explicit root. MCP `scan_script` further requires any `workspace_root`
argument to sit inside the server's configured root.
**Evidence.** `tests/security/test_security.py` (traversal, absolute outside
path, symlink escape, sensitive files, oversized file, unsupported format,
directory), MCP tests for traversal / sensitive / bad workspace root.

### T4 — Malicious help output during Mode B probe
**Mitigation.** Probe is opt-in (`--allow-help-probe`), allowlisted by tool name
only (no paths or arbitrary executables), `shell=False`, argv arrays, minimal
sanitised environment (no user secrets), temporary cwd, `stdin=DEVNULL`, timeout
(default 5 s) with process-tree kill (`taskkill /T` on Windows, process group on
POSIX), output capped at 512 KiB, at most 200 new option names accepted per
probe, and help text is treated as data (never executed or parsed as a script).
**Residual risk.** Invoking `<tool> --help` executes that binary; a malicious or
environment-sensitive binary can still have side effects. Probing is only as
trustworthy as the binary on `PATH`. This is documented to users and never
triggered automatically.

### T5 — Environment variable leakage to probed processes
**Mitigation.** The probe builds a small allowlisted environment (PATH, locale,
temp/home dirs, and SYSTEMROOT/COMSPEC/WINDIR on Windows) instead of copying
the user environment. Tested with a secret env var that must not appear in a
fake tool's `env` dump.

### T6 — Denial of service via oversized inputs
**Mitigation.** Limits in `cmdproof/limits.py`: command ≤ 8192 chars, argv ≤ 256
items, argument ≤ 4096 chars, scan file ≤ 1 MiB, ≤ 5000 scanned files, help
probe output ≤ 512 KiB, hook stdin ≤ 1 MiB. Oversized inputs yield
`UNSUPPORTED_SYNTAX` or tool errors — never hangs or crashes. Loops are linear
in input size. Regexes do not use nested unbounded quantifiers on user input.

### T7 — Hook bypass, fail-closed vs fail-open confusion
**Mitigation.** Hook handlers return a deny decision only for a definitive
validation result under the active policy. Malformed JSON, missing
`tool_input`, non-shell tools, internal errors and oversized payloads fail
**open** (no decision) so a CmdProof bug cannot wedge the host; this is
documented. `VALID` returns no output — never `permissionDecision: "allow"` or
`updatedInput`. The hook never bypasses host sandbox/approval flows: returning
no decision simply lets the host's normal permission flow continue.
**Residual risk.** A host that misconfigures the hook matcher (e.g. not
matching its shell tool) won't call CmdProof; CmdProof cannot enforce beyond
what the host invokes it for. Codex documents hooks as "a useful guardrail, not
a complete enforcement boundary"; the same applies here.

### T8 — False `VALID` giving unearned confidence
**Mitigation.** Unknown executables are `UNVERIFIED`; shell syntax outside the
simple subset is `UNSUPPORTED`; unknown subcommands/options on extensible CLIs
(git aliases/plugins, gh extensions, pnpm scripts, docker plugins) are
`UNVERIFIED`; version mismatches are `UNVERIFIED`; opaque subcommands are
`UNVERIFIED`. Specs record the verified version/range and provenance. Findings
include confidence and `definitive`. Docs and SKILL/AGENTS instructions state
that `VALID` is not safety or authorization.
**Residual risk.** Complex `--` positionals, values of options, and commands
after pass-through points (e.g. container commands after `docker run IMAGE`,
program arguments after `python -m`/`python script.py`, `uv run COMMAND`) are
not validated. Behaviour of a CLI can change within the tested version or by
configuration (aliases, npm config keys). See `benchmarks/reports/REPORT.md`
for measured false positives/negatives on the curated dataset.

### T9 — Trojans in specs or registry
**Mitigation.** Built-in specs are repository JSON validated by strict Pydantic
models that forbid extra keys. Plugins load only through installed Python
entry points (`cmdproof.adapters`) — installing a plugin is equivalent to
installing code, same trust decision as any package. Cached specs live in the
user's cache directory; the probe preserves existing option metadata and only
adds discovered option names with provisional semantics.

### T10 — Secret or command leakage from cache / telemetry
**Mitigation.** Raw commands are never stored in the cache; only specs, detected
versions and timestamps. No telemetry exists. The cache directory respects
`CMDPROOF_CACHE_DIR` and can be inspected/cleared with `cmdproof cache`.

### T11 — MCP server abuse
**Mitigation.** stdio transport only (no network listener). Inputs are validated;
`scan_script` is confined; tools are deterministic and never execute commands.
Tool descriptions state explicitly that VALID is not authorization.
**Residual risk.** Any MCP host/client that can talk to the server can call
`scan_script` for files inside the configured workspace root. Choose the
`--workspace-root` deliberately.

### T12 — Malicious configuration merge during `cmdproof init`
**Mitigation.** Existing JSON is parsed and preserved; non-object or invalid
JSON aborts without writing; existing `cmdproof` entries and unrelated keys are
never overwritten; diffs are shown before writing; existing files are backed up
with timestamps; `--yes` or interactive confirmation is required. User-scope
changes under `~` require `--scope user` explicitly.

## Out of scope

CmdProof does not protect against: the command actually doing something harmful
when executed (that is the host's sandbox/approval job), compromised Python
dependencies, a compromised local machine, malicious code inside the CLI being
probed, or policy evasion by prompts that bypass the host's tool hooks
entirely.

## Review checklist for new features

1. Does it spawn a process or evaluate text? If yes, it needs explicit opt-in,
   argv arrays, `shell=False`, timeout, environment sanitisation and a test.
2. Does it read files? Enforce workspace confinement, sensitivity checks and
   size limits; add traversal tests.
3. Does it add a finding? Add evidence, confidence, `definitive`, catalogue
   entry, schema update and dataset cases.
4. Does it affect a hook? Keep "never approve" and fail-open on internal error.
