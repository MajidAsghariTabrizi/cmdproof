# Posting rules notes — verified 2026-12-31 (UTC)

Scope: self-promotion / announcement rules for the platforms targeted by the
CmdProof v0.2.0 launch packages. I read public rule pages directly with HTTP
fetches on **2026-12-31**; nothing was posted, sent, upvoted or submitted.
Where a page could not be retrieved, the entry says **UNKNOWN** rather than
guessing.

| Platform | Rule page(s) read | Status | Bottom line for CmdProof |
|---|---|---|---|
| Hacker News | showhn.html; newsguidelines.html; item?id=22336638 (dang's Show HN tips, edited 2026-03-28) | **VERIFIED** (HTTP 200) | Show HN only for personal, non-trivial work people can try; title starts with "Show HN"; **no generated/LLM text — write it yourself by hand**; no upvote/comment solicitation; version bumps are generally not Show HN |
| Reddit — r/programming | reddit.com / old.reddit.com rule URLs | **UNKNOWN** (repeated `ECONNRESET`) | Do not post until a human reads the current rules in a browser; search index also points to an LLM-topic ban |
| Reddit — r/ChatGPTCoding | reddit.com/r/ChatGPTCoding/wiki/promotion/ | **UNKNOWN** (repeated `ECONNRESET`) | Search snippets indicate weekly self-promotion/feedback threads and "only promote once per project"; verify in browser and use the current thread |
| Reddit — r/ClaudeAI, r/mcp, others | not reachable | **UNKNOWN** | Not researched; each subreddit has its own rules |
| DEV Community | dev.to/terms; dev.to/code-of-conduct | **VERIFIED** (HTTP 200) | On-topic, high-quality, substantial content; not designed primarily for promotion/backlinks; disclose affiliate links if any |
| Hashnode | hashnode.com/code-of-conduct; hashnode.com/terms | **VERIFIED** (HTTP 200) | No spam/manipulation or using the platform primarily for self-promotion without contributing; AI-assisted content is the author's responsibility and must be reviewed before publishing |
| LinkedIn | linkedin.com/legal/professional-community-policies | **VERIFIED** (HTTP 200) | True identity, authentic content, no untargeted promotional messages, no artificial engagement; disclose ownership in the post |
| GitHub Discussions (CmdProof repo) | docs.github.com Acceptable Use Policies §4, §10; repo Discussions categories | **VERIFIED** (HTTP 200 + API) | Owner announcement in the project's own Discussions is fine; no bulk promotion in other repos' issues; no incentivized starring |
| Official MCP Registry | registry README + docs/modelcontextprotocol-io/quickstart.mdx; GraphQL check of Discussions categories | **VERIFIED** | Registry hosts metadata only; the PyPI package must exist first (and README needs the `mcp-name` token); registry repo Discussions has a "Show and tell" category |
| Console newsletter | console.dev/; console.dev/about | **VERIFIED** (HTTP 200) | Weekly devtools newsletter by David Mytton; contact `hello@console.dev`; looks for tools for developers with easy self-service, clear docs, strengths/limitations |
| Changelog News | changelog.com/news/submit | **VERIFIED** (HTTP 200) | Sign-in required to submit; NOT interested in how-tos/tutorials or commercial products/services; submitting own work is encouraged; pitch the research angle |
| PyCoder's Weekly | pycoders.com/submissions | **VERIFIED** (HTTP 200) | "Submit a Link"; explicitly welcomes projects you are working on; no guarantee of inclusion |
| Python Weekly | pythonweekly.com | **UNKNOWN** (HTTP 403 Cloudflare) | Not verified; do not use without checking |
| DevOps'ish | devopsish.com | **PARTIAL** (site 200; no submission channel found) | Not verified as a pitch channel; do not guess an address |

## Details and direct quotes

### Hacker News

- <https://news.ycombinator.com/showhn.html> — Show HN is for "something you've
  made that other people can play with"; the project should be non-trivial and
  personal; "Please make it easy for users to try your thing out, ideally
  without barriers such as signups or emails"; title must begin "Show HN"; "New
  features and upgrades ('Foo 1.3.1 is out') generally aren't substantive enough
  to be Show HNs"; "Please don't ask friends to upvote or comment."
- <https://news.ycombinator.com/newsguidelines.html> — "Please don't use HN
  primarily for promotion. It's ok to post your own stuff part of the time, but
  the primary use of the site should be for curiosity."; "Please don't put
  generated text in HN posts. Write your text yourself"; no
  uppercase/exclamation/gratuitous numbers in titles; "don't automate posting."
- <https://news.ycombinator.com/item?id=22336638> (dang, Show HN tips; edited
  2026-03-28) — "Write your text by hand. Don't use an LLM to generate any of
  it (not even a tiny bit, including to edit or spruce it up)."; include
  backstory and what is different; state clearly what the project is; "Drop any
  language that sounds like marketing or sales. Use factual, direct language.";
  a new release is Show HN only if significantly different, with a link to the
  prior thread; a maximum of once or twice a year for re-posts.
