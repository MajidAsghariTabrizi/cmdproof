# Validate pytest commands without running your test suite

`pytest --verbsoe` starts pytest, loads your conftest and plugins, and only then
fails with "unrecognized arguments". For an AI agent or a CI script, that is a
wasted turn. CmdProof validates pytest invocations statically against a built-in
specification generated from `pytest 9.0.2` (target range `>=8.0,<10`) without
collecting or running any tests.

## Example 1 — misspelled option

```console
$ cmdproof check "pytest --verbsoe"
CmdProof 0.2.0

INVALID COMMAND

Command: pytest --verbsoe
Executable: pytest
Specification: pytest 9.0.2 (range >=8.0,<10, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'pytest'.

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--verbsoe' for 'pytest'
  Invalid option:
    --verbsoe
  Suggested correction:
    --verbose (confidence: high)
  Confidence:
    HIGH (definitive)

Original command was NOT executed.
```

Exit code `1`. Corrected:

```console
$ cmdproof check "pytest --verbose"
VALID COMMAND
Summary: VALID: matches the verified pytest 9.0.2 specification.
exit=0
```

Other valid forms, such as `pytest -x --maxfail=3`, validate too.

## Use it in an AI coding loop

Install (PyPI publication is pending; install from GitHub today):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "pytest --verbsoe"
```

Configure the MCP server so an agent can ask before running the command:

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

The agent should correct an `INVALID` result using the finding/suggestion and
revalidate. `UNVERIFIED` and `UNSUPPORTED` mean the command was not verified.
`VALID` is not execution approval — normal sandboxing and approvals still apply.

## Use it in CI and documentation

```yaml
- uses: actions/checkout@v7
- uses: MajidAsghariTabrizi/cmdproof@v0.2.0
  with:
    paths: docs
    policy: block-invalid
```

Or scan a whole documentation tree locally:

```bash
cmdproof scan --policy block-invalid docs/
```

## What this does not verify

- **Plugin options are not in the built-in spec.** Flags added by plugins
  (`pytest-cov`'s `--cov`, `pytest-xdist`'s `-n`, custom conftest options) are
  not known statically. CmdProof evaluates only the core pytest specification;
  check plugin flags against the plugin's own documentation. This is a known
  limitation of static validation, not a statement that those flags are invalid.
- **Test collection, markers and Python imports are out of scope.** CmdProof
  does not run pytest and cannot tell whether a test path exists.
- **Shell composition is out of scope.** Pipes, `&&`/`||` and redirections
  return `UNSUPPORTED`; validate each simple command separately.
- **Version-dependent behaviour is explicit.** Use
  `cmdproof check --target-version 8.5.0 "pytest …"` to test against another
  supported version; out-of-range targets return `UNVERIFIED` with
  `VERSION_MISMATCH`.

## References

- [Supported commands and specification provenance](../COMMAND_SPECIFICATIONS.md)
- [Limitations](../../site-src/limitations.md) · [GitHub Actions](../GITHUB_ACTIONS.md) · [MCP server](../MCP.md)
- pytest reference: <https://docs.pytest.org/en/stable/reference/reference.html#command-line-flags>

*Disclosure: this page is by the CmdProof maintainer. Outputs are real CmdProof
0.2.0 runs; no pytest command was executed to produce them.*
