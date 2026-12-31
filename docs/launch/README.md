# Launch and distribution plan

Goal: reach developers and agent builders who actually run CLI commands from
AI agents, and learn from their false-positive/false-negative reports. The
long-term ambition is 1,000 genuine GitHub stars — an ambition, not a
guarantee, and never bought or gamed.

## Rules (non-negotiable)

- No spam, no mass posting, no automated star exchanges, no bought stars, no
  fake users/contributors, no fabricated testimonials or benchmarks.
- Share only where the content fits the community's rules (read each
  community's self-promotion policy first).
- Every number and claim must be reproducible from the repository
  (`benchmarks/reports/REPORT.md`, tests, `assets/demo.cast`).
- Never claim CmdProof is the first tool of its kind (see `docs/BENCHMARK.md`).
- Respond to feedback; turn real bug reports into fixed issues and tests.

## Assets

| Asset | Path |
|---|---|
| Real terminal demo (asciinema v2) | `assets/demo.cast` — play with `asciinema play assets/demo.cast` |
| Demo transcript | `assets/terminal-demo.txt` |
| Rendered demo (real captured output) | `assets/terminal-demo.svg` |
| Logo / hero / architecture | `assets/logo.svg`, `assets/hero.svg`, `assets/architecture.svg` |
| Technical launch article | `docs/launch/launch-article.md` |
| Benchmark article | `docs/launch/benchmark-article.md` |
| Hacker News draft | `docs/launch/hacker-news.md` |
| Reddit drafts | `docs/launch/reddit-r-programming.md`, `docs/launch/v0.2.0/reddit-ai-coding.md` |
| LinkedIn post | `docs/launch/linkedin.md` |
| Contributor announcement | `docs/launch/contributor-announcement.md` |

## v0.2.0 launch package (2026-12-31)

The v0.2.0 pull-request reporting release has an updated package under
[`docs/launch/v0.2.0/`](v0.2.0/) (Show HN outline, Reddit drafts, LinkedIn,
DEV/Hashnode article, GitHub Discussion, MCP community post, newsletter pitches,
posting-rules notes) and four original technical articles under
[`docs/articles/`](../articles/). **Nothing has been posted automatically.**
Review each platform's current rules before posting; Hacker News prohibits
LLM-generated post text, so `show-hn.md` is a factual outline to rewrite by
hand. Reddit rules pages were unreachable during preparation (marked UNKNOWN in
`POSTING_RULES_NOTES.md`) and must be checked in a browser before posting.

Demo recording is regenerated from real execution:
`python scripts/record_demo.py` (runs the real CLI through
`scripts/record_demo.py`; nothing hand-written).

## Channel plan

1. **Hacker News** — Show HN post with the demo transcript and honest
   limitations; answer technical questions with evidence. One post, no repost
   spam.
2. **Reddit** — r/programming (technical framing, respect self-promo rules),
   r/ClaudeAI, r/LocalLLaMA, r/ChatGPTCoding, r/ExperiencedDevs, r/devops,
   r/dataengineering. Tailor each post to the subreddit's pain (never copy-paste
   the same promo into ten subs on the same day).
3. **Dev.to / Hashnode** — publish the launch article and a deeper benchmark
   methodology article.
4. **Technical newsletters** — pitch the benchmark/evidence angle, not "new AI
   tool".
5. **Agent framework communities** — CrewAI, LangChain, OpenAI Agents SDK,
   Google ADK, MCP directories; share working configs and verified versions.
6. **Open-source contributor networks** — "good first spec" issues, requested
   CLIs, adapter interface.

## Suggested sequence

- **Day 0**: repository public, v0.1.0 release, CI green, tag exists.
- **Day 1**: Hacker News Show HN + LinkedIn post (30s demo).
- **Day 2-3**: two tailored Reddit posts (r/programming + one AI-coding sub).
- **Week 1**: launch article on Dev.to/Hashnode; respond to issues; ship fixes
  with regression tests; add one requested CLI spec if feasible.
- **Week 2+**: benchmark article; framework community posts; newsletter pitches;
  monthly "what changed" updates.

## What success looks like early (leading indicators)

- Issues with real CLI versions and false-positive/negative reproductions
- Inbound spec/adapter PRs or requests
- Install attempts and MCP config shares
- Qualitative feedback that CmdProof caught a mistake before execution

Stars are a lagging indicator; do not optimize for them.
