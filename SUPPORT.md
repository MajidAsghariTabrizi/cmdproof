# Support

CmdProof is a small, community-maintained open-source project. Here is how to
get help or report a problem.

## Documentation first

- [README.md](README.md) — overview, installation, integrations
- [QUICKSTART.md](QUICKSTART.md) — from zero to a validated command in five minutes
- [docs/MCP.md](docs/MCP.md) — MCP server tools, setup and limits
- [docs/HARNESS_INTEGRATIONS.md](docs/HARNESS_INTEGRATIONS.md) — what each integration can and cannot do
- [docs/COMMAND_SPECIFICATIONS.md](docs/COMMAND_SPECIFICATIONS.md) — how specs and adapters work
- [docs/FAQ.md](docs/FAQ.md) — common questions and known limitations

## Getting help

- **Questions, ideas, "is this supposed to work like this?"** — open a GitHub
  Discussion or a question issue.
- **Bug reports** — use the bug report issue template. Include:
  - the command you validated (never include secrets),
  - `cmdproof --version`,
  - `cmdproof inspect <tool>` output when the finding looks wrong,
  - your OS and Python version.
- **Wrong validation result** — a false positive (valid command flagged
  INVALID) or false negative (invalid command reported VALID) is a bug. Include
  the real CLI version (`<tool> --version`) and its `--help` output for the
  relevant subcommand when possible.
- **Security issues** — do **not** open a public issue. Follow
  [SECURITY.md](SECURITY.md).

## What CmdProof is not

CmdProof is not a sandbox, a permission system, or a security scanner. A
`VALID` result is not an approval to execute a command. See
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Supported versions

The latest released minor version receives fixes. v0.1.x is alpha software;
interfaces may change with a documented schema version bump.
