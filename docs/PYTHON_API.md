# Python API

CmdProof's public Python API is importable from `cmdproof` or `cmdproof.api`.
Every function is static: **nothing in this API executes, spawns or contacts a
CLI**. The command text is only read as data.

```python
import cmdproof

result = cmdproof.validate_command("pytest --verbsoe")
print(result.status)        # Status.INVALID
print(result.findings[0].suggestion)  # --verbose
```

Requires Python 3.11+ (`uv tool install "cmdproof[mcp]"` or
`pip install "cmdproof[mcp]"`).

## `validate_command`

```python
cmdproof.validate_command(
    command: str,
    *,
    shell: str = "posix",
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> ValidationResult
```

Validates one simple POSIX-style command string. Pipelines, `&&`/`||` lists,
redirections and substitutions return `UNSUPPORTED`. Set `target_version` to
test version compatibility (out-of-range targets return `UNVERIFIED` with
`VERSION_MISMATCH`). `extension_context=True` treats unknown options as
`UNVERIFIED` for plugin-capable tools such as pytest.

`ValidationResult` (schema `schemas/validation-result.schema.json`) contains:
`status`, `summary`, `original_command`, `argv`, `executable`, `subcommand`,
`spec` (name, `version_tested`, `version_range`, source, confidence),
`findings` (code, severity, message, `token`, `option`, `suggestion`,
`suggestion_confidence`, evidence, docs), and
`original_command_executed` (always `false`).

## `validate_argv`

```python
cmdproof.validate_argv(
    argv: Sequence[str],
    *,
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> ValidationResult
```

Preferred when a caller already has structured arguments (no shell parsing
ambiguity).

## `plan_command`

```python
cmdproof.plan_command(
    command: str,
    *,
    shell: str = "posix",
    harness: str | None = None,
    context: str | Path | None = None,
    target_version: str | None = None,
    extension_context: bool = False,
    store: SpecStore | None = None,
) -> PreflightResult
```

Static execution preflight for an AI coding harness. The unchanged validation
result is embedded as `command_validity`; `execution_profile` independently
reports `lifecycle`, `interaction`, `output`, `recommended_mode`,
`completion_strategy`, `cleanup_requirement` and `confidence` with
`risk_findings`, `evidence` and advisory `recommended_harness_behavior`
(`enforcement: "guidance_only"`; harnesses: `opencode`, `claude-code`,
`codex`, `cline`, `vscode-copilot`, or omitted for `generic`). The contract is
`cmdproof-execution-preflight-v1` (`schema_version: "1.0"`, JSON Schema
`schemas/execution-preflight.schema.json`); `execution_authorization` is always
`"NOT_EVALUATED"` and `original_command_executed` is always `False`.

`context` is an optional directory; only allowlisted files (`package.json`,
`pyproject.toml`, compose files, `Makefile`) are read as data, nothing is
imported or executed, and symlinked/oversized/malformed files are skipped with
notes. Unresolvable scripts/targets and compound shell syntax abstain as
`UNKNOWN`. A bad `context` path or unknown `harness` raises `ValueError`.

```python
plan = cmdproof.plan_command("docker compose up", harness="claude-code")
plan.execution_profile.lifecycle       # Lifecycle.PERSISTENT
plan.execution_profile.recommended_mode  # RecommendedMode.BACKGROUND
[risk.code.value for risk in plan.risk_findings]
# ['PERSISTENT_FOREGROUND', 'INHERITED_OUTPUT_HANDLE', 'PROCESS_TREE_CLEANUP', 'STREAMING_OUTPUT']
plan.execution_authorization             # 'NOT_EVALUATED'
```

## `build_correction` — Validate → Explain → Correct → Revalidate

```python
from cmdproof import build_correction

plan = build_correction("pytest --verbsoe")
print(plan.changed)            # True
print(plan.corrected_command)  # pytest --verbose
print(plan.corrected_status)   # Status.VALID
print(plan.confidence)         # Confidence.HIGH
```

`build_correction(command, *, target_version=None, store=None,
extension_context=False) -> CorrectionPlan` produces a deterministic,
API-compatible correction representation (`correction_schema:
"cmdproof-correction-v1"`, `schemas/correction-plan.schema.json`):

