## Command Validation

Before executing a newly generated or materially modified CLI command, use
CmdProof to validate its syntax whenever the tool is available:

- call the `validate_command` or `validate_argv` MCP tool (server `cmdproof`), or
- run `cmdproof check "<command>"` / `cmdproof check-argv -- <argv...>`.

If the result is `INVALID`, correct the command using the suggested correction
and validate again before execution. If the result is `UNVERIFIED` or
`UNSUPPORTED`, do not claim that the command has been validated — check the
tool's own help or ask the user.

`VALID` means the command matches the verified CLI specification. It does not
authorize execution and does not replace Codex sandboxing, approvals or user
permission policies.

Skip validation for shell builtins/navigation (`cd`, `pwd`, `export`, simple
`echo`), simple read-only utilities (`ls`, `cat`, `grep`, `find`), commands the
user already ran, and commands already validated unchanged in this session.
