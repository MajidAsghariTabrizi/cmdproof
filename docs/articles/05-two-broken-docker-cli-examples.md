# Two broken Docker CLI examples — and which one CmdProof actually caught

On 2026-12-31 we ran CmdProof 0.2.0 over the documentation in
[`docker/cli`](https://github.com/docker/cli) at commit
[`0fd4807`](https://github.com/docker/cli/commit/0fd480722286da80ac4d4210f56102c5b9100efe)
and found two genuine examples that cannot work as written. Both were submitted
upstream as small docs-only pull requests:

- [docker/cli#7670](https://github.com/docker/cli/pull/7670) — `docker plugins set` should be `docker plugin set`
- [docker/cli#7671](https://github.com/docker/cli/pull/7671) — a missing `rm` subcommand in a platform-removal example

**Transparency first:** CmdProof flagged the first mistake directly as `INVALID`.
The second was surfaced as `UNVERIFIED`, not proved invalid — it was found by a
human reading the unverified commands and confirmed against Docker's CLI
source. This article explains the difference, because it matters for anyone
evaluating static command validation.

Status of both PRs at the time of writing: **open, mergeable, DCO check
passing, no maintainer review yet.** Neither is merged. CmdProof is an
independent open-source project and is not affiliated with or endorsed by
Docker.

## Setup

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof@v0.2.0"
cmdproof version
# cmdproof 0.2.0 (adapter schema 1)
```

The Docker specification is built in (`docker 29.10.2`, supported range
`>=24.0,<30`). Every run below validated a string; no command was executed.
Source files were retrieved with `curl` from `raw.githubusercontent.com` at the
pinned commit and hashed locally.

## Finding 1 — `docker plugins set` (flagged `INVALID` by CmdProof)

File:
[`docs/reference/commandline/plugin_set.md`](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/docs/reference/commandline/plugin_set.md#L97)
(sha256 `b8bd9c47…90db95`), lines 97, 105, 117, 126 and 137.

The documented example reads:

```console
$ docker plugins set myplugin mymount.source=/bar
```

Docker's command is `docker plugin set` (singular). In Cobra's command tree the
command is defined with `Use: "plugin"` and no alias for `plugins`
([`cli/command/plugin/cmd.go`](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/cli/command/plugin/cmd.go#L17)).

`cmdproof check` output (abridged):

```console
$ cmdproof check "docker plugins set myplugin mymount.source=/bar"
CmdProof 0.2.0

INVALID COMMAND

Command: docker plugins set myplugin mymount.source=/bar
Executable: docker
Specification: docker 29.10.2 (range >=24.0,<30, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'docker'.

Finding 1/1:
  UNKNOWN_SUBCOMMAND
  unknown subcommand 'plugins' for 'docker'
  Unknown subcommand:
    plugins
  Suggested correction:
    plugin (confidence: high)
  Confidence:
    HIGH (definitive)

Original command was NOT executed.
```

The suggested correction validates:

```console
$ cmdproof check "docker plugin set myplugin mymount.source=/bar"
VALID COMMAND
Subcommand: plugin set
Summary: VALID: matches the verified docker plugin set 29.10.2 specification.
```

`cmdproof scan` on the raw markdown extracted 85 command occurrences; three
were `INVALID` — the three fenced-console `$ docker plugins set …` lines
(`plugin_set.md:97`, `:117`, `:137`). The other two occurrences are inside a
`> [!NOTE]` blockquote (lines 105 and 126); the scanner does not extract
blockquote lines as commands, so they were found by text search and fixed in the
same patch.

Patch: 5 replacements of `docker plugins set` → `docker plugin set`. PR:
<https://github.com/docker/cli/pull/7670>.

## Finding 2 — missing `rm` in a platform-removal example (surfaced as `UNVERIFIED`, confirmed manually)

File:
[`docs/reference/commandline/image_rm.md`](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/docs/reference/commandline/image_rm.md#L157)
(sha256 `995b7a96…8905a`), line 157:

```console
$ docker image --platform=linux/amd64,linux/ppc64le --force alpine
```

`docker image` is a management command; it takes subcommands, and `--platform`
and `--force` belong to `docker image rm` (`cli/command/image/remove.go`, whose
annotations list the aliases `docker image rm`, `docker image remove`,
`docker rmi`). The surrounding examples in the same file use `docker image rm`.
Without `rm`, Docker prints the `image` help and does not delete anything.

CmdProof's output for the original line:

```console
$ cmdproof check "docker image --platform=linux/amd64,linux/ppc64le --force alpine"
CmdProof 0.2.0

UNVERIFIED COMMAND

Command: docker image --platform=linux/amd64,linux/ppc64le --force alpine
Executable: docker
Subcommand: image
Specification: docker 29.10.2 (range >=24.0,<30, source: builtin, confidence: high)
Summary: UNVERIFIED: docker is supported, but part of this command is outside the verified specification.
...
exit=2
```

and for the corrected line:

```console
$ cmdproof check "docker image rm --platform=linux/amd64,linux/ppc64le --force alpine"
VALID COMMAND
Subcommand: image rm
Summary: VALID: matches the verified docker image rm 29.10.2 specification.
```

Why `UNVERIFIED` and not `INVALID`: the generated Docker spec gives management
commands that have subcommands, no options of their own, and an open
unknown-option policy (`unknown_option_policy: open`). That conservative choice
prevents false `INVALID` verdicts when global flags appear in unusual positions,
but it also means a flag placed directly on a subcommand-only group is reported
as "cannot verify" instead of "this group takes no such flag". Here the flags
plus the trailing positional produced three `UNVERIFIED_COMMAND` findings.

**So CmdProof did not prove this defect.** The scanner surfaced the line among
50 `UNVERIFIED` results for `image_rm.md`; a reviewer reading the unverified
`docker …` commands noticed the missing subcommand and confirmed it against
Docker's source. We record this as a product gap, not a detection success, and a
regression test now pins the current `UNVERIFIED` classification so a future
spec change is a deliberate decision. We did not weaken the open-option policy
to chase this single case.

Patch: insert `rm` after `image` on line 157. PR:
<https://github.com/docker/cli/pull/7671>.

## What this small audit does and does not show

- It shows that real CLI documentation contains command-contract mistakes that
  are invisible to shell linters: `docker plugins set` is valid shell syntax and
  only fails when Docker parses it.
- It shows the limits of static validation on generated specifications. The
  first defect was a high-confidence `INVALID` with a suggestion; the second
  needed a human and authoritative source verification.
- It does not estimate an error rate. Two findings in two files are a
  case study, not a sample. CmdProof's public research distinguishes its
  curated benchmark (247 cases), its synthetic mutation study (205 mutations,
  188 detected) and real-world scanning.
- It does not imply Docker adopted or endorsed CmdProof. The fixes are plain
  documentation corrections, submitted without promotional text. The published
  Docker docs site renders from a separate `docker/docs` data repository that
  still mirrors both lines; if maintainers want it, a companion docs-data fix
  can follow.

## Reproduce it

```bash
SHA=0fd480722286da80ac4d4210f56102c5b9100efe
curl -sfL "https://raw.githubusercontent.com/docker/cli/$SHA/docs/reference/commandline/plugin_set.md" -o plugin_set.md
curl -sfL "https://raw.githubusercontent.com/docker/cli/$SHA/docs/reference/commandline/image_rm.md" -o image_rm.md
sha256sum plugin_set.md image_rm.md

cmdproof check "docker plugins set myplugin mymount.source=/bar"; echo "exit=$?"
cmdproof check "docker plugin set myplugin mymount.source=/bar"; echo "exit=$?"
cmdproof check "docker image --platform=linux/amd64,linux/ppc64le --force alpine"; echo "exit=$?"
cmdproof check "docker image rm --platform=linux/amd64,linux/ppc64le --force alpine"; echo "exit=$?"
cmdproof scan --policy warn --format json plugin_set.md image_rm.md
```

Raw evidence (command outputs, scan JSON, file hashes, PR state JSON) is in the
repository's private growth workspace, not in this public repo; the pinned
commit and hashes above make the check independently reproducible. Docker's
docs are licensed under Apache-2.0; only the two lines needed to explain each
finding are quoted here.

*Disclosure: this article is by the CmdProof maintainer. CmdProof validated
these commands statically; no Docker binary was available in the audit
environment, so correctness was confirmed against `docker/cli` source at the
pinned commit.*
