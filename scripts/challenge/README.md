# CmdProof Challenge — "Can you beat CmdProof?"

Source for three static, instant, privacy-friendly pages built into the CmdProof
docs site by `scripts/build_site.py` (integration by the orchestrator):

| Route | Source fragment | Purpose |
|---|---|---|
| `/challenge/` | `scripts/challenge/index.html` | 10-question, 60-second timed run (+ `?mode=untimed` practice) |
| `/challenge/daily/` | `scripts/challenge/daily.html` | 5-question deterministic daily set (UTC date) |
| `/challenge/agent/` | `scripts/challenge/agent.html` | Bring Your Own Agent: human vs self-reported AI round |

No Pyodide, no external libraries, no external fonts/images, no analytics and no
backend. Every command in the question bank is checked statically with CmdProof
(`cmdproof.validate_command`); no command is executed by the challenge or by the
verification script.

## Files

| File | Purpose |
|---|---|
| `questions.json` | Verified 24-question bank (`q01`–`q24`), 8 per question type, covering pytest, git, Docker, kubectl, GitHub CLI, npm, uv, Python and pnpm. |
| `verify_questions.py` | Schema checks + runs `cmdproof.validate_command` on every verification command and asserts its `expected_status`. Exits 0 only on full success. |
| `index.html` | Timed/practice page fragment. HTML fragment only (no `html/head/body/script/link` tags). |
| `daily.html` | Daily page fragment. |
| `agent.html` | Bring Your Own Agent page fragment. |
| `challenge.css` | All page styles, scoped under `.challenge-app` with `ch-` class names. Loaded only on the three challenge routes. |
| `challenge.js` | Single controller for all three pages (`data-page="timed" \| "daily" \| "agent"`). Vanilla JS, no `innerHTML`, no `eval`/`new Function`, DOM built with `textContent`/`createElement`. |
| `README.md` | This document. |

The pytest guard lives outside this directory at
`tests/unit/test_challenge_bank.py` and runs the same schema + validator checks.

## Verification

From the repository root:

```bash
.venv\Scripts\python.exe scripts\challenge\verify_questions.py
.venv\Scripts\python.exe -m pytest -q tests/unit/test_challenge_bank.py
node --check scripts\challenge\challenge.js
```

The verifier loads `questions.json` and:

1. Enforces the schema: required fields, `id` format `qNN`, unique IDs, exactly
   4 options with unique texts and IDs `A`–`D`, a valid `answer`, non-empty
   prompt/explanation, evidence block (`spec_path` exists on disk, https
   reference URL, `verified_version` matching `tool_version`), and
   `verification_status == "verified"`.
2. Enforces type rules:
   - `spot_broken`: all 4 full commands are probed; exactly one option is
     `INVALID` (the answer) and the other 3 are `VALID`.
   - `hallucinated_flag`: all 4 flags are probed through a command; the answer
     flag's probe is `INVALID` and the other 3 are `VALID`.
   - `fix_invalid`: `base_command` is recorded as an `INVALID` `control`
     probe; exactly one option probe is `VALID` (the answer); the other option
     probes are `INVALID` or `UNVERIFIED` (verified and recorded).
3. Requires every type to be present and at least 5 tools to be covered.
4. Runs `cmdproof.validate_command(command).status.value` for every entry in
   `verification.commands` and asserts it equals `expected_status`.
5. Prints a compact per-question OK/MISMATCH line and summary counts.

Current bank summary: 24 questions — `spot_broken=8`,
`hallucinated_flag=8`, `fix_invalid=8`; tools: `docker=3, gh=3, git=3,
kubectl=3, npm=2, pnpm=2, pytest=3, python=2, uv=3`; 104 verification commands
checked, all expected statuses matched. The latest run output is saved at
`.handoff/growth/mission-07/evidence/challenge/verify_output.txt`.

## Question bank schema

`questions.json` is a JSON object:

