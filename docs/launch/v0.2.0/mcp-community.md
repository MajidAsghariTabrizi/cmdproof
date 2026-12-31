# MCP community post — CmdProof MCP server (registry publish pending)

> **Posting notes (not part of the post)**
> - **Best-fit channel:** the `Show and tell` category in
>   `modelcontextprotocol/registry` Discussions (verified 2026-12-31 through the
>   GitHub GraphQL API: Discussions are enabled with categories Announcements,
>   General, Ideas, Polls, Q&A, Show and tell). Post only **one** thread there;
>   the registry README also points feedback to GitHub Discussions and the
>   `#registry-dev` Discord, but do not cross-post the same text to multiple
>   channels the same day.
> - An alternative is r/mcp — **rules not verified** (`reddit.com` requests were
>   reset from this environment on 2026-12-31); read its rules and any weekly
>   self-promo thread before posting there.
> - **Registry status is stated plainly:** PyPI publish is pending owner setup;
>   the package is **not on PyPI** and **not in the Official MCP Registry** yet.
>   `server.json` is prepared in the repo, and the prepared metadata passed
>   `mcp-publisher validate --offline` (v1.8.63), but registry rules require the
>   PyPI package to exist first, and the README must contain the `mcp-name:
>   io.github.MajidAsghariTabrizi/cmdproof` ownership marker (it does).
> - Post after `v0.2.0` is tagged. No vote/star requests. Disclose ownership.

**Channel:** `modelcontextprotocol/registry` Discussions → Show and tell

**Title:**

CmdProof: local stdio MCP server that validates CLI flags/subcommands before agents run them (registry listing pending PyPI)

**Body:**

Hello — I maintain **CmdProof**, a static type checker for terminal commands,
and I'm sharing the MCP surface for feedback. It is an MCP server over **local
stdio** with five tools that let a host check a proposed command before calling
a shell:

| Tool | Purpose |
|---|---|
| `validate_command` | Validate a command string (`{"command": "...", "shell": "posix"}`) |
| `validate_argv` | Validate a structured argv vector (no shell parsing) |
| `scan_script` | Statically scan one file inside the configured workspace root |
| `list_supported_commands` | Supported CLIs, tested versions, ranges and provenance |
| `get_validation_explanation` | Explain finding codes and evidence for a command |

It returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with structured
findings (code, severity, message, token, optional suggestion, confidence,
`definitive`, evidence reference) and `original_command_executed: false`.
Specs are evidence-backed: nine built-in CLIs (git 2.49.0, docker 29.10.2 incl.
compose, kubectl 1.38.0, gh 2.96.0, npm 11.21.3, pnpm 12.19.0, pytest 9.0.2, uv
0.14.0, python 3.14.3) generated from captured `--help` snapshots with ranges;
unknown tools return `UNVERIFIED`, and pipelines/`&&`/redirections/substitutions
return `UNSUPPORTED`.

**Install (not on PyPI yet; PyPI publishing is pending owner account setup):**

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

Since v0.2.0 `mcp>=2.4,<3` is a default dependency (the `[mcp]` extra is kept as
an alias). Server command: `cmdproof mcp serve --transport stdio`
(`--workspace-root DIR` or `CMDPROOF_WORKSPACE_ROOT` limits `scan_script`).

Generic client config:

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"]
    }
  }
}
```

VS Code uses `"servers"` with `"type": "stdio"`; Codex uses
`[mcp_servers.cmdproof]` (`command = "cmdproof"`,
`args = ["mcp", "serve", "--transport", "stdio"]`). Config files for Claude
Code, Cursor, Gemini CLI, Cline, OpenCode and VS Code are under
`integrations/`.

**Safety model:** validation is static — no subprocess, shell, eval or network
call, no telemetry, and no file writes during MCP use. `scan_script` reads only
inside the configured workspace root, rejects symlink escapes/files and
sensitive file names (`.env*`, keys, credentials), caps files at 1 MiB, and
refuses unsupported formats. Input caps: command ≤ 8192 chars, argv ≤ 256 items
of ≤ 4096 chars each. Transport is local stdio only; there is no remote HTTP
transport. `VALID` is not execution approval, not a safety verdict, and not a
sandbox.

**Registry status:** a `server.json` for
`io.github.MajidAsghariTabrizi/cmdproof` (version 0.2.0, package
`registryType: "pypi"`, identifier `cmdproof`, stdio, args `mcp serve`) is
prepared in the repository. Earlier prepared registry metadata passed
`mcp-publisher validate --offline` with mcp-publisher 1.8.63; validation will be
re-run on the final 0.2.0 file before publishing. It is **not** published to the
Official MCP Registry: the registry hosts metadata only and requires the package
to already exist on PyPI, and PyPI publishing is pending. I'm not asking anyone
to work around that; I'll submit once the release exists.

**Honest limits:** nine CLIs only; simple POSIX commands only; pass-through
regions (`python -c`, `docker run IMAGE CMD...`, `npm run ... --`), open
policies and `docker buildx` stay `UNVERIFIED`; help snapshots were captured on
Windows. The MCP host must call the tool — MCP itself is not pre-execution
interception (CmdProof also ships Claude Code/Codex hook handlers, tested
against the documented schemas but not exercised inside a live binary in this
environment).

Repo: https://github.com/MajidAsghariTabrizi/cmdproof · docs/MCP.md · MIT.
I maintain CmdProof. Feedback on tool schemas, output shape, limits, or
compatibility with specific MCP hosts is welcome — and reproducible false
positives with the CLI version and `--help` output are the most useful reports.
