"""CmdProof command line interface.

Exit codes (stable contract):
    0  VALID / success
    1  INVALID (or blocking findings under the active policy)
    2  UNVERIFIED or UNSUPPORTED (or blocked by block-unverified policy)
    3  internal error / usage problem
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from cmdproof._version import __version__
from cmdproof.api import explain_finding, list_supported_commands, scan_paths, validate_argv, validate_command
from cmdproof.changed import parse_added_lines
from cmdproof.github_report import (
    append_job_summary,
    github_pr_number,
    post_or_update_pr_comment,
    render_annotations,
    render_job_summary,
    render_pr_comment,
)
from cmdproof.models import ADAPTER_VERSION, Status, ValidationResult
from cmdproof.output import (
    render_json,
    render_sarif_result,
    render_sarif_scan,
    render_scan_text,
    render_text,
)
from cmdproof.preflight import HARNESS_IDS, plan_command
from cmdproof.preflight.render import render_preflight_text
from cmdproof.registry import cache_info, clear_cache, default_cache_dir, get_default_store

EXIT_VALID = 0
EXIT_INVALID = 1
EXIT_UNVERIFIED = 2
EXIT_INTERNAL = 3
EXIT_CODES_HELP = "exit codes: 0 VALID, 1 INVALID, 2 UNVERIFIED/UNSUPPORTED, 3 internal error"


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # pragma: no cover - argparse plumbing
        self.print_usage(sys.stderr)
        self.exit(EXIT_INTERNAL, f"{self.prog}: error: {message}\n")


def _color_enabled(args: argparse.Namespace) -> bool:
    if getattr(args, "no_color", False):
        return False
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


def _status_exit(result: ValidationResult) -> int:
    if result.status == Status.VALID:
        return EXIT_VALID
    if result.status == Status.INVALID:
        return EXIT_INVALID
    return EXIT_UNVERIFIED


def _reconfigure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="cmdproof",
        description="CmdProof — a type checker for terminal commands. Validate CLI commands before they are executed.",
        epilog=EXIT_CODES_HELP,
    )
    parser.add_argument("--version", action="version", version=f"cmdproof {__version__}")
    sub = parser.add_subparsers(dest="command_name", metavar="<command>")

    # check -----------------------------------------------------------------
    p = sub.add_parser("check", help="Validate a command string without executing it")
    p.add_argument("command", help="Command string to validate (quote it)")
    p.add_argument("--format", choices=["text", "json", "sarif"], default="text")
    p.add_argument("--shell", default="posix", choices=["posix"], help="Shell syntax family (posix only in v0.1)")
    p.add_argument("--target-version", default=os.environ.get("CMDPROOF_TARGET_VERSION"))
    p.add_argument("--no-color", action="store_true")
    p.add_argument(
        "--extension-context",
        action="store_true",
        help="Treat unknown options of plugin-capable tools (e.g. pytest) as UNVERIFIED plugin options instead of INVALID",
    )

    # check-argv ------------------------------------------------------------
    p = sub.add_parser("check-argv", help="Validate a structured argv vector (use -- before the command)")
    p.add_argument("argv", nargs=argparse.REMAINDER, help="argv tokens, e.g. -- pytest --verbose tests/")
    p.add_argument("--format", choices=["text", "json", "sarif"], default="text")
    p.add_argument("--target-version", default=os.environ.get("CMDPROOF_TARGET_VERSION"))
    p.add_argument("--no-color", action="store_true")

    # preflight ---------------------------------------------------------------
    p = sub.add_parser(
        "preflight",
        help="Static execution preflight profile for an AI coding harness (never executes or approves)",
    )
    p.add_argument("command", help="Command string to analyze (quote it)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("--shell", default="posix", choices=["posix"], help="Shell syntax family (posix only)")
    p.add_argument(
        "--harness",
        choices=["generic", *HARNESS_IDS],
        default=None,
        help="Optional harness guidance profile (guidance only; never enforcement)",
    )
    p.add_argument(
        "--context",
        default=None,
        metavar="DIR",
        help="Optional directory with allowlisted read-only project context (package.json, pyproject.toml, compose files, Makefile)",
    )
    p.add_argument("--target-version", default=os.environ.get("CMDPROOF_TARGET_VERSION"))
    p.add_argument("--no-color", action="store_true")

    # scan ------------------------------------------------------------------
    p = sub.add_parser("scan", help="Scan files/directories for CLI commands without executing them")
    p.add_argument("paths", nargs="*", default=["."], help="Files or directories to scan (default: .)")
    p.add_argument("--format", choices=["text", "json", "sarif", "markdown"], default="text")
    p.add_argument(
        "--policy",
        choices=["off", "warn", "block-invalid", "block-unverified"],
        default=os.environ.get("CMDPROOF_POLICY", "block-invalid"),
    )
    p.add_argument("--root", default=None, help="Workspace root; paths outside it are skipped")
    p.add_argument("--target-version", default=os.environ.get("CMDPROOF_TARGET_VERSION"))
    p.add_argument("--include-builtins", action="store_true", help="List skipped shell builtins/utilities")
    p.add_argument(
        "--extension-context",
        action="store_true",
        default=None,
        help="Force plugin/extension-aware validation for plugin-capable tools (default: auto-detect from repository files)",
    )
    p.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="Exclude repo-relative paths matching this gitignore-like glob (repeatable)",
    )
    p.add_argument(
        "--diff-file",
        default=None,
        metavar="PATH",
        help="Unified diff (e.g. git diff --unified=0) limiting the scan to added lines; use '-' for stdin",
    )
    p.add_argument(
        "--severity-threshold",
        choices=["info", "warning", "error"],
        default="info",
        help="Minimum finding severity that counts toward blocking and GitHub reports (default: info)",
    )
    p.add_argument(
        "--github-annotations",
        action="store_true",
        help="Emit GitHub Actions workflow annotations (printed to stderr when --format is not text)",
    )
    p.add_argument(
        "--github-summary",
        action="store_true",
        help="Append a Markdown job summary to $GITHUB_STEP_SUMMARY",
    )
    p.add_argument(
        "--github-comment",
        action="store_true",
        help="Opt-in: create/update a pull request comment using GITHUB_TOKEN and GITHUB_REPOSITORY",
    )
    p.add_argument("--pr", type=int, default=None, help="Pull request number for --github-comment (default: from GITHUB_EVENT_PATH)")
    p.add_argument("--no-color", action="store_true")

    # list ------------------------------------------------------------------
    p = sub.add_parser("list", help="List supported executables and specifications")
    p.add_argument("--format", choices=["text", "json"], default="text")

    # inspect ---------------------------------------------------------------
    p = sub.add_parser("inspect", help="Inspect an adapter specification")
    p.add_argument("name")
    p.add_argument("--format", choices=["text", "json"], default="text")

    # specs -----------------------------------------------------------------
    p_specs = sub.add_parser("specs", help="Manage command specifications")
    specs_sub = p_specs.add_subparsers(dest="specs_command", metavar="<action>")
    p = specs_sub.add_parser("refresh", help="Explicitly probe an allowlisted CLI's help output and cache a local spec")
    p.add_argument("name")
    p.add_argument("--allow-help-probe", action="store_true", help="Required: explicitly enables Mode B help probing")
    p.add_argument("--timeout", type=float, default=None)
    p.add_argument("--format", choices=["text", "json"], default="text")

    # cache -----------------------------------------------------------------
    p_cache = sub.add_parser("cache", help="Inspect or clear the CmdProof cache")
    cache_sub = p_cache.add_subparsers(dest="cache_command", metavar="<action>")
    p = cache_sub.add_parser("info", help="Show cache location and size")
    p.add_argument("--format", choices=["text", "json"], default="text")
    cache_sub.add_parser("path", help="Print the cache directory")
    cache_sub.add_parser("clear", help="Remove cached specifications and versions")

    # explain ---------------------------------------------------------------
    p = sub.add_parser("explain", help="Explain a finding code, optionally with a command for context")
    p.add_argument("code")
    p.add_argument("--command", default=None)
    p.add_argument("--target-version", default=None)
    p.add_argument("--format", choices=["text", "json"], default="text")

    # mcp -------------------------------------------------------------------
    p_mcp = sub.add_parser("mcp", help="Model Context Protocol server")
    mcp_sub = p_mcp.add_subparsers(dest="mcp_command", metavar="<action>")
    p = mcp_sub.add_parser("serve", help="Serve CmdProof over MCP")
    p.add_argument("--transport", choices=["stdio"], default="stdio")
    p.add_argument("--workspace-root", default=os.environ.get("CMDPROOF_WORKSPACE_ROOT") or os.getcwd())

    # hook ------------------------------------------------------------------
    p = sub.add_parser("hook", help="Native pre-execution hook handlers (read hook JSON from stdin)")
    p.add_argument("harness", choices=["claude-code", "codex", "pre-tool-use"], help="Hook payload flavour")
    p.add_argument("--harness", dest="harness_opt", choices=["claude-code", "codex"], default=None)
    p.add_argument("--policy", choices=["off", "warn", "block-invalid", "block-unverified"],
                   default=os.environ.get("CMDPROOF_HOOK_POLICY", "block-invalid"))
    p.add_argument("--target-version", default=os.environ.get("CMDPROOF_TARGET_VERSION"))

    # init ------------------------------------------------------------------
    p = sub.add_parser("init", help="Guided setup: detect harnesses and write configs (with diff + backup + confirmation)")
    p.add_argument("--harness", action="append", choices=["claude-code", "codex", "cursor", "gemini-cli", "vscode", "all"],
                   help="Harness to configure (repeatable). Default: auto-detected")
    p.add_argument("--scope", choices=["project", "user"], default="project")
    p.add_argument("--dry-run", action="store_true", help="Show diffs only; write nothing")
    p.add_argument("--yes", action="store_true", help="Do not ask for confirmation (still backs up existing files)")
    p.add_argument("--list", action="store_true", help="List harnesses and whether they were detected")

    sub.add_parser("version", help="Print the CmdProof version")
    return parser


# ---------------------------------------------------------------------------
# command handlers
# ---------------------------------------------------------------------------


def _cmd_check(args: argparse.Namespace) -> int:
    result = validate_command(
        args.command,
        shell=args.shell,
        target_version=args.target_version,
        extension_context=bool(getattr(args, "extension_context", False)),
    )
    if args.format == "json":
        print(render_json(result))
    elif args.format == "sarif":
        print(render_sarif_result(result))
    else:
        print(render_text(result, color=_color_enabled(args)))
    return _status_exit(result)


def _cmd_check_argv(args: argparse.Namespace) -> int:
    argv = list(args.argv)
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        print("cmdproof check-argv: no argv given; usage: cmdproof check-argv -- pytest --verbose tests/", file=sys.stderr)
        return EXIT_INTERNAL
    result = validate_argv(argv, target_version=args.target_version)
    if args.format == "json":
        print(render_json(result))
    elif args.format == "sarif":
        print(render_sarif_result(result))
    else:
        print(render_text(result, color=_color_enabled(args)))
    return _status_exit(result)


def _cmd_preflight(args: argparse.Namespace) -> int:
    try:
        result = plan_command(
            args.command,
            shell=args.shell,
            harness=None if args.harness in (None, "generic") else args.harness,
            context=args.context,
            target_version=args.target_version,
        )
    except ValueError as exc:
        print(f"cmdproof preflight: {exc}", file=sys.stderr)
        return EXIT_INTERNAL
    if args.format == "json":
        print(render_json(result))
    else:
        print(render_preflight_text(result))
    # Exit code mirrors command validity only; execution risks never authorize or block execution.
    return _status_exit(result.command_validity)


def _cmd_scan(args: argparse.Namespace) -> int:
    changed_lines: dict[str, set[int]] | None = None
    if args.diff_file:
        try:
            if args.diff_file == "-":
                diff_text = sys.stdin.read()
            else:
                diff_text = Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"cmdproof scan: cannot read diff file: {exc}", file=sys.stderr)
            return EXIT_INTERNAL
        changed_lines = parse_added_lines(diff_text)
    try:
        result = scan_paths(
            args.paths,
            root=args.root,
            policy=args.policy,
            target_version=args.target_version,
            include_builtins=args.include_builtins,
            exclude=args.exclude,
            diff_lines=changed_lines,
            severity_threshold=args.severity_threshold,
            extension_context=args.extension_context,
        )
    except ValueError as exc:
        print(f"cmdproof scan: {exc}", file=sys.stderr)
        return EXIT_INTERNAL
    if args.format == "json":
        print(render_json(result))
    elif args.format == "sarif":
        print(render_sarif_scan(result))
    elif args.format == "markdown":
        print(render_job_summary(result, threshold=args.severity_threshold), end="")
    else:
        print(render_scan_text(result, color=_color_enabled(args)))

    if args.github_annotations:
        annotations = render_annotations(result, threshold=args.severity_threshold)
        stream = sys.stdout if args.format == "text" else sys.stderr
        for line in annotations:
            print(line, file=stream)
    if args.github_summary:
        summary = render_job_summary(result, threshold=args.severity_threshold)
        if append_job_summary(summary):
            print("CmdProof: job summary appended to GITHUB_STEP_SUMMARY", file=sys.stderr)
        else:
            print("CmdProof: --github-summary requested but GITHUB_STEP_SUMMARY is not set; summary skipped", file=sys.stderr)
    if args.github_comment:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        pr_number = args.pr if args.pr is not None else github_pr_number()
        body = render_pr_comment(result, threshold=args.severity_threshold)
        outcome = post_or_update_pr_comment(
            body,
            token=token,
            repo=repo,
            pr_number=pr_number if pr_number is not None else 0,
            api_url=os.environ.get("GITHUB_API_URL", "https://api.github.com"),
        )
        print(f"CmdProof: PR comment {outcome.action}: {outcome.detail}", file=sys.stderr)
    return result.exit_code


def _cmd_list(args: argparse.Namespace) -> int:
    commands = list_supported_commands()
    if args.format == "json":
        payload = {
            "schema_version": "1",
            "tool_version": __version__,
            "commands": [c.model_dump(mode="json") for c in commands],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return EXIT_VALID
    print(f"CmdProof {__version__} — supported executables ({len(commands)})")
    print()
    print(f"{'NAME':10} {'TESTED':10} {'RANGE':14} {'SUBS':>5} {'OPTIONS':>8}  DESCRIPTION")
    for c in commands:
        print(
            f"{c.name:10} {c.version_tested:10} {c.version_range:14} {len(c.subcommands):>5} {c.option_count:>8}  {c.description[:60]}"
        )
    print()
    print("Run 'cmdproof inspect <name>' for details. Unknown CLIs return UNVERIFIED; CmdProof never guesses.")
    return EXIT_VALID


def _count_options_tree(spec_dict: dict[str, Any]) -> tuple[int, int]:
    opts = len(spec_dict.get("global_options", []))
    leaves = 0 if spec_dict.get("subcommands") else 1

    def walk(sub: dict[str, Any]) -> None:
        nonlocal opts, leaves
        opts += len(sub.get("options", []))
        subs = sub.get("subcommands", {})
        if not subs:
            leaves += 1
        for child in subs.values():
            walk(child)

    for sub in spec_dict.get("subcommands", {}).values():
        walk(sub)
    return opts, leaves


def _cmd_inspect(args: argparse.Namespace) -> int:
    store = get_default_store()
    resolved = store.resolve(args.name)
    if resolved is None:
        print(f"cmdproof inspect: no specification found for '{args.name}'", file=sys.stderr)
        print("Run 'cmdproof list' to see supported executables.", file=sys.stderr)
        return EXIT_UNVERIFIED
    spec = resolved.spec
    if args.format == "json":
        payload = {
            "kind": resolved.kind,
            "spec_path": str(resolved.path) if resolved.path else None,
            "spec": spec.model_dump(mode="json", exclude_none=True),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return EXIT_VALID
    total_opts, leaves = _count_options_tree(spec.model_dump(mode="json"))
    print(f"{spec.name} {spec.version_tested}")
    print(f"  executable:   {spec.executable}")
    if spec.aliases:
        print(f"  aliases:      {', '.join(spec.aliases)}")
    print(f"  description:  {spec.description}")
    print(f"  version:      tested {spec.version_tested} (range {spec.version_range})")
    print(f"  source:       {spec.source.type} — confidence {spec.confidence.value}")
    if spec.source.references:
        print(f"  references:   {', '.join(spec.source.references)}")
    if spec.source.snapshot:
        print(f"  snapshot:     {spec.source.snapshot}")
    print(f"  verified:     {spec.source.verified_at or 'n/a'} against {spec.source.verified_version or 'n/a'}")
    print(f"  coverage:     {len(spec.subcommands)} root subcommands, {leaves} leaf commands, {total_opts} option entries")
    print(f"  loaded from:  {resolved.kind} ({resolved.path})")
    if spec.source.notes:
        print(f"  notes:        {spec.source.notes}")
    if spec.subcommands:
        print()
        print("  Subcommands:")
        for name in sorted(spec.subcommands):
            sub = spec.subcommands[name]
            nested = f" ({len(sub.subcommands)} subcommands)" if sub.subcommands else ""
            flags = " [opaque]" if sub.opaque else ""
            print(f"    {name:16} {len(sub.options):3} opts{nested}{flags}  {sub.description[:70]}")
    return EXIT_VALID


def _cmd_specs(args: argparse.Namespace) -> int:
    if args.specs_command != "refresh":
        print("usage: cmdproof specs refresh <tool> --allow-help-probe", file=sys.stderr)
        return EXIT_INTERNAL
    if not args.allow_help_probe:
        print(
            "cmdproof specs refresh: refusing to execute anything without --allow-help-probe.\n"
            "Mode B help probing is explicit and restricted to the trusted allowlist.",
            file=sys.stderr,
        )
        return EXIT_UNVERIFIED
    try:
        from cmdproof.probe import probe_tool
    except Exception as exc:  # pragma: no cover
        print(f"cmdproof specs refresh: probe module unavailable: {exc}", file=sys.stderr)
        return EXIT_INTERNAL
    try:
        result = probe_tool(args.name, timeout=args.timeout or 5.0)
    except ValueError as exc:
        print(f"cmdproof specs refresh: {exc}", file=sys.stderr)
        return EXIT_UNVERIFIED
    if args.format == "json":
        payload = {
            "tool": result.tool,
            "ok": result.ok,
            "executable": result.executable,
            "executable_path": result.executable_path,
            "version": result.version,
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "truncated": result.truncated,
            "new_options": result.new_options,
            "cached_spec_path": result.cached_spec_path,
            "duration_ms": result.duration_ms,
            "message": result.message,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        if not result.ok:
            print(f"Help probe failed: {result.message}", file=sys.stderr)
        else:
            print(f"CmdProof help probe: {result.tool}")
            print(f"  executable: {result.executable_path}")
            print(f"  version:    {result.version or 'unknown'}")
            print(f"  exit code:  {result.exit_code}")
            print(f"  duration:   {result.duration_ms} ms")
            print(f"  truncated:  {result.truncated}")
            print(f"  new top-level options discovered: {len(result.new_options)}")
            if result.new_options:
                print("    " + ", ".join(result.new_options[:20]))
            if result.cached_spec_path:
                print(f"  cached spec: {result.cached_spec_path}")
            print("Note: even a help invocation is not a security guarantee; the probe ran with a minimal environment, no shell and a timeout.")
    return EXIT_VALID if result.ok else EXIT_UNVERIFIED


def _cmd_cache(args: argparse.Namespace) -> int:
    action = args.cache_command or "info"
    if action == "path":
        print(default_cache_dir())
        return EXIT_VALID
    if action == "clear":
        removed = clear_cache()
        print(f"Removed {removed} cached file(s) from {default_cache_dir()}")
        return EXIT_VALID
    info = cache_info()
    if getattr(args, "format", "text") == "json":
        print(json.dumps(info, indent=2, sort_keys=True))
    else:
        for key, value in info.items():
            print(f"{key}: {value}")
    return EXIT_VALID


def _cmd_explain(args: argparse.Namespace) -> int:
    try:
        explanation = explain_finding(args.code, command=args.command, target_version=args.target_version)
    except ValueError as exc:
        print(f"cmdproof explain: {exc}", file=sys.stderr)
        return EXIT_INTERNAL
    if args.format == "json":
        print(json.dumps(explanation.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return EXIT_VALID
    print(f"{explanation.code.value} — {explanation.title}")
    print()
    print(explanation.summary)
    print()
    print("How to fix:")
    print(f"  {explanation.how_to_fix}")
    if explanation.example_invalid:
        print()
        print(f"Example invalid: {explanation.example_invalid}")
    if explanation.example_valid:
        print(f"Example valid:   {explanation.example_valid}")
    if explanation.findings:
        print()
        print(f"Findings for the supplied command ({len(explanation.findings)}):")
        for f in explanation.findings:
            print(f"  - {f.message}")
            print(f"    evidence: {f.evidence.source.value} ({f.evidence.reference})")
    return EXIT_VALID


def _cmd_mcp(args: argparse.Namespace) -> int:
    if args.mcp_command != "serve":
        print("usage: cmdproof mcp serve --transport stdio [--workspace-root DIR]", file=sys.stderr)
        return EXIT_INTERNAL
    try:
        from cmdproof.mcp.server import main as mcp_main
    except SystemExit as exc:  # missing optional dependency message
        print(str(exc), file=sys.stderr)
        return EXIT_INTERNAL
    return mcp_main(["--transport", args.transport, "--workspace-root", args.workspace_root])


def _cmd_hook(args: argparse.Namespace) -> int:
    harness = args.harness_opt or args.harness
    if harness == "pre-tool-use":
        print("cmdproof hook: specify the harness, e.g. 'cmdproof hook claude-code' or 'cmdproof hook codex'", file=sys.stderr)
        return EXIT_INTERNAL
    from cmdproof.hooks import handle_hook_stdin_text, render_hook_output

    try:
        raw = sys.stdin.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            return EXIT_VALID
        decision = handle_hook_stdin_text(raw, harness=harness, policy=args.policy, target_version=args.target_version)  # type: ignore[arg-type]
        out = render_hook_output(decision)
        if out:
            print(out)
        return EXIT_VALID
    except Exception as exc:  # fail open: never break the host because of a CmdProof crash
        print(f"cmdproof hook: internal error ignored (fail-open): {exc}", file=sys.stderr)
        return EXIT_VALID


def _cmd_init(args: argparse.Namespace) -> int:
    from cmdproof.initcfg import HARNESSES, apply_change, detect_harnesses, plan_change

    base = Path.cwd()
    detected = detect_harnesses(base)
    if args.list:
        print("Harnesses:")
        for name, info in HARNESSES.items():
            mark = "detected" if name in detected else "not detected"
            print(f"  {name:12} {mark:13} {info['label']}")
        return EXIT_VALID
    selected: list[str] = []
    if args.harness:
        for h in args.harness:
            if h == "all":
                selected.extend(HARNESSES.keys())
            else:
                selected.append(h)
    else:
        selected = detected
    selected = list(dict.fromkeys(selected))
    if not selected:
        print("No supported harness configuration detected in this directory.")
        print("Run 'cmdproof init --list' to see harnesses, or pass --harness <name> (e.g. --harness claude-code).")
        return EXIT_VALID
    if args.scope == "user":
        print("User-scope configuration touches global harness settings under your home directory.")
    plans = []
    for h in selected:
        try:
            plans.append(plan_change(h, args.scope, base))
        except ValueError as exc:
            print(f"cmdproof init: {h}: {exc}", file=sys.stderr)
            return EXIT_UNVERIFIED
    changed = [p for p in plans if p.changed]
    for p in plans:
        print(f"== {p.harness}: {p.path} — {p.note or ('changed' if p.changed else 'no change')}")
        if p.changed:
            print(p.diff)
    if not changed:
        print("Nothing to change.")
        return EXIT_VALID
    if args.dry_run:
        print("Dry run: no files were modified.")
        return EXIT_VALID
    if not args.yes:
        if not sys.stdin.isatty():
            print("Refusing to write without confirmation in a non-interactive session; re-run with --yes.", file=sys.stderr)
            return EXIT_UNVERIFIED
        answer = input(f"Apply {len(changed)} change(s)? Existing files will be backed up. [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted; nothing was written.")
            return EXIT_VALID
    for p in changed:
        apply_change(p)
        backup = f" (backup: {p.backup_path})" if p.backup_path else ""
        print(f"Wrote {p.path}{backup}")
    return EXIT_VALID


def main(argv: Sequence[str] | None = None) -> int:
    _reconfigure_streams()
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    name = args.command_name
    if not name:
        parser.print_help()
        return EXIT_VALID
    handlers = {
        "check": _cmd_check,
        "check-argv": _cmd_check_argv,
        "preflight": _cmd_preflight,
        "scan": _cmd_scan,
        "list": _cmd_list,
        "inspect": _cmd_inspect,
        "specs": _cmd_specs,
        "cache": _cmd_cache,
        "explain": _cmd_explain,
        "mcp": _cmd_mcp,
        "hook": _cmd_hook,
        "init": _cmd_init,
        "version": lambda a: (print(f"cmdproof {__version__} (adapter schema {ADAPTER_VERSION})") or 0),
    }
    handler = handlers.get(name)
    if handler is None:  # pragma: no cover
        parser.print_help()
        return EXIT_INTERNAL
    try:
        return int(handler(args))
    except BrokenPipeError:  # pragma: no cover
        return EXIT_VALID
    except Exception as exc:  # pragma: no cover - defensive top level
        if os.environ.get("CMDPROOF_DEBUG"):
            raise
        print(f"cmdproof: internal error: {exc}", file=sys.stderr)
        if os.environ.get("CMDPROOF_DEBUG"):
            import traceback

            traceback.print_exc()
        return EXIT_INTERNAL


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
