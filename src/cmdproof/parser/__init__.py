"""Static command parsing (no shell execution)."""

from cmdproof.parser.shell import ParsedCommand, ParseIssue, parse_argv, parse_command

__all__ = ["ParseIssue", "ParsedCommand", "parse_argv", "parse_command"]
