# CmdProof Report Card (`/report-card/`)

"How reliable are the commands in your README?" — a private, browser-side repository
documentation validation tool. It turns Markdown, shell scripts, Dockerfiles, Makefiles,
CI YAML, or an existing `cmdproof scan --format json` result into a **Command Reliability
Report Card** with explicit denominators, findings, suggested corrections and exports.

Everything runs in the visitor's browser. Nothing is uploaded, logged, stored or placed in
a URL, and the inspected commands are never executed.

## Files

| File | Purpose |
| --- | --- |
| `content.html` | HTML fragment injected into the site page template (no `<html>`, `<head>`, `<body>`, `<script>` or `<link>`). |
| `report-card.css` | Page-scoped styles (`.rc-*`), dark theme using the site CSS variables with fallbacks. |
| `report-card.js` | Page controller: tabs, local file reading, worker lifecycle, JSON import validation, aggregation, report rendering, Markdown/JSON/PNG/workflow exports. |
| `worker.js` | Module Web Worker: pinned Pyodide, `pydantic`/`packaging`/`micropip`, same-origin CmdProof wheel, `_cp_scan_batch` calling `cmdproof.scan_text`. |
| `README.md` | This file (not bundled into the built site). |

## Integration contract with `scripts/build_site.py`

`build_site.py` renders the fragment through `render_app_html(template, "report-card", wheel_ok)`
and bundles the static assets into `assets/report-card/` via `bundle_app_assets`.

Placeholders used in `content.html` (all filled by `render_app_html`; no others are used):

| Placeholder | Value for `/report-card/` | Used for |
| --- | --- | --- |
| `{{ROOT}}` | `..` | `data-root`, worker URL, site links |
| `{{WHEEL_URL}}` | `../assets/playground/cmdproof-<version>-py3-none-any.whl` | `data-wheel-url` |
| `{{WHEEL_AVAILABLE}}` | `true` / `false` | `data-wheel-available` |
| `{{PYODIDE_BASE}}` | `https://cdn.jsdelivr.net/pyodide/v314.0.8/full/` | `data-pyodide-base` |
| `{{PYODIDE_VERSION}}` | `314.0.8` | `data-pyodide-version` + copy |
| `{{VERSION}}` | package version | `data-wheel-version`, `data-action-ref`, copy |

The root element is `#report-card-app` with:

```html
data-root="{{ROOT}}"
data-wheel-url="{{WHEEL_URL}}"
data-wheel-available="{{WHEEL_AVAILABLE}}"
data-worker-url="{{ROOT}}/assets/report-card/worker.js"
data-pyodide-base="{{PYODIDE_BASE}}"
data-pyodide-version="{{PYODIDE_VERSION}}"
data-wheel-version="{{VERSION}}"
data-action-ref="MajidAsghariTabrizi/cmdproof@v{{VERSION}}"
```

`report-card.js` reads all runtime values from these data attributes — JS and CSS files are
not placeholder-substituted. `content.html` must never contain literal `{{` outside the
supported placeholders (`render_app_html` rejects leftovers); template-variable examples
in copy use HTML entities (`&#123;&#123;…&#125;&#125;`).

The wheel is shared with `/playground/` (`assets/playground/cmdproof-<version>-py3-none-any.whl`).
The build requires a wheel that includes `cmdproof.scan_text()` (added for v0.3.1). If the
wheel is missing, `data-wheel-available="false"` and the page shows an explicit
"engine unavailable" banner and error state; JSON import still works, and no result is faked.

## Runtime flow

1. **Paste text** (filename selects the extractor; default `README.md`), **Local files**
   (file picker or folder picker with `webkitdirectory`; relative paths preserved), or
   **Import scan JSON** (single `ScanResult`, array of them, or this page's own exported
   report JSON). File limits: 8 files, 150 KB each; pasted text 300,000 chars; JSON 2 MB and
   5,000 occurrences. Unsupported/binary/oversized files are skipped with a visible reason.
2. Browser paths lazily create `new Worker(workerUrl, { type: "module" })` only when
   "Check my commands" is pressed. The worker loads pinned Pyodide from jsDelivr, runs
   `loadPackage(["pydantic", "packaging", "micropip"])`, installs the same-origin wheel with
   `micropip.install(wheelUrl, deps=False)` and defines `_cp_scan_batch(items_json)`:

   ```python
   def _cp_scan_batch(items_json):
       items = _rc_json.loads(items_json)
       results = []
       for item in items:
           filename = str(item.get('filename') or 'README.md')
           try:
               text = item.get('text')
               if not isinstance(text, str):
                   raise ValueError('scan item is missing text')
               scan = _rc_cmdproof.scan_text(text, filename=filename, policy='warn')
               results.append({'ok': True, 'filename': filename, 'result': scan.model_dump(mode='json')})
           except Exception as exc:
               results.append({'ok': False, 'filename': filename, 'error': str(exc) or exc.__class__.__name__})
       return _rc_json.dumps(results, ensure_ascii=False)
   ```

   Items are sent in chunks (at most 2 files or ~180 KB per message). The worker only
   exchanges `postMessage` payloads with the page; it performs no fetch of its own beyond
   Pyodide's module/package loading and micropip's wheel fetch.