```json
{
  "schema_version": "cmdproof-challenge-bank-v1",
  "title": "…",
  "description": "…",
  "tool": "CmdProof",
  "question_count": 24,
  "questions": [ { …question… } ]
}
```

Each question object:

| Field | Type | Notes |
|---|---|---|
| `id` | string | Stable ID `q01`–`q24`; used by the fixed agent set. |
| `type` | string | `spot_broken`, `hallucinated_flag`, or `fix_invalid`. |
| `tool` | string | Executable name: `pytest`, `git`, `docker`, `kubectl`, `gh`, `npm`, `uv`, `python`, `pnpm`. |
| `tool_version` | string | Version tested by the matching spec. |
| `prompt` | string | Plain-text question shown on screen; answerable without a terminal. |
| `base_command` | string (optional) | Only for `fix_invalid`; the invalid command shown in the question. |
| `options` | array | Exactly 4 objects `{ "id": "A".."D", "text": "…" }`; unique texts. |
| `answer` | string | Option ID of the correct choice. |
| `explanation` | string | Original technical explanation shown after answering/reviewing. |
| `evidence` | object | `{ "spec_path": "specs/<tool>/spec.json", "reference": "https://…", "verified_version": "…", "note": "…" }`. `reference` comes from the spec's source references. |
| `verification` | object | `{ "commands": [ { "command": "…", "expected_status": "VALID"\|"INVALID"\|"UNVERIFIED", "role": "correct"\|"distractor"\|"control" } ] }`. For `hallucinated_flag`, commands are probe invocations containing the flag. For `fix_invalid`, the base command is a `control` probe. |
| `verification_status` | string | Must be `"verified"`. |
| `difficulty` | string | `easy`, `medium`, or `hard` (display badge only; not used for scoring). |
| `tags` | array (optional) | Free-form labels for maintenance. |

### Adding or changing a question

1. Verify the candidate commands against the real spec/validator first:
   `cmdproof.validate_command("…").status.value`. Do not guess flags. Note that
   some tools have open policies: unknown options for npm/pnpm may be
   `UNVERIFIED` rather than `INVALID`, and `git diff --cached` is not in the
   git 2.49 spec even though `--staged` is. Prefer commands whose ground truth
   is unambiguous under both the real CLI and CmdProof's spec.
2. Add/edit the question in `questions.json` with all four option probes (or
   probes for hallucinated flags) and the required `expected_status` values.
   Keep option texts unique and keep the correct answer unique per type rules.
3. Run `verify_questions.py` and `pytest tests/unit/test_challenge_bank.py`.
4. Keep the `evidence.reference` on the official documentation URL used by the
   spec (`source.references` in `specs/<tool>/spec.json`).

No answer key, explanation, evidence or verification block is ever included in
the agent prompt or in share links/messages.

## Page behaviour

### Timed run (`/challenge/`, `data-page="timed"`)

- Fetches `{{ROOT}}/assets/challenge/questions.json` immediately (small local
  JSON, no heavy runtime). Renders Q1 and the "Start the 60-second run" button
  in one pass; options are usable before pressing Start. Choosing an option
  before Start starts the clock too.
- The set is 10 questions chosen deterministically from the current UTC date
  (4 `spot_broken`, 3 `hallucinated_flag`, 3 `fix_invalid`, shuffled with a
  date seed). The page never claims global standardisation; it says the set
  rotates from the UTC date.
- Selecting an answer locks the radios, marks the choice, and auto-advances
  after 160 ms. Correctness is not revealed until results. On timeout,
  unanswered questions count as missed and results open.
- Countdown: visible `role="timer"` displays `60s`…`0s` (tabular numerals,
  `is-low` at ≤10 s). A separate visually hidden `role="status"
  aria-live="polite"` region announces "Timer started", "30 seconds
  remaining", "10 seconds remaining" and "Time is up" so screen readers are
  not flooded every second.
