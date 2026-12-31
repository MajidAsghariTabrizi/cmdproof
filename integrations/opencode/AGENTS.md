# CmdProof command validation

Before running a shell command that uses one of the supported CLIs (git, docker,
docker compose, kubectl, gh, npm, pnpm, pytest, uv, python), validate it with the
`cmdproof` MCP server:

- prefer `validate_argv` with an argv array when you build the command yourself;
- use `validate_command` for an existing simple POSIX command string.

Rules:

- If the result is `INVALID`, fix the command using the suggested correction and
  validate again before running it.
- `VALID` means the command matches the verified specification. It does not
  authorize execution and does not replace user approvals or sandboxing.
- `UNVERIFIED` and `UNSUPPORTED` mean CmdProof could not confirm the command;
  inspect the tool's own help or ask the user. Never describe them as validated.
- Validate each simple command separately in pipelines, `&&`/`||` lists,
  redirections and substitutions.
