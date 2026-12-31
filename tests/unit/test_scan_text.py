from __future__ import annotations

import pytest

from cmdproof import scan_text
from cmdproof.models import Status
from cmdproof.registry import get_default_store
from cmdproof.scanner import scan_script_file

README = """# Demo

Run tests:

```bash
pytest --verbsoe
pytest --verbose
```

```bash
docker image --platform=linux/amd64 --force alpine
mytool --fast
echo hello
```
"""


def test_scan_text_markdown_extracts_and_validates_without_execution() -> None:
    result = scan_text(README, filename="README.md", policy="warn")
    assert result.original_commands_executed is False
    assert result.files_scanned == 1
    assert result.root == "README.md"
    assert result.status == Status.INVALID
    # warn policy never fails a build
    assert result.exit_code == 0
    by_cmd = {o.command: o for o in result.occurrences}
    assert by_cmd["pytest --verbsoe"].status == Status.INVALID
    assert by_cmd["pytest --verbose"].status == Status.VALID
    assert by_cmd["docker image --platform=linux/amd64 --force alpine"].status == Status.INVALID
    assert by_cmd["mytool --fast"].status == Status.UNVERIFIED
    assert result.counts["valid"] == 1
    assert result.counts["invalid"] == 2
    assert result.counts["unverified"] == 1
    assert result.counts["skipped_builtin"] == 1  # echo


def test_scan_text_blocking_policy_sets_exit_code() -> None:
    result = scan_text("```bash\npytest --verbsoe\n```\n", filename="README.md", policy="block-invalid")
    assert result.status == Status.INVALID
    assert result.exit_code == 1
    clean = scan_text("```bash\npytest --verbose\n```\n", filename="README.md", policy="block-invalid")
    assert clean.exit_code == 0


def test_scan_text_matches_file_scanner(tmp_path) -> None:
    path = tmp_path / "README.md"
    path.write_text(README, encoding="utf-8")
    from_file = scan_script_file(path, workspace_root=tmp_path, policy="warn")
    from_text = scan_text(README, filename="README.md", policy="warn")
    assert [(o.line, o.command, o.status) for o in from_text.occurrences] == [
        (o.line, o.command, o.status) for o in from_file.occurrences
    ]
    assert from_text.counts == from_file.counts


def test_scan_text_supports_shell_and_github_actions() -> None:
    shell = scan_text("#!/usr/bin/env bash\npytest --verbsoe\n", filename="scripts/test.sh", policy="warn")
    assert shell.status == Status.INVALID
    assert shell.occurrences[0].source == "shell"

    workflow = """name: CI
on: push
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: pytest --verbsoe
"""
    gh = scan_text(workflow, filename=".github/workflows/ci.yml", policy="warn")
    assert gh.status == Status.INVALID
    assert gh.occurrences[0].command == "pytest --verbsoe"


def test_scan_text_skips_placeholders_and_handles_pytest_plugin_context() -> None:
    placeholder = scan_text("```bash\nmytool {{path/to/file}}\n```\n", filename="README.md")
    assert placeholder.occurrences[0].skipped_reason == "placeholder-template"
    assert placeholder.counts["skipped_placeholder"] == 1

    plugin_doc = """# Plugin docs
pytest_addoption registers project flags.
```bash
pytest --my-plugin-flag
```
"""
    with_ctx = scan_text(plugin_doc, filename="README.md", extension_context=None)
    assert with_ctx.status == Status.UNVERIFIED
    without_ctx = scan_text("```bash\npytest --my-plugin-flag\n```\n", filename="README.md", extension_context=False)
    assert without_ctx.status == Status.INVALID


def test_scan_text_rejects_unknown_type_and_bad_policy() -> None:
    with pytest.raises(ValueError, match="unsupported file type"):
        scan_text("hello", filename="notes.unknown")
    with pytest.raises(ValueError, match="unknown policy"):
        scan_text("```bash\npytest --verbose\n```\n", filename="README.md", policy="strict")
    assert get_default_store() is not None