- Results: score, time used (or 60.0s time limit), per-type breakdown,
  accurate computed summary sentence, full review (question, your answer,
  correct answer, explanation, spec path, reference and spec-on-GitHub links),
  local canvas score card (1200×630 PNG download), "Copy result", "Challenge a
  friend", install/next-step CTAs (`/playground/`, `/report-card/`,
  `/quickstart/`, PyPI) and "Practice untimed — no timer".
- Practice untimed mode: toggled by the `#ch-mode-toggle` button or by loading
  `/challenge/?mode=untimed`. No countdown; selecting an answer immediately
  reveals correct/incorrect, explanation and evidence; a Next button advances;
  results include the full review and share card. Toggling updates the URL via
  `history.replaceState` (mode only — never answers).

### Daily challenge (`/challenge/daily/`, `data-page="daily"`)

- Shows `Daily challenge — YYYY-MM-DD (UTC)` in the `<h1>` and a secondary line;
  the date is the current UTC date at load.
- Selects 5 questions deterministically from the 24-question bank using an
  FNV-1a hash of the UTC date string (`daily|YYYY-MM-DD|type`, then seeded
  shuffle): 2 `spot_broken`, 2 `hallucinated_flag`, 1 `fix_invalid`. Same UTC
  date → same set for everyone; the set rotates when the UTC date changes.
- Reuses the untimed learning UI (instant feedback, Next, full review at end).
- No backend, account, leaderboard or global score. Results include the share
  card, copy/friend text and a `Play the full 10-question challenge` link to
  `{{ROOT}}/challenge/`.

### Bring Your Own Agent (`/challenge/agent/`, `data-page="agent"`)

- Fixed 10-question comparison set (`cmdproof-agent-10-v1`):
  `q01, q05, q09, q11, q13, q17, q18, q07, q22, q24` (all 9 tools; 4 spot,
  3 flag, 3 fix). Both the human round and the generated prompt use this exact
  list so scores match.
- Step 1: the test-taker must declare **Closed-book (no tools)** or
  **Tool-assisted** before the human round starts; Start stays disabled until a
  declaration is chosen. The human round is untimed, shows no correctness, and
  locks each answer with a Next button.
- Step 2: after the human round, copy the Markdown prompt or download `.json` /
  `.md`. The prompt contains protocol/schema version
  (`cmdproof-challenge-agent-v1`), `challenge_id`, instructions, response
  format and the 10 questions with IDs, tools/versions, prompts, base commands
  and options — no answer key, explanations, evidence or verification data.
  Nothing is sent anywhere; no API keys are used.
- Step 3: import the agent answer by pasting JSON and/or choosing a `.json`
  file. Parsing is defensive:
  - malformed JSON / non-object / missing or non-array `answers` → clear error,
    no crash; existing input is kept;
  - `schema_version` or `challenge_id` missing/different → warning shown and
    scoring continues with the mismatch noted;
  - `mode` missing/unrecognised → warning, treated as "unspecified" and shown
    separately;
  - unknown question IDs → listed and ignored for scoring;
  - missing responses → listed and counted as unanswered;
  - duplicate IDs → warning, **first occurrence kept** (stated in the UI);
  - invalid choices → listed and counted as unanswered;
  - confidence outside 0.0–1.0 → clamped to [0,1] with a message; non-numeric
    confidence is ignored with a warning;
  - `explanation` is optional; non-string explanations are ignored with a
    warning. Agent explanations are rendered with `textContent` only.
- Comparison: computes from actual answers only:
  `You caught X mistakes. Your agent caught Y. You disagreed on Z commands.`
  where X/Y are correct-answer counts and Z is the number of questions whose
  normalised choices differ (unanswered/invalid counts as no choice). Shows a
  per-question table, disagreements side-by-side (question, your answer, agent
  answer, correct answer, explanation, evidence, optional agent explanation),
  and confidence calibration only when confidence values were actually
  provided (average confidence on correct vs incorrect answers, counts per
  confidence bucket, clamped values noted).
