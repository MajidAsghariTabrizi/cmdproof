from __future__ import annotations

import pytest

from cmdproof.limits import MAX_ARG_LENGTH, MAX_ARGV_ITEMS, MAX_COMMAND_LENGTH
from cmdproof.parser import parse_argv, parse_command


@pytest.mark.parametrize(
    "command,expected_argv",
    [
        ("git status", ["git", "status"]),
        ("pytest -q", ["pytest", "-q"]),
        ("  pytest   -q   tests/  ", ["pytest", "-q", "tests/"]),
        ('git commit -m "fix the bug"', ["git", "commit", "-m", "fix the bug"]),
        ("git commit -m 'single quoted $HOME'", ["git", "commit", "-m", "single quoted $HOME"]),
        ('echo "escaped \\"quote\\""', ["echo", 'escaped "quote"']),
        ("echo a\\ b", ["echo", "a b"]),
        ("pytest --tb=short --color=yes", ["pytest", "--tb=short", "--color=yes"]),
        ("pytest tests/test_*.py", ["pytest", "tests/test_*.py"]),
        ("pytest tests/", ["pytest", "tests/"]),
        ("git log --grep='fix: thing'", ["git", "log", "--grep=fix: thing"]),
        ('git commit -m "multi word" --amend', ["git", "commit", "-m", "multi word", "--amend"]),
        ("pytest -k 'not slow'", ["pytest", "-k", "not slow"]),
        ("pytest -knot", ["pytest", "-knot"]),
        ("git status # trailing comment", ["git", "status"]),
        ('pytest --junit-xml="report file.xml"', ["pytest", "--junit-xml=report file.xml"]),
        ("pytest -k 'a \"b\" c'", ["pytest", "-k", 'a "b" c']),
        ('pytest -k "a \'b\' c"', ["pytest", "-k", "a 'b' c"]),
        ('python -c "print(1 + 2)"', ["python", "-c", "print(1 + 2)"]),
        ("docker run --rm alpine sh -c 'echo hi'", ["docker", "run", "--rm", "alpine", "sh", "-c", "echo hi"]),
        ("pytest --price=$10", ["pytest", "--price=$10"]),
        ('pytest -k "100% pass"', ["pytest", "-k", "100% pass"]),
        ("pytest ~/tests", ["pytest", "~/tests"]),
        ("pytest {a,b}", ["pytest", "{a,b}"]),
        ("pytest a#b", ["pytest", "a#b"]),
        # Double-quoted backslash before a non-special character is preserved (POSIX).
        ('echo "C:\\temp"', ["echo", "C:\\temp"]),
    ],
)
def test_parse_command_tokenises_simple_posix(command: str, expected_argv: list[str]) -> None:
    parsed = parse_command(command)
    assert parsed.issues == []
    assert parsed.argv == expected_argv


def test_env_assignments_are_extracted_and_not_part_of_argv() -> None:
    parsed = parse_command("FOO=bar BAZ=1 pytest -q")
    assert parsed.issues == []
    assert parsed.assignments == ["FOO=bar", "BAZ=1"]
    assert parsed.argv == ["pytest", "-q"]


def test_only_assignments_is_unsupported() -> None:
    parsed = parse_command("FOO=bar")
    assert not parsed.ok
    assert parsed.issues[0].code == "UNSUPPORTED_SYNTAX"
    assert "no executable" in parsed.issues[0].message


@pytest.mark.parametrize(
    "command",
    [
        "git status && git add .",
        "git status || true",
        "git status; git add .",
        "git status | cat",
        "git status &",
        "git status > out.txt",
        "git status >> out.txt",
        "git status < in.txt",
        "pytest $(echo hi)",
        "pytest `echo hi`",
        "pytest $HOME",
        "pytest ${HOME}",
        'pytest "$(echo hi)"',
        'pytest "${HOME}"',
        "pytest `whoami`",
        "(cd repo && git status)",
        "git status\ngit add .",
        "git status\r\ngit add .",
        "",
        "   ",
        "pytest 'unterminated",
        'pytest "unterminated',
        "pytest trailing\\",
        "pytest \x00 --verbose",
        "pytest --verbose \x07",
        "pytest $((1+2))",
    ],
)
def test_unsupported_syntax_is_explicitly_rejected(command: str) -> None:
    parsed = parse_command(command)
    assert not parsed.ok, f"{command!r} should be rejected"
    assert parsed.issues[0].code == "UNSUPPORTED_SYNTAX"


def test_overlong_command_is_rejected() -> None:
    parsed = parse_command("pytest " + "a" * (MAX_COMMAND_LENGTH + 10))
    assert not parsed.ok
    assert "maximum length" in parsed.issues[0].message


def test_overlong_argument_is_rejected() -> None:
    parsed = parse_command("pytest --grep=" + "a" * (MAX_ARG_LENGTH + 1))
    assert not parsed.ok
    assert "maximum length" in parsed.issues[0].message


def test_unsupported_shell_is_reported() -> None:
    parsed = parse_command("Get-ChildItem", shell="powershell")
    assert not parsed.ok
    assert "not supported" in parsed.issues[0].message


def test_shlex_style_quotes_inside_argument_are_preserved() -> None:
    parsed = parse_command('gh pr create --title "Fix: \\"quoted\\" title"')
    assert parsed.ok
    assert parsed.argv[-1] == 'Fix: "quoted" title'


def test_parse_argv_direct() -> None:
    parsed = parse_argv(["pytest", "--verbose", "tests/"])
    assert parsed.ok
    assert parsed.argv == ["pytest", "--verbose", "tests/"]
    assert parsed.mode == "argv"


def test_parse_argv_rejects_string() -> None:
    parsed = parse_argv("pytest --verbose")  # type: ignore[arg-type]
    assert not parsed.ok


def test_parse_argv_rejects_empty_and_non_string_items() -> None:
    assert not parse_argv([]).ok
    assert not parse_argv(["pytest", 1]).ok  # type: ignore[list-item]


def test_parse_argv_rejects_null_bytes_and_newlines() -> None:
    assert not parse_argv(["pytest", "a\x00b"]).ok
    assert not parse_argv(["pytest", "a\nb"]).ok


def test_parse_argv_limits() -> None:
    too_many = ["pytest"] + ["--verbose"] * (MAX_ARGV_ITEMS + 1)
    assert not parse_argv(too_many).ok
    too_long = ["pytest", "x" * (MAX_ARG_LENGTH + 1)]
    assert not parse_argv(too_long).ok


def test_parse_argv_accepts_windows_paths_and_spaces() -> None:
    parsed = parse_argv(["C:\\Program Files\\Git\\cmd\\git.exe", "status"])
    assert parsed.ok
    assert parsed.argv[0] == "C:\\Program Files\\Git\\cmd\\git.exe"


def test_parse_command_accepts_windows_path_as_quoted_executable() -> None:
    parsed = parse_command("'C:\\Program Files\\Git\\cmd\\git.exe' status")
    assert parsed.ok
    assert parsed.argv == ["C:\\Program Files\\Git\\cmd\\git.exe", "status"]


def test_parse_command_does_not_execute_anything() -> None:
    # Pure parsing: a non-existent executable with command-substitution-like text
    # must never be launched.
    parsed = parse_command("nonexistent-binary-xyz --flag")
    assert parsed.ok
    assert parsed.argv[0] == "nonexistent-binary-xyz"
