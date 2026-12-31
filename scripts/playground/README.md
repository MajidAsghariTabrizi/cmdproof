# CmdProof Playground (`/playground/`)

Source for the zero-install browser playground built into the docs site by
`scripts/build_site.py`. It runs the **real** CmdProof Python package in the
visitor's browser via Pyodide (CPython compiled to WebAssembly) inside a module
Web Worker. It never executes the submitted command.

## Files

| File | Purpose |
|---|---|
| `content.html` | Main content fragment. `build_site.py` inserts it into the standard docs page template and replaces `{{...}}` placeholders at build time. |
| `playground.css` | Page-scoped styles (`pg-*` classes), loaded only on `/playground/`. |
| `playground.js` | Main-thread controller: presets, lazy worker startup, result rendering, correction plan (diff, confidence, review-only options, copy, revalidate), "Apply corrected command", raw JSON copy. |
| `worker.js` | Module Web Worker: loads pinned Pyodide from CDN, preloads `pydantic`, `packaging`, `micropip` from Pyodide's package index, installs the same-origin CmdProof wheel with `deps=False`, and runs `cmdproof.validate_command(cmd)` plus `cmdproof.build_correction(cmd)` (when the wheel provides it) with `model_dump(mode="json")`. |

Built output:

- `site/playground/index.html`
- `site/assets/playground/{playground.css,playground.js,worker.js}`
- `site/assets/playground/cmdproof-<version>-py3-none-any.whl` (copied at build time, never committed)

## Build

```bash
# With a wheel (what the docs workflow does):
python scripts/build_site.py --out site \
  --playground-wheel dist/cmdproof-0.3.1-py3-none-any.whl \
  --require-playground-wheel

# Without a wheel (local docs work): prints a warning, bundles no wheel, and the
# page shows an explicit "engine bundle missing" notice instead of faking results.
python scripts/build_site.py --out site
```

If `--playground-wheel` is omitted, `build_site.py` looks for
`dist/cmdproof-<version>-py3-none-any.whl` and then
`scripts/playground/cmdproof-<version>-py3-none-any.whl`. The version is read
from `src/cmdproof/_version.py`. The wheel is a build artifact and is
gitignored via `dist/` and `site/`; do not commit it.

`.github/workflows/docs.yml` downloads the release wheel for the version in
`pyproject.toml` before building:

```bash
curl -fsSL -o "dist/cmdproof-${VERSION}-py3-none-any.whl" \
  "https://github.com/MajidAsghariTabrizi/cmdproof/releases/download/v${VERSION}/cmdproof-${VERSION}-py3-none-any.whl"
```

## Runtime configuration

- **Pyodide pin:** `v314.0.8` from `https://cdn.jsdelivr.net/pyodide/v314.0.8/full/`
  (constant `PLAYGROUND_PYODIDE_VERSION` in `scripts/build_site.py`). It ships
  CPython 3.14.2 and a lock file containing `pydantic 2.12.5`,
  `pydantic-core 2.41.5` (cp314 wasm32), `packaging 26.1` and `micropip 0.11.1`.
- **When bumping Pyodide:** check the new `pyodide-lock.json` still provides
  `pydantic`, `pydantic-core`, `packaging` and `micropip`; update
  `PLAYGROUND_PYODIDE_VERSION`; rebuild and re-run the browser check below.
- **Why a module worker:** `importScripts()` of a cross-origin classic script
  fails in Chrome workers. `worker.js` is created with `{ type: "module" }` and
  dynamically `import()`s `pyodide.mjs`, which jsDelivr serves with CORS `*`.
- **Why same-origin wheel:** GitHub release asset downloads redirect to
  `release-assets.githubusercontent.com` without CORS headers, and keeping the
  wheel same-origin avoids a third-party dependency for project code.
- **Dependencies:** only `pydantic`, `packaging` and `micropip` (plus their
  Pyodide-index deps) are loaded before the wheel. `cmdproof` does not import
  `mcp` at import time, so the MCP SDK is never installed in the browser.

## Journeys, CTAs and shareable preset links

- Three guided journeys in `content.html`: validate an AI-generated CLI command,
  catch a broken documentation command, and understand a real Docker mistake.
  Every preset is validated statically with `cmdproof check` against the built-in
  specs.
- Correction plan (Mission 07): for INVALID commands, `build_correction` returns
  a `CorrectionPlan`. The page shows the original command, `del`/`ins` diff of
  each applied high-confidence token change, confidence, specification version,
  the revalidated corrected command with a copy button and "Apply corrected
  command & revalidate". Medium/low-confidence or ambiguous suggestions are
  listed as review-only options (never applied automatically) with a preview
  and an explicit "Use preview & revalidate" button.
- CTAs: copy install command, report-only GitHub Action snippet
  (`policy: warn`), MCP config, reliability dashboard and research links,
  "Report a false positive" (`false_positive.yml`), "Request a new CLI
  specification" (`spec_request.yml`) and the contributor spec guide
  (`/adding-a-spec/`).
- Shareable fixed preset links: `/playground/?try=<preset-id>` (or
  `#try=<preset-id>`), where `preset-id` is one of the fixed `data-preset-id`
  values in `content.html` (`ai-typo`, `ai-flag`, `ai-subcommand`, `valid`,
  `docker-plugin`, `kubectl-valid`, `docker-mistake`, `docker-fixed`,
  `docker-compose-bad`, `autopsy-docker-image-platform`, `autopsy-git-show-no-stat`,
  `autopsy-kubectl-patch-raw`, `autopsy-pnpm-prod-false-positive`, `unknown`,
  `unsupported`). Only these fixed IDs are read
  from the URL; user-entered command text is never read from or written to it.

## Privacy guarantees enforced by the page

- No `localStorage`, `sessionStorage`, cookies or analytics.
- The submitted command is only posted to the local Web Worker; it is never put
  in a URL, request body, log or storage.
- No network request happens until the visitor presses **Validate** or a preset.
  At that point the only external origin contacted is `cdn.jsdelivr.net` (static
  Pyodide runtime + Python packages); the wheel and page assets are same-origin.
- The page never fabricates a result: if the wheel is missing or the engine
  cannot load, it shows an error card and a retry hint / release link.

## Browser verification

The end-to-end check lives outside the repo (gitignored handoff evidence):
`.handoff/growth/mission-03/EVIDENCE/playground/run_e2e.py`. It serves `site/`
under a `/cmdproof/` path prefix (like GitHub Pages), drives headless Chromium
with Playwright, checks all presets, "Apply correction", typed commands with the
Enter key, mobile overflow, storage/network privacy and screenshots, and writes
`e2e-results.json`.

```bash
python scripts/build_site.py --out site \
  --playground-wheel dist/cmdproof-0.2.0-py3-none-any.whl --require-playground-wheel
python .handoff/growth/mission-03/EVIDENCE/playground/run_e2e.py
```

First validation downloads roughly 10 MB (Pyodide + packages + wheel); in local
headless tests the first result arrived in 6–11 s and later validations are
effectively instant.
