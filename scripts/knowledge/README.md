# Knowledge base renderer and curated mistakes

This directory contains the pure-standard-library renderer for the derived
`/knowledge/` page and notes for maintaining the curated
`knowledge/common_mistakes.json` layer.

## Architecture

- **Authoritative contracts:** `specs/index.json` and `specs/<tool>/spec.json`.
  Nothing here edits specs or adds another command-spec schema.
- **Derived page:** `scripts/knowledge/render.py` reads specs and
  `knowledge/common_mistakes.json` directly with `json`, then emits a single
  HTML fragment. It does not import `cmdproof` or `pydantic` because the GitHub
  Pages workflow installs only the `markdown` package.
- **Curated sidecar:** `knowledge/common_mistakes.json` holds evidence-verified
  invalid → corrected command pairs keyed by `tool` and `spec_path`. It is not
  loaded by the validator at runtime and does not change validation results.
- **Verification:** `tests/unit/test_knowledge_base.py` runs the real
  `cmdproof.validate_command` over every invalid and corrected command and
  checks the derived page contract. `build_correction` is also checked against
  the declared `agent-correction` surface.

## Renderer contract

```python
from scripts.knowledge.render import render_knowledge_page
page = render_knowledge_page()
# {
#   "slug": "knowledge",
#   "title": "Command intelligence knowledge base",
#   "description": "...",
#   "body_html": "<details class=\"toc\">...",  # fragment only
# }
```

- `slug`: `knowledge`; page lives at `/knowledge/` (depth 1).
- `body_html`: contains no `<html>`, `<head>`, `<body>`, `<script>` or `<link>`
  tags. Dynamic text is escaped with `html.escape`.
- **Relative links:** only `../playground/`, `../supported-commands/`,
  `../adding-a-spec/`, `../challenge/`, `../limitations/`, etc. — never
  root-absolute links (`/...`). External links are absolute `https://` URLs.
- **Playground links:** only fixed preset IDs that exist in
  `scripts/playground/content.html` may appear as
  `https://majidasgharitabrizi.github.io/cmdproof/playground/?try=<preset-id>`.
  Command text is never placed in a URL. `PLAYGROUND_PRESETS` maps curated
  mistake IDs to existing preset IDs; update it only after adding a preset to
  `content.html`.
- **Counts:** computed from specs at render time (subcommands recursively,
  global plus subcommand options, deprecated markers, positionals, value
  choices, plugin profiles). Do not hardcode counts in the renderer or in
  Markdown docs.
- `render_knowledge_page(root=None)` accepts an optional repository root path
  for synthetic tests; with no argument it resolves the repository from
  `__file__`.

Suggested site integration (owned by the site build): add the `knowledge` slug
to page sources/NAV, call `render_knowledge_page()` inside the build for that
slug, and use `body_html` as the page body with no extra assets. The fragment
includes its own `<details class="toc">` table of contents.

## Adding a verified common mistake

Add one JSON object to the array in `knowledge/common_mistakes.json`:

```json
{
  "id": "mistake-pytest-verbsoe",
  "tool": "pytest",
  "tool_version": "9.0.2",
  "spec_path": "specs/pytest/spec.json",
  "command_invalid": "pytest --verbsoe",
  "command_corrected": "pytest --verbose",
  "finding_codes": ["UNKNOWN_OPTION"],
  "why": "Original short technical explanation.",
  "correction_confidence": "high",
  "evidence": {
    "type": "docs-example",
    "reference": "docs/guides/validate-pytest-commands.md",
    "url": "https://optional.example/source",
    "note": "Why this evidence supports the claim."
  },
  "surfaces": ["cli-validation", "mcp-validation", "github-action-reporting", "challenge", "docs", "regression-tests", "explanations"],
  "intent_claim": false
}
```

Rules:

1. `tool`, `tool_version` and `spec_path` must match an existing built-in spec.
2. Run `python -m pytest -q tests/unit/test_knowledge_base.py`. The invalid
   command must return `INVALID` with exactly `finding_codes`; the corrected
   command must return `VALID`.
3. `correction_confidence`:
   - `high` — the corrected form follows directly from the verified spec or a
     human-verified public fix (high-confidence validator suggestion, documented
     flag/value replacement, or human-verified public defect);
   - `medium` — the invalid form is definite but the corrected literal is one
     illustrative valid completion; other values are equally valid.
4. Add `"agent-correction"` to `surfaces` only when `build_correction` on the
   invalid command deterministically produces `command_corrected` and
   revalidates it as `VALID` (high-confidence engine suggestion). The test
   enforces this equivalence.
5. Add `"playground"` only when a fixed existing preset in
   `scripts/playground/content.html` demonstrates the case, and add the mapping
   to `PLAYGROUND_PRESETS` in `render.py`. Never put command text in a URL.
6. Evidence must be honest and traceable: `type` is `verified-spec`,
   `docs-example` or `public-issue`; `reference` must be an existing repository
   path; `url` is optional and must be `https://`.
7. `intent_claim` must be `false`. Do not write "the user meant..." or imply the
   correction proves intent. Do not claim frequency or population error rates
   without a cited denominator; this file is curated examples, not telemetry.
8. Prefer examples that are simple commands and demonstrate one concrete defect.
   If a real-world defect still returns `UNVERIFIED`, do not force it into this
   layer (the layer requires `INVALID`).

## Intentionally not included

- No new JSON Schema for command specifications; `schemas/command-spec.schema.json`
  and `src/cmdproof/models.py` remain the only schema. The common-mistakes file
  is intentionally small and validated by tests.
- No runtime injection of curated corrections into the validator or
  `build_correction`. The runtime uses specs and deterministic suggestions.
- No free-form changelog or version-history field; specs only carry tested
  version/range, deprecated markers and optional per-node `version_range`.
- No user-intent labels, telemetry, frequency estimates or popularity rankings.
- No private/enterprise knowledge loader. The entry shape is spec-agnostic and
  can be reused with private specs, but this page renders built-in specs only.
- No new issue template; contributors use the existing false-positive /
  specification-request forms or a pull request.

## Manual checks

```bash
python -m pytest -q tests/unit/test_knowledge_base.py
python scripts/knowledge/render.py   # prints slug and fragment byte size
```
