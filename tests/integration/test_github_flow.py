from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ACTION_SCRIPT = REPO / "scripts" / "action_scan.sh"


def _find_bash() -> str | None:
    """Prefer a real bash (Git Bash on Windows) over the WSL stub in System32."""
    candidates: list[str] = []
    which = shutil.which("bash")
    if which and "system32" not in which.lower():
        candidates.append(which)
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            candidates.append(str(Path(base) / "Git" / "bin" / "bash.exe"))
            candidates.append(str(Path(base) / "Git" / "usr" / "bin" / "bash.exe"))
    if os.name != "nt":
        candidates.append("/bin/bash")
    for cand in candidates:
        if cand and Path(cand).exists() and "system32" not in cand.lower():
            return cand
    return None


BASH = _find_bash()


def run_action(cwd: Path, env: dict, timeout: int = 90):
    """Run the action script through `bash -s` so it works with Git Bash on Windows too."""
    assert BASH
    script = ACTION_SCRIPT.read_bytes().replace(b"\r\n", b"\n")
    proc = subprocess.run(
        [BASH, "-s"],
        input=script,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        timeout=timeout,
    )
    proc.stdout = proc.stdout.decode("utf-8", "replace")
    proc.stderr = proc.stderr.decode("utf-8", "replace")
    return proc


def run_cli(*args: str, cwd: Path | None = None, env_extra: dict | None = None, input_text: str | None = None, timeout: int = 60):
    env = dict(os.environ)
    env.setdefault("CMDPROOF_CACHE_DIR", str(Path(os.environ.get("TEMP", ".")) / "cmdproof-test-cache"))
    env["NO_COLOR"] = "1"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", "cmdproof.cli", *args],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd or REPO),
        env=env,
        timeout=timeout,
    )


