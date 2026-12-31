# Why AI coding agents hallucinate CLI commands — and how to check them statically

A coding agent proposes this command:

```bash
pytest --verbsoe
```

The shell parses it without complaint. A shell linter has nothing to flag —
`--verbsoe` is a perfectly ordinary argument token. Then pytest starts, rejects
the option as unrecognized, and the agent spends another turn reading the error
and retrying. The same thing happens with `kubectl get pods --namespce prod`,
`git comit -m "fix"` or `docker compose up --invalid-flag`.

The command was not a *shell* mistake. It was a **CLI contract** mistake.

## Why a language model gets this wrong

CLI flags are an arbitrary, versioned vocabulary. A model that has seen many
commands can produce something that looks statistically plausible — the right
verb, a believable-looking flag — without having looked up the exact option set
of the CLI version on the machine it is driving. Git, Docker, kubectl, npm and
GitHub's CLI all change options across releases; subcommands nest; some commands
accept pass-through arguments that belong to another program entirely.

Plausibility is not verification against the binary installed here and now, and
nothing in a normal shell tool call checks the contract first — so the mistake
surfaces at the latest possible moment.

That is a mechanism, not a measured rate. CmdProof's research report is explicit:
no paid model APIs were called and no agent transcripts were collected, so the
project does not claim "X% of agent commands are invalid". It publishes two local
studies and a protocol for measuring natural agent output in future.

## What a static CLI checker does

CmdProof is a type checker for terminal commands. You give it a command; it
parses the command as a simple POSIX invocation and checks the executable,
subcommands, options, option values, positional argument shape and target
version range against a specification. It never executes the command it
validates.

The specifications are evidence-backed: nine built-in CLIs (git, docker
including compose, kubectl, gh, npm, pnpm, pytest, uv and python) with option
data generated from captured `--help` output snapshots committed in the
repository, or curated from official docs with the source recorded in the
spec's provenance. The tested versions are git 2.49.0, docker 29.10.2, kubectl
1.38.0, gh 2.96.0, npm 11.21.3, pnpm 12.19.0, pytest 9.0.2, uv 0.14.0 and
python 3.14.3, each with a verified version range.

A real run:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "pytest --verbsoe"
```

```console
CmdProof 0.2.0

INVALID COMMAND

Command: pytest --verbsoe
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'pytest'.

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Invalid option:
    --verbsoe
  Suggested correction:
    --verbose (confidence: high)
  Evidence:
    Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
  Confidence:
    HIGH (definitive)
  Docs: https://docs.pytest.org/en/stable/reference/reference.html#command-line-flags

Original command was NOT executed.
```

Exit code is `1`. Subcommands work the same way: `git comit -m 'fix'` returns
`UNKNOWN_SUBCOMMAND` and suggests `commit`. Version ranges are checked too:
`cmdproof check --target-version 10.0.0 "pytest --verbose"` returns `UNVERIFIED`
with `VERSION_MISMATCH` (pytest 10.0.0 is outside the verified `>=8.0,<10` range).

## Four statuses instead of a guess

The part that makes static checking usable is not only what it rejects, but what
it refuses to claim:

| Status | Meaning | Example |
|---|---|---|
| `VALID` | Matches the verified specification | `pytest --verbose` |
| `INVALID` | Definitive contract violation, with finding code and evidence | `pytest --verbsoe` → `UNKNOWN_OPTION` |
| `UNVERIFIED` | Outside what the spec can decide; never a fake `VALID` | unknown CLI, `pip install requests`, out-of-range version, git alias |
| `UNSUPPORTED` | Shell syntax CmdProof does not parse | `git status && git add .`, pipelines, redirections, `$()` |

The parser deliberately handles only simple POSIX-style commands. If a command
contains `&&`, a pipe, redirection, command substitution, variable expansion or
multiple lines, CmdProof returns `UNSUPPORTED` and asks you to validate each
simple command separately. Pass-through regions such as `docker run IMAGE CMD`,
`python -c ...`, `npm run ... --` and open policies (git aliases, gh extensions,
pnpm scripts) are `UNVERIFIED`, not guessed. That is also why CmdProof is not a
ShellCheck replacement: ShellCheck validates the shell language; CmdProof
validates the CLI contract. Run both.

## Checking whole docs and scripts

The same engine scans files:

```console
$ cmdproof scan sample.md
CmdProof 0.2.0 — repository scan
Root: .
Policy: block-invalid
INVALID (1 files scanned, 3 candidate commands)

  INVALID     sample.md:6  pytest --verbsoe
      UNKNOWN_OPTION: unknown option '--verbsoe' for 'pytest' -> --verbose
  INVALID     sample.md:7  git comit -m "fix"
      UNKNOWN_SUBCOMMAND: unknown subcommand 'comit' for 'git' -> commit

