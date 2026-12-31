# CmdProof — command intelligence for developers and AI agents

**Catch invalid CLI commands before they become failed tool calls, broken documentation or wasted retries.**

CmdProof validates a proposed CLI command — flags, subcommands, option values
and version compatibility — against evidence-backed command specifications. It
returns `VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with findings,
evidence and a correction plan. It **never executes** the command it validates
and **never approves execution**.

<p class="hero-actions">
<a class="btn primary" href="playground/">Validate a Command — live Playground</a>
<a class="btn" href="challenge/">Challenge Your AI</a>
<a class="btn" href="report-card/">Scan Your README</a>
<a class="btn" href="quickstart/">Install CmdProof</a>
</p>

## Try it now — no install

| Experience | What you get | Time |
|---|---|---|
| [Playground](playground/) | Validate a simple CLI command with the real CmdProof engine in your browser: findings, evidence, a correction plan with diff and confidence, and copy-ready output. | seconds |
| [Challenge](challenge/) | "How well do you really know the terminal?" 10 commands, 60 seconds, no terminal — plus a [daily challenge](challenge/daily/) and [Bring Your Own Agent](challenge/agent/) comparison. | 1 minute |
| [Report card](report-card/) | Paste a README or choose local files and get a private, browser-side command reliability report with Markdown/JSON/PNG downloads and a report-only Action snippet. | 1 minute |
| [Command autopsy](autopsy/) | Real command mistakes from public issues and documentation, independently verified corrections — and CmdProof's own false positives. | 5 minutes |

Everything above runs locally in your browser. No account, no upload, no
analytics, and the inspected command is never executed.

## Can you trust it?

CmdProof publishes what it gets wrong as well as what it gets right:

- **Curated benchmark:** 247/247 curated cases exact, 0 false INVALID — and a
  205-case synthetic typo study with explicit limits.
- **Real-world docs study (30 pinned repositories):** 118 manually reviewed
  false alerts in v0.2.0; v0.3.0 resolves **113/118 (95.76%)** with repository
  plugin context and **104/118 (88.14%)** under the default strict policy.
  Five residual trade-offs are documented publicly.
- **Independent holdout (36 pinned repositories, 6,786 files):** v0.2.0 flagged
  22 INVALID findings, **0 genuine (precision 0/22 = 0.00%)**. The v0.3.0
  rescan produced 0 INVALID findings across 15,114 occurrences, so blocking
  precision after the fix is **not measurable (0/0)** — we do not claim ≥90%
  precision.
- **Honest abstention:** unknown CLIs return `UNVERIFIED`; compound shell syntax
  returns `UNSUPPORTED`. `VALID` means the command matches the verified
  specification — it is not execution approval and CmdProof is not a sandbox.

See the [reliability dashboard](reliability/) for every denominator, the
[real-world study](research/real-world/) for methodology, and
[limitations](limitations/) for what is out of scope.

![CmdProof terminal demo — real captured CLI output](docs/assets/demo.gif)

## Catch a real mistake in one second

```console
$ cmdproof check "pytest --verbsoe"
INVALID COMMAND
Command: pytest --verbsoe
Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Suggested correction:
    --verbose (confidence: high)
  Evidence:
    Built-in command specification (pytest 9.0.2, specs/pytest/spec.json)
Original command was NOT executed.
```

```console
$ cmdproof check "pytest --verbose"
VALID COMMAND
Summary: VALID: matches the verified pytest 9.0.2 specification.
Original command was NOT executed.
```

In the [Playground](playground/) the same mistake also produces a structured
correction plan (`cmdproof.build_correction`): the original command is
preserved, the changed token is shown as an explicit diff, high-confidence
single-token fixes are re-validated, and lower-confidence suggestions are shown
for review instead of being applied automatically.

## How can I use it in my workflow?

- **In the browser, before installing:** [Playground](playground/),
  [Challenge](challenge/), [Report card](report-card/) and
  [Command autopsy](autopsy/).
- **Locally:** `cmdproof check "<command>"` for one command and
  `cmdproof scan <path>` for Markdown, shell scripts, CI files and Dockerfiles.
- **Inside AI agents:** the [MCP server](mcp/) exposes five tools over local
  stdio; native hooks exist for [Claude Code](integrations/claude-code/) and
  [Codex](integrations/codex/), plus wrappers for OpenAI Agents SDK,
  LangChain/LangGraph, CrewAI and Google ADK.
- **In pull requests:** the [GitHub Action](github-actions/) starts in
  report-only mode (`policy: warn` by default) and turns findings into inline
  annotations, a job summary and an opt-in deduplicated comment.
- **For your own CLIs:** [add an evidence-backed specification](adding-a-spec/);
  every surface validates against the same `specs/<tool>/spec.json` contract.

## Why CmdProof

- **Catches hallucinated flags and subcommands** — `--verbsoe`, `--namespce`,
  `git comit` — with suggested corrections and evidence.
- **Version-aware** — specs record the tested version and supported range;
  out-of-range targets return `UNVERIFIED` + `VERSION_MISMATCH`.
- **Never executes inspected commands** — static validation enforced by
  sentinel tests; safe for CI, hooks, docs scanning and the browser Playground.
- **One knowledge source, many surfaces** — CLI, Python API, MCP stdio server,
  native hooks, framework wrappers, pre-commit, GitHub Action, browser
  Playground, [challenge](challenge/) bank and [knowledge base](knowledge/)
  derive from the same specification layer.
- **Honest by design** — unknown CLIs return `UNVERIFIED`, compound shell
  syntax returns `UNSUPPORTED`, and `VALID` is not execution approval.

## Quick install

Requires Python 3.11+. Install from [PyPI](https://pypi.org/project/cmdproof/):

```bash
uv tool install "cmdproof[mcp]"
cmdproof check "pytest --verbsoe"
cmdproof list
```

## GitHub Actions in 10 lines

```yaml
name: CmdProof
on: pull_request
permissions:
  contents: read
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: MajidAsghariTabrizi/cmdproof@v0.3.1
        with:
          paths: .
          policy: warn
          changed-only: true
```

Invalid commands become inline annotations and a job summary. Add
`comment: true` (with `pull-requests: write`) for one deduplicated PR comment.
See [GitHub Actions](github-actions/) and the
[safe adoption guide](adoption/).

## Research and the command knowledge layer

- [Terminal Intelligence Index](research/intelligence/): an independent
  evaluation harness and methodology for how accurately AI systems understand
  CLI syntax and version-dependent behavior.
- [Machine-readable CLI contracts](research/contracts/): what exists today, what
  is missing, and a small export/diff proof of concept for a compatibility layer
  between CLI producers and AI consumers.
- [Knowledge base](knowledge/): how verified command knowledge is derived from
  the specifications, what is curated and verified, and what remains a
  limitation.
- [Benchmarks](benchmarks/) and [research](research/): what the 247-case
  curated corpus and a 205-case synthetic typo study actually show — and what
  they do not.
- [Comparison with adjacent tools](comparison/) · [Limitations](limitations/)

## Documentation

[Quick start](quickstart/) · [CLI reference](cli-reference/) ·
[Configuration](configuration/) · [Examples](examples/) ·
[FAQ](faq/) · [Contributing](contributing/) ·
[Security](security/) · [GitHub repository](https://github.com/MajidAsghariTabrizi/cmdproof)
