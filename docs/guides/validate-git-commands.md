# Validate git commands without running them

`git comit -m "fix"` is valid shell syntax and an invalid git command. Git
prints its usage text after the shell has already accepted the line. A static
validator catches misspelled subcommands and options before the command runs.

CmdProof's built-in git specification is generated from `git 2.49.0` with a
supported target range `>=2.30,<3`. It validates simple git invocations and
never runs them.

## Example 1 — misspelled subcommand

```console
$ cmdproof check "git comit -m 'fix'"
CmdProof 0.2.0

INVALID COMMAND

Command: git comit -m 'fix'
Executable: git
Specification: git 2.49.0 (range >=2.30,<3, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'git'.

Finding 1/1:
  UNKNOWN_SUBCOMMAND
  unknown subcommand 'comit' for 'git'
  Unknown subcommand:
    comit
  Suggested correction:
    commit (confidence: high)
  Confidence:
    HIGH (definitive)

Original command was NOT executed.
```

Exit code `1`. The corrected command validates:

```console
$ cmdproof check "git commit -m 'fix'"
VALID COMMAND
Summary: VALID: matches the verified git commit 2.49.0 specification.
exit=0
```

`git stauts` similarly reports `UNKNOWN_SUBCOMMAND` with suggestion `status`.

## Example 2 — misspelled option

```console
$ cmdproof check "git push --forc origin main"
INVALID COMMAND
Summary: INVALID: 1 error(s) found in 'git push'.

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--forc' for 'git push'
  Invalid option:
    --forc
  Suggested correction:
    --force (confidence: high)
exit=1

$ cmdproof check "git push --force-with-lease origin main"
VALID COMMAND
Summary: VALID: matches the verified git push 2.49.0 specification.
exit=0
```

## Use it before an AI agent runs a generated command

Install (PyPI publication is pending; install from GitHub today):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "git comit -m 'fix'"
```

Or configure the MCP server for an agent (`validate_command`, `validate_argv`,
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

Suggested agent instruction: validate a newly generated CLI command before
execution; correct `INVALID` results and revalidate; treat `UNVERIFIED` and
`UNSUPPORTED` as unresolved; validation never grants execution permission.

## Scan documentation and CI in a GitHub Action

```yaml
- uses: actions/checkout@v7
- uses: MajidAsghariTabrizi/cmdproof@v0.2.0
  with:
    paths: docs
    policy: block-invalid
```

## What this does not verify

- **Git aliases and external subcommands** (custom aliases, `git flow`,
  `git-lfs`, etc.) are not part of the built-in specification and return
  `UNVERIFIED` — CmdProof does not guess whether a custom subcommand exists.
- **Compound shell syntax** (pipes, `&&`/`||`, redirections, substitution)
  returns `UNSUPPORTED`; validate each simple command separately.
- **Repository state, hooks, refs and remote permissions are out of scope.**
  `VALID` means the tokens match the git specification, not that the push will
  succeed or is safe. It is never execution approval.

## References

- [Supported commands and specification provenance](../COMMAND_SPECIFICATIONS.md)
- [Limitations](../../site-src/limitations.md) · [GitHub Actions](../GITHUB_ACTIONS.md) · [MCP server](../MCP.md)
- Git reference: <https://git-scm.com/docs>

*Disclosure: this page is by the CmdProof maintainer. Outputs are real CmdProof
0.2.0 runs; no git command was executed to produce them.*