| Field | Meaning |
|---|---|
| `original_command`, `original_status`, `original_summary` | The untouched input and its validation result |
| `changed` | Whether at least one high-confidence single-token replacement was applied |
| `corrected_command`, `corrected_status`, `corrected_summary` | Result after applying safe steps and re-validating; `null` when nothing was applied |
| `confidence` | `high` when the corrected command re-validates `VALID` with no remaining error-level findings, `medium` when findings remain, `null` when unchanged |
| `requires_review` | `true` when error-level findings remain or when suggestions exist that were **not** applied automatically |
| `steps` | Each applied replacement: `finding_code`, `token`, `replacement`, `confidence`, `reason` (e.g. "closest known option in the pytest 9.0.2 specification"), `evidence_reference`, `corrected_command`, `validation_status`, `remaining_issue_count` |
| `options` | Applied steps plus non-applied review options (medium/low confidence or ambiguous token position) with `applied`, `requires_review`, `reason`, `preview_command` |
| `remaining_findings` | Number of error-level findings left after the applied steps |
| `spec` | Specification used (`name`, `version_tested`, `version_range`, source, confidence) |
| `original_command_executed` | Always `false` |

Rules:

- Only **high-confidence** single-token suggestions are applied to
  `corrected_command`.
- Replacement is skipped when the token position is ambiguous (e.g. the token
  occurs more than once and no single boundary-delimited occurrence exists).
- Each applied step is re-validated with the same engine, so the caller knows
  whether the fix actually resolves the problem.
- Medium/low-confidence suggestions are exposed as review-only options and are
  never applied automatically.
- The original command is preserved; nothing is executed.

Example with a medium-confidence suggestion:

```python
plan = build_correction("pytest --verbo")
# plan.changed is False; plan.requires_review is True
# plan.options[0].replacement == "--verbose" (confidence medium, applied False)
```

## `scan_paths`, `scan_script`, `scan_text`

```python
cmdproof.scan_paths(
    paths, *, root=None, policy="block-invalid", target_version=None,
    include_builtins=False, exclude=None, diff_lines=None,
    severity_threshold="info", store=None, extension_context=None,
) -> ScanResult

cmdproof.scan_script(
    path, *, workspace_root=None, policy="block-invalid",
    target_version=None, store=None,
) -> ScanResult

cmdproof.scan_text(
    text: str, *, filename="README.md", policy="warn",
    target_version=None, include_builtins=False,
    severity_threshold="info", store=None, extension_context=None,
) -> ScanResult
```

- `scan_paths` scans files/directories on disk.
- `scan_script` scans one file inside an explicit workspace root with
  path-traversal, symlink, sensitive-file and size protections.
- `scan_text` scans **in-memory** text without touching the filesystem.
  `filename` selects the extractor by extension (`README.md`, `ci.yml`,
  `setup.sh`, `Dockerfile`, ...) and is displayed as the relative path. It
  powers the browser [Report card](https://majidasgharitabrizi.github.io/cmdproof/report-card/) through Pyodide and any tool
  that holds documentation text in memory.

`ScanResult` (schema `schemas/scan-result.schema.json`) contains `status`,
`exit_code`, `root`, `policy`, `files_scanned`, `counts` (`occurrences`,
`valid`, `invalid`, `unverified`, skipped reasons) and `occurrences` with
`file`, `line`, `source`, `command`, `status`, `findings`, `skipped_reason`.
`original_commands_executed` is always `false`.

## `explain_finding`, `list_supported_commands`

```python
explanation = cmdproof.explain_finding("UNKNOWN_OPTION", command="pytest --verbsoe")
commands = cmdproof.list_supported_commands()
```

`explain_finding` returns the finding-code catalogue entry, optionally
contextualised with findings from a command/argv. `list_supported_commands`
returns the built-in executable specifications with tested versions, ranges,
subcommands and provenance.

## Compatibility

- `schema_version` remains `"1"`; `ValidationResult`, `ScanResult` and
  `CommandSpec` schemas are unchanged by `build_correction`, `scan_text` and
  `plan_command` (which embeds the unchanged `ValidationResult`).
- The correction representation is additive and versioned separately as
  `correction_schema: "cmdproof-correction-v1"`.
- Execution preflight is additive and versioned separately as
  `contract: "cmdproof-execution-preflight-v1"` (`schema_version: "1.0"`,
  `schemas/execution-preflight.schema.json`).
- See [Limitations](https://majidasgharitabrizi.github.io/cmdproof/limitations/) — `VALID` is not execution approval, and
  CmdProof is not a sandbox.
