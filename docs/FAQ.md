# FAQ

## What exactly does CmdProof validate?

A proposed command (string or argv) against a verified, version-aware
specification of the CLI: executable, subcommands (nested), options (short,
long, aliases, values, choices, repetition, deprecation), positional
arguments, wrappers (`sudo`, `env`, `timeout`, ...), and shell syntax support.
It returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with evidence.

## Is `VALID` the same as "safe to run"?

No. `VALID` means the command matches the CLI contract we have evidence for.
It says nothing about whether the command is safe, destructive or authorized.
CmdProof is not a security scanner, sandbox or permission system. Keep your
host's approval and sandboxing.

## Does CmdProof execute my command?

Never during validation, scanning, MCP calls or hooks. Tests place fake
executables on `PATH` that would write a sentinel file if invoked, and assert
nothing happens; source tests forbid `shell=True`, `os.system`, `os.popen` and
confine `subprocess` to the optional help-probe module. Only the explicit
`cmdproof specs refresh <tool> --allow-help-probe` runs `<tool> --version` and
`<tool> --help` for allowlisted tools.

## Why is `git status && git add .` UNSUPPORTED instead of validated per command?

v0.1 intentionally validates one simple POSIX-style command at a time. Rather
than silently dropping `&&`, pipes, redirections, substitutions or expansions,
it returns `UNSUPPORTED` with a `UNSUPPORTED_SYNTAX` finding. Validate each
simple command separately or pass argv. Brace/path globs and `~` are treated as
literal data.

## Why does my real command show UNVERIFIED?

Examples: `pip install requests` (no spec for `pip`), `git worktree ...` typo
not near a known name, `gh extension ...` unknown sub-action, `pnpm lint`
(script shorthand), `docker buildx build ...` (opaque plugin), a config key
npm/pnpm doesn't know, a version outside the verified range, or a pass-through
context. `UNVERIFIED` is deliberate honesty: CmdProof does not guess. Run
`cmdproof list` and `cmdproof inspect <tool>` to see coverage.

## How accurate is it?

On the curated 247-case benchmark dataset, the current run has 100% exact
agreement (status + finding codes) — see `benchmarks/reports/REPORT.md`. That
number describes the curated corpus on one machine, not universal accuracy or
guarantees for commands outside the dataset. False positives/negatives on
other commands should be reported as bugs with the real CLI version and help
output.

## Which CLIs are supported in v0.1?

`git`, `docker` (including `docker compose`), `kubectl`, `gh`, `npm`, `pnpm`,
`pytest`, `uv`, `python` — with tested versions and ranges listed in
`cmdproof list` and `docs/COMMAND_SPECIFICATIONS.md`. Plus built-in wrapper
handling for `env`, `sudo`, `command`, `time`, `nohup`, `timeout`.

## Is PowerShell / cmd.exe / Bash-specific syntax supported?

Not in v0.1. Only simple POSIX-style commands and structured argv. Passing
`shell="powershell"` returns `UNSUPPORTED`. Dedicated parsers are on the
roadmap.

## Why does `--target-version 10.0.0` make pytest commands UNVERIFIED?

The built-in pytest spec covers `>=8.0,<10` (tested 9.0.2). Findings verified on
9.x would not be trustworthy for 10.x, so CmdProof returns `VERSION_MISMATCH`
unless a cached local spec for 10.x exists (from an explicit help probe).

## What does `cmdproof specs refresh ... --allow-help-probe` do?

It is Mode B: explicit, allowlisted probing of `<tool> --help`/`--version`
with argv arrays, minimal environment, temp cwd, timeout + process-tree kill
and bounded output, caching a local spec and detected version. Even a help
invocation can have side effects (a `--help` flag is not guaranteed harmless),
so it is never automatic and only allowed for trusted tool names.

## How do I add my favourite CLI?

Install the CLI, run the maintainer script (or write a spec JSON validated by
`CommandSpec`), or ship an adapter package exposing `load_specs()` via the
`cmdproof.adapters` entry point. See `docs/COMMAND_SPECIFICATIONS.md`.

## Does it send telemetry or need an API key / LLM?

No telemetry, no network access, no keys, no LLM. Local-first by design.

## How do I install it?

From GitHub (v0.1 is not published on PyPI/npm):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

## Why is MCP `FastMCP` mentioned in old docs but CmdProof imports `MCPServer`?

mcp 2.x renamed `FastMCP` to `MCPServer` (`mcp.server.mcpserver`). CmdProof pins
`mcp>=2.4,<3` and uses the current API. The MCP server is an optional extra;
the core package has only `pydantic` and `packaging` as dependencies.

## Does CmdProof support remote (Streamable HTTP) MCP?

Not in v0.1. Stdio transport only. Any future HTTP transport must include
authentication, Origin/Host validation and DNS-rebinding protection.

## Do hooks approve commands?

No. Claude Code and Codex hooks only ever emit `permissionDecision: "deny"` for
blocked commands and print nothing otherwise. They never return `"allow"`,
never rewrite commands, and fail open (no output) on malformed input or
internal errors so a bug cannot wedge the host. CmdProof does not bypass host
sandboxing or approval policies.

## Why did my hook not block an UNVERIFIED command?

Default hook policy is `block-invalid` (block definitive errors only). Use
`--policy block-unverified` or `CMDPROOF_HOOK_POLICY=block-unverified` to block
`UNVERIFIED`/`UNSUPPORTED` too.

## What is scanned by `cmdproof scan`?

Markdown code blocks with a shell-ish language tag, `.sh/.bash/.zsh/.ksh`
scripts, Makefiles, GitHub Actions workflows (`run:`), GitLab CI
(`script/before_script/after_script`), Dockerfiles (`RUN`, exec-form `CMD`/
`ENTRYPOINT`) and Compose files (`command`/`entrypoint`). Shell builtins and
ubiquitous utilities are skipped; complex shell lines are recorded as skipped;
sensitive files (`.env*`, keys, credentials) and symlinks are skipped/rejected.
Nothing is executed.

## Where is the cache and what is in it?

`%LOCALAPPDATA%\cmdproof\cache` (Windows), `~/.cache/cmdproof` (POSIX, or
`$XDG_CACHE_HOME/cmdproof`), override with `CMDPROOF_CACHE_DIR`. It contains
only probe-generated specs (`probed/*.json`) and `versions.json`. Raw commands
and secrets are never stored. `cmdproof cache info|path|clear` manages it.

## Is the name "cmdproof" unique / trademarked?

At research time no GitHub repo, PyPI package or npm package named "cmdproof"
was found. No trademark claim is made and no legal advice is given.