class MockGitHub:
    """Tiny local HTTP server emulating the pull request comments API."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, str, dict | None, str | None]] = []
        self.comments: list[dict] = []
        self.deny = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # noqa: D102
                pass

            def _send(self, code: int, payload) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                payload = json.loads(raw) if raw else None
                outer.requests.append((self.command, self.path, payload, self.headers.get("Authorization")))
                if outer.deny:
                    return self._send(403, {"message": "Resource not accessible by integration"})
                if self.command == "GET":
                    return self._send(200, outer.comments)
                if self.command == "POST":
                    cid = 100 + len(outer.comments) + 1
                    comment = {"id": cid, "body": payload["body"]}
                    outer.comments.append(comment)
                    return self._send(201, comment)
                if self.command == "PATCH":
                    cid = int(self.path.rsplit("/", 1)[-1])
                    for comment in outer.comments:
                        if comment["id"] == cid:
                            comment["body"] = payload["body"]
                    return self._send(200, {"id": cid, "body": payload["body"]})
                return self._send(404, {"message": "not found"})

            do_GET = do_POST = do_PATCH = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self) -> "MockGitHub":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def _demo_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text(
        "# Demo\n\n```bash\npytest --verbsoe\npytest --verbose\n```\n", encoding="utf-8"
    )
    return repo


def test_cli_github_comment_create_then_update(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    summary = tmp_path / "summary.md"
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 7}}), encoding="utf-8")
    with MockGitHub() as gh:
        env = {
            "CMDPROOF_CACHE_DIR": str(tmp_path / "cache"),
            "GITHUB_TOKEN": "test-token",
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_API_URL": gh.url,
            "GITHUB_STEP_SUMMARY": str(summary),
            "GITHUB_EVENT_PATH": str(event),
        }
        args = [
            "scan",
            "--policy",
            "block-invalid",
            "--github-annotations",
            "--github-summary",
            "--github-comment",
            "README.md",
        ]
        first = run_cli(*args, cwd=repo, env_extra=env)
        assert first.returncode == 1, first.stderr
        assert "::error file=README.md,line=4,col=1,title=CmdProof UNKNOWN_OPTION::" in first.stdout
        summary_text = summary.read_text(encoding="utf-8")
        assert "## CmdProof scan summary" in summary_text
        assert "pytest --verbsoe" in summary_text
        assert len(gh.comments) == 1
        body = gh.comments[0]["body"]
        assert body.startswith("<!-- cmdproof:pr-summary -->")
        assert "**Suggested correction:** `pytest --verbose`" in body
        assert [r[0] for r in gh.requests] == ["GET", "POST"]
        assert gh.requests[0][3] == "Bearer test-token"
        assert gh.requests[1][1] == "/repos/owner/repo/issues/7/comments"

        second = run_cli(*args, cwd=repo, env_extra=env)
        assert second.returncode == 1
        assert len(gh.comments) == 1, "second run must update the existing comment, not duplicate it"
        assert [r[0] for r in gh.requests][-2:] == ["GET", "PATCH"]
        assert gh.requests[-1][1] == f"/repos/owner/repo/issues/comments/{gh.comments[0]['id']}"
        assert summary.read_text(encoding="utf-8").count("## CmdProof scan summary") == 2


def test_cli_json_stdout_stays_valid_with_annotations(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    p = run_cli(
        "scan",
        "--format",
        "json",
        "--github-annotations",
        "README.md",
        cwd=repo,
        env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "cache")},
    )
    assert p.returncode == 1
    data = json.loads(p.stdout)  # stdout must remain machine-readable JSON
    assert data["status"] == "INVALID"
    assert "::error file=README.md,line=4," in p.stderr
    assert "::error" not in p.stdout


def test_cli_markdown_reports_invalid_findings_and_preserves_policy_exit(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    summary = tmp_path / "summary.md"
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "cache"), "GITHUB_STEP_SUMMARY": str(summary)}
    result = run_cli(
        "scan", "--format", "markdown", "--policy", "warn", "--github-annotations",
        "--github-summary", "README.md", cwd=repo, env_extra=env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("## CmdProof scan summary\n")
    assert "**Status:** `INVALID`" in result.stdout
    assert "**Policy:** `warn` (report-only)" in result.stdout
    assert "**Suggested correction:** `pytest --verbose`" in result.stdout
    assert "Verified pytest 9.0.2 command specification" in result.stdout
    assert "never executed" in result.stdout
    assert "::error" not in result.stdout
    assert "::error file=README.md,line=4," in result.stderr
    assert "<!-- cmdproof:pr-summary -->" not in result.stdout
    assert summary.read_text(encoding="utf-8") == result.stdout
    blocked = run_cli("scan", "--format", "markdown", "--policy", "block-invalid", "README.md",
                      cwd=repo, env_extra=env)
    assert blocked.returncode == 1, blocked.stderr
    assert "**Policy:** `block-invalid` (blocking)" in blocked.stdout


def test_cli_markdown_clean_and_threshold_filtered(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "cache")}
    (repo / "README.md").write_text("# Demo\n\n```bash\npytest --verbose\n```\n", encoding="utf-8")
    clean = run_cli("scan", "--format", "markdown", "README.md", cwd=repo, env_extra=env)
    assert clean.returncode == 0, clean.stderr
    assert "**Status:** `VALID`" in clean.stdout
    assert "No invalid or unverified commands" in clean.stdout
    assert "never executed" in clean.stdout
    (repo / "README.md").write_text("# Demo\n\n```bash\nterraform plan\n```\n", encoding="utf-8")
    filtered = run_cli(
        "scan", "--format", "markdown", "--policy", "block-unverified", "--severity-threshold", "error",
        "README.md", cwd=repo, env_extra=env,
    )
    assert filtered.returncode == 0, filtered.stderr
    assert "**Threshold:** `error`" in filtered.stdout
    assert "No invalid or unverified commands" in filtered.stdout
    assert "### " not in filtered.stdout


def test_cli_markdown_bounds_findings_without_losing_counts(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    (repo / "README.md").write_text(
        "# Demo\n\n```bash\n" + "pytest --verbsoe\n" * 55 + "```\n", encoding="utf-8"
    )
    result = run_cli("scan", "--format", "markdown", "--policy", "warn", "README.md",
                     cwd=repo, env_extra={"CMDPROOF_CACHE_DIR": str(tmp_path / "cache")})
    assert result.returncode == 0, result.stderr
    assert "**55** finding(s) in **55** command(s)." in result.stdout
    assert result.stdout.count("\n### ") == 50
    assert "and 5 more finding(s)" in result.stdout
    assert "never executed" in result.stdout


def test_cli_markdown_is_scan_only(tmp_path: Path) -> None:
    result = run_cli("check", "--format", "markdown", "pytest --verbose", cwd=tmp_path)
    assert result.returncode == 3
    assert "invalid choice" in result.stderr


def test_cli_comment_permission_denied_keeps_scan_exit_code(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    with MockGitHub() as gh:
        gh.deny = True
        env = {
            "CMDPROOF_CACHE_DIR": str(tmp_path / "cache"),
            "GITHUB_TOKEN": "readonly-token",
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_API_URL": gh.url,
        }
        p = run_cli("scan", "--github-comment", "--pr", "7", "README.md", cwd=repo, env_extra=env)
        assert p.returncode == 1  # scan verdict unchanged by comment permission failure
        assert "PR comment skipped" in p.stderr
        assert "pull-requests: write" in p.stderr
        assert gh.comments == []


def test_cli_comment_without_token_is_skipped(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_TOKEN", "GH_TOKEN")}
    env["CMDPROOF_CACHE_DIR"] = str(tmp_path / "cache")
    p = subprocess.run(
        [sys.executable, "-m", "cmdproof.cli", "scan", "--github-comment", "--pr", "7", "README.md"],
        capture_output=True,
        text=True,
        cwd=str(repo),
        env=env,
        timeout=60,
    )
    assert p.returncode == 1
    assert "PR comment skipped" in p.stderr
    assert "no GitHub token" in p.stderr


def test_cli_diff_file_from_stdin(tmp_path: Path) -> None:
    repo = _demo_repo(tmp_path)
    env = {"CMDPROOF_CACHE_DIR": str(tmp_path / "cache")}
    invalid_diff = (
        "diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n"
        "@@ -3,0 +4,1 @@\n+pytest --verbsoe\n"
    )
    p = run_cli("scan", "--format", "json", "--diff-file", "-", "README.md", cwd=repo, env_extra=env, input_text=invalid_diff)
    assert p.returncode == 1
    data = json.loads(p.stdout)
    assert [o["line"] for o in data["occurrences"] if o.get("status")] == [4]
    assert data["counts"].get("filtered_out_not_changed", 0) >= 1

    valid_diff = (
        "diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n"
        "@@ -4,0 +5,1 @@\n+pytest --verbose\n"
    )
    p2 = run_cli("scan", "--format", "json", "--diff-file", "-", "README.md", cwd=repo, env_extra=env, input_text=valid_diff)
    assert p2.returncode == 0
    data2 = json.loads(p2.stdout)
    assert [o["line"] for o in data2["occurrences"] if o.get("status")] == [5]

    p3 = run_cli("scan", "--diff-file", str(tmp_path / "missing.diff"), "README.md", cwd=repo, env_extra=env)
    assert p3.returncode == 3
    assert "cannot read diff file" in p3.stderr


# --------------------------------------------------------------------------- action script


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


@pytest.mark.skipif(not BASH or not shutil.which("git"), reason="bash and git are required")
def test_action_script_changed_only_ignores_preexisting_findings(tmp_path: Path) -> None:
    repo = tmp_path / "action-repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    readme = repo / "README.md"
    readme.write_text("# Demo\n\n```bash\npytest --verbsoe\n```\n", encoding="utf-8")  # pre-existing invalid at line 4
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "base with pre-existing invalid command")
    base = _git(repo, "rev-parse", "HEAD")

    # Commit 2 only appends a new valid block; the old invalid line is unchanged.
    with readme.open("a", encoding="utf-8") as fh:
        fh.write("\n```bash\npytest -q\n```\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "add valid example")
    summary = tmp_path / "summary.md"
    env = dict(os.environ)
    env.update(
        {
            "CMDPROOF_PYTHON": sys.executable,
            "CMDPROOF_CACHE_DIR": str(tmp_path / "cache"),
            "CMDPROOF_INPUT_PATHS": "README.md",
            "CMDPROOF_INPUT_POLICY": "block-invalid",
            "CMDPROOF_INPUT_FORMAT": "json",
            "CMDPROOF_INPUT_CHANGED_ONLY": "true",
            "CMDPROOF_DIFF_BASE": base,
            "CMDPROOF_INPUT_ANNOTATIONS": "true",
            "CMDPROOF_INPUT_SUMMARY": "true",
            "CMDPROOF_INPUT_COMMENT": "false",
            "GITHUB_STEP_SUMMARY": str(summary),
            "RUNNER_TEMP": str(tmp_path),
        }
    )
    proc = run_action(repo, env)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads(proc.stdout)
    assert [o["command"] for o in data["occurrences"] if o.get("status")] == ["pytest -q"]
    assert not any(o["line"] == 4 for o in data["occurrences"]), "unchanged pre-existing invalid line must be ignored"
    assert "## CmdProof scan summary" in summary.read_text(encoding="utf-8")
    assert "::error file=README.md,line=4," not in proc.stderr

    # Commit 3 changes the new block to contain an invalid command -> blocks and annotates.
    readme.write_text(
        "# Demo\n\n```bash\npytest --verbsoe\n```\n\n```bash\npytest --verbsoe --strict-config --bogus-flag\n```\n",
        encoding="utf-8",
    )
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "introduce invalid command in changed block")
    proc2 = run_action(repo, env)
    assert proc2.returncode == 1, proc2.stderr
    data2 = json.loads(proc2.stdout)
    assert any(o.get("status") == "INVALID" and o["line"] == 8 for o in data2["occurrences"])
    assert "::error file=README.md,line=8," in proc2.stderr


@pytest.mark.skipif(not BASH, reason="bash is required")
def test_action_script_missing_path_returns_internal_error(tmp_path: Path) -> None:
    env = dict(os.environ)
    env.update(
        {
            "CMDPROOF_PYTHON": sys.executable,
            "CMDPROOF_CACHE_DIR": str(tmp_path / "cache"),
            "CMDPROOF_INPUT_PATHS": "does-not-exist.md",
            "CMDPROOF_INPUT_POLICY": "warn",
        }
    )
    proc = run_action(tmp_path, env, timeout=60)
    assert proc.returncode == 3
    assert "path not found" in proc.stderr
