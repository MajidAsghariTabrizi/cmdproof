from __future__ import annotations

from pathlib import Path

import pytest

from cmdproof import scan_paths, scan_script
from cmdproof.models import Status
from cmdproof.scanner import classify_file, extract_candidates

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests" / "fixtures" / "repo_sample"


def _by_command(result) -> dict[str, list]:
    out: dict[str, list] = {}
    for occ in result.occurrences:
        out.setdefault(occ.command, []).append(occ)
    return out


def test_classify_file_kinds() -> None:
    assert classify_file(Path("README.md")) == "markdown"
    assert classify_file(Path("scripts/run.sh")) == "shell"
    assert classify_file(Path("Makefile")) == "makefile"
    assert classify_file(Path("GNUmakefile")) == "makefile"
    assert classify_file(Path("rules.mk")) == "makefile"
    assert classify_file(Path(".github/workflows/ci.yml")) == "github-actions"
    assert classify_file(Path(".gitlab-ci.yml")) == "gitlab-ci"
    assert classify_file(Path("Dockerfile")) == "dockerfile"
    assert classify_file(Path("api.Dockerfile")) == "dockerfile"
    assert classify_file(Path("docker-compose.yml")) == "compose"
    assert classify_file(Path("compose.prod.yaml")) == "compose"
    assert classify_file(Path("main.py")) is None
    assert classify_file(Path("data.json")) is None


def test_markdown_extraction_skips_non_shell_blocks() -> None:
    text = "# T\n\n```bash\n$ pytest -q\n```\n\n```python\nprint('pytest --verbsoe')\n```\n"
    cands = extract_candidates("markdown", text, "README.md")
    assert [c.command for c in cands] == ["pytest -q"]


def test_shell_extraction_joins_continuations_and_skips_comments() -> None:
    text = "#!/bin/sh\n# comment\ndocker run \\\n  --rm alpine\n\n# another\npytest -q\n"
    cands = extract_candidates("shell", text, "x.sh")
    assert [c.command for c in cands] == ["docker run --rm alpine", "pytest -q"]


def test_makefile_extraction_strips_prefixes() -> None:
    text = "test:\n\t@echo hi\n\t-pytest -q \\\n\t\t--verbose\n"
    cands = extract_candidates("makefile", text, "Makefile")
    assert [c.command for c in cands] == ["echo hi", "pytest -q --verbose"]


def test_github_actions_extraction_inline_and_block() -> None:
    text = (
        "jobs:\n  t:\n    steps:\n"
        "      - run: pytest -q\n"
        "      - name: multi\n        run: |\n          npm ci\n          git status\n"
        "      - run: \"docker ps -a\"\n"
    )
    cands = extract_candidates("github-actions", text, ".github/workflows/ci.yml")
    assert [c.command for c in cands] == ["pytest -q", "npm ci", "git status", "docker ps -a"]


def test_dockerfile_extraction_shell_and_exec_forms() -> None:
    text = "FROM alpine\nRUN apk add curl\nRUN --mount=type=cache,target=/root/.cache pip install x\nRUN [\"pytest\", \"-q\"]\nCMD [\"python\", \"-m\", \"app\"]\nENTRYPOINT [\"./entrypoint.sh\"]\n"
    cands = extract_candidates("dockerfile", text, "Dockerfile")
    assert cands[0].command == "apk add curl"
    assert cands[1].command == "pip install x"
    assert cands[2].argv == ["pytest", "-q"]
    assert cands[3].argv == ["python", "-m", "app"]
    assert cands[4].argv == ["./entrypoint.sh"]


def test_gitlab_ci_extraction() -> None:
    text = "test:\n  script:\n    - pytest -q\n    - docker compose up --invalid-flag\n    - git status && git add .\n"
    cands = extract_candidates("gitlab-ci", text, ".gitlab-ci.yml")
    assert len(cands) == 3
    assert cands[0].command == "pytest -q"


