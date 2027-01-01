# Contributing to CmdProof

Thanks for helping make CmdProof better. The project values small,
evidence-backed changes over large speculative ones.

## Ground rules

- **Accuracy beats coverage.** A wrong `VALID` or a false `INVALID` is worse
  than reporting `UNVERIFIED`. Never invent flags or behaviour from memory.
- Every finding must keep its evidence, confidence and `definitive` fields.
- Validation must never execute, rewrite or approve a command.
- Do not add mandatory network calls, API keys, LLM dependencies or telemetry.
- Do not describe CmdProof as a sandbox or security boundary.
- Security issues go through [SECURITY.md](SECURITY.md), not public issues.

## Development setup

```bash
git clone https://github.com/MajidAsghariTabrizi/cmdproof
cd cmdproof
python -m venv .venv
# Windows: .venv\Scripts\activate ; POSIX: source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
```

Optional framework extras for integration tests:

```bash
python -m pip install -e ".[mcp]" langchain-core crewai google-adk openai-agents
```

> Tip: `openai-agents`, `crewai` and `google-adk` can pin conflicting
> `openai`/`websockets` versions in one environment. If the OpenAI Agents test
> is skipped because `agents` fails to import, run it in an isolated venv:
> `pip install -e ".[mcp]" openai-agents pytest`.

Requires Python ≥ 3.11. Runtime dependencies are `pydantic` and `packaging`.

## Repository layout

| Path | Contents |
|---|---|
| `src/cmdproof/` | Package source (engine, parser, registry, scanner, probe, MCP, hooks, CLI, integrations) |
| `specs/` | Built-in command specifications + raw help snapshots (`specs/<tool>/help/`) + `index.json` |
| `schemas/` | JSON Schemas generated from the public models |
| `tests/` | `unit/`, `security/`, `hooks/`, `integration/`, `fixtures/` |
| `benchmarks/` | `datasets/*.jsonl`, `fixtures/`, `reports/` |
| `integrations/` | Per-harness configs, examples and setup notes |
| `skills/cmdproof/SKILL.md` | Portable Agent Skill |
| `scripts/` | Maintainer tools: spec builder, schema generator, benchmarks, demo recorder |
| `docs/` | Benchmark, architecture, threat model, MCP and integration guides |

## Changing command specifications

> Adding a new CLI end-to-end? Start with the step-by-step contributor guide:
> [docs/ADDING_A_SPEC.md](docs/ADDING_A_SPEC.md). For a request first, use the
> "New CLI specification request" issue template.

Built-in specs are generated from captured help output, not hand-written from
memory:

1. Install/download the target CLI (maintainer-only tools live outside the
   repository; see `scripts/build_specs.py` header).
2. Run `python scripts/build_specs.py --only <tool>` to capture snapshots under
   `specs/<tool>/help/` and rebuild `specs/<tool>/spec.json` and `index.json`.
3. Inspect the printed stats and `specs/<tool>/spec.json`. For curated entries
   (options not printed by `-h`, aliases) document the official source URL in
   `source.references`/`source.notes`.
4. Run the test suite and `python scripts/run_benchmarks.py`; add dataset
   cases for the new surface.

Spec JSON must validate against `schemas/command-spec.schema.json`
(`CommandSpec.model_validate`). Every option must come from real help output or
official documentation. Never add a flag because it "should" exist.

## Adding an adapter

External packages can contribute specs through the `cmdproof.adapters` entry
point group. The [Hello CLI example](examples/adapters/hello-cli/README.md) is a
complete, runnable third-party package with offline installation instructions:

```python
# my_pkg/adapters.py
from cmdproof.models import CommandSpec

def load_specs() -> list[dict]:
    return [CommandSpec.model_validate({...}).model_dump()]
```

```toml
[project.entry-points."cmdproof.adapters"]
mycli = "my_pkg.adapters"
```

The entry point can name a module or `module:object` target exposing a callable
`load_specs()` (not the loader function itself).

Specs with `source.type: "verified-adapter"` should include references and a
verified version. Broken plugins are ignored by the registry.

## Adding a test

- Every bug fix needs a regression test. Prefer parametrized cases in
  `tests/unit/test_validator_cases.py` (or the scanner/probe/hook suites).
- Security-relevant changes need a test in `tests/security/`.
- New MCP tools need discovery/invocation/structured-output tests.
- Keep tests deterministic and offline; never require a network connection.

## Running checks

```bash
python -m pytest -q                     # full suite
python scripts/generate_schemas.py      # after model changes
python scripts/run_benchmarks.py        # benchmark report
python -m build                         # wheel + sdist (if `build` installed)
```

## Pull request checklist

- [ ] Tests added/updated and passing locally
- [ ] `schemas/` regenerated if models changed
- [ ] Docs updated (README/QUICKSTART/FAQ/integration guide as relevant)
- [ ] No secrets, tokens or personal environment files committed
- [ ] No `shell=True`, `os.system` or command execution added outside
      `cmdproof.probe`
- [ ] CHANGELOG.md updated under `Unreleased`

## Commit / PR style

Imperative subject lines (`fix: suggest --filename for --fil`), small logically
grouped commits, and a PR description that states what was verified and how
(commands + output), not just what changed.

## License

By contributing you agree your contributions are licensed under the MIT
License (see `LICENSE`).
