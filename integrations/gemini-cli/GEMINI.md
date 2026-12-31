# Command validation

Before executing a newly generated or modified CLI command, validate it with
the CmdProof MCP tools (`validate_command` or `validate_argv`) when available.

- If the result is `INVALID`, correct the command from the finding/suggestion
  and validate again before execution.
- If the result is `UNVERIFIED` or `UNSUPPORTED`, do not claim it was validated;
  inspect the tool's own help or ask the user.
- `VALID` is not execution authorization. Keep normal approval and sandboxing.

Skip validation for shell builtins/navigation, simple read-only utilities,
commands already run by the user, and commands already validated unchanged.
