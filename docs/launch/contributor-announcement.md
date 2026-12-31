# Contributor announcement

**CmdProof v0.1.0 is out — and we need evidence-backed contributions**

CmdProof validates CLI commands against version-aware specifications before AI
agents or developers execute them (CLI, MCP server, native Claude Code/Codex
hooks, Python SDK/framework wrappers, GitHub Action, pre-commit). It never
executes the command being validated.

Good first contributions:

1. **Report false positives / false negatives** with the real CLI version and
   `--help` output for the subcommand. A reproducible bad result is a bug.
2. **Add dataset cases**: `scripts/build_benchmark_dataset.py` +
   `scripts/run_benchmarks.py`. Every fixed bug should get a case.
3. **Broaden specs with evidence**: capture `--help` snapshots for a CLI or
   subcommand, rebuild with `scripts/build_specs.py`, document curated flags
   with official docs in `source.references`/`notes`. Never add a flag from
   memory.
4. **Write an adapter** for a CLI we don't cover via the `cmdproof.adapters`
   entry point (see `docs/COMMAND_SPECIFICATIONS.md`).
5. **Harden or test integrations**: MCP clients, framework wrappers, CI
   examples, Windows/POSIX parser edge cases, security tests.

Ground rules: accuracy beats coverage; UNVERIFIED over guessing; validation
never executes or approves; evidence (command output, diff, source URL) in
every PR.

Read `CONTRIBUTING.md`, `docs/THREAT_MODEL.md` and `docs/FAQ.md` before you
start. Open an issue to discuss scope — small PRs get reviewed faster.
