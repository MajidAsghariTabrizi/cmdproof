"""Smoke tests for an installed example adapter (no network or mocks)."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from importlib.metadata import entry_points

from hello_cli.cli import main

from cmdproof import list_supported_commands, validate_command
from cmdproof.models import FindingCode, Status


class InstalledAdapterTest(unittest.TestCase):
    def test_discovery(self) -> None:
        registered = entry_points(group="cmdproof.adapters", name="hello-cli")
        self.assertEqual(len(registered), 1)
        self.assertEqual(next(iter(registered)).value, "hello_cli.adapters")
        supported = {command.name: command for command in list_supported_commands()}
        self.assertIn("hello-cli", supported)
        self.assertEqual(supported["hello-cli"].version_tested, "0.1.0")

    def test_valid_greeting(self) -> None:
        result = validate_command("hello-cli greet --name x --shout")
        self.assertEqual(result.status, Status.VALID)
        self.assertFalse(result.original_command_executed)
        self.assertIsNotNone(result.spec)
        self.assertEqual(result.spec.source, "plugin")

    def test_unknown_flag(self) -> None:
        result = validate_command("hello-cli greet --nmae x")
        self.assertEqual(result.status, Status.INVALID)
        self.assertIn(FindingCode.UNKNOWN_OPTION, [finding.code for finding in result.findings])
        self.assertFalse(result.original_command_executed)

    def test_missing_name_value(self) -> None:
        result = validate_command("hello-cli greet --name")
        self.assertEqual(result.status, Status.INVALID)
        self.assertIn(FindingCode.MISSING_OPTION_VALUE, [finding.code for finding in result.findings])

    def test_real_greeting(self) -> None:
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["greet", "--name", "x", "--shout"]), 0)
        self.assertEqual(output.getvalue(), "HELLO, X!\n")


if __name__ == "__main__":
    unittest.main()