- **Implication for `show-hn.md`:** HN's no-LLM-text rule means the drafted text
  **must not be posted verbatim**. Rewrite it by hand; treat the file as an
  outline of verified facts. HN also fits the project, not the "0.2.0 release"
  framing, so the post leads with the project.

### Reddit — UNKNOWN (network blocked)

- Every tried Reddit URL (`www.reddit.com/.../about/rules.json`,
  `old.reddit.com/...`, subreddit wiki pages) failed with `ECONNRESET` from
  this environment on 2026-12-31, and one retry round after backoff failed the
  same way. Status: **UNKNOWN**.
- Search-engine results (not authoritative; verify in a browser) surfaced:
  - <https://www.reddit.com/r/ChatGPTCoding/wiki/promotion/> (dated 2026-12-07)
    with a "Where each kind of post goes" table and weekly self-promotion /
    project feedback threads; snippets mention "Only promote once per project".
  - <https://www.reddit.com/r/programming/> reflected an LLM-programming
    discussion ban via an HN thread about it
    (<https://news.ycombinator.com/item?id=47610336>, ~9 months before
    2026-12-31). That is second-hand; verify the actual r/programming rules.
  - A general Reddit guideline ("10:1" non-promotional to promotional posts)
    appeared in an r/ModSupport thread snippet; treat as unverified for any
    specific subreddit.
- **Implication:** `reddit-programming.md` and `reddit-ai-coding.md` are
  drafts only. Before posting, a human must open the subreddit rules, check
  whether tool/LLM posts are allowed at all, and prefer the designated weekly
  thread where one exists. Never post the same text to multiple subreddits.

### DEV Community

- <https://dev.to/terms> — "Users must make a good-faith effort to share content
  that is on-topic, of high-quality, and is not designed primarily for the
  purposes of promotion or creating backlinks. Posts must contain substantial
  content — they may not merely reference an external link that contains the
  full post." Affiliate links must be disclosed.
- <https://dev.to/code-of-conduct> — general community conduct expectations.
- **Implication:** publish the full article body on DEV (not a link stub) with
  the ownership disclosure; set `canonical_url` on any cross-post.

### Hashnode

- <https://hashnode.com/code-of-conduct> — "Spam and manipulation. Automated or
  bulk posting, engagement farming, misleading links, SEO abuse, or using the
  platform primarily for self-promotion without contributing to the community."
  Also: "Own what you publish — You are responsible for your content, including
  AI-assisted writing."
- <https://hashnode.com/terms> — "AI content is your responsibility. Review and
  approve any AI-generated suggestions before publishing."
- **Implication:** the maintainer must review/edit the article before publishing
  and set the canonical URL if cross-posting.

### LinkedIn

- <https://www.linkedin.com/legal/professional-community-policies> — "Be
  trustworthy: Use your true identity and share information that is real and
  authentic." "Do not spam members or the platform. We don't allow untargeted,
  irrelevant, obviously unwanted, unauthorized, inappropriate commercial or
  promotional, or gratuitously repetitive messages." "Please make the effort to
  create original, professional, relevant, and interesting content in order to
  gain engagement. Don't do things to artificially increase engagement."
- **Implication:** post from the maintainer's real profile, disclose
  authorship, keep it to one post, no engagement-bait.

### GitHub Discussions + GitHub Acceptable Use Policies

