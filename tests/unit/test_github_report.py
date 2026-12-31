from __future__ import annotations

import json
from pathlib import Path

import pytest

from cmdproof import scan_paths
from cmdproof.changed import parse_added_lines
from cmdproof.github_report import (
    COMMENT_MARKER,
    CommentOutcome,
    append_job_summary,
    github_escape_data,
    github_escape_property,
    github_pr_number,
    post_or_update_pr_comment,
    render_annotations,
    render_job_summary,
    render_pr_comment,
)
from cmdproof.models import Status


def _write_repo(tmp_path: Path) -> Path:
    (tmp_path / "README.md").write_text(
        "# Demo\n\n```bash\npytest --verbsoe\npytest --verbose\n```\n", encoding="utf-8"
    )
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guide.md").write_text("# Guide\n\n```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    (docs / "generated.generated.md").write_text("# Gen\n\n```bash\npytest --verbsoe\n```\n", encoding="utf-8")
    return tmp_path


def _write_unverified_repo(tmp_path: Path) -> Path:
    (tmp_path / "README.md").write_text("# Demo\n\n```bash\nterraform plan\n```\n", encoding="utf-8")
    return tmp_path


# --------------------------------------------------------------------------- diff parsing


def test_parse_added_lines_handles_hunks_renames_and_deletes() -> None:
    diff = """diff --git a/README.md b/README.md
index 111..222 100644
--- a/README.md
+++ b/README.md
@@ -3,0 +4,1 @@
+pytest --verbsoe
@@ -6,0 +8,2 @@
+line eight
+line nine
diff --git a/old.md b/docs/moved.md
similarity index 80%
rename from old.md
rename to docs/moved.md
--- a/old.md
+++ b/docs/moved.md
@@ -1,0 +2,1 @@
+pytest --verbsoe
\\ No newline at end of file
diff --git a/deleted.md b/deleted.md
--- a/deleted.md
+++ /dev/null
@@ -1,2 +0,0 @@
-gone one
-gone two
"""
    assert parse_added_lines(diff) == {"README.md": {4, 8, 9}, "docs/moved.md": {2}}


@pytest.mark.parametrize(
    ("header", "path"),
    [
        (r'"b/docs/my docs/caf\303\251.md"', "docs/my docs/café.md"),
        (r'"b/docs/\"quoted\"\\file.md"', r'docs/"quoted"\file.md'),
        ("b/docs/guide.md\t2026-01-01 12:00:00 +0000", "docs/guide.md"),
    ],
)
def test_parse_added_lines_decodes_target_path(header: str, path: str) -> None:
    diff = f"--- /dev/null\n+++ {header}\n@@ -0,0 +1 @@\n+new\n"
    assert parse_added_lines(diff) == {path: {1}}


def test_parse_added_lines_counts_new_lines_in_crlf_diff() -> None:
    diff = (
        "--- a/guide.md\r\n+++ b/guide.md\r\n"
        "@@ -5,2 +5,3 @@\r\n context\r\n-old\r\n+new\r\n+extra\r\n"
    )
    assert parse_added_lines(diff) == {"guide.md": {6, 7}}


def test_parse_added_lines_ignores_binary_section() -> None:
    diff = (
        "diff --git a/logo.png b/logo.png\n"
        "Binary files a/logo.png and b/logo.png differ\n"
        "diff --git a/guide.md b/guide.md\n"
        "--- a/guide.md\n+++ b/guide.md\n@@ -1 +1 @@\n-old\n+new\n"
    )
    assert parse_added_lines(diff) == {"guide.md": {1}}


def test_parse_added_lines_tolerates_garbage() -> None:
    assert parse_added_lines("") == {}
    assert parse_added_lines("not a diff\n@@ -1 +1 @@\n+x\n") == {}


# --------------------------------------------------------------------------- scan options


