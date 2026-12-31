"""Static parsers for command input.

Two input modes exist:

``posix``
    A *simple* POSIX-style command line is tokenised without ever invoking a
    shell. Quotes and backslash escapes are honoured. Shell syntax that would
    change how a command is executed (pipelines, lists, redirections, command
    substitution, variable expansion, subshells, multi-line input) is reported
    as an explicit issue instead of being silently discarded.

``argv``
    A structured argument vector is validated as-is.

Nothing in this module executes, evaluates or expands anything.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Sequence

from cmdproof.limits import MAX_ARG_LENGTH, MAX_ARGV_ITEMS, MAX_COMMAND_LENGTH

_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_UNSUPPORTED_CHARS = {
    "|": "pipeline",
    "&": "command chaining or background execution",
    ";": "command chaining",
    "<": "input redirection",
    ">": "output redirection",
    "(": "subshell or grouping",
    ")": "subshell or grouping",
    "`": "command substitution",
}


@dataclass(frozen=True)
class ParseIssue:
    """A reason the input could not be statically parsed."""

    code: Literal["UNSUPPORTED_SYNTAX"]
    message: str
    token: str | None = None


@dataclass
class ParsedCommand:
    """Outcome of parsing a command string or argv vector."""

    argv: list[str] = field(default_factory=list)
    assignments: list[str] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)
    mode: Literal["posix", "argv"] = "posix"

    @property
    def ok(self) -> bool:
        return not self.issues


def _issue(message: str, token: str | None = None) -> ParsedCommand:
    return ParsedCommand(issues=[ParseIssue(code="UNSUPPORTED_SYNTAX", message=message, token=token)])


def _expansion_at(text: str, i: int) -> bool:
    """Return True when ``$`` at index ``i`` starts a shell expansion."""
    if i + 1 >= len(text):
        return False
    nxt = text[i + 1]
    if nxt in "({":
        return True
    return nxt.isalpha() or nxt == "_"


def parse_command(command: str, *, shell: str = "posix") -> ParsedCommand:
    """Tokenise a simple POSIX-style command string without executing it.

    ``shell`` must be ``"posix"``. Other shells are not supported by this
    parser; callers should pass a structured argv instead.
    """
    if shell != "posix":
        return _issue(
            f"shell {shell!r} is not supported; CmdProof v0.1 parses simple POSIX commands only",
            token=shell,
        )
    if not isinstance(command, str):
        return _issue("command must be a string")
    if len(command) > MAX_COMMAND_LENGTH:
        return _issue(f"command exceeds the maximum length of {MAX_COMMAND_LENGTH} characters")
    if "\x00" in command:
        return _issue("command contains a null byte")
    if "\n" in command or "\r" in command:
        return _issue("multi-line commands are not supported")
    if re.search(r"(^|\s)--%(\s|$)", command):
        return _issue(
            "unsupported shell syntax: the PowerShell stop-parsing token '--%' is not part of POSIX shell syntax",
            token="--%",
        )
    placeholder = re.search(r"\{\{[^{}]+\}\}", command)
    if placeholder:
        return _issue(
            "documentation template placeholder is not a runnable command "
            f"({placeholder.group(0)}); replace placeholders with real values before validating",
            token=placeholder.group(0),
        )

    tokens: list[str] = []
    buf: list[str] = []
    in_token = False
    i = 0
    n = len(command)

    def flush() -> None:
        nonlocal buf, in_token
        if in_token:
            tokens.append("".join(buf))
            buf = []
            in_token = False

    while i < n:
        ch = command[i]
        if ch in " \t":
            flush()
            i += 1
            continue
        if ch == "#" and not in_token:
            # Comment starts at a word boundary.
            break
        if ch in _UNSUPPORTED_CHARS:
            tok = "".join(buf) or ch
            return _issue(
                f"unsupported shell syntax: {_UNSUPPORTED_CHARS[ch]} ({ch!r}) is not parsed; "
                "validate one simple command at a time",
                token=tok,
            )
        if ord(ch) < 32:
            return _issue("command contains an unsupported control character")
        if ch == "'":
            in_token = True
            end = command.find("'", i + 1)
            if end == -1:
                return _issue("unterminated single quote", token="".join(buf) + command[i:])
            buf.append(command[i + 1 : end])
            i = end + 1
            continue
        if ch == '"':
            in_token = True
            j = i + 1
            closed = False
            while j < n:
                c = command[j]
                if c == '"':
                    closed = True
                    j += 1
                    break
                if c == "\\":
                    if j + 1 >= n:
                        return _issue("dangling backslash inside double quotes", token="".join(buf))
                    nxt = command[j + 1]
                    if nxt in '"\\$`':
                        buf.append(nxt)
                    else:
                        buf.append("\\")
                        buf.append(nxt)
                    j += 2
                    continue
                if c == "`":
                    return _issue(
                        "unsupported shell syntax: command substitution with backticks",
                        token="".join(buf) + "`",
                    )
                if c == "$" and _expansion_at(command, j):
                    return _issue(
                        "unsupported shell syntax: variable or command expansion inside double quotes",
                        token="".join(buf) + command[j : j + 2],
                    )
                buf.append(c)
                j += 1
            if not closed:
                return _issue("unterminated double quote", token='"' + "".join(buf))
            i = j
            continue
        if ch == "\\":
            if i + 1 >= n:
                return _issue("trailing backslash at end of command", token="".join(buf) + "\\")
            in_token = True
            buf.append(command[i + 1])
            i += 2
            continue
        if ch == "$" and _expansion_at(command, i):
            return _issue(
                "unsupported shell syntax: variable or command expansion",
                token="".join(buf) + command[i : i + 2],
            )
        in_token = True
        buf.append(ch)
        i += 1

    flush()

    if not tokens:
        return _issue("empty command")

    assignments: list[str] = []
    while tokens and _ASSIGNMENT_RE.match(tokens[0]):
        assignments.append(tokens.pop(0))
    if not tokens:
        return _issue("no executable found; only environment assignments were provided")

    for tok in tokens:
        if len(tok) > MAX_ARG_LENGTH:
            return _issue(f"argument exceeds the maximum length of {MAX_ARG_LENGTH} characters")

    return ParsedCommand(argv=tokens, assignments=assignments, mode="posix")


def parse_argv(argv: Sequence[str]) -> ParsedCommand:
    """Validate a structured argv vector without any shell parsing."""
    if isinstance(argv, (str, bytes)):
        return _issue("argv must be a list of strings, not a single string")
    try:
        items = list(argv)
    except TypeError:
        return _issue("argv must be an iterable of strings")
    if len(items) > MAX_ARGV_ITEMS:
        return _issue(f"argv exceeds the maximum of {MAX_ARGV_ITEMS} items")
    clean: list[str] = []
    for idx, item in enumerate(items):
        if not isinstance(item, str):
            return _issue(f"argv item {idx} is not a string")
        if "\x00" in item:
            return _issue("argument contains a null byte")
        if len(item) > MAX_ARG_LENGTH:
            return _issue(f"argument {idx} exceeds the maximum length of {MAX_ARG_LENGTH} characters")
        if "\n" in item or "\r" in item:
            # Newlines inside structured argv are data, not command separators,
            # but they are almost always a sign of injection attempts.
            return _issue("argument contains a line break; structured argv items must be single-line")
        clean.append(item)
    if not clean:
        return _issue("empty argv")
    return ParsedCommand(argv=clean, assignments=[], mode="argv")
