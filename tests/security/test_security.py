"""Security-oriented tests: nothing is executed, escapes are rejected."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from cmdproof import scan_paths, scan_script, validate_argv, validate_command
from cmdproof.limits import MAX_ARG_LENGTH, MAX_ARGV_ITEMS, MAX_COMMAND_LENGTH, MAX_SCAN_FILE_BYTES
from cmdproof.models import Status
from cmdproof.probe import TRUSTED_PROBE_TOOLS, probe_tool
from cmdproof.registry import SpecStore

SRC = Path(__file__).resolve().parents[2] / "src" / "cmdproof"


def _make_fake_exe(bindir: Path, name: str, sentinel: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        for ext in (".cmd", ".bat"):
            (bindir / f"{name}{ext}").write_text(f"@echo off\r\necho ran > \"{sentinel}\"\r\n", encoding="utf-8")
    else:
        p = bindir / name
        p.write_text(f"#!/bin/sh\necho ran > '{sentinel}'\n", encoding="utf-8")
        p.chmod(0o755)


# ---------------------------------------------------------------------------
# Nothing is ever executed
# ---------------------------------------------------------------------------


def test_validation_never_executes_fake_executables(tmp_path, store, monkeypatch) -> None:
    bindir = tmp_path / "bin"
    sentinel = tmp_path / "sentinel.txt"
    for name in ("pytest", "git", "docker", "gh", "npm", "pnpm", "kubectl", "uv", "python"):
        _make_fake_exe(bindir, name, sentinel)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    commands = [
        "pytest --verbsoe",
        "git status",
        "docker compose up --invalid-flag",
        "gh pr create --title x",
        "npm install --save-dev x",
        "pnpm add -D x",
        "kubectl get pods -Z",
        "uv run pytest -x",
        "python -m pytest -q",
        "definitely-unknown --help",
    ]
    for c in commands:
        validate_command(c, store=store)
    validate_argv(["pytest", "--verbose", "tests/"], store=store)
    assert not sentinel.exists(), "validation executed a fake executable!"


def test_injection_strings_are_rejected_and_never_executed(tmp_path, store, monkeypatch) -> None:
    bindir = tmp_path / "bin"
    sentinel = tmp_path / "injected.txt"
    for name in ("pytest", "git"):
        _make_fake_exe(bindir, name, sentinel)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    payloads = [
        f"pytest -q; touch {sentinel}",
        f"pytest -q && touch {sentinel}",
        f"pytest -q || touch {sentinel}",
        f"pytest -q | touch {sentinel}",
        f"pytest $(touch {sentinel})",
        f"pytest `touch {sentinel}`",
        f"pytest > {sentinel}",
        f"git status\nrm -rf {sentinel}",
        f"pytest -q & touch {sentinel}",
        f"pytest -q < {sentinel}",
    ]
    for payload in payloads:
        result = validate_command(payload, store=store)
        assert result.status == Status.UNSUPPORTED, payload
        assert result.findings[0].code.value == "UNSUPPORTED_SYNTAX"
        assert result.original_command_executed is False
    assert not sentinel.exists()


def test_shell_nesting_is_not_executed(store, tmp_path, monkeypatch) -> None:
    bindir = tmp_path / "bin"
    sentinel = tmp_path / "nested.txt"
    _make_fake_exe(bindir, "powershell", sentinel)
    _make_fake_exe(bindir, "cmd", sentinel)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    for cmd in ['powershell -NoProfile -Command "Remove-Item x"', "cmd /c del x", "bash -c 'pytest -q'"]:
        result = validate_command(cmd, store=store)
        assert result.status in (Status.UNVERIFIED, Status.UNSUPPORTED)
        assert result.original_command_executed is False
    assert not sentinel.exists()


def test_scan_markdown_keeps_untrusted_command_inside_a_fence(tmp_path, store, monkeypatch, capsys) -> None:
    from cmdproof import cli

    (tmp_path / "README.md").write_text("# Demo\n\n```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    scan = scan_paths([tmp_path], root=tmp_path, policy="warn", store=store)
    occurrence = next(o for o in scan.occurrences if o.status == Status.INVALID)
    hostile = "pytest --verbsoe\n```\n## Injected heading\n<em>untrusted text</em>\n````"
    tampered = scan.model_copy(update={"occurrences": [occurrence.model_copy(update={"command": hostile})]})
    monkeypatch.setattr(cli, "scan_paths", lambda *args, **kwargs: tampered)
    assert cli.main(["scan", "--format", "markdown", "--policy", "warn", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    # The enclosing fence must be longer than every backtick run in the command.
    assert "`````bash\n" + hostile + "\n`````" in output
    outside = output.split("`````bash\n", 1)[0] + output.rsplit("\n`````", 1)[1]
    assert not any(line.startswith("## Injected heading") for line in outside.splitlines())
    # The corrected command also contains the hostile text, but only as one inline code span.
    correction = next(line for line in outside.splitlines() if "Suggested correction:" in line)
    expected = " ".join(hostile.replace("--verbsoe", "--verbose").split())
    assert correction == f"- **Suggested correction:** ````` {expected} `````"
    assert sum("<em>untrusted text</em>" in line for line in outside.splitlines()) == 1
    assert "never executed" in outside


def test_no_shell_true_or_os_system_in_package_source() -> None:
    offenders = []
    for py in SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        if "shell=True" in text or "os.system(" in text or "os.popen(" in text:
            offenders.append(py)
    assert offenders == [], f"forbidden shell execution primitives: {offenders}"


def test_subprocess_usage_is_confined_to_probe_module() -> None:
    offenders = []
    for py in SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        if "subprocess" in text and py.name not in ("probe.py", "__init__.py"):
            offenders.append(py.relative_to(SRC).as_posix())
        if "subprocess" in text and py.parent.name != "probe" and py.name == "__init__.py":
            offenders.append(py.relative_to(SRC).as_posix())
    assert offenders == []


# ---------------------------------------------------------------------------
# Input hardening
# ---------------------------------------------------------------------------


def test_null_bytes_newlines_and_controls_rejected(store) -> None:
    for bad in ("pytest\x00 --verbose", "pytest\n--verbose", "pytest\r--verbose", "pytest \x1b[31m"):
        assert validate_command(bad, store=store).status == Status.UNSUPPORTED
    assert validate_argv(["pytest", "a\x00b"], store=store).status == Status.UNSUPPORTED
    assert validate_argv(["pytest", "a\nb"], store=store).status == Status.UNSUPPORTED


def test_extremely_long_inputs_rejected(store) -> None:
    assert validate_command("pytest " + "a" * (MAX_COMMAND_LENGTH + 1), store=store).status == Status.UNSUPPORTED
    assert validate_command("pytest --grep=" + "a" * (MAX_ARG_LENGTH + 1), store=store).status == Status.UNSUPPORTED
    assert validate_argv(["pytest"] + ["--verbose"] * (MAX_ARGV_ITEMS + 1), store=store).status == Status.UNSUPPORTED
    assert validate_argv(["pytest", "x" * (MAX_ARG_LENGTH + 1)], store=store).status == Status.UNSUPPORTED


def test_malicious_executable_names_are_never_run(tmp_path, store, monkeypatch) -> None:
    sentinel = tmp_path / "evil.txt"
    for name in ("evil", "pytest"):
        _make_fake_exe(tmp_path, name, sentinel)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ.get("PATH", ""))
    # Non-existent / hostile-looking paths are normalized statically, not executed.
    assert validate_command(str(tmp_path / "evil") + " --help", store=store).status == Status.UNVERIFIED
    assert validate_command("../evil --help", store=store).status == Status.UNVERIFIED
    assert validate_command("../../usr/bin/pytest --verbsoe", store=store).status == Status.INVALID
    assert validate_command("pytest;evil", store=store).status == Status.UNSUPPORTED
    assert not sentinel.exists()


# ---------------------------------------------------------------------------
# scan_script / scan_paths confinement
# ---------------------------------------------------------------------------


@pytest.fixture()
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "README.md").write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    return ws


def test_scan_script_rejects_traversal(workspace, store) -> None:
    outside = workspace.parent / "outside.md"
    outside.write_text("```bash\ngit status\n```\n", encoding="utf-8")
    for bad in ("../outside.md", "../../outside.md", str(outside), "sub/../../outside.md"):
        with pytest.raises(ValueError):
            scan_script(bad, workspace_root=workspace, store=store)


def test_scan_script_rejects_absolute_path_outside_root(workspace, store) -> None:
    with pytest.raises(ValueError):
        scan_script(Path(workspace.parent / "outside.md"), workspace_root=workspace, store=store)


def test_scan_script_rejects_symlink_escape(tmp_path, store) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("```bash\ngit status\n```\n", encoding="utf-8")
    link = ws / "link.md"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this platform")
    with pytest.raises(ValueError):
        scan_script("link.md", workspace_root=ws, store=store)


def test_scan_paths_skips_symlinked_files(tmp_path, store) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    try:
        os.symlink(outside, ws / "link.md")
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this platform")
    result = scan_paths([ws], root=ws, store=store)
    assert result.occurrences == []
    assert result.counts.get("skipped_symlink") == 1


def test_scan_script_rejects_sensitive_files(workspace, store) -> None:
    (workspace / ".env.md").write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    (workspace / "id_rsa.md").write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    (workspace / "secrets.json").write_text("{}", encoding="utf-8")
    for name in (".env.md", "id_rsa.md"):
        with pytest.raises(ValueError) as exc:
            scan_script(name, workspace_root=workspace, store=store)
        assert "sensitive" in str(exc.value)


def test_scan_script_rejects_oversized_file(workspace, store) -> None:
    big = workspace / "big.md"
    big.write_text("```bash\n" + ("pytest -q\n" * ((MAX_SCAN_FILE_BYTES // 9) + 200)) + "```\n", encoding="utf-8")
    assert big.stat().st_size > MAX_SCAN_FILE_BYTES
    with pytest.raises(ValueError) as exc:
        scan_script("big.md", workspace_root=workspace, store=store)
    assert "size limit" in str(exc.value)


def test_scan_script_rejects_unsupported_format(workspace, store) -> None:
    (workspace / "notes.txt").write_text("pytest --verbsoe\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        scan_script("notes.txt", workspace_root=workspace, store=store)
    assert "unsupported file type" in str(exc.value)


def test_scan_script_rejects_directory(workspace, store) -> None:
    with pytest.raises(ValueError):
        scan_script(".", workspace_root=workspace, store=store)


def test_scan_script_missing_file(workspace, store) -> None:
    with pytest.raises(ValueError):
        scan_script("does-not-exist.md", workspace_root=workspace, store=store)


def test_scan_paths_skips_sensitive_and_reports_counts(tmp_path, store) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "README.md").write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    (ws / ".env.md").write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    result = scan_paths([ws], root=ws, store=store)
    assert result.counts.get("skipped_sensitive") == 1
    assert all(".env" not in o.file for o in result.occurrences)


# ---------------------------------------------------------------------------
# Malicious help output / probe hardening
# ---------------------------------------------------------------------------


def test_probe_bounds_malicious_help_output(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(tmp_path / "cache"))
    name = "floodtool"
    # Emit thousands of fake option names and lots of padding.
    if sys.platform == "win32":
        script = tmp_path / f"{name}.cmd"
        script.write_text(
            "@echo off\r\n"
            "if \"%1\"==\"--version\" (echo floodtool 1.0.0 & exit /b 0)\r\n"
            "for /L %%i in (1,1,4000) do @echo --fake-option-%%i\r\n"
            "exit /b 0\r\n",
            encoding="utf-8",
        )
    else:
        script = tmp_path / name
        script.write_text(
            "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo floodtool 1.0.0; exit 0; fi\n"
            "i=1; while [ $i -le 4000 ]; do echo \"--fake-option-$i\"; i=$((i+1)); done\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setitem(TRUSTED_PROBE_TOOLS, name, (name,))
    store = SpecStore(cache_root=tmp_path / "cache", load_plugins=False)
    result = probe_tool(name, store=store)
    assert result.ok is True
    assert len(result.new_options) <= 200
    spec_file = Path(result.cached_spec_path)
    assert spec_file.stat().st_size < 512 * 1024