- <https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies>
  - §4 Spam and Inauthentic Activity: no "bulk distribution of promotions and
    advertising prohibited by GitHub terms and policies", no "rank abuse, such
    as automated starring or following".
  - §10 Advertising on GitHub: "the primary focus of the Content posted in or
    through your Account to the Service should not be advertising or
    promotional marketing"; "You may not advertise in other Users' Accounts,
    such as by posting monetized or excessive bulk content in issues."
- CmdProof repo: Discussions enabled (verified via GraphQL); the announcement
  belongs in the project's own **Announcements** category. `github-discussion.md`
  is written for that.
- MCP Registry repo (`modelcontextprotocol/registry`): Discussions enabled;
  categories: Announcements, General, Ideas, Polls, Q&A, **Show and tell**
  (verified via GraphQL 2026-12-31). Use Show and tell for one post; do not
  cross-post the same text to multiple repos/discords the same day.

### Official MCP Registry

- <https://github.com/modelcontextprotocol/registry> and
  `docs/modelcontextprotocol-io/quickstart.mdx` (fetched 2026-12-31): registry
  is in preview, hosts metadata only, and the package must be published before
  listing (PyPI packages are verified via a `mcp-name` token in the README;
  GitHub login verifies the `io.github.<username>/*` namespace). Registry API
  docs live at <https://registry.modelcontextprotocol.io/docs>.
- **Implication for `mcp-community.md`:** state clearly that PyPI publishing is
  pending and CmdProof is **not yet listed** in the registry. `server.json` is
  prepared in the repo for `io.github.MajidAsghariTabrizi/cmdproof`.

### Newsletters

- **Console** — <https://console.dev/> ("a free weekly devtools newsletter"),
  <https://console.dev/about> (how tools are chosen), contact
  `hello@console.dev` listed on the site. Verified HTTP 200 on 2026-12-31.
- **Changelog News** — <https://changelog.com/news/submit>: sign-in required;
  "Submitting other people's work is encouraged. Submitting your own work is
  also encouraged."; not interested in "How-to's and tutorials" or "Commercial
  products/services"; golden rule: "if your fellow devs will find it
  interesting, submit it." Newsletter page: <https://changelog.com/news>.
- **PyCoder's Weekly** — <https://pycoders.com/submissions>: "We want to hear
  from you about projects you are working on"; "Submit Your Link"; no guarantee
  of inclusion. Verified HTTP 200.
- **Python Weekly** — HTTP 403 (Cloudflare) on 2026-12-31 → **UNKNOWN**, not
  used in `newsletter-pitches.md`.
- **DevOps'ish** — <https://devopsish.com/> reachable, but no submission
  address/form found on the pages fetched → pitch channel **UNKNOWN**, not used.

## Cross-platform rules applied to every draft

1. **Disclose ownership** ("I maintain CmdProof", MIT) in posts, articles and
   pitches.
2. **No engagement asks:** no upvote, star, like, repost or "comment below"
   requests; no incentivized engagement; no fake testimonials or endorsements.
3. **One community, one post:** tailor each text to the venue; never copy-paste
   the same promo across subreddits, Discords or forums on the same day.
4. **No LLM text on HN** and human review before publishing on Hashnode / DEV
   (their own terms).
5. **Do not post before `v0.2.0` is tagged** and the GitHub install paths work.
   PyPI is still pending, so say so and use GitHub install commands.
6. **Numbers carry their scope:** 247/247 is the curated corpus only; the 205
   synthetic mutations gave 188 detected and 4 false `VALID` in documented
   pass-through regions. Never claim universal accuracy or a real-world agent
   error rate.
7. **No "first/only", no "ShellCheck replacement", no "sandbox".**
8. Answer technical criticism with reproducible evidence; turn valid bug
   reports into issues/tests.

## Not verified / not covered

- Reddit rules for every subreddit (network reset) — **UNKNOWN**.
- Hacker News moderation edge cases; whether a specific post is flagged is up
  to HN moderators.
- X/Twitter, Mastodon, Bluesky, Product Hunt, Discord servers, npm — not
  researched for this pack; no accounts are available in this environment.
- Any page behind a login (e.g. Changelog's actual signed-in submission form).
