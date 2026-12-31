# LinkedIn launch post

AI coding agents write terminal commands that look right and fail.

`pytest --verbsoe`. `docker compose up --invalid-flag`. `kubectl get pods
--namespce prod`. `git comit -m "fix"`. All valid shell. All broken.

I built **CmdProof** — a type checker for terminal commands. It validates a
proposed command against a version-aware specification of the actual CLI,
before execution, and never runs the command itself.

It returns one of four honest statuses — VALID, INVALID, UNVERIFIED,
UNSUPPORTED — with evidence, confidence, and a suggested correction when one
is unambiguous.

What ships in v0.1.0:
• CLI + Python SDK + JSON/SARIF output
• MCP server (official MCP Python SDK, local stdio, 5 tools)
• Native pre-execution hooks for Claude Code and OpenAI Codex — they only ever
  deny or stay silent; they never approve and never replace the host's
  permission flow
• Wrappers for OpenAI Agents SDK, LangChain, CrewAI, Google ADK
• GitHub Action, pre-commit hook, and a static repo scanner
• Built-in specs for git, docker + compose, kubectl, gh, npm, pnpm, pytest, uv
  and python, generated from captured real `--help` output with provenance

What it is not: a sandbox, a security scanner, a ShellCheck replacement, or an
execution approver. VALID is not authorization. Unknown CLIs stay UNVERIFIED.

Local-first. No API key. No telemetry. MIT.

Install: `uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"`

Repo + benchmark report + false-positive/negative lists:
https://github.com/MajidAsghariTabrizi/cmdproof

If your agents run shell commands, I'd love your feedback — especially real
false positives/negatives with the CLI version and help output.