def test_scan_exclude_globs(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    result = scan_paths(
        [repo],
        root=repo,
        exclude=["docs/", "*.generated.md"],
        store=store,
    )
    assert {o.file for o in result.occurrences} == {"README.md"}
    assert result.counts.get("skipped_excluded", 0) >= 2
    # A single-file glob matches at any depth.
    result2 = scan_paths([repo], root=repo, exclude=["**/guide.md"], store=store)
    assert "docs/guide.md" not in {o.file for o in result2.occurrences}
    # Patterns in a single string with newlines are supported too.
    result3 = scan_paths([repo], root=repo, exclude=["docs/guide.md\n*.generated.md"], store=store)
    assert {o.file for o in result3.occurrences} == {"README.md"}


def test_scan_diff_lines_limits_to_added_lines(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    result = scan_paths([repo], root=repo, diff_lines={"README.md": {4}}, store=store)
    assert [(o.file, o.line, o.status) for o in result.occurrences if o.status] == [
        ("README.md", 4, Status.INVALID)
    ]
    assert result.exit_code == 1
    assert result.counts.get("skipped_not_changed", 0) >= 2

    valid_only = scan_paths([repo], root=repo, diff_lines={"README.md": {5}}, store=store)
    assert [o.status for o in valid_only.occurrences if o.status] == [Status.VALID]
    assert valid_only.exit_code == 0

    empty = scan_paths([repo], root=repo, diff_lines={}, store=store)
    assert empty.occurrences == []
    assert empty.exit_code == 0


def test_scan_diff_lines_plus_exclude(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    lines = {"README.md": {4}, "docs/guide.md": {4}}
    result = scan_paths([repo], root=repo, diff_lines=lines, exclude=["docs/"], store=store)
    assert {o.file for o in result.occurrences} == {"README.md"}


def test_severity_threshold_controls_blocking(tmp_path: Path, store) -> None:
    repo = _write_unverified_repo(tmp_path)
    # UNVERIFIED_COMMAND is a warning-severity finding.
    low = scan_paths([repo], root=repo, policy="block-unverified", severity_threshold="info", store=store)
    assert low.status == Status.UNVERIFIED
    assert low.exit_code == 2
    mid = scan_paths([repo], root=repo, policy="block-unverified", severity_threshold="warning", store=store)
    assert mid.exit_code == 2
    high = scan_paths([repo], root=repo, policy="block-unverified", severity_threshold="error", store=store)
    assert high.status == Status.UNVERIFIED
    assert high.exit_code == 0
    # Invalid commands have error-severity findings, so they still block at the highest threshold.
    bad = tmp_path / "bad"
    bad.mkdir()
    _write_repo(bad)
    invalid = scan_paths([bad], root=bad, policy="block-invalid", severity_threshold="error", store=store)
    assert invalid.exit_code == 1


# --------------------------------------------------------------------------- annotations


def test_github_escape_helpers() -> None:
    assert github_escape_data("a%b\nc\r") == "a%25b%0Ac%0D"
    assert github_escape_property("a,b:c%d\ne") == "a%2Cb%3Ac%25d%0Ae"


def test_render_annotations_for_real_scan(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    result = scan_paths([repo], root=repo, store=store)
    annotations = render_annotations(result)
    assert annotations, "expected at least one annotation"
    readme = [a for a in annotations if "file=README.md,line=4," in a]
    assert len(readme) == 1
    line = readme[0]
    assert line.startswith("::error file=README.md,line=4,col=1,title=CmdProof UNKNOWN_OPTION::")
    assert "Command: pytest --verbsoe" in line
    assert "Problem: unknown option '--verbsoe' for 'pytest'" in line
    assert "Suggested correction: pytest --verbose" in line
    assert "Evidence: Verified pytest 9.0.2 command specification" in line
    # The valid command on line 5 is not annotated.
    assert not any("line=5," in a for a in annotations)


def test_annotations_escape_untrusted_content(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    result = scan_paths([repo], root=repo, store=store)
    occ = next(o for o in result.occurrences if o.status == Status.INVALID)
    hostile = "pytest --verbsoe 100%\n::error::injected, x:y"
    tampered = result.model_copy(update={"occurrences": [occ.model_copy(update={"command": hostile})]})
    annotations = render_annotations(tampered)
    assert len(annotations) == 1
    line = annotations[0]
    assert "\n" not in line
    assert "100%25" in line
    assert line.startswith("::error file=README.md,line=4,")
    assert not line.startswith("::error::injected")
    # The command data stays after the single command separator; :: inside message data is inert.
    assert line.split("::", 2)[2].startswith("Command: pytest --verbsoe 100%25 ")


def test_annotations_threshold_and_unverified(tmp_path: Path, store) -> None:
    repo = _write_unverified_repo(tmp_path)
    result = scan_paths([repo], root=repo, store=store)
    low = render_annotations(result, threshold="warning")
    assert len(low) == 1 and low[0].startswith("::warning file=README.md,line=4,")
    assert render_annotations(result, threshold="error") == []


# --------------------------------------------------------------------------- markdown


def test_pr_comment_markdown_and_escaping(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    result = scan_paths([repo], root=repo, store=store)
    body = render_pr_comment(result)
    assert body.startswith(COMMENT_MARKER + "\n")
    assert body.count(COMMENT_MARKER) == 1
    assert "## CmdProof validation report" in body
    assert "`README.md`:4" in body
    assert "```bash\npytest --verbsoe\n```" in body
    assert "**Suggested correction:** `pytest --verbose`" in body
    assert "Verified pytest 9.0.2 command specification" in body
    assert "never executed" in body
    assert "blocking" in body
    assert "`README.md`:5" not in body  # valid line is not reported

    # Report-only mode is stated explicitly.
    warn = scan_paths([repo], root=repo, policy="warn", store=store)
    assert "report-only" in render_pr_comment(warn)

    # Untrusted text cannot reproduce the dedupe marker or inject markdown headings.
    occ = next(o for o in result.occurrences if o.status == Status.INVALID)
    hostile = f"pytest --verbsoe {COMMENT_MARKER}\n## Injected"
    tampered = result.model_copy(update={"occurrences": [occ.model_copy(update={"command": hostile})]})
    hostile_body = render_pr_comment(tampered)
    assert hostile_body.count(COMMENT_MARKER) == 1
    assert "[cmdproof-marker-removed]" in hostile_body
    # Newlines inside untrusted commands stay inside the fenced code block and cannot add headings.
    assert "```bash\npytest --verbsoe [cmdproof-marker-removed]\n## Injected\n```" in hostile_body
    outside_fences = []
    in_fence = False
    for ln in hostile_body.splitlines():
        if ln.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            outside_fences.append(ln)
    assert not any(ln.startswith("## Injected") for ln in outside_fences)


def test_job_summary_has_no_comment_marker(tmp_path: Path, store) -> None:
    repo = _write_repo(tmp_path)
    result = scan_paths([repo], root=repo, store=store)
    summary = render_job_summary(result)
    assert COMMENT_MARKER not in summary
    assert "## CmdProof scan summary" in summary
    assert "pytest --verbsoe" in summary
    assert summary.endswith("\n")


def test_append_job_summary(tmp_path: Path) -> None:
    target = tmp_path / "summary.md"
    target.write_text("existing\n", encoding="utf-8")
    assert append_job_summary("## Added\n", env={"GITHUB_STEP_SUMMARY": str(target)}) is True
    assert target.read_text(encoding="utf-8") == "existing\n## Added\n"
    assert append_job_summary("x", env={}) is False


# --------------------------------------------------------------------------- PR comment API


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict, dict | None]] = []

    def __call__(self, method, url, headers, payload):
        self.calls.append((method, url, headers, payload))
        return self.responses.pop(0)


def _body() -> str:
    return COMMENT_MARKER + "\n## CmdProof validation report\n"


def test_comment_create_when_absent() -> None:
    api = FakeTransport([(200, [{"id": 1, "body": "unrelated"}]), (201, {"id": 42})])
    outcome = post_or_update_pr_comment(
        _body(), token="tok", repo="owner/repo", pr_number=7, transport=api
    )
    assert isinstance(outcome, CommentOutcome)
    assert outcome.action == "created"
    assert outcome.comment_id == 42
    assert [c[0] for c in api.calls] == ["GET", "POST"]
    assert api.calls[1][1].endswith("/repos/owner/repo/issues/7/comments")
    assert api.calls[1][3] == {"body": _body()}
    assert api.calls[0][2]["Authorization"] == "Bearer tok"


def test_comment_updates_existing_marker_comment() -> None:
    existing = [{"id": 5, "body": "old body\n" + COMMENT_MARKER}, {"id": 6, "body": "other"}]
    api = FakeTransport([(200, existing), (200, {"id": 5})])
    outcome = post_or_update_pr_comment(_body(), token="tok", repo="owner/repo", pr_number=7, transport=api)
    assert outcome.action == "updated"
    assert outcome.comment_id == 5
    assert [c[0] for c in api.calls] == ["GET", "PATCH"]
    assert api.calls[1][1].endswith("/repos/owner/repo/issues/comments/5")


def test_comment_paginates_to_find_existing() -> None:
    page1 = [{"id": i, "body": "noise"} for i in range(100)]
    page2 = [{"id": 123, "body": COMMENT_MARKER}]
    api = FakeTransport([(200, page1), (200, page2), (200, {"id": 123})])
    outcome = post_or_update_pr_comment(_body(), token="tok", repo="owner/repo", pr_number=7, transport=api)
    assert outcome.action == "updated" and outcome.comment_id == 123
    assert api.calls[1][1].endswith("page=2")


@pytest.mark.parametrize("status", [401, 403, 404, 422])
def test_comment_permission_denied_is_skipped(status: int) -> None:
    api = FakeTransport([(status, {"message": "Resource not accessible by integration"})])
    outcome = post_or_update_pr_comment(_body(), token="tok", repo="owner/repo", pr_number=7, transport=api)
    assert outcome.action == "skipped"
    assert outcome.status_code == status
    assert "pull-requests: write" in outcome.detail
    assert [c[0] for c in api.calls] == ["GET"]


def test_comment_read_only_post_is_skipped() -> None:
    api = FakeTransport([(200, []), (403, {"message": "Resource not accessible by integration"})])
    outcome = post_or_update_pr_comment(_body(), token="tok", repo="owner/repo", pr_number=7, transport=api)
    assert outcome.action == "skipped"
    assert outcome.comment_id is None


def test_comment_network_error_is_reported_not_raised() -> None:
    def boom(*args, **kwargs):
        raise TimeoutError("timed out")

    outcome = post_or_update_pr_comment(_body(), token="tok", repo="owner/repo", pr_number=7, transport=boom)
    assert outcome.action == "failed"
    assert "TimeoutError" in outcome.detail


def test_comment_precondition_checks() -> None:
    no_token = post_or_update_pr_comment(_body(), token="", repo="o/r", pr_number=1, transport=FakeTransport([]))
    assert no_token.action == "skipped"
    bad_repo = post_or_update_pr_comment(_body(), token="t", repo="bad repo", pr_number=1, transport=FakeTransport([]))
    assert bad_repo.action == "skipped"
    no_pr = post_or_update_pr_comment(_body(), token="t", repo="o/r", pr_number=0, transport=FakeTransport([]))
    assert no_pr.action == "skipped"
    no_marker = post_or_update_pr_comment("no marker", token="t", repo="o/r", pr_number=1, transport=FakeTransport([]))
    assert no_marker.action == "failed"


def test_github_pr_number_from_event_file(tmp_path: Path) -> None:
    pr_event = tmp_path / "pr.json"
    pr_event.write_text(json.dumps({"number": 12, "pull_request": {"number": 12}}), encoding="utf-8")
    assert github_pr_number(pr_event) == 12
    push_event = tmp_path / "push.json"
    push_event.write_text(json.dumps({"before": "abc", "after": "def"}), encoding="utf-8")
    assert github_pr_number(push_event) is None
    assert github_pr_number(tmp_path / "missing.json") is None
