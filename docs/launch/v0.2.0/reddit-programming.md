# Reddit — r/programming draft (CmdProof v0.2.0)

> **Posting notes (not part of the post)**
> - **Channel rules: UNKNOWN.** `reddit.com` and `old.reddit.com` requests were
>   reset from this environment on 2026-12-31, so the subreddit rules could not
>   be read directly. Search-index snippets also mention that r/programming
>   banned LLM-programming discussion (an HN thread about it:
>   <https://news.ycombinator.com/item?id=47610336>, 9 months before
>   2026-12-31). **Verify the current r/programming rules and ban list in a
>   browser before posting anything.** If LLM-adjacent tooling is off-topic
>   there, do not post this; the tool framing below is deliberately about static
>   analysis and CI/docs checking, not AI hype.
> - Post from a human account with a comment history; the format here is a
>   technical text post with one repo link, not an image/link drop.
> - Do not cross-post the same text to multiple subreddits on the same day.
> - Preconditions: `v0.2.0` tag/release published; repo public. PyPI publishing
>   is still pending, so install instructions are GitHub-based.

**Subreddit:** r/programming

**Title (77 chars):**

CmdProof: static validation of CLI flags and subcommands from captured --help

**Body:**

Most "command failed" mistakes are not shell bugs. `pytest --verbsoe`,
`kubectl get pods --namespce prod`, `git comit -m "fix"` and
`docker compose up --invalid-flag` are all valid shell, pass shell linters, and
fail only when the CLI parses its arguments.

I maintain CmdProof, a static checker for that layer. You give it a command;
it checks the executable, subcommands, options, option values, positional shape
and version range against a pinned CLI specification, and returns `VALID`,
`INVALID`, `UNVERIFIED` or `UNSUPPORTED` with finding codes and evidence. It
never executes the command it validates.

What it does, technically:

```console
$ cmdproof check "pytest --verbsoe"
INVALID COMMAND
UNKNOWN_OPTION: unknown option '--verbsoe' for 'pytest'
Suggested correction: --verbose (confidence: high)
Evidence: Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
Original command was NOT executed.
```

- **Specs are evidence-backed.** Nine built-in specs (git 2.49.0, docker 29.10.2
  incl. compose, kubectl 1.38.0, gh 2.96.0, npm 11.21.3, pnpm 12.19.0,
  pytest 9.0.2, uv 0.14.0, python 3.14.3) are generated from captured `--help`
  snapshots committed under `specs/`, with curated option docs recorded in
  provenance. No flag is added from memory.
- **Static by default.** No subprocess, shell, eval or network call during
  validation. The only process execution is an explicit, allowlisted help probe
  (`cmdproof specs refresh <tool> --allow-help-probe`), never triggered by
  hooks, MCP or CI.
- **Honest uncertainty.** Unknown executables are `UNVERIFIED`. Pipelines, `&&`,
  redirections, substitution and multi-line shell are `UNSUPPORTED` instead of
  being guessed at. Pass-through regions (`python -c ...`, `docker run IMAGE
  CMD...`, `npm run ... --`) and open policies (git aliases, gh extensions)
  stay `UNVERIFIED`.
- **Same engine everywhere.** CLI (text/JSON/SARIF), repository scanner for
  Markdown/shell/Makefiles/workflows/Dockerfiles, pre-commit hook, GitHub
  Action, MCP server and agent hooks.

For docs and CI, `cmdproof scan` reads README code blocks, shell scripts,
Makefiles, GitHub Actions `run:` blocks, GitLab CI, Dockerfiles and Compose
files without executing them:

```console
$ cmdproof scan sample.md
INVALID (1 files scanned, 3 candidate commands)
  INVALID     sample.md:6  pytest --verbsoe
      UNKNOWN_OPTION: unknown option '--verbsoe' for 'pytest' -> --verbose
  INVALID     sample.md:7  git comit -m "fix"
      UNKNOWN_SUBCOMMAND: unknown subcommand 'comit' for 'git' -> commit
Counts: invalid=2, occurrences=3, unverified=0, valid=1
Original commands were NOT executed.
```

v0.2.0 adds GitHub pull request reporting to the Action: inline annotations, a
Markdown job summary, `changed-only` diff filtering, `exclude`,
`severity-threshold`, and an opt-in single PR comment (`comment: true`,
skipped on fork PRs with a read-only token).

Limits, plainly: only nine CLIs; simple POSIX commands only (not a shell
parser); `VALID` is not a safety verdict and not a ShellCheck replacement;
help snapshots were captured on Windows. The repo publishes a 247-case curated
benchmark (247/247 exact agreement on that corpus) and a 205-mutation synthetic
study (188 detected, 4 false `VALID` in documented pass-through regions, 11
`UNVERIFIED`); neither is a claim of universal accuracy. Benchmark, methodology
and mismatch lists are in the repository.

Install (not on PyPI yet):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
```

Repo: https://github.com/MajidAsghariTabrizi/cmdproof

I maintain CmdProof (MIT). Happy to answer questions about the spec format,
parser boundaries or benchmark methodology — and especially interested in
reproducible false positives/negatives with the CLI version and `--help`
output.
