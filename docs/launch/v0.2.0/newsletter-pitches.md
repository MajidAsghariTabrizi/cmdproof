# Newsletter pitches — 3 tailored emails

> **Status:** DRAFTS ONLY — nothing was sent (no email/social connectors are
> available). Verified 2026-12-31 against each newsletter's public site; URLs and
> verification notes are listed with each pitch. Anything marked `verify before
> sending` was not confirmed from this environment.
>
> **Preconditions:** `v0.2.0` tag/release published; GitHub install paths work;
> PyPI publishing is still pending (all pitches say so). Do not pitch before the
> release exists.

---

## 1. Console — weekly devtools newsletter (David Mytton)

- **Channel:** `hello@console.dev` (mailto contact listed on https://console.dev/)
- **Why it fits:** Console publishes short reviews of developer tools with
  strengths and limitations; its "How we choose tools" page says it looks for
  tools "built for developers, with easy self-service signup and clear
  documentation that solve an interesting problem" (https://console.dev/about).
- **Verified 2026-12-31:** console.dev and console.dev/about returned HTTP 200;
  the site describes itself as "a free weekly devtools newsletter" and lists
  `hello@console.dev` as contact.

**Subject:** Tool review pitch: CmdProof — static validation of CLI flags and subcommands

**Body:**

Hi David,

I maintain CmdProof, an open-source (MIT) developer tool that checks terminal
commands against version-aware CLI specifications before they run. It catches
things like `pytest --verbsoe` (suggests `--verbose`), `git comit -m "fix"`
(suggests `commit`) and `kubectl get pods --namespce prod` (suggests
`--namespace`), returning VALID, INVALID, UNVERIFIED or UNSUPPORTED with
evidence — and it never executes the command it validates.

I think it could suit Console's review format because the strengths and limits
are both concrete. It ships nine built-in specs (git, docker + compose, kubectl,
gh, npm, pnpm, pytest, uv, python) generated from captured `--help` snapshots, a
CLI, an MCP server, agent hooks, a repo/CI scanner and a GitHub Action that now
posts PR annotations. Limits: simple POSIX commands only; unknown tools stay
UNVERIFIED; it is not a sandbox or a ShellCheck replacement; a 247-case curated
benchmark agrees 247/247 on that corpus, which is not universal accuracy.

Repo with docs and benchmark: https://github.com/MajidAsghariTabrizi/cmdproof
Install (not on PyPI yet):
`uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"`

I maintain CmdProof. If it looks like a fit for a future issue, I'd be glad to
answer questions or provide a short demo. No pressure either way.

Thanks,
Majid Asghari Tabrizi

---

## 2. PyCoder's Weekly — Python email newsletter

- **Channel:** submission form at https://pycoders.com/submissions (linked from
  https://pycoders.com/ as "Submit a Link"). No email address was verified on
  the page; **verify before sending** if you prefer email.
- **Why it fits:** the submissions page says "We want to hear from you about
  projects you are working on" and considers every submitted link
  (https://pycoders.com/submissions).
- **Verified 2026-12-31:** pycoders.com and pycoders.com/submissions returned
  HTTP 200. A site account/login is not shown on the submissions page, but the
  button may require JavaScript/browser — **verify before sending**.

**Subject:** Submission: CmdProof — static CLI-contract validation with pytest, uv and python specs

**Body:**

Hi PyCoder's Weekly,

Submitting CmdProof for consideration — a Python 3.11+ (MIT) project that
statically validates CLI commands against evidence-backed specifications:
flags, subcommands, option values and version ranges. It never executes the
command it checks. It ships built-in specs for pytest 9.0.2, uv 0.14.0 and
python 3.14.3 alongside git, docker, kubectl, gh, npm and pnpm.

The Python angle that may interest readers: the benchmark harness is
reproducible (`python scripts/run_benchmarks.py`: 247 maintainer-curated cases,
247/247 exact agreement on that corpus, false positives/negatives published),
and a separate synthetic study generated 205 adjacent-swap typos, detecting 188
while reporting 4 false VALID in documented pass-through regions and 11
UNVERIFIED. The report is explicit that neither number is a real-world agent
error rate.

It also works as a CLI, a local stdio MCP server, Claude Code/Codex hooks and a
GitHub Action. Install (not on PyPI yet):
`uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"`

Repo: https://github.com/MajidAsghariTabrizi/cmdproof
Research: https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/report.md

I maintain CmdProof. Thanks for considering it.

Majid Asghari Tabrizi

---

## 3. Changelog News — software newsletter + podcast

- **Channel:** https://changelog.com/news/submit (sign-in required; the page
  says submitting other people's work is encouraged and submitting your own
  work is also encouraged).
- **Rules that shape this pitch:** the submission page explicitly says they are
  **not interested in** "How-to's and tutorials" or "Commercial products/services"
  ("Sponsorship is your path"), and the golden rule is "if your fellow devs will
  find it interesting, submit it". So this pitch leads with the **research/news
  angle**, not a tutorial or product launch. The site also says "Every word is
  100% crafted by humans" — write the final submission in your own words.
- **Verified 2026-12-31:** changelog.com/news and changelog.com/news/submit
  returned HTTP 200.

**Subject:** News pitch: what 247 curated cases and 205 synthetic CLI typos reveal about command validation

**Body:**

Hi Changelog News,

A news item you may find interesting: an open, reproducible study of CLI-command
validation, with the uncomfortable parts left in.

The project CmdProof (MIT; I maintain it) asks whether a command's flags,
subcommands and version ranges can be checked statically before execution. The
repo publishes two local studies using no paid APIs: a 247-case maintainer-curated
corpus (247/247 exact agreement on status and finding codes, with false
positives/negatives listed) and a deterministic synthetic mutation study of 205
adjacent-swap typos in options and subcommands. The synthetic study detected 188,
returned UNVERIFIED for 11 under open/opaque policies, and returned VALID for 4
mutations that landed in documented pass-through regions (e.g. arguments after
`npm test --`). The report explicitly says neither study measures real-world agent
error rates and publishes a protocol for that future study.

It is a small, scope-honest dataset story rather than a "new AI tool" pitch. No
tutorial, no commercial offer.

Repo and methodology:
https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/research/report.md
Install paths (not on PyPI yet) and source:
https://github.com/MajidAsghariTabrizi/cmdproof

I maintain CmdProof. Thanks for reading.

Majid Asghari Tabrizi

---

## Notes for the sender

- Send **one** pitch per newsletter, from the maintainer's own address, in your
  own words; do not send follow-ups more than once.
- Do not pitch before `v0.2.0` is tagged and the GitHub install command works
  from a clean machine.
- If a newsletter replies asking not to be contacted, stop.
- **Could not verify quickly (do not use without checking):** Python Weekly
  returned HTTP 403 (Cloudflare) from this environment; DevOps'ish
  (https://devopsish.com/) was reachable but no verified submission address or
  form was found on the pages fetched.
