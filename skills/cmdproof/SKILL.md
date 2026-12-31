---
name: cmdproof
description: >-
  Validate a proposed terminal command's CLI contract (subcommands, flags,
  values, positional arguments, version compatibility) before executing it,
  using the CmdProof CLI or its validate_command / validate_argv MCP tools.
  Use when about to run a newly generated or modified shell command for a CLI
  such as git, docker, kubectl, gh, npm, pnpm, pytest, uv or python, or when a
  command fails with "unknown option/subcommand" and needs a checked
  correction. Do not use for shell builtins, pure navigation, or to authorize
  execution - validation never replaces the host's approval flow.
---

# CmdProof: validate CLI commands before execution

CmdProof is a *type checker for terminal commands*. It checks a command
against a version-aware specification of the actual CLI and returns
`VALID`, `INVALID`, `UNVERIFIED` or `UNSUPPORTED` with evidence and suggested
corrections. It **never executes** the command and never approves execution.

## When to use it

Use CmdProof before executing a command when:

- you just generated or changed a shell command that invokes an external CLI
  (`git`, `docker`, `docker compose`, `kubectl`, `gh`, `npm`, `pnpm`, `pytest`,
  `uv`, `python`), especially with flags, subcommands, values or versions;
- a command failed with "unknown option", "unknown subcommand" or "invalid
  value" and you need a checked correction;
- you are reviewing a script, README or CI file for command mistakes
  (`cmdproof scan` / `scan_script`).

Skip it (to avoid unnecessary latency) for:

- shell builtins and navigation (`cd`, `pwd`, `export`, `echo`, loops, `if`);
- simple read-only utilities (`ls`, `cat`, `head`, `tail`, `grep`, `find`);
- commands the user pasted and already ran themselves;
- a command already validated in this session that has not changed;
- arbitrary binaries not in the supported list - the answer will only be
  `UNVERIFIED`, which is still honest but adds no information.

## How to call it

Prefer MCP when the server is connected (tool names are exact):

- `validate_command({ "command": "docker compose up --invalid-flag", "shell": "posix" })`
- `validate_argv({ "argv": ["docker", "compose", "up", "--invalid-flag"] })` -
  preferred whenever you already have tokens; no shell parsing is involved.
- `scan_script({ "path": "scripts/deploy.sh" })`
- `list_supported_commands({})`
- `get_validation_explanation({ "command": "pytest --verbsoe" })`

CLI fallback:

```bash
cmdproof check "pytest --verbsoe"
cmdproof check --format json "pytest --verbsoe"
cmdproof check-argv -- pytest --verbose tests/
```

Input rules:

- one simple POSIX-style command per call (quotes work; no pipelines, `&&`,
  `;`, redirections, `$(...)`, backticks or `$VAR` - those return
  `UNSUPPORTED`, so validate each simple command separately);
- keep the command exactly as you intend to execute it; do not silently fix it
  before validation;
- pass values containing spaces in quotes; use `--option=value` for values
  starting with `-`.

## How to interpret the result

| Status | Meaning | What to do |
|---|---|---|
| `VALID` | Every token matches the verified specification. | Proceed to the host's normal approval/execution flow. Do not call it "approved" or "safe". |
| `INVALID` | Definite error(s): unknown option/subcommand, missing/invalid value, unexpected/missing argument, unsupported syntax. | Read the findings, apply the `suggestion` when present, validate again, then proceed only through normal approvals. |
| `UNVERIFIED` | No verified evidence (unknown executable, plugin/alias/script, open config key, version mismatch, opaque subcommand). | Do **not** say the command is valid. Check the tool's own help (`--help`) or ask the user; consider `--target-version`. |
| `UNSUPPORTED` | Shell syntax outside the simple-command subset, or input over limits. | Split into simple commands or use `validate_argv`; do not claim validation happened. |

Each finding carries `code`, `message`, `token`, optional `suggestion`,
`confidence`, `definitive`, and `evidence` (`source`, `reference`, spec name and
tested version). Quote the finding code and evidence when reporting to the user
or in your reasoning.

## Handling INVALID

1. Apply the suggested correction if one is given (it is only offered when a
   single clear candidate exists).
2. Validate the corrected command again.
3. If still invalid, inspect the findings: option value choices, missing
   required positional arguments, or an unknown subcommand. Check the CLI's own
   help rather than guessing flags.
4. Never run the invalid command anyway "to see what happens" without user
   approval; never hide that validation failed.

## Handling UNVERIFIED / UNSUPPORTED

- `UNVERIFIED`: say clearly "CmdProof could not verify this command" - do not
  claim it is valid. Check the official help of the installed tool or ask the
  user. Do not retry the same call expecting a different result.
- `UNSUPPORTED`: validate each simple command separately or pass argv. Never
  describe an `UNSUPPORTED` result as a pass.

## Boundaries (always true)

- Validation is **not** authorization, permission or a safety judgement.
- CmdProof does not execute, rewrite or approve commands.
- Always keep the host's permission, sandboxing and approval steps intact.
- Do not trigger help probing (`cmdproof specs refresh`) unless the user
  explicitly asks for it.
- Pipelines/lists/redirections are out of scope for string input; do not
  pretend they were validated.

## Reporting findings to the user

Keep it short and evidence-backed:

- Status and executable, e.g. `INVALID pytest (spec 9.0.2)`;
- finding code + offending token + suggestion;
- what you changed and the re-validation status;
- for `UNVERIFIED`: that no verified specification/coverage exists and what you
  suggest instead.
