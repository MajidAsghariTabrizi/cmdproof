# CmdProof v0.3.0

Reliability, adoption-safe defaults and distribution.

## Highlights

- **Fewer false alerts.** Mission 04 replayed the 118 historical false alerts
  from the 30-repository study and resolved 113/118 (95.8%) with generalized
  engine, scanner, parser and specification fixes (104/118, 88.1%, in default
  strict mode without repository plugin context). All 5 known genuine defects
  are detected: the 4 previously confirmed documentation errors remain
  `INVALID`, and the 5th (previously `UNVERIFIED`)
  `docker image --platform=... --force alpine` error is now `INVALID`.
- **Independent holdout.** On the pinned 36-repository holdout, the v0.2.0
  baseline produced 22 `INVALID` findings (0 confirmed defects, reviewed
  manually); after the fixes the same scan produces 0 `INVALID` findings while
  supported-tool occurrence coverage is preserved (docker 519→518, gh 32→31,
  git 289→286, kubectl 92→91, npm 1033→1033, pnpm 712→712, pytest 18→18,
  python 788→782, uv 585→585). With zero `INVALID` findings, blocking precision
  is not measurable from this holdout (0/0) and no precision improvement is
  claimed; enforcement therefore remains opt-in (`warn` default).
- **Curated benchmark preserved:** 247/247 cases still pass unchanged.
- **Adoption-safe default:** the GitHub Action's default `policy` is now
  `warn` (report-only onboarding). Set `policy: block-invalid` explicitly to
  fail jobs on `INVALID` commands. See `docs/ADOPTION.md`.
- **pytest plugin awareness:** shipped extension profiles for common
  `pytest-xdist` and `pytest-cov` options, plus repository plugin-context
  detection (`pytest_addoption`, `pytest_plugins =`, `[pytest11]`).
- **Spec coverage** from upstream help snapshots/sources: `git notes`
  subcommands, `rev-list` revision options, `gc --no-prune`, `ls-remote
  --heads`, `blame -C`; `docker build` documented buildx flags, `docker run
  --net`, `docker port` optional private port, `docker compose build
  --force-rm`; `kubectl` aliases (`create deploy`) and boolean literals; `npm`
  config shorthands and `--prefix`/`--message`; `uv` hidden flags/aliases;
  `pnpm` boolean literals and `pm`.
- **Scanner/extractor precision:** console output, captured help text and
  template placeholders are no longer validated as commands; placeholders are
  skipped with an explicit reason.
- **Release consistency:** `scripts/check_release_consistency.py` runs in CI
  and validates version metadata, Marketplace action metadata, release notes
  and docs references.
- **Public reliability dashboard:** `/reliability/` on the documentation site,
  built from versioned machine-readable data.

## Install

```bash
# from source (PyPI publication is pending owner Trusted Publishing setup)
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.3.0"

# GitHub Action
- uses: MajidAsghariTabrizi/cmdproof@v0.3.0
  with:
    paths: docs/
    policy: warn            # report-only default; use block-invalid to enforce
```

## Verification

- `python -m pytest -q` — full unit, security, hooks, CLI, MCP and integration
  suites.
- `python scripts/run_benchmarks.py` — 247/247 curated benchmark cases.
- `python scripts/check_release_consistency.py` — release metadata checks.
- Holdout and historical regression evidence lives in the private Mission 04
  workspace and the public `/reliability/` page.

## Community contributions

- [#7](https://github.com/MajidAsghariTabrizi/cmdproof/pull/7) — Markdown scan output format for non-GitHub CI summaries, by [@itshussainsprojects](https://github.com/itshussainsprojects)
- [#8](https://github.com/MajidAsghariTabrizi/cmdproof/pull/8) — Git diff test coverage for quoted paths, CRLF hunks and binary sections, by [@Saadia751](https://github.com/Saadia751)

## Breaking/behavior changes

- GitHub Action default `policy`: `block-invalid` → `warn`. Explicit `policy`
  values are unchanged; add `policy: block-invalid` to keep enforcement.
- Option-less command groups no longer receive an implicit open option policy;
  `docker image --platform=...` is now `INVALID` (a real documentation defect
  in docker/cli).
- Single-edit suggestions are only high-confidence above 80% string similarity:
  low-similarity single-edit suggestions (e.g. `git clear`, `docker urn`,
  `pnpm jest`) no longer escalate an open-policy unknown subcommand/option to
  `INVALID`; they are reported `UNVERIFIED` with a medium-confidence
  suggestion. Close typos (`instal`→`install`, `imerge`→`merge`) stay `INVALID`.