3. JSON import validates the structure (schema_version 1, `occurrences` array, known status
   values, numeric `counts`, occurrence cap) and renders from the supplied results without
   re-running validation or loading the engine.

### Worker protocol

- Page → worker: `{type: "init", config: {pyodideBase, wheelUrl, pyodideVersion, wheelVersion}}`,
  `{type: "scan", id, items: [{filename, text}]}`
- Worker → page: `{type: "status", stage: "runtime"|"deps"|"wheel", message}`,
  `{type: "ready", cmdproofVersion, pythonVersion, pyodideVersion}`,
  `{type: "scan-result", id, json}` (JSON array of `{ok, filename, result|error}`),
  `{type: "error", stage: "init"|"scan", id?, message}`

## Definitions shown in the report

- **Discovered** = `occurrences` across inputs (from `ScanResult.occurrences`).
- **Validated** = `VALID + INVALID + UNVERIFIED`; **Coverage** = validated ÷ discovered.
- **Matched a built-in spec** = `VALID + INVALID`; `UNVERIFIED` means no verified rule
  covers the command and is not a pass.
- **Skipped** = discovered occurrences that were not validated (unsupported shell syntax,
  template placeholders, empty/oversized), plus shell builtins/utilities counted separately
  from `ScanResult.counts.skipped_builtin`.
- **CLI family** = first token of each extracted command (leading `KEY=value` assignments
  skipped, path segments stripped).

Every number in the UI, exports and PNG canvas is computed from the scan results in memory.
No sample statistics are hard-coded. The synthetic example README ("Acme Widgets") is
explicitly labelled as made-up and is validated by the real engine when run.

## Exports (all client-side)

- Markdown (`cmdproof-report-card.md`): summary, CLI family table, findings with evidence and
  correction previews, valid/skipped lists, per-file table, limitations & method.
- JSON (`cmdproof-report-card.json`): `kind: "cmdproof-report-card"`, totals, coverage,
  `by_cli`, original per-file `ScanResult`s, skipped inputs, method notes. Re-importable.
- PNG (`cmdproof-report-card.png`): 1200-px-wide canvas "Command Reliability Report Card"
  with coverage, counts, top findings, CLI families, CmdProof version and limitations footer.
- Report-only GitHub Action YAML (copy/download), plus repository-tailored workflow YAML with
  `paths` derived from scanned folders (`.`, or up to 12 folders; root-level files, pasted
  text, unsafe paths fall back to `.`) and `policy: warn`, `changed-only: true`, optional
  opt-in `comment: true`. Only inputs declared in `action.yml` are offered; CmdProof has no
  separate config file.

## Privacy guarantees

- No uploads, no `fetch`/XHR in the controller, no analytics, no cookies, no local/session
  storage, no IndexedDB, no command text in URLs or console output.
- No `innerHTML`, `eval`, or `new Function`; all dynamic text uses `textContent` / DOM APIs.
- Network requests happen only when the browser engine is started: the same-origin worker,
  the pinned Pyodide runtime/packages from `cdn.jsdelivr.net`, and the same-origin wheel.

## Limitations

- Static validation only. `VALID` is not execution approval; CmdProof is not a sandbox.
- A report card is not a certification, audit opinion or security review.
- Compound shell syntax is skipped as unsupported and not validated; shell builtins/utilities
  are skipped by the scanner.
- Unsupported file types (generic `.yml`/`.yaml` outside workflows/Compose/GitLab CI, `.txt`,
  etc.) are rejected by `scan_text`; the page pre-filters with the same rules and shows the
  reason instead of failing the run.
- Folder picking relies on the browser's `webkitdirectory` support; plain file selection keeps
  only the base name, so workflow YAML needs the folder picker to be recognised.
- The browser engine downloads ~10 MB on first use (Pyodide + packages + wheel).

## Testing

- Syntax: `node --check scripts/report-card/report-card.js` and `node --check scripts/report-card/worker.js`.
- Static asset checks: `python -m pytest tests/unit/test_report_card_assets.py -q`.
- Python API contract used by the worker:

  ````bash
  python -c "from cmdproof import scan_text; print(scan_text('```bash\npytest --verbsoe\n```\n', filename='README.md', policy='warn').model_dump(mode='json')['status'])"
  ````
