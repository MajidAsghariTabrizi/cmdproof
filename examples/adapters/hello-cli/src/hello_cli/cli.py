"""The real CLI that the example adapter describes."""

from __future__ import annotations

import argparse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hello-cli", allow_abbrev=False)
    subparsers = parser.add_subparsers(dest="command", required=True)
    greet = subparsers.add_parser("greet", help="Print a greeting", allow_abbrev=False)
    greet.add_argument("--name", default="world", help="Name to greet")
    greet.add_argument("--shout", action="store_true", help="Print in uppercase")
    args = parser.parse_args(argv)

    greeting = f"Hello, {args.name}!"
    print(greeting.upper() if args.shout else greeting)
    return 0