- Agent results are labelled **SELF-REPORTED**. If both sides declared
  closed-book, the result appears as a closed-book comparison; if either side
  is tool-assisted or unspecified, it is shown in a separate panel headed
  "Tool-assisted — shown separately, not directly comparable" (or "Mode
  unspecified — …"). An explicit disclaimer states this is not a secure or
  scientifically independent evaluation.
- Optional local result card (canvas PNG), "Copy result" and "Challenge a
  friend" text. Nothing is uploaded or persisted.

## Privacy and design decisions

- **No storage, no cookies, no tracking.** No `localStorage`, `sessionStorage`,
  cookies or analytics. Answers live only in JS memory for the page lifetime
  and are lost on reload. Reloading is a fresh attempt.
- **One same-origin request.** The only network request is `fetch` of the
  question bank at `{{ROOT}}/assets/challenge/questions.json` (credentials
  omitted). External reference links, PyPI and GitHub links are ordinary
  anchors that leave the page only when clicked. No Pyodide/CDN is referenced
  on challenge routes.
- **No answers in URLs or share text.** `?mode=untimed` is the only query
  parameter and contains no user data. Share URLs are `origin + pathname` only.
  "Copy result" / "Challenge a friend" / canvas cards contain only computed
  scores, mode/date/set metadata and the page link — never selected options,
  commands or agent explanations.
- **No fabricated data.** Every displayed number comes from the actual answers:
  no global averages, ranks, percentiles or user counts are invented. The
  daily set is deterministic from the UTC date; it is not described as a global
  exam or leaderboard.
- **Local canvas only.** Score cards are drawn on a `<canvas>` with system
  fonts and downloaded with `canvas.toBlob`/object URL; no external images or
  fonts. Copy uses `navigator.clipboard` with an `execCommand("copy")`
  fallback and a visible status message.
- **Accessibility.** Native radios inside labels with `role="radiogroup"` and
  `aria-labelledby`, visible focus outlines (`:focus-visible` and
  `:focus-within`), 44 px minimum controls/links, headings focused on question
  and result transitions, `aria-live="polite"` feedback/status regions,
  `role="alert"` import errors, `prefers-reduced-motion` disabling animations
  and transitions, responsive layout down to 375 px. Palette stays on the
  dark site tokens (`#0d1117`/`#161b22`/`#30363d`/`#e6edf3`/`#58a6ff` with
  green/amber/red states) and meets AA contrast.
- **No unsafe DOM APIs in `challenge.js`.** No `innerHTML`, `outerHTML`,
  `insertAdjacentHTML`, `document.write`, `eval`, or `new Function`; elements
  and text nodes are created with `createElement`/`textContent`.

## Integration contract for `scripts/build_site.py`

The orchestrator integrates the challenge; do not add challenge routes to any
other worker's files. Required steps:

1. **Page slugs and sources.** Add three raw-HTML fragment pages (like
   `playground`) instead of Markdown conversion:

   | slug | source | suggested title | suggested description |
   |---|---|---|---|
   | `challenge` | `scripts/challenge/index.html` | `Can you beat CmdProof?` | `How well do you really know the terminal? 10 commands. 60 seconds. No terminal.` |
   | `challenge/daily` | `scripts/challenge/daily.html` | `Daily challenge` | `Five verified terminal questions, deterministic from the UTC date.` |
   | `challenge/agent` | `scripts/challenge/agent.html` | `Bring your own agent` | `Compare your terminal knowledge with any AI on the same 10 questions, locally.` |

2. **Placeholder replacement.** For each fragment, replace exactly:
   - `{{ROOT}}` → `asset_prefix(slug).rstrip("/") or "."` → `..` for
     `challenge`, `../..` for `challenge/daily` and `challenge/agent`.
   - `{{VERSION}}` → `read_package_version()` (used in visible
     `pip install cmdproof==…` CTA text).
   Assert no `{{` remains after replacement. Do not run Markdown conversion on
   these fragments; insert them directly as the page body. The fragments
   contain no `<html>`, `<head>`, `<body>`, `<script>` or `<link>` tags.

3. **Static assets.** Copy/serve:
   - `scripts/challenge/challenge.css` → `site/assets/challenge/challenge.css`
   - `scripts/challenge/challenge.js` → `site/assets/challenge/challenge.js`
   - `scripts/challenge/questions.json` → `site/assets/challenge/questions.json`
   - register `assets/challenge/{challenge.css,challenge.js,questions.json}`
     in `assets_ok` so the build's asset/health checks include them.

4. **Head injection.** For each of the three challenge slugs set
   `extra_head` to (with `{root}` = page's root prefix, e.g. `..` or `../..`):

   ```html
   <link rel="stylesheet" href="{root}/assets/challenge/challenge.css">
   <script defer src="{root}/assets/challenge/challenge.js"></script>
   ```

   Load `challenge.js` with `defer` (after the fragment is parsed); it
   self-initialises from `[data-challenge-root]`. No inline script or style is
   needed. `challenge.js` must not be combined with Pyodide loading.

5. **Page containers.** Each fragment's `<section>` already carries:
   - `data-challenge-root`
   - `data-page="timed" | "daily" | "agent"`
   - `data-root="{{ROOT}}"`
   - `data-questions-url="{{ROOT}}/assets/challenge/questions.json"`
   - `id="ch-workspace"` for dynamic rendering.

   The JS reads `data-root`, `data-page` and `data-questions-url`, so the pages
   work at any directory depth, including the GitHub Pages `/cmdproof/` prefix
   (`https://majidasgharitabrizi.github.io/cmdproof/challenge/`).

6. **Links.** Static links use `{{ROOT}}/…` only (no absolute `/` paths, no
   query-string anchors). They target the existing slugs `quickstart`,
   `playground`, `report-card`, `supported-commands`, `limitations`,
   `adding-a-spec`, `contributing` and the new `challenge`,
   `challenge/daily`, `challenge/agent` routes. If navigation/sitemap entries
   are added, the three slugs above are the ones to use. The build's broken
   internal link check resolves `{{ROOT}}/challenge/daily/` etc. correctly once
   all three pages exist; all challenge fragments and CSS/JS contain no
   `{{…}}` placeholders other than `{{ROOT}}` and `{{VERSION}}` in the HTML
   fragments (JS/CSS have none).

7. **No other build changes needed.** The pages are pure static HTML/CSS/JS +
   one small JSON file; no workflow, dependency, wheel or CDN change is
   required.

## Limitations and notes

- The bank is pinned to the CmdProof specs current at build time (pytest 9.0.2,
  git 2.49.0, Docker 29.10.2, kubectl 1.38.0, gh 2.96.0, npm 11.21.3, uv
  0.14.0, Python 3.14.3, pnpm 12.19.0). Regenerate/verify with
  `verify_questions.py` whenever specs change.
- Some options are `UNVERIFIED` rather than `INVALID` because npm/pnpm have
  open option policies; questions avoid relying on ambiguous open-policy cases
  except q24 where the `UNVERIFIED` distractors are explicitly explained.
- The timed set and daily set are deterministic from the UTC date at page load;
  crossing UTC midnight while a page is open does not reshuffle the current
  run (a reload does).
- Daily/timed/agent results are not persisted between reloads; share cards and
  copied text are the only artifacts and are generated locally.
- The agent flow is explicitly self-reported and cannot verify that an AI
  followed the prompt, used no tools, or answered without seeing a bank. The
  prompt intentionally omits answers/explanations/evidence; answers are matched
  only by question ID.
- The canvas score card uses system fonts (no embedded webfonts), so glyph
  metrics can vary slightly across operating systems.
- The ad-hoc browser check used during development served the same fragments
  under `/cmdproof/` and exercised timed (including timeout via Playwright
  clock), untimed, daily (determinism + mobile), agent (declaration, prompt
  download, malformed and crafted imports, calibration, disagreements, share
  card/copy), privacy and console cleanliness; the orchestrator will run the
  final Playwright E2E against the built site.
