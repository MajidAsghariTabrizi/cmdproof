# LinkedIn post — CmdProof v0.2.0

> **Posting notes (not part of the post)**
> - Rules read 2026-12-31:
>   <https://www.linkedin.com/legal/professional-community-policies> — be
>   trustworthy (true identity, real and authentic content); no untargeted or
>   irrelevant promotional messages; no artificial engagement. Post from the
>   maintainer's real profile, disclose ownership, and do not ask for likes or
>   shares.
> - Preconditions: `v0.2.0` tag/release published; repo public. Not on PyPI.
> - Keep the link in the post or first comment; the draft uses one link only.

**Body (~150 words):**

AI coding agents write terminal commands that look right and fail. `pytest
--verbsoe`. `git comit -m "fix"`. `kubectl get pods --namespce prod`. These are
valid shell and pass shell linters, then break at runtime.

I maintain **CmdProof**, a type checker for terminal commands. It checks a
proposed command's flags, subcommands, option values and version range against
version-aware specifications built from captured `--help` output — and it never
runs the command. It returns VALID, INVALID, UNVERIFIED or UNSUPPORTED with
evidence and a suggested correction when one is unambiguous.

What's new in 0.2.0: the GitHub Action now reports invalid commands directly in
pull requests — inline annotations, a Markdown job summary, and an opt-in
single PR comment — with `changed-only`, `exclude` and `severity-threshold`
controls. The MCP server is included by default, and Claude Code/Codex hooks,
framework wrappers and the CLI share one engine.

It is deliberately small: nine built-in CLIs, simple POSIX commands only,
unknown tools stay UNVERIFIED. It is not a sandbox, a security scanner, a
ShellCheck replacement, or an execution approver. Our 247-case curated
benchmark shows 247/247 agreement on that corpus, not universal accuracy.

It is not on PyPI yet; install from GitHub:
`uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"`

Repo, benchmark report and limitations: https://github.com/MajidAsghariTabrizi/cmdproof

MIT, local-first, no API key, no telemetry. I maintain CmdProof — feedback and
reproducible false positives/negatives are welcome.
