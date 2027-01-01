"""Unit and CLI tests for the static execution preflight layer."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from cmdproof import plan_command
from cmdproof.cli import main as cli_main
from cmdproof.preflight import (
    HARNESS_IDS,
    PREFLIGHT_CONTRACT,
    PREFLIGHT_SCHEMA_VERSION,
    CleanupRequirement,
    CompletionStrategy,
    Interaction,
    Lifecycle,
    OutputBehavior,
    PreflightResult,
    RecommendedMode,
)


def test_preflight_result_contract_and_core_fields() -> None:
    result = plan_command("docker compose up")
    assert isinstance(result, PreflightResult)
    assert result.schema_version == PREFLIGHT_SCHEMA_VERSION == "1.0"
    assert result.contract == PREFLIGHT_CONTRACT == "cmdproof-execution-preflight-v1"
    assert result.command == "docker compose up"
    assert result.shell == "posix"
    assert result.harness is None
    assert result.command_validity.status.value == "VALID"
    assert result.command_validity.schema_version == "1"
    assert result.execution_authorization == "NOT_EVALUATED"
    assert result.original_command_executed is False
    assert result.evidence
    assert result.evidence[0].source == "validation"
    payload = result.model_dump(mode="json")
    assert payload["execution_profile"]["lifecycle"] == "PERSISTENT"
    assert payload["recommended_harness_behavior"]["harness"] == "generic"
    assert payload["recommended_harness_behavior"]["enforcement"] == "guidance_only"


@pytest.mark.parametrize(
    ("command", "lifecycle", "interaction", "output", "mode", "completion", "cleanup", "risk"),
    [
        (
            "vite --host",
            Lifecycle.PERSISTENT,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.STREAMING,
            RecommendedMode.BACKGROUND,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_TREE,
            "PERSISTENT_FOREGROUND",
        ),
        (
            "uvicorn app.main:app --reload",
            Lifecycle.PERSISTENT,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.STREAMING,
            RecommendedMode.BACKGROUND,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_TREE,
            "INHERITED_OUTPUT_HANDLE",
        ),
        (
            "uvicorn app.main:app",
            Lifecycle.PERSISTENT,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.STREAMING,
            RecommendedMode.BACKGROUND,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_GROUP,
            "STREAMING_OUTPUT",
        ),
        (
            "python -m http.server 8000",
            Lifecycle.PERSISTENT,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.STREAMING,
            RecommendedMode.BACKGROUND,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_GROUP,
            "PERSISTENT_FOREGROUND",
        ),
        (
            "docker compose up",
            Lifecycle.PERSISTENT,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.STREAMING,
            RecommendedMode.BACKGROUND,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_TREE,
            "INHERITED_OUTPUT_HANDLE",
        ),
        (
            "docker compose up -d",
            Lifecycle.BOUNDED,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.BOUNDED,
            RecommendedMode.FOREGROUND,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "DETACHED_SERVICE_LEFTOVER",
        ),
        (
            "tail -f app.log",
            Lifecycle.PERSISTENT,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.STREAMING,
            RecommendedMode.BACKGROUND,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_GROUP,
            "STREAMING_OUTPUT",
        ),
        (
            "vim README.md",
            Lifecycle.PERSISTENT,
            Interaction.TTY_REQUIRED,
            OutputBehavior.STREAMING,
            RecommendedMode.INTERACTIVE,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_GROUP,
            "TTY_REQUIRED",
        ),
        (
            "less README.md",
            Lifecycle.PERSISTENT,
            Interaction.TTY_REQUIRED,
            OutputBehavior.BOUNDED,
            RecommendedMode.INTERACTIVE,
            CompletionStrategy.USER_STOP,
            CleanupRequirement.PROCESS_GROUP,
            "TTY_REQUIRED",
        ),
        (
            "npm init",
            Lifecycle.BOUNDED,
            Interaction.MAY_PROMPT,
            OutputBehavior.BOUNDED,
            RecommendedMode.INTERACTIVE,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "MAY_PROMPT",
        ),
        (
            "git rebase -i HEAD~3",
            Lifecycle.BOUNDED,
            Interaction.TTY_REQUIRED,
            OutputBehavior.BOUNDED,
            RecommendedMode.INTERACTIVE,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "TTY_REQUIRED",
        ),
        (
            "pytest -q",
            Lifecycle.LONG_RUNNING,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.BOUNDED,
            RecommendedMode.FOREGROUND,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "TIMEOUT_AMBIGUITY",
        ),
        (
            "pytest -vv",
            Lifecycle.LONG_RUNNING,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.HIGH_VOLUME,
            RecommendedMode.FOREGROUND,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "HIGH_VOLUME_OUTPUT",
        ),
        (
            "docker build --progress=plain .",
            Lifecycle.LONG_RUNNING,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.HIGH_VOLUME,
            RecommendedMode.FOREGROUND,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "HIGH_VOLUME_OUTPUT",
        ),
        (
            "find / -name secret",
            Lifecycle.UNKNOWN,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.UNBOUNDED,
            RecommendedMode.UNKNOWN,
            CompletionStrategy.UNKNOWN,
            CleanupRequirement.PROCESS_GROUP,
            "UNBOUNDED_RECURSIVE_SEARCH",
        ),
        (
            "grep -rn TODO /usr/share",
            Lifecycle.UNKNOWN,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.UNBOUNDED,
            RecommendedMode.UNKNOWN,
            CompletionStrategy.UNKNOWN,
            CleanupRequirement.PROCESS_GROUP,
            "UNBOUNDED_OUTPUT",
        ),
        (
            "find . -name '*.py'",
            Lifecycle.LONG_RUNNING,
            Interaction.NON_INTERACTIVE,
            OutputBehavior.HIGH_VOLUME,
            RecommendedMode.FOREGROUND,
            CompletionStrategy.EXIT_CODE,
            CleanupRequirement.HARNESS_MANAGED,
            "TIMEOUT_AMBIGUITY",
        ),
    ],
)
def test_static_execution_profiles(command, lifecycle, interaction, output, mode, completion, cleanup, risk) -> None:
    result = plan_command(command)
    profile = result.execution_profile
    assert profile.lifecycle == lifecycle
    assert profile.interaction == interaction
    assert profile.output == output
    assert profile.recommended_mode == mode
    assert profile.completion_strategy == completion
    assert profile.cleanup_requirement == cleanup
    codes = [r.code.value for r in result.risk_findings]
    assert risk in codes
    assert result.execution_authorization == "NOT_EVALUATED"
    assert result.original_command_executed is False


def test_validity_is_independent_from_execution_profile() -> None:
    # INVALID command still receives an execution profile (validity is not safety or runtime behavior).
    invalid = plan_command("git show HEAD --no-stat")
    assert invalid.command_validity.status.value == "INVALID"
    assert invalid.execution_profile.lifecycle == Lifecycle.BOUNDED
    assert invalid.execution_profile.recommended_mode == RecommendedMode.FOREGROUND

    # VALID persistent command is high risk for a foreground agent call.
    valid = plan_command("docker compose up")
    assert valid.command_validity.status.value == "VALID"
    assert valid.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert any(r.code.value == "PERSISTENT_FOREGROUND" for r in valid.risk_findings)


def test_abstains_for_unknown_and_unsupported_shell() -> None:
    unknown = plan_command("mytool --fast")
    assert unknown.command_validity.status.value == "UNVERIFIED"
    profile = unknown.execution_profile
    assert profile.lifecycle == Lifecycle.UNKNOWN
    assert profile.interaction == Interaction.UNKNOWN
    assert profile.output == OutputBehavior.UNKNOWN
    assert profile.recommended_mode == RecommendedMode.UNKNOWN
    assert profile.completion_strategy == CompletionStrategy.UNKNOWN
    assert profile.cleanup_requirement == CleanupRequirement.UNKNOWN
    assert profile.confidence.value == "UNKNOWN"
    assert [r.code.value for r in unknown.risk_findings] == ["UNKNOWN_BEHAVIOR"]

    compound = plan_command("npm run dev && echo done")
    assert compound.command_validity.status.value == "UNSUPPORTED"
    assert compound.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert [r.code.value for r in compound.risk_findings] == ["UNSUPPORTED_SHELL_SYNTAX"]


def test_package_script_resolution_from_context(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "scripts": {
                    "dev": "vite --host",
                    "start": "npm run dev",
                    "serve": "next dev",
                    "watch": "nodemon server.js",
                    "test": "pytest -q",
                    "compound": "tsc -b && vite build",
                    "loop": "npm run loop",
                    "mystery": "my-custom-runner --go",
                }
            }
        ),
        encoding="utf-8",
    )

    dev = plan_command("npm run dev", context=tmp_path)
    assert dev.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert dev.execution_profile.recommended_mode == RecommendedMode.BACKGROUND
    assert dev.context is not None
    assert dev.context.resolved_command == "vite --host"
    assert dev.context.inspected_files == ["package.json"]
    assert any("scripts.dev" in step for step in dev.context.resolution_chain)
    assert dev.command_validity.status.value == "VALID"

    start = plan_command("npm start", context=tmp_path)
    assert start.execution_profile.lifecycle == Lifecycle.PERSISTENT

    serve = plan_command("npm run serve", context=tmp_path)
    assert serve.execution_profile.lifecycle == Lifecycle.PERSISTENT

    watch = plan_command("npm run watch", context=tmp_path)
    assert watch.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert watch.execution_profile.cleanup_requirement == CleanupRequirement.PROCESS_TREE

    test_script = plan_command("npm run test", context=tmp_path)
    assert test_script.execution_profile.lifecycle == Lifecycle.LONG_RUNNING
    assert test_script.execution_profile.output == OutputBehavior.BOUNDED

    compound = plan_command("npm run compound", context=tmp_path)
    assert compound.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert any(r.code.value == "UNRESOLVED_SCRIPT" for r in compound.risk_findings)

    loop = plan_command("npm run loop", context=tmp_path)
    assert loop.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert any(r.code.value == "UNRESOLVED_SCRIPT" for r in loop.risk_findings)

    mystery = plan_command("npm run mystery", context=tmp_path)
    assert mystery.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert any(r.code.value == "UNRESOLVED_SCRIPT" for r in mystery.risk_findings)


def test_without_context_npm_script_abstains() -> None:
    result = plan_command("npm run dev")
    assert result.command_validity.status.value == "VALID"
    assert result.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert result.execution_profile.recommended_mode == RecommendedMode.UNKNOWN
    assert result.context is None
    codes = [r.code.value for r in result.risk_findings]
    assert "UNRESOLVED_SCRIPT" in codes
    assert "UNKNOWN_BEHAVIOR" in codes


def test_pnpm_shortcut_resolves_only_with_context(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"dev": "vite --host"}}), encoding="utf-8"
    )
    with_ctx = plan_command("pnpm dev", context=tmp_path)
    # Validation status stays UNVERIFIED (pnpm dev is not a modelled subcommand), while the
    # execution profile resolves via package.json. Validity and execution compatibility are separate.
    assert with_ctx.command_validity.status.value == "UNVERIFIED"
    assert with_ctx.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert with_ctx.context is not None and with_ctx.context.resolved_command == "vite --host"

    without = plan_command("pnpm dev")
    assert without.execution_profile.lifecycle == Lifecycle.UNKNOWN


def test_compose_and_makefile_context(tmp_path: Path) -> None:
    (tmp_path / "docker-compose.yml").write_text(
        "services:\n  web:\n    image: nginx\n    healthcheck:\n      test: ['CMD', 'true']\n"
        "  db:\n    image: postgres\n",
        encoding="utf-8",
    )
    (tmp_path / "Makefile").write_text(
        "dev:\n\tuvicorn app:app --reload\nbuild:\n\tpytest -q\n",
        encoding="utf-8",
    )

    wait = plan_command("docker compose up --wait", context=tmp_path)
    assert wait.execution_profile.completion_strategy == CompletionStrategy.HEALTH_CHECK
    assert wait.context is not None
    assert "docker-compose.yml" in wait.context.inspected_files
    assert any("web" in e.detail and "db" in e.detail for e in wait.evidence)

    make_dev = plan_command("make dev", context=tmp_path)
    assert make_dev.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert make_dev.context is not None
    assert make_dev.context.resolved_command == "uvicorn app:app --reload"
    assert make_dev.execution_profile.confidence.value == "MEDIUM"

    make_unknown = plan_command("make unknown", context=tmp_path)
    assert make_unknown.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert any(r.code.value == "UNRESOLVED_SCRIPT" for r in make_unknown.risk_findings)

    no_ctx = plan_command("make dev")
    assert no_ctx.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert any(r.code.value == "UNRESOLVED_SCRIPT" for r in no_ctx.risk_findings)


def test_pyproject_scripts_are_read_but_not_guessed(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\n[project.scripts]\ndemo = 'demo.cli:main'\n",
        encoding="utf-8",
    )
    result = plan_command("uv run demo", context=tmp_path)
    assert result.context is not None
    assert "pyproject.toml" in result.context.inspected_files
    assert any("project.scripts.demo" in e.reference for e in result.evidence)
    assert result.execution_profile.lifecycle == Lifecycle.UNKNOWN


def test_malformed_oversized_and_missing_context_files(tmp_path: Path, capsys) -> None:
    (tmp_path / "package.json").write_text("{not-json", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("not toml [", encoding="utf-8")
    (tmp_path / "docker-compose.yml").write_text("services:\n  web:\n    image: nginx\n", encoding="utf-8")
    result = plan_command("npm run dev", context=tmp_path)
    assert result.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert result.context is not None
    notes = "\n".join(result.context.notes)
    assert "package.json: invalid JSON" in notes
    assert "pyproject.toml: invalid TOML" in notes

    big = tmp_path / "big"
    big.mkdir()
    (big / "package.json").write_text(" " * 250_000 + '{"scripts": {}}', encoding="utf-8")
    oversized = plan_command("npm run dev", context=big)
    assert oversized.context is not None
    assert "package.json" not in oversized.context.inspected_files
    assert any("larger than" in note for note in oversized.context.notes)

    empty = tmp_path / "empty"
    empty.mkdir()
    no_files = plan_command("pytest -q", context=empty)
    assert no_files.context is not None
    assert no_files.context.inspected_files == []
    assert any("no supported context files" in note for note in no_files.context.notes)


def test_context_rejects_missing_or_non_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        plan_command("npm run dev", context=tmp_path / "does-not-exist")
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        plan_command("npm run dev", context=file_path)


def test_symlinked_context_files_are_skipped(tmp_path: Path) -> None:
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"scripts": {"dev": "vite --host"}}), encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    (root / "other.json").write_text(json.dumps({"scripts": {"dev": "vite --host"}}), encoding="utf-8")
    link = root / "package.json"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available in this environment")
    result = plan_command("npm run dev", context=root)
    assert result.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert result.context is not None
    assert "package.json" not in result.context.inspected_files
    assert any("symlinked context files are not read" in note for note in result.context.notes)

    # Even a symlink whose target is inside the context root must not make a non-allowlisted
    # target readable through an allowlisted filename.
    link.unlink()
    os.symlink(root / "other.json", link)
    in_root = plan_command("npm run dev", context=root)
    assert in_root.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert in_root.context is not None
    assert "package.json" not in in_root.context.inspected_files


def test_wrapper_effects_sudo_timeout_nohup() -> None:
    sudo = plan_command("sudo apt-get update")
    assert sudo.command_validity.status.value == "UNVERIFIED"
    assert sudo.command_validity.wrapper_chain == ["sudo"]
    assert sudo.execution_profile.interaction == Interaction.MAY_PROMPT
    assert sudo.execution_profile.recommended_mode == RecommendedMode.INTERACTIVE
    assert any(r.code.value == "MAY_PROMPT" for r in sudo.risk_findings)

    sudo_n = plan_command("sudo -n apt-get update")
    assert sudo_n.execution_profile.interaction != Interaction.MAY_PROMPT

    timeout = plan_command("timeout 5 npm run dev")
    assert timeout.command_validity.wrapper_chain == ["timeout"]
    # Inner command is unresolved without context, so the profile abstains; the timeout wrapper
    # adds timeout ambiguity rather than inventing a bound.
    assert timeout.execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert any(r.code.value == "TIMEOUT_AMBIGUITY" for r in timeout.risk_findings)
    assert any(e.reference == "wrapper:timeout" for e in timeout.evidence)

    wrapped_server = plan_command("timeout 30 docker compose up")
    assert wrapped_server.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert any(e.reference == "wrapper:timeout" for e in wrapped_server.evidence)

    nohup = plan_command("nohup docker compose up")
    assert nohup.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert any(e.reference == "wrapper:nohup" for e in nohup.evidence)


def test_harness_guidance_is_advisory_for_all_harnesses() -> None:
    for harness in HARNESS_IDS:
        result = plan_command("docker compose up", harness=harness)
        guidance = result.recommended_harness_behavior
        assert result.harness == harness
        assert guidance.harness == harness
        assert guidance.display_name
        assert guidance.run_mode == RecommendedMode.BACKGROUND
        assert guidance.background_required is True
        assert guidance.interactive_terminal_required is False
        assert guidance.timeout_risk.value == "HIGH"
        assert guidance.enforcement == "guidance_only"
        assert guidance.source_refs, harness
        assert guidance.action and guidance.cancellation and guidance.cleanup and guidance.output_handling

    interactive = plan_command("vim README.md", harness="claude-code")
    guide = interactive.recommended_harness_behavior
    assert guide.interactive_terminal_required is True
    assert guide.background_required is False
    assert guide.run_mode == RecommendedMode.INTERACTIVE
    assert "TTY" in guide.action

    unknown = plan_command("mytool --fast", harness="codex")
    guide = unknown.recommended_harness_behavior
    assert guide.run_mode == RecommendedMode.UNKNOWN
    assert guide.timeout_risk.value == "UNKNOWN"
    assert guide.enforcement == "guidance_only"

    generic = plan_command("docker compose up")
    assert generic.harness is None
    assert generic.recommended_harness_behavior.harness == "generic"
    assert generic.recommended_harness_behavior.source_refs == []


def test_harness_aliases_and_invalid_values() -> None:
    assert plan_command("pytest -q", harness="claude").harness == "claude-code"
    assert plan_command("pytest -q", harness="copilot").harness == "vscode-copilot"
    with pytest.raises(ValueError):
        plan_command("pytest -q", harness="not-a-harness")
    with pytest.raises(ValueError):
        plan_command("pytest -q", harness=123)  # type: ignore[arg-type]


def test_preflight_is_deterministic_json() -> None:
    first = plan_command("docker compose up --wait", harness="opencode")
    second = plan_command("docker compose up --wait", harness="opencode")
    payload = first.model_dump(mode="json")
    assert payload == second.model_dump(mode="json")
    text = json.dumps(payload, indent=2)
    assert not re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", text)  # no ISO timestamps embedded

    def _keys(node):
        if isinstance(node, dict):
            for key, value in node.items():
                yield key
                yield from _keys(value)
        elif isinstance(node, list):
            for item in node:
                yield from _keys(item)

    assert not (set(_keys(payload)) & {"timestamp", "created_at", "updated_at", "measured_at", "duration_ms"})
    parsed = json.loads(text)
    assert parsed["contract"] == "cmdproof-execution-preflight-v1"
    assert parsed["original_command_executed"] is False
    assert parsed["execution_authorization"] == "NOT_EVALUATED"


def test_preflight_never_executes_commands_or_scripts(tmp_path: Path, monkeypatch) -> None:
    marker = tmp_path / "marker.txt"
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"dev": f"touch {marker.as_posix()}"}}), encoding="utf-8"
    )

    def _forbidden(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("preflight must never spawn subprocesses")

    monkeypatch.setattr(subprocess, "run", _forbidden)
    monkeypatch.setattr(subprocess, "Popen", _forbidden)
    monkeypatch.setattr(os, "system", _forbidden)
    plan_command("npm run dev", context=tmp_path)
    plan_command("docker compose up", context=tmp_path)
    assert not marker.exists()


def test_preflight_cli_text_json_and_exit_codes(tmp_path: Path, capsys) -> None:
    rc = cli_main(["preflight", "docker compose up"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "EXECUTION PROFILE" in out
    assert "lifecycle: PERSISTENT" in out
    assert "EXECUTION AUTHORIZATION: NOT_EVALUATED" in out
    assert "original_command_executed: false" in out

    rc = cli_main(["preflight", "docker compose up", "--format", "json", "--harness", "claude-code"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["schema_version"] == "1.0"
    assert payload["execution_profile"]["recommended_mode"] == "BACKGROUND"
    assert payload["recommended_harness_behavior"]["harness"] == "claude-code"

    # Exit code mirrors command validity only, never the execution risks.
    rc = cli_main(["preflight", "git show HEAD --no-stat", "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert payload["command_validity"]["status"] == "INVALID"
    assert payload["execution_profile"]["lifecycle"] == "BOUNDED"

    rc = cli_main(["preflight", "mytool --fast", "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 2
    assert payload["execution_profile"]["lifecycle"] == "UNKNOWN"

    rc = cli_main(["preflight", "npm run dev", "--context", str(tmp_path / "missing")])
    captured = capsys.readouterr()
    assert rc == 3
    assert "context must be an existing directory" in captured.err

    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"dev": "vite --host"}}), encoding="utf-8")
    rc = cli_main(["preflight", "npm run dev", "--context", str(tmp_path), "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["execution_profile"]["lifecycle"] == "PERSISTENT"
    assert payload["context"]["resolved_command"] == "vite --host"


def test_preflight_cli_rejects_unknown_harness(capsys) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli_main(["preflight", "pytest -q", "--harness", "nope"])
    assert excinfo.value.code == 3


def test_review_regressions_wrappers_flags_and_argument_positions(tmp_path: Path) -> None:
    # A wrapper option value equal to the inner executable must not corrupt the inner argv.
    sudo_user = plan_command("sudo -u git git status")
    assert sudo_user.command_validity.status.value == "VALID"
    assert sudo_user.execution_profile.lifecycle == Lifecycle.BOUNDED
    assert sudo_user.execution_profile.interaction == Interaction.MAY_PROMPT

    # sudo -n detection scans only wrapper-prefix options (combined short flags included).
    assert plan_command("sudo -En apt-get update").execution_profile.interaction != Interaction.MAY_PROMPT
    assert plan_command("sudo -n apt-get update").execution_profile.interaction != Interaction.MAY_PROMPT
    assert plan_command("sudo npm test -n").execution_profile.interaction == Interaction.MAY_PROMPT

    # Interpreter/CLI version flags are not confused with script arguments or persistent defaults.
    assert plan_command("python app.py --version").execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert plan_command("python --version").execution_profile.lifecycle == Lifecycle.BOUNDED
    for command in ("vite --version", "tsc --version", "webpack --version"):
        result = plan_command(command)
        assert result.execution_profile.lifecycle == Lifecycle.BOUNDED, command
        assert result.execution_profile.recommended_mode == RecommendedMode.FOREGROUND, command
        assert not any(r.code.value == "PERSISTENT_FOREGROUND" for r in result.risk_findings), command

    # git commit with attached/clustered message flags does not require a TTY.
    for command in ("git commit -am msg", "git commit -mmsg", "git commit --message=msg"):
        assert plan_command(command).execution_profile.interaction == Interaction.NON_INTERACTIVE, command
    assert plan_command("git commit").execution_profile.interaction == Interaction.TTY_REQUIRED

    # --flag=false is not treated as enabled.
    detach_false = plan_command("docker compose up --detach=false")
    assert detach_false.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert not any(r.code.value == "DETACHED_SERVICE_LEFTOVER" for r in detach_false.risk_findings)
    assert plan_command("kubectl get pods --watch=false").execution_profile.lifecycle == Lifecycle.BOUNDED

    # kubectl -owide is an output-format value, not -w.
    assert plan_command("kubectl get pods -owide").execution_profile.lifecycle == Lifecycle.BOUNDED
    assert plan_command("kubectl get pods -Aw").execution_profile.lifecycle == Lifecycle.PERSISTENT

    # Combined docker run flags: -itd is detached; docker logs -ft follows.
    itd = plan_command("docker run -itd ubuntu")
    assert itd.execution_profile.lifecycle == Lifecycle.BOUNDED
    assert itd.execution_profile.recommended_mode == RecommendedMode.FOREGROUND
    assert any(r.code.value == "DETACHED_SERVICE_LEFTOVER" for r in itd.risk_findings)
    assert plan_command("docker logs -ft web").execution_profile.lifecycle == Lifecycle.PERSISTENT

    # Any Windows drive root counts as broad, not only C:.
    ddrive = plan_command("cmd /c where /r D:\\ node.exe")
    assert ddrive.execution_profile.output == OutputBehavior.UNBOUNDED
    assert any(r.code.value == "UNBOUNDED_RECURSIVE_SEARCH" for r in ddrive.risk_findings)

    # node --watch after the script is a script argument, not a node watcher.
    assert plan_command("node app.js --watch").execution_profile.lifecycle == Lifecycle.UNKNOWN

    # npm loglevel non-verbose values are not high-volume.
    npm_error = plan_command("npm install --loglevel error")
    assert npm_error.execution_profile.output == OutputBehavior.BOUNDED
    assert not any(r.code.value == "HIGH_VOLUME_OUTPUT" for r in npm_error.risk_findings)
    npm_verbose = plan_command("npm install --loglevel verbose")
    assert npm_verbose.execution_profile.output == OutputBehavior.HIGH_VOLUME

    # Watch-mode test runners abstain rather than claim bounded foreground.
    assert plan_command("react-scripts test").execution_profile.lifecycle == Lifecycle.UNKNOWN
    assert plan_command("ng test").execution_profile.lifecycle == Lifecycle.UNKNOWN

    # make options before the target (e.g. -j 4) do not become the target.
    (tmp_path / "Makefile").write_text("dev:\n\tuvicorn app:app --reload\n", encoding="utf-8")
    make_j = plan_command("make -j 4 dev", context=tmp_path)
    assert make_j.execution_profile.lifecycle == Lifecycle.PERSISTENT
    assert make_j.context is not None
    assert make_j.context.resolved_command == "uvicorn app:app --reload"

    # git network operations may prompt for credentials/host keys regardless of URL scheme.
    https_clone = plan_command("git clone https://github.com/org/repo.git")
    assert https_clone.execution_profile.interaction == Interaction.MAY_PROMPT
    assert any(r.code.value == "MAY_PROMPT" for r in https_clone.risk_findings)


def test_agent_execution_docs_source_and_demo_assets() -> None:
    repo = Path(__file__).resolve().parents[2]
    source = (repo / "site-src" / "agent-execution.md").read_text(encoding="utf-8")
    assert source.startswith("# Your command is valid. Your agent can still get stuck.")
    headings = [line[3:].strip() for line in source.splitlines() if line.startswith("## ")]
    assert headings == [
        "1. Why valid commands fail in agent harnesses",
        "2. Background versus foreground execution",
        "3. Timeouts and process trees",
        "4. Interactive terminal problems",
        "5. Output handling",
        "6. How CmdProof Preflight works",
        "7. Limitations",
        "8. Harness integrations",
        "9. Reproducible examples",
    ]
    assert "<!--PREFLIGHT_DEMO-->" in source
    assert "<!--PREFLIGHT_STATS-->" in source
    js = (repo / "scripts" / "agent-execution" / "agent-execution.js").read_text(encoding="utf-8")
    # The client renders embedded real engine data with textContent only: no HTML injection,
    # no network requests, no storage and no arbitrary command analysis in the browser.
    assert "innerHTML" not in js
    for forbidden in ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "eval("):
        assert forbidden not in js
    render = (repo / "scripts" / "agent-execution" / "render.py").read_text(encoding="utf-8")
    assert "plan_command" in render
    assert "build_demo_payload" in render
    # Preflight engine source must not spawn processes.
    preflight_src = "\n".join(
        p.read_text(encoding="utf-8") for p in (repo / "src" / "cmdproof" / "preflight").glob("*.py")
    )
    assert "subprocess" not in preflight_src
    assert "os.system" not in preflight_src
    assert "shell=True" not in preflight_src