Counts: invalid=2, occurrences=3, unverified=0, valid=1
Original commands were NOT executed.
```

`sample.md` was a Markdown file with those two broken commands in a fenced block
plus one valid `kubectl get pods --namespace prod`. The scanner reads Markdown,
shell scripts, Makefiles, GitHub Actions workflows, GitLab CI, Dockerfiles and
Compose files, skips sensitive files and symlinks, and can emit JSON or SARIF.

## Putting the check before execution

There are several places to run it:

- **CLI:** `cmdproof check "..."`, `cmdproof check-argv -- pytest --verbose`.
- **MCP server:** `cmdproof mcp serve --transport stdio` exposes five tools
  (`validate_command`, `validate_argv`, `scan_script`,
  `list_supported_commands`, `get_validation_explanation`) to MCP hosts.
- **Claude Code / Codex hooks:** `cmdproof hook claude-code` and
  `cmdproof hook codex` read the `PreToolUse` payload and return
  `permissionDecision: "deny"` only for blocked commands. For valid commands
  they print nothing and never return "allow"; malformed input fails open.
- **CI:** the composite GitHub Action (`MajidAsghariTabrizi/cmdproof@v0.2.0`)
  emits inline annotations, a job summary and an opt-in single PR comment.

Caveat from the README: the hooks implement the documented `PreToolUse` schemas
and pass automated tests, but were not exercised inside a live Claude Code or
Codex binary in this environment. MCP hosts (Cursor, Gemini CLI, VS Code) only
benefit when the agent calls the tool — MCP is not pre-execution interception.

## What this does not solve

- **Safety.** `VALID` means "matches the specification", not "safe". A valid
  `rm` or `kubectl delete` is still dangerous. CmdProof is not a sandbox, a
  security scanner, or an approval system, and it never approves execution.
- **Scope.** Only nine CLIs are built in; unknown tools are `UNVERIFIED`.
  Opaque nodes such as `docker buildx` are not validated. Help snapshots were
  captured on Windows, so platform-specific flags elsewhere may differ.
- **Accuracy claims.** The 247-case curated benchmark agrees 247/247 on that
  corpus, which was written by the maintainer; a 205-mutation synthetic typo
  study detected 188, with 4 return-`VALID` results in documented pass-through
  regions. Neither is a real-world error rate or a universal guarantee.
The mental model is small: check a command against the CLI that will run it
before execution, accept an honest "I don't know", and keep your shell linter,
sandbox and approvals where they are.

## Install

Requires Python 3.11+. Not on PyPI yet:

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or: pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "pytest --verbsoe"
```

Repo, benchmark report, methodology and limitation lists:
<https://github.com/MajidAsghariTabrizi/cmdproof>

---

*Disclosure: I maintain CmdProof (MIT) and was not paid to write this article.
Outputs above were captured locally with CmdProof 0.2.0 on Python 3.14.3,
Windows 11; benchmark and study numbers come from the repository's
`benchmarks/reports/REPORT.md` and `research/report.md`.*
