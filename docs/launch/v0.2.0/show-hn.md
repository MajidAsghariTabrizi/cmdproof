# Show HN package — CmdProof v0.2.0

> **Posting notes (not part of the post)**
> - **Do not post this text verbatim.** HN's news guidelines say "Please don't put
>   generated text in HN posts. Write your text yourself" and moderator dang's
>   Show HN tips (edited 2026-03-28) say not to use an LLM to generate or even
>   edit text posted to HN. Treat this file as a **factual outline** and write the
>   final post by hand in your own words.
> - Rules read on 2026-12-31: <https://news.ycombinator.com/showhn.html>,
>   <https://news.ycombinator.com/newsguidelines.html>,
>   <https://news.ycombinator.com/item?id=22336638> (see `POSTING_RULES_NOTES.md`).
> - Title length: **56 characters** (limit 80; no site name, no exclamation mark,
>   no gratuitous number).
> - HN says new-version posts ("Foo 1.3.1 is out") are generally not substantive
>   enough for Show HN. This post therefore leads with the **project**, not the
>   0.2.0 bump; v0.2.0 is mentioned only when the post gets to PR reporting.
> - Preconditions before posting: repo is public, the `v0.2.0` tag and release
>   exist, and the commands below work from a clean machine. Do not ask anyone
>   to upvote or comment. Reply to questions with links to evidence.

**Title (56 chars):**

Show HN: CmdProof - a type checker for terminal commands

**URL:** https://github.com/MajidAsghariTabrizi/cmdproof

**Text (submission text or first comment):**

Hi HN — I maintain CmdProof, a local-first static checker for terminal commands.

An agent (or a person) proposes a command like `pytest --verbsoe` or
`kubectl get pods --namespce prod`. The command is valid shell, so a shell
linter has nothing to say about it, and the mistake only shows up when the
shell tries to run it. CmdProof checks the command against a version-aware
specification of the CLI before execution: subcommands, flags, option values,
argument shape and version range. It never executes the command it validates
and never approves execution.

Here is a real run (CmdProof 0.2.0, pytest 9.0.2 specification):

```console
$ cmdproof check "pytest --verbsoe"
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

It returns one of four statuses: `VALID`, `INVALID`, `UNVERIFIED` or
`UNSUPPORTED`. Unknown executables are `UNVERIFIED`, not `VALID`. Pipelines,
`&&`/`||` lists, redirections and substitutions are `UNSUPPORTED` — validate
each simple command separately.

What is in the repository:

- Nine built-in, version-aware specifications: git, docker (including
  `docker compose`), kubectl, gh, npm, pnpm, pytest, uv and python. Options come
  from captured `--help` snapshots or curated official docs recorded with
  provenance; the snapshots ship in `specs/`.
- A CLI (`check`, `check-argv`, `scan`, `list`, `inspect`, `explain`) with text,
  JSON and SARIF output and documented exit codes.
- An MCP server with five tools over local stdio (official MCP Python SDK).
- Claude Code and Codex `PreToolUse` hook handlers that only ever deny or stay
  silent; they never return "allow" and leave the host's permission flow
  untouched.
- Wrappers for OpenAI Agents SDK, LangChain, CrewAI and Google ADK, plus MCP
  configuration examples for other hosts.
- A repository scanner, a pre-commit hook and a GitHub Action.
- **New in 0.2.0 — pull request reporting in the GitHub Action:** inline
  annotations, a Markdown job summary, and an opt-in single PR comment
  (`comment: true`, skipped gracefully on fork PRs with a read-only token).
  `changed-only: true` scans only added lines; `exclude` and
  `severity-threshold` scope the scan. The action never executes scanned
  commands and never checks out or runs PR code.

Try it (it is not on PyPI yet, so these are the verified install paths):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or: pipx install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or from a downloaded release wheel:
# pip install "cmdproof-0.2.0-py3-none-any.whl[mcp]"

cmdproof check "pytest --verbsoe"
cmdproof scan .
```

Honest limitations:

- Only nine CLIs are built in. Pass-through regions (`docker run IMAGE CMD...`,
  `python -c`, `npm run ... --`), open policies (git aliases, gh extensions,
  pnpm scripts) and opaque nodes (`docker buildx`) return `UNVERIFIED`.
- Simple POSIX-style commands only; no PowerShell and no compound-shell parsing.
- `VALID` means the command matches the specification. It does not mean the
  command is safe, and it is not authorization. CmdProof is not a sandbox or a
  security scanner, and it complements rather than replaces ShellCheck.
- Hooks are tested against the documented hook schemas but were not exercised
  inside a live Claude Code or Codex binary in this environment. MCP-based
  hosts (Cursor, Gemini CLI, VS Code) require the agent to call the tool.
- The benchmark is 247 curated, maintainer-written cases; it currently agrees
  247/247, with false positives and negatives published in the report. That is
  not universal accuracy. A separate synthetic study generated 205 typo
  mutations: 188 were detected, 4 returned `VALID` in documented pass-through
  regions, 11 were `UNVERIFIED`, and 4 differed in code or suggestion.
- Help snapshots were captured on Windows; platform-specific flags elsewhere
  may differ.

`docs/COMPARISON.md` covers where other tools are the better choice
(ShellCheck for shell language, cli-schema-mcp for Kubernetes/OpenShift-family
flag catalogs over MCP, policy/sandbox tools for containment).

I maintain CmdProof (MIT). The benchmark report, research methodology and
false-positive/false-negative lists are in the repo so they can be attacked.
Feedback and reproducible invalid/valid surprises are welcome.

**Pre-post checklist**

- [ ] Rewrite the text by hand in your own voice (required by HN rules/tips).
- [ ] `v0.2.0` tag and release published; `@v0.2.0` action ref resolves.
- [ ] Release wheel filename matches the install line you keep.
- [ ] Do not add "please upvote" anywhere; do not ask friends to comment.
- [ ] One Show HN only; no repost without a substantive change and a link to the
      previous thread.