def test_scan_fixture_repository(store) -> None:
    result = scan_paths([FIXTURE], root=FIXTURE, policy="block-invalid", store=store)
    assert result.original_commands_executed is False
    assert result.status == Status.INVALID
    assert result.exit_code == 1
    by_cmd = _by_command(result)

    # invalid findings across every supported file type
    assert by_cmd["pytest --verbsoe"][0].status == Status.INVALID
    assert any(o.file.endswith("README.md") and o.line == 6 for o in by_cmd["pytest --verbsoe"])
    assert any(o.source == "makefile" and o.command == "pytest --verbsoe -q" and o.status == Status.INVALID for o in result.occurrences)
    assert any(o.source == "dockerfile" and o.command == "pytest --verbsoe" and o.status == Status.INVALID for o in result.occurrences)
    assert by_cmd["docker compose up --invalid-flag"][0].status == Status.INVALID
    assert by_cmd["gh pr create --titel \"x\""][0].findings[0].suggestion == "--title"
    assert by_cmd["kubectl get pods --namespce prod"][0].findings[0].suggestion == "--namespace"

    # valid commands
    assert by_cmd["pytest -q tests/"][0].status == Status.VALID
    assert by_cmd["docker build -t app:1.0 ."][0].status == Status.VALID
    assert by_cmd["npm ci --no-audit"][0].status == Status.VALID
    assert by_cmd["npm run start"][0].status == Status.VALID
    assert by_cmd["python -m app"][0].status == Status.VALID

    # unsupported syntax is recorded as skipped, never executed
    assert any(o.skipped_reason == "unsupported-syntax" for o in result.occurrences)
    # shell builtins/utilities are skipped
    assert "echo hello" not in by_cmd
    # sensitive files are skipped
    assert result.counts.get("skipped_sensitive", 0) >= 1
    assert all(".env" not in o.file for o in result.occurrences)
    # files_scanned covers all classified fixture files
    assert result.files_scanned >= 7


def test_scan_policy_warn_never_blocks(store) -> None:
    result = scan_paths([FIXTURE], root=FIXTURE, policy="warn", store=store)
    assert result.exit_code == 0
    assert result.status == Status.INVALID


def test_scan_policy_off_never_blocks(store) -> None:
    result = scan_paths([FIXTURE], root=FIXTURE, policy="off", store=store)
    assert result.exit_code == 0


def test_scan_unknown_policy_raises(store) -> None:
    with pytest.raises(ValueError):
        scan_paths([FIXTURE], root=FIXTURE, policy="bogus", store=store)


def test_scan_script_single_file(store) -> None:
    result = scan_script("README.md", workspace_root=FIXTURE, store=store)
    assert result.files_scanned == 1
    assert result.exit_code == 1
    assert all(o.file == "README.md" for o in result.occurrences)


def test_scan_paths_outside_root_is_skipped(tmp_path, store) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "README.md").write_text("```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    result = scan_paths([outside / "README.md"], root=root, store=store)
    assert result.files_scanned == 0
    assert result.counts.get("skipped_outside_root") == 1
    assert result.exit_code == 0


def test_scan_never_executes_commands(tmp_path, store, monkeypatch) -> None:
    # A fake executable on PATH that would create a sentinel if it were run.
    bindir = tmp_path / "bin"
    bindir.mkdir()
    sentinel = tmp_path / "sentinel.txt"
    if os.name == "nt":
        script = bindir / "pytest.cmd"
        script.write_text(f"@echo off\r\necho ran > \"{sentinel}\"\r\n", encoding="utf-8")
    else:
        script = bindir / "pytest"
        script.write_text(f"#!/bin/sh\necho ran > '{sentinel}'\n", encoding="utf-8")
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    (tmp_path / "README.md").write_text("```bash\npytest --verbsoe\npytest -q\n```\n", encoding="utf-8")
    result = scan_paths([tmp_path], root=tmp_path, policy="warn", store=store)
    assert result.occurrences
    assert not sentinel.exists()

import os  # noqa: E402  (used in the sentinel test above)
