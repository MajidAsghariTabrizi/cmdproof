# CmdProof v0.1.0

**A type checker for terminal commands.** CmdProof validates a proposed CLI
command against a version-aware, evidence-backed specification and returns
`VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with findings, evidence and
suggestions. It **never executes the command it validates** and never approves
execution.

## Highlights

- **Core engine** — simple POSIX-style command parser, argv entry point, wrapper
  handling (`env`, `sudo`, `command`, `time`, `nohup`, `timeout`, leading
  `VAR=value`), lazy spec store, version gating, edit-distance suggestions,
  evidence on every finding.
- **9 built-in command specifications** generated from captured `--help`
  snapshots of real CLIs (snapshots committed under `specs/<tool>/help/`):
  `git` 2.49.0, `docker` 29.10.2 (+ `docker compose` v5.8.1),
  `kubectl` 1.38.0, `gh` 2.96.0, `npm` 11.21.3, `pnpm` 12.19.0,
  `pytest` 9.0.2, `uv` 0.14.0, `python` 3.14.3.
- **CLI** — `check`, `check-argv`, `scan`, `list`, `inspect`, `explain`,
  `specs refresh --allow-help-probe`, `init`, `hook`, `mcp serve`, `cache`,
  `version`; text/JSON/SARIF output; exit codes `0` valid, `1` invalid,
  `2` unverified/unsupported (or blocked), `3` internal/usage.
- **MCP server** — official MCP Python SDK (`mcp>=2.4,<3`), local stdio
  transport, five tools: `validate_command`, `validate_argv`, `scan_script`,
  `list_supported_commands`, `get_validation_explanation`.
- **Native agent hooks** — Claude Code and OpenAI Codex `PreToolUse` handlers.
  They only ever deny (with a reason) or print nothing; they never return
  `"allow"`, rewrite commands, or bypass host permissions, and fail open on
  malformed input.
- **Framework wrappers** — OpenAI Agents SDK (`FunctionTool`), LangChain
  (`StructuredTool`), CrewAI (`BaseTool` + MCP), Google ADK (`FunctionTool` +
  `McpToolset`). Verified against openai-agents 0.30.0, langchain-core 1.9.8,
  crewai 1.15.56 and google-adk 2.17.1.
- **Repository scanner** — Markdown code blocks, shell scripts, Makefiles,
  GitHub Actions, GitLab CI, Dockerfiles and Compose files, without executing
  anything.
- **CI integration** — composite GitHub Action (`action.yml`) and pre-commit
  hooks (`cmdproof-scan`, `cmdproof-scan-strict`).
- **Integrations and docs** — configs for Claude Code, Codex (incl. plugin
  bundle), Cursor, Gemini CLI, VS Code/Copilot; agent skill under
  `skills/cmdproof/`; examples and launch notes under `docs/`.

## Verification

- CI is green on Ubuntu and Windows across Python 3.11–3.14, plus isolated
  framework jobs for LangChain, CrewAI, Google ADK and the OpenAI Agents SDK.
- Test suite covers parser, validator corpus, specs integrity, scanner, help
  probe, security (source-level forbidding of `shell=True`/`os.system` and
  sentinel fake-executable tests proving validation never runs commands), hooks,
  CLI, MCP stdio, framework integrations and the benchmark dataset.
- Benchmark dataset: 247 curated cases; current report:
  `benchmarks/reports/REPORT.md` (result on this dataset: 247/247 exact
  agreement; in-process warm validation ~0.47 ms mean; CLI process wall
  ~282 ms dominated by interpreter startup). These numbers describe the curated
  corpus on one machine, not universal accuracy.

## Install (v0.1.0 is not published to PyPI/npm)

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
# or from the release wheel:
pip install cmdproof-0.1.0-py3-none-any.whl
```

Requires Python 3.11+.

## Known limitations

- Simple POSIX-style commands only. Pipelines, `&&`/`||` lists, redirections,
  command substitution, expansions and PowerShell/cmd syntax return
  `UNSUPPORTED` for string input (validate each simple command separately, or
  pass argv).
- Coverage is evidence-backed but not exhaustive: pass-through points
  (`docker run IMAGE COMMAND...`, `python -c/-m/script`, `uv run`), open
  policies (git aliases/plugins, npm/pnpm config keys, pnpm scripts) and opaque
  nodes (`docker buildx`) return `UNVERIFIED`.
- `VALID` is not authorization or safety; CmdProof is not a sandbox, security
  boundary or ShellCheck replacement.
- Remote (Streamable HTTP) MCP transport, PowerShell parsing and additional
  language ecosystems are not part of v0.1.0 (see `ROADMAP.md`).

## License

MIT
