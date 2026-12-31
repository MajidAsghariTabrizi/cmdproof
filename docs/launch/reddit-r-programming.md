# Reddit drafts

Post one subreddit at a time, tailored to its audience, and follow each
subreddit's self-promotion rules.

## r/programming — title

`CmdProof: a static "type checker" for terminal commands, validated against captured CLI --help evidence`

Body:

Agents and humans write commands like `pytest --verbsoe`, `git comit -m x`, or
`docker compose up --invalid-flag`. They're valid shell and pass ShellCheck,
but fail at runtime.

CmdProof validates a command against a version-aware spec of the CLI before it
is executed: subcommands, flags, values, positional counts, wrappers (`sudo`,
`env`, `timeout`), version range. Statuses: VALID / INVALID / UNVERIFIED /
UNSUPPORTED, each finding with evidence source, confidence, and an optional
suggested correction (edit distance, only when unambiguous).

Implementation notes:

- Built-in specs for git, docker+compose, kubectl, gh, npm, pnpm, pytest, uv,
  python are generated from real `--help` output snapshots committed to the repo
  (a maintainer script recaptures them). No LLM-generated flag lists.
- Validation is pure static analysis. Nothing is ever executed. The only
  process invocation is an explicit allowlisted help probe
  (`cmdproof specs refresh ... --allow-help-probe`) with a sanitised env,
  timeout and capped output.
- Unknown tools are UNVERIFIED, not VALID. Pipelines / `&&` / redirection /
  `$()` return UNSUPPORTED instead of being guessed.
- Ships as CLI, Python API, MCP server, Claude Code/Codex PreToolUse hooks, GH
  Action, pre-commit hook, and wrappers for OpenAI Agents/LangChain/CrewAI/ADK.
- MIT. Benchmarks and false-positive/negative lists are in the repo; 247-case
  curated set currently agrees 100%, which is not a claim of universal accuracy.

Limitations: simple POSIX commands only (no PowerShell/Bash compound parsing),
partial coverage documented per tool, install from git for now.

Repo: https://github.com/MajidAsghariTabrizi/cmdproof — happy to answer
questions about the spec model, hook schemas, or benchmark methodology.

## r/ClaudeAI / r/ChatGPTCoding / r/LocalLLaMA-ish AI-coding subs — title

`I built a pre-execution command validator for coding agents (Claude Code hook + MCP)`

Body focus:

- The concrete failure: agents make typos in flags/subcommands; the tool call
  fails after execution starts.
- Claude Code: native `PreToolUse` hook (`matcher: Bash`) calls
  `cmdproof hook claude-code`; invalid commands get
  `permissionDecision: "deny"` with the finding and suggestion; valid commands
  return no decision so the normal permission prompt still appears. Never
  auto-approves.
- Codex: same idea via `.codex/hooks.json`.
- MCP: 5 tools over stdio, official MCP SDK; configs for Cursor/Gemini
  CLI/VS Code included (MCP-based, not guaranteed interception).
- Local-first, no API key, no telemetry, never executes the validated command.
- Install: `uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"`,
  then `cmdproof init --harness claude-code`.
- Honest caveats: pipelines/&& return UNSUPPORTED (not blocked by default);
  git aliases/gh extensions/pnpm scripts return UNVERIFIED unless close typo;
  PowerShell tool calls not handled yet.

## r/ExperiencedDevs / r/devops — angle

Frame as static analysis for CI/docs: `cmdproof scan` reads README code blocks,
shell scripts, Makefiles, GitHub Actions `run:`, GitLab CI script, Dockerfiles
and Compose files without executing them; SARIF output; GitHub Action and
pre-commit hook; skipped shell builtins; sensitive files and symlinks excluded.

## r/devops — extra talking point

`kubectl`, `docker` (incl. `docker compose`) and `gh` specs with nested
subcommands; examples: `kubectl get pods --namespce prod → --namespace`,
`docker compose up --detatch → --detach`, `gh pr create --titel → --title`.
Note that `kubectl top pods` resource aliases and `docker buildx` being opaque
(UNVERIFIED) are handled explicitly.
