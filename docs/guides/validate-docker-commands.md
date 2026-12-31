# Validate Docker commands without running them

Most broken Docker commands are not shell mistakes. `docker plugins set myplugin
mymount.source=/bar` is valid shell syntax — the shell hands every token to
`docker`, and Docker rejects the command after it starts. A static CLI validator
catches that before anything runs.

CmdProof checks Docker commands against a built-in specification generated from
the `docker` CLI (`docker 29.10.2`, supported target range `>=24.0,<30`,
including the `docker compose` subcommands). It never executes the command it
validates and `VALID` is never execution approval.

## Example 1 — wrong subcommand (a real Docker docs bug)

This line shipped in Docker's own `plugin_set.md` documentation (fixed upstream
in [docker/cli#7670](https://github.com/docker/cli/pull/7670)):

```bash
docker plugins set myplugin mymount.source=/bar
```

`docker plugins` does not exist; the Cobra command is `plugin` (singular).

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

Exit code `1`. The corrected command validates:

```console
$ cmdproof check "docker plugin set myplugin mymount.source=/bar"
VALID COMMAND
Subcommand: plugin set
Summary: VALID: matches the verified docker plugin set 29.10.2 specification.
exit=0
```

## Example 2 — unknown option and a missing required argument

```bash
docker compose up --invalid-flag
docker run --rm
```

```console
$ cmdproof check "docker compose up --invalid-flag"
INVALID COMMAND
Summary: INVALID: 1 error(s) found in 'docker compose up'.

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--invalid-flag' for 'docker compose up'
exit=1

$ cmdproof check "docker run --rm"
INVALID COMMAND
Summary: INVALID: 1 error(s) found in 'docker run'.

Finding 1/1:
  MISSING_REQUIRED_ARGUMENT
  missing required argument 'image' for 'docker run'
exit=1
```

Both become valid with the correct form: `docker compose up -d` and
`docker run --rm alpine`.

## Check Docker commands in CI, in your editor, or via MCP

Install (PyPI publication is pending; install from GitHub today):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "docker compose up --invalid-flag"
```

Validate the Docker commands in your documentation and scripts in a GitHub
Action (annotations, job summary and optional PR comment):

```yaml
- uses: actions/checkout@v7
- uses: MajidAsghariTabrizi/cmdproof@v0.2.0
  with:
    paths: docs
    policy: block-invalid
```

Or give an AI agent the optional MCP tools (`validate_command`, `validate_argv`,
`scan_script`, `list_supported_commands`, `get_validation_explanation`):

```json
{
  "mcpServers": {
    "cmdproof": {
      "command": "cmdproof",
      "args": ["mcp", "serve", "--transport", "stdio"]
    }
  }
}
```

## What this does not verify

- **Checked:** Docker subcommands, options and their values, required
  positionals, and target-version range for the built-in Docker and Docker
  Compose specification.
- **Not checked / conservative `UNVERIFIED`:** arguments after the image or
  command (pass-through regions such as `docker run IMAGE COMMAND...`),
  `docker buildx` (opaque), and flags placed directly on a management command
  that has subcommands (for example `docker image --platform=...` returns
  `UNVERIFIED`, not a proof of invalidity).
- **Not a sandbox.** `VALID` means the tokens match the specification. It does
  not mean the command is safe, authorized, or that the image exists. Compound
  shell syntax (pipes, `&&`, redirections) returns `UNSUPPORTED`; validate each
  simple command separately.

## References

- [Two broken Docker CLI examples — and which one CmdProof actually caught](../articles/05-two-broken-docker-cli-examples.md)
- [Supported commands and specification provenance](../COMMAND_SPECIFICATIONS.md)
- [GitHub Actions integration](../GITHUB_ACTIONS.md) · [MCP server](../MCP.md) · [Limitations](../../site-src/limitations.md)
- Docker CLI reference: <https://docs.docker.com/reference/cli/docker/>

*Disclosure: this page is by the CmdProof maintainer. Outputs are real CmdProof
0.2.0 runs; no Docker command was executed to produce them.*
