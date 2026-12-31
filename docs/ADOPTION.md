# Safe adoption: evaluate before you enforce

CmdProof validates CLI commands statically and **never executes or approves**
the command it checks. Validity is not execution authorization: a `VALID`
result means the command matches a verified version-aware specification; your
agent, shell or CI policy still decides whether to run it.

Because no static specification is perfect, adopt CmdProof in stages. The
default GitHub Action policy in v0.3.0 is **`warn` (report-only onboarding)**.

## Stage 1 — Report-only onboarding (recommended first)

Run CmdProof where it can observe real documentation and agent commands
without blocking anyone:

- GitHub Action with `policy: warn` (the default in v0.3.0). Findings appear as
  annotations and in the job summary; the job never fails because of CmdProof.
- CLI checks with `cmdproof check "..."` or `cmdproof scan --policy warn .`.
- Hooks and MCP server in report-only mode: hooks return a warning decision
  instead of blocking, and the MCP server only returns structured findings.

Collect findings for at least one sprint or a representative pull request set.
Triage every `INVALID` finding:

- Is it a real documentation/command defect? Fix the command (CmdProof
  suggests corrections when it is confident).
- Is it a false alert? Report it with the command, CmdProof version and finding
  code: <https://github.com/MajidAsghariTabrizi/cmdproof/issues/new/choose>.
  Extractors and specs are improved with upstream evidence; commands are never
  hardcoded.

## Stage 2 — High-confidence findings and suggested corrections

Once the report-only noise level is understood:

- Turn on annotations, job summaries and (optionally) PR comments in
  `warn` mode for reviewers.
- Apply CmdProof's suggested corrections in documentation and agent prompts.
- For projects that use custom pytest plugins, rely on repository plugin
  context detection (or pass `--extension-context`) so project-defined options
  are reported as `UNVERIFIED`, not `INVALID`. Common `pytest-xdist` and
  `pytest-cov` options are covered by shipped extension profiles.

## Stage 3 — Optional enforcement with explicit policy

Only after evaluating findings, opt in to blocking explicitly:

```yaml
- uses: MajidAsghariTabrizi/cmdproof@v0.3.0
  with:
    paths: docs/
    policy: block-invalid      # explicit enforcement: fail the job on INVALID
```

Policies:

| Policy | Behavior |
|---|---|
| `off` | Never block; findings still reported. |
| `warn` | Report-only (default in v0.3.0). Never fails the job. |
| `block-invalid` | Fails on `INVALID` commands. |
| `block-unverified` | Fails on `INVALID` and `UNVERIFIED` commands (strictest). |

`severity-threshold` (`info` / `warning` / `error`) further scopes which
findings count toward blocking. `VALID` means "matches the verified
specification"; it is not permission to execute. Unknown executables,
extensions and plugin options are reported as `UNVERIFIED`, and shell syntax
outside the simple POSIX parser is `UNSUPPORTED`; neither is silently treated
as valid.

## What changed in v0.3.0 (migration)

- **GitHub Action default policy changed from `block-invalid` to `warn`.**
  Existing workflows that set `policy:` explicitly keep their chosen behavior.
  To preserve the v0.2.0 blocking behavior, add `policy: block-invalid`.
- `cmdproof scan` CLI default (`block-invalid`) and hook defaults are
  unchanged; pass `--policy warn` for report-only runs.
- The MCP server and Python SDK never block execution; they return structured
  results and leave enforcement to the host.

## Minimal report-only workflow

See [`examples/adoption-report-only.yml`](../examples/adoption-report-only.yml)
for a copy-paste workflow that scans documentation in report-only mode with
uploaded JSON results, so teams can measure findings before enabling
enforcement.
