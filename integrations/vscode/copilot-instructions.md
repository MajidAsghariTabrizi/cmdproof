## Command validation (CmdProof)

Before running a newly generated or changed CLI command in the terminal, call
the CmdProof MCP tool `validate_command` (or `validate_argv` when tokens are
already available).

- `INVALID` → fix using the suggested correction and validate again.
- `UNVERIFIED` / `UNSUPPORTED` → the command was not validated; check the CLI's
  help or ask the user.
- `VALID` → the command matches the verified specification; it is not execution
  approval. Keep normal confirmations and terminal approvals.

Skip validation for shell builtins/navigation, simple read-only utilities, and
commands already validated unchanged in this session.
