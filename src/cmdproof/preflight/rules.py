"""Deterministic static execution classification rules for CmdProof preflight.

These rules are curated static heuristics. They never execute, probe or import
the inspected command or project scripts. Every classification carries explicit
evidence and abstains with UNKNOWN when evidence is insufficient.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from cmdproof.parser.shell import parse_command
from cmdproof.validator.wrappers import strip_wrappers

from .context import ContextData
from .models import (
    CleanupRequirement,
    CompletionStrategy,
    ExecutionProfile,
    Interaction,
    Lifecycle,
    OutputBehavior,
    ProfileConfidence,
    RecommendedMode,
)

# Reference kinds for deterministic evidence output.
SRC_RULE = "execution-rule"
SRC_CONTEXT = "context"
SRC_WRAPPER = "wrapper"
SRC_VALIDATION = "validation"

MAX_MAKE_RECIPES = 6
MAX_SCRIPT_DEPTH = 3

_BROAD_ROOTS = {
    "/",
    "c:/",
    "c:\\",
    "c:/users",
    "c:\\users",
    "/home",
    "/usr",
    "/var",
    "/etc",
    "/opt",
    "/root",
    "~",
    "%userprofile%",
    "%localappdata%",
    "$home",
}
_BROAD_PREFIXES = ("c:/users/", "c:\\users\\", "/home/", "/usr/", "/var/", "/etc/", "/opt/", "/root/")

_PYTEST_QUICK_FLAGS = {"--collect-only", "--co", "--fixtures", "--markers", "--help", "--version", "-V"}
_VERBOSE_FLAGS = ("-v", "-vv", "-vvv", "--verbose", "--debug")

_PNPM_SUBCOMMANDS = {
    "add", "audit", "bin", "ci", "config", "deploy", "dlx", "env", "exec", "fetch", "i", "import",
    "init", "install", "licenses", "link", "list", "ls", "outdated", "pack", "patch", "patch-commit",
    "prune", "publish", "rebuild", "remove", "root", "run", "server", "setup", "start", "store",
    "test", "unlink", "unpack", "up", "update", "why",
}

_PERSISTENT_SERVERS: dict[str, set[str] | None] = {
    # executable: subcommands that start a persistent dev server (None = default invocation)
    "vite": None,
    "next": {"dev", "start"},
    "nuxt": {"dev", "start"},
    "astro": {"dev", "preview"},
    "ng": {"serve"},
    "webpack": {"serve"},
    "parcel": {"watch"},
    "react-scripts": {"start"},
    "svelte-kit": {"dev", "preview"},
    "remix": {"dev", "vite:dev", "watch"},
    "uvicorn": None,
    "gunicorn": None,
    "flask": {"run"},
    "fastapi": {"dev", "run"},
    "nodemon": None,
    "tsx": {"watch"},
    "ts-node-dev": None,
    "cargo": {"watch"},
    "watchexec": None,
    "entr": None,
    "fswatch": None,
    "chokidar": None,
    "http-server": None,
    "serve": None,  # only reached via explicit rule for the npm "serve" package? kept out to avoid overclaim
}
# Remove ambiguous bare "serve" from generic matching (overclaim); keep explicit patterns elsewhere.
_PERSISTENT_SERVERS.pop("serve", None)

_BUILD_SUBCOMMANDS: dict[str, set[str]] = {
    "next": {"build"},
    "nuxt": {"build", "generate"},
    "astro": {"build"},
    "ng": {"build"},
    "webpack": None,  # plain webpack is a build; handled separately
    "parcel": {"build"},
    "react-scripts": {"build"},
    "svelte-kit": {"build"},
    "remix": {"build"},
    "vite": {"build", "optimize"},
    "tsc": None,
    "tsc.exe": None,
    "cargo": {"build", "test", "check", "clippy", "bench", "doc"},
    "pytest": None,
}

_TUI_EDITORS = {"vim", "vi", "nvim", "nano", "emacs", "micro", "hx", "helix"}
_TUI_PAGERS = {"less", "more", "most", "man"}
_TUI_MONITORS = {"top", "htop", "btop", "iotop", "nmon"}


@dataclass
class Classification:
    """Internal decision before risk findings and harness guidance are derived."""

    lifecycle: Lifecycle = Lifecycle.UNKNOWN
    interaction: Interaction = Interaction.UNKNOWN
    output: OutputBehavior = OutputBehavior.UNKNOWN
    recommended_mode: RecommendedMode = RecommendedMode.UNKNOWN
    completion_strategy: CompletionStrategy = CompletionStrategy.UNKNOWN
    cleanup_requirement: CleanupRequirement = CleanupRequirement.UNKNOWN
    confidence: ProfileConfidence = ProfileConfidence.UNKNOWN
    rule_id: str = "no-static-rule"
    evidence: list[tuple[str, str, str]] = field(default_factory=list)
    flags: set[str] = field(default_factory=set)
    resolved_command: str | None = None
    resolution_chain: list[str] = field(default_factory=list)

    def profile(self) -> ExecutionProfile:
        return ExecutionProfile(
            lifecycle=self.lifecycle,
            interaction=self.interaction,
            output=self.output,
            recommended_mode=self.recommended_mode,
            completion_strategy=self.completion_strategy,
            cleanup_requirement=self.cleanup_requirement,
            confidence=self.confidence,
        )

    def add_evidence(self, source: str, reference: str, detail: str) -> None:
        item = (source, reference, detail)
        if item not in self.evidence:
            self.evidence.append(item)


def _exe(token: str) -> str:
    value = str(token or "").replace("\\", "/").strip()
    base = value.rsplit("/", 1)[-1].lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base


def _before_double_dash(argv: list[str]) -> list[str]:
    for i, tok in enumerate(argv):
        if tok == "--":
            return argv[:i]
    return argv


_FALSE_VALUES = {"false", "0", "no", "off"}


def _has_flag(tokens: Iterable[str], flags: Iterable[str]) -> bool:
    flag_set = set(flags)
    for tok in tokens:
        if tok in flag_set:
            return True
        for flag in flag_set:
            if flag.startswith("--") and tok.startswith(flag + "="):
                value = tok.split("=", 1)[1].strip().lower()
                if value not in _FALSE_VALUES:
                    return True
    return False


def _short_flag_present(tokens: Iterable[str], letters: str) -> bool:
    for tok in tokens:
        if tok.startswith("-") and not tok.startswith("--") and len(tok) > 1:
            if any(ch in letters for ch in tok[1:]):
                return True
    return False


def _short_flag_present_with_values(tokens: Iterable[str], letters: str, value_letters: str) -> bool:
    """Short flags where some letters consume the rest of the token as a value."""
    for tok in tokens:
        if tok.startswith("--") or not tok.startswith("-") or len(tok) <= 1:
            continue
        for ch in tok[1:]:
            if ch in value_letters:
                break
            if ch in letters:
                return True
    return False


def _leading_flags(tokens: Iterable[str]) -> list[str]:
    """Option tokens that precede the first positional argument."""
    out: list[str] = []
    for tok in tokens:
        if tok == "--":
            break
        if tok.startswith("-"):
            out.append(tok)
        else:
            break
    return out


def _wrapper_option_present(prefix: list[str], long_flags: tuple[str, ...], short_letter: str | None = None) -> bool:
    for tok in prefix:
        if _has_flag([tok], long_flags):
            return True
        if short_letter and tok.startswith("-") and not tok.startswith("--") and len(tok) > 1:
            if short_letter in tok[1:]:
                return True
    return False


def _has_verbose(tokens: Iterable[str]) -> bool:
    toks = list(tokens)
    if _has_flag(toks, _VERBOSE_FLAGS):
        return True
    for i, tok in enumerate(toks):
        if tok in ("-v", "-vv", "-vvv"):
            return True
        if tok in ("--loglevel", "--log-level") and i + 1 < len(toks):
            if toks[i + 1].lower() in ("verbose", "debug", "silly", "trace"):
                return True
        if tok.startswith("--loglevel=") or tok.startswith("--log-level="):
            if tok.split("=", 1)[1].lower() in ("verbose", "debug", "silly", "trace"):
                return True
        if tok == "--progress=plain":
            return True
        if tok == "--progress" and i + 1 < len(toks) and toks[i + 1] == "plain":
            return True
    return False


def _has_it_flags(tokens: Iterable[str]) -> bool:
    """True when interactive + TTY flags are both present (e.g. -it, -i -t, --interactive --tty)."""
    toks = list(tokens)
    has_i = _has_flag(toks, ("--interactive",))
    has_t = _has_flag(toks, ("--tty",))
    for tok in toks:
        if tok.startswith("-") and not tok.startswith("--") and len(tok) > 1:
            letters = tok[1:]
            if "i" in letters:
                has_i = True
            if "t" in letters:
                has_t = True
    return has_i and has_t


def _first_positional(argv: list[str], start: int = 1) -> str | None:
    skip_next = False
    value_options = {
        "-f", "--filter", "--format", "--config", "--env", "--env-file", "--profile", "--project-name",
        "-p", "-c", "--project-directory", "--timeout", "--workdir", "-w",
    }
    for tok in argv[start:]:
        if skip_next:
            skip_next = False
            continue
        if tok == "--":
            break
        if tok in value_options:
            skip_next = True
            continue
        if tok.startswith("-"):
            continue
        return tok
    return None


def _flag_value(argv: list[str], names: tuple[str, ...]) -> str | None:
    for i, tok in enumerate(argv):
        if tok in names and i + 1 < len(argv):
            return argv[i + 1]
        for name in names:
            if name.startswith("--") and tok.startswith(name + "="):
                return tok.split("=", 1)[1]
    return None


def _is_broad_root(token: str) -> bool:
    raw_token = token.strip().strip('"').strip("'")
    if raw_token in ("/", "\\", "//"):
        return True
    value = raw_token.replace("\\", "/").lower().rstrip("/")
    if not value:
        return False
    if value in {"c:", "c:/users", "/home", "/usr", "/var", "/etc", "/opt", "/root", "~", "%userprofile%", "%localappdata%", "$home"}:
        return True
    if re.fullmatch(r"[a-z]:", value):
        return True
    if re.match(r"^[a-z]:/(users|windows)(/|$)", value):
        return True
    if value.startswith(("/home/", "/usr/", "/var/", "/etc/", "/opt/", "/root/")):
        return True
    return False


def _command_text_broad(text: str) -> bool:
    """Detect a broad root inside a quoted/composite shell argument (static text only)."""
    lower = text.replace("\\", "/").lower()
    for marker in ("c:/users", "c:/windows", "/home/", "/usr/", "/var/", "/etc/", "/opt/", "/root/", "%userprofile%", "%localappdata%"):
        if marker in lower:
            return True
    if re.search(r"(^|[\s\"'])[a-z]:/(users|windows)(/|$)", lower):
        return True
    if re.search(r"(^|[\s\"'])/[\s\"']", lower):
        return True
    if re.search(r"(^|[\s\"'])[a-z]:/($|[\s\"'])", lower):
        return True
    return False


def _is_unknown_profile(classification: Classification) -> bool:
    return all(
        value == enum.UNKNOWN
        for value, enum in (
            (classification.lifecycle, Lifecycle),
            (classification.interaction, Interaction),
            (classification.output, OutputBehavior),
            (classification.recommended_mode, RecommendedMode),
            (classification.completion_strategy, CompletionStrategy),
            (classification.cleanup_requirement, CleanupRequirement),
        )
    )


def _make(
    rule_id: str,
    *,
    lifecycle: Lifecycle,
    interaction: Interaction,
    output: OutputBehavior,
    mode: RecommendedMode,
    completion: CompletionStrategy,
    cleanup: CleanupRequirement,
    confidence: ProfileConfidence,
    detail: str,
    source: str = SRC_RULE,
    flags: Iterable[str] = (),
) -> Classification:
    c = Classification(
        lifecycle=lifecycle,
        interaction=interaction,
        output=output,
        recommended_mode=mode,
        completion_strategy=completion,
        cleanup_requirement=cleanup,
        confidence=confidence,
        rule_id=rule_id,
        flags=set(flags),
    )
    c.add_evidence(source, f"rule:{rule_id}", detail)
    return c


def _bounded_rule(rule_id: str, detail: str, *, confidence: ProfileConfidence = ProfileConfidence.HIGH) -> Classification:
    return _make(
        rule_id,
        lifecycle=Lifecycle.BOUNDED,
        interaction=Interaction.NON_INTERACTIVE,
        output=OutputBehavior.BOUNDED,
        mode=RecommendedMode.FOREGROUND,
        completion=CompletionStrategy.EXIT_CODE,
        cleanup=CleanupRequirement.HARNESS_MANAGED,
        confidence=confidence,
        detail=detail,
    )


def _long_build_rule(
    rule_id: str,
    detail: str,
    *,
    high_volume: bool,
    confidence: ProfileConfidence = ProfileConfidence.HIGH,
) -> Classification:
    return _make(
        rule_id,
        lifecycle=Lifecycle.LONG_RUNNING,
        interaction=Interaction.NON_INTERACTIVE,
        output=OutputBehavior.HIGH_VOLUME if high_volume else OutputBehavior.BOUNDED,
        mode=RecommendedMode.FOREGROUND,
        completion=CompletionStrategy.EXIT_CODE,
        cleanup=CleanupRequirement.HARNESS_MANAGED,
        confidence=confidence,
        detail=detail,
    )


def _persistent_server_rule(
    rule_id: str,
    detail: str,
    *,
    cleanup: CleanupRequirement = CleanupRequirement.PROCESS_TREE,
    interaction: Interaction = Interaction.NON_INTERACTIVE,
    confidence: ProfileConfidence = ProfileConfidence.HIGH,
    mode: RecommendedMode = RecommendedMode.BACKGROUND,
    completion: CompletionStrategy = CompletionStrategy.USER_STOP,
    output: OutputBehavior = OutputBehavior.STREAMING,
    lifecycle: Lifecycle = Lifecycle.PERSISTENT,
) -> Classification:
    return _make(
        rule_id,
        lifecycle=lifecycle,
        interaction=interaction,
        output=output,
        mode=mode,
        completion=completion,
        cleanup=cleanup,
        confidence=confidence,
        detail=detail,
    )


def _stream_follow_rule(rule_id: str, detail: str, *, cleanup: CleanupRequirement = CleanupRequirement.PROCESS_GROUP) -> Classification:
    return _persistent_server_rule(
        rule_id,
        detail,
        cleanup=cleanup,
        confidence=ProfileConfidence.HIGH,
    )


def _unknown_rule(
    rule_id: str,
    detail: str,
    *,
    source: str = SRC_RULE,
    flags: Iterable[str] = (),
    interaction: Interaction = Interaction.UNKNOWN,
    mode: RecommendedMode = RecommendedMode.UNKNOWN,
    confidence: ProfileConfidence = ProfileConfidence.UNKNOWN,
) -> Classification:
    c = Classification(
        rule_id=rule_id,
        interaction=interaction,
        recommended_mode=mode,
        confidence=confidence,
        flags=set(flags),
    )
    c.add_evidence(source, f"rule:{rule_id}", detail)
    return c


# ---------------------------------------------------------------------------
# Recursive search classification
# ---------------------------------------------------------------------------


def _recursive_search_rule(rule_id: str, *, broad: bool, cleanup: CleanupRequirement, detail: str, confidence: ProfileConfidence = ProfileConfidence.MEDIUM) -> Classification:
    if broad:
        c = _make(
            rule_id,
            lifecycle=Lifecycle.UNKNOWN,
            interaction=Interaction.NON_INTERACTIVE,
            output=OutputBehavior.UNBOUNDED,
            mode=RecommendedMode.UNKNOWN,
            completion=CompletionStrategy.UNKNOWN,
            cleanup=cleanup,
            confidence=confidence,
            detail=detail,
            flags={"recursive_search_broad"},
        )
    else:
        c = _make(
            rule_id,
            lifecycle=Lifecycle.LONG_RUNNING,
            interaction=Interaction.NON_INTERACTIVE,
            output=OutputBehavior.HIGH_VOLUME,
            mode=RecommendedMode.FOREGROUND,
            completion=CompletionStrategy.EXIT_CODE,
            cleanup=CleanupRequirement.HARNESS_MANAGED,
            confidence=confidence,
            detail=detail,
        )
    return c


def _search_root_broad(tokens: Iterable[str]) -> bool:
    return any(_is_broad_root(tok) for tok in tokens if not tok.startswith("-"))


def _classify_search(argv: list[str], exe: str, raw_command: str = "") -> Classification | None:
    lower = [tok.lower() for tok in argv]
    if exe == "find":
        roots = [tok for tok in argv[1:] if not tok.startswith("-") and tok not in ("(", ")", "!", ",")]
        # Expression arguments after -name/-path etc. may look like paths; check for broad tokens anyway.
        broad = _search_root_broad(roots) or _search_root_broad(argv[1:]) or _command_text_broad(raw_command)
        detail = "find traverses directory trees; broad roots can make duration and output unbounded"
        return _recursive_search_rule("recursive-search-find", broad=broad, cleanup=CleanupRequirement.PROCESS_GROUP, detail=detail)
    if exe in {"grep", "egrep", "fgrep"}:
        before = _before_double_dash(argv[1:])
        recursive = _has_flag(before, ("--recursive", "--dereference-recursive")) or _short_flag_present(before, "rR")
        if not recursive:
            return None
        broad = _search_root_broad(before) or _command_text_broad(raw_command)
        detail = "recursive grep over a broad root can scan large trees with high-volume output"
        return _recursive_search_rule("recursive-search-grep", broad=broad, cleanup=CleanupRequirement.PROCESS_GROUP, detail=detail)
    if exe in {"rg", "ripgrep"}:
        before = _before_double_dash(argv[1:])
        if _has_flag(before, ("--help", "--version", "-V")):
            return _bounded_rule("rg-help", "ripgrep help/version exits quickly", confidence=ProfileConfidence.MEDIUM)
        broad = _search_root_broad(before) or _command_text_broad(raw_command)
        detail = "ripgrep searches directory trees recursively by default"
        return _recursive_search_rule("recursive-search-rg", broad=broad, cleanup=CleanupRequirement.PROCESS_GROUP, detail=detail)
    if exe == "where":
        if _has_flag(lower[1:], ("/r", "/recursive")) or "/r" in lower[1:]:
            broad = _search_root_broad(argv[1:])
            detail = "Windows where /r recursively searches a directory tree"
            return _recursive_search_rule("recursive-search-where", broad=broad, cleanup=CleanupRequirement.PROCESS_GROUP, detail=detail, confidence=ProfileConfidence.HIGH if broad else ProfileConfidence.MEDIUM)
        return None
    return None


def _windows_shell_search(argv: list[str], exe: str, raw_command: str = "") -> Classification | None:
    lower = [tok.lower() for tok in argv]
    if exe == "cmd":
        if not (_has_flag(lower[1:], ("/c", "/k")) or "/c" in lower[1:] or "/k" in lower[1:]):
            return None
        inner = []
        seen_switch = False
        for tok in argv[1:]:
            if not seen_switch and tok.lower() in ("/c", "/k"):
                seen_switch = True
                continue
            if seen_switch:
                inner.append(tok)
        if not inner:
            return None
        inner_joined = " ".join(tok.lower() for tok in inner)
        if inner[0].lower().removesuffix(".exe") == "where" and ("/r" in inner_joined or "/recursive" in inner_joined):
            broad = _search_root_broad(inner[1:]) or _search_root_broad(argv[1:]) or _command_text_broad(inner_joined) or _command_text_broad(raw_command)
            detail = "cmd /c where /r runs a recursive Windows search through a shell wrapper"
            c = _recursive_search_rule("recursive-search-windows-cmd", broad=broad, cleanup=CleanupRequirement.PROCESS_TREE, detail=detail, confidence=ProfileConfidence.HIGH if broad else ProfileConfidence.MEDIUM)
            return c
        if inner[0].lower().removesuffix(".exe") == "dir" and ("/s" in inner_joined):
            broad = _search_root_broad(inner[1:]) or _search_root_broad(argv[1:]) or _command_text_broad(inner_joined) or _command_text_broad(raw_command)
            detail = "cmd /c dir /s runs a recursive directory listing through a shell wrapper"
            c = _recursive_search_rule("recursive-search-windows-dir", broad=broad, cleanup=CleanupRequirement.PROCESS_TREE, detail=detail, confidence=ProfileConfidence.MEDIUM)
            return c
        return None
    if exe in {"powershell", "pwsh", "powershell_ise"}:
        joined = " ".join(lower)
        recursive_cmdlet = any(name in joined for name in ("get-childitem", "gci", "get-childitem.exe"))
        if recursive_cmdlet and "-recurse" in joined:
            broad = _search_root_broad(argv[1:]) or _command_text_broad(joined) or _command_text_broad(raw_command)
            detail = "PowerShell Get-ChildItem -Recurse scans a directory tree (possibly via a compatibility child process)"
            c = _recursive_search_rule("recursive-search-powershell", broad=broad, cleanup=CleanupRequirement.PROCESS_TREE, detail=detail, confidence=ProfileConfidence.MEDIUM)
            return c
        return None
    return None


# ---------------------------------------------------------------------------
# Package script / Make / pyproject context resolution
# ---------------------------------------------------------------------------


def _script_name_from_argv(argv: list[str], context: ContextData | None) -> tuple[str | None, str | None]:
    """Return (requested script name, default-script reason) for npm/pnpm invocations."""
    exe = _exe(argv[0]) if argv else ""
    if exe not in {"npm", "pnpm", "yarn"}:
        return None, None
    if len(argv) < 2:
        return None, None
    sub = argv[1]
    if sub in {"run", "run-script"}:
        for tok in argv[2:]:
            if tok == "--":
                break
            if not tok.startswith("-"):
                return tok, None
        return None, "missing script name after run"
    if sub in {"start", "test"}:
        return sub, None
    if exe == "pnpm" and not sub.startswith("-") and sub not in _PNPM_SUBCOMMANDS:
        if context is not None and sub in context.package_scripts:
            return sub, None
        return sub, None
    return None, None


def _resolve_script_chain(context: ContextData | None, name: str) -> tuple[list[str] | None, list[str], str | None]:
    """Resolve package.json scripts (including nested npm/pnpm run) without execution."""
    chain: list[str] = []
    if context is None:
        return None, chain, "no --context was provided; package script behavior cannot be resolved"
    if context.package_file is None:
        return None, chain, "package.json was not found in the provided context"
    current = name
    seen: set[str] = set()
    for _depth in range(MAX_SCRIPT_DEPTH + 1):
        if current in seen:
            return None, chain, "script resolution encountered a cycle"
        if current not in context.package_scripts:
            return None, chain, f"script {current!r} was not found in package.json"
        seen.add(current)
        text = context.package_scripts[current]
        compact = text.replace("\r", " ").replace("\n", " ").strip()
        if len(compact) > 200:
            compact = compact[:197] + "..."
        chain.append(f"package.json#scripts.{current} = {compact}")
        parsed = parse_command(text)
        if parsed.issues or not parsed.argv:
            return None, chain, f"script {current!r} is not a simple statically parseable command"
        argv = list(parsed.argv)
        nested, nested_reason = _script_name_from_argv(argv, context)
        if nested is not None and _exe(argv[0]) in {"npm", "pnpm", "yarn"} and len(argv) >= 2 and argv[1] in {"run", "run-script"}:
            current = nested
            continue
        if nested is not None and _exe(argv[0]) == "pnpm" and len(argv) >= 2 and argv[1] in context.package_scripts and argv[1] not in _PNPM_SUBCOMMANDS:
            current = nested
            continue
        if nested_reason:
            return None, chain, f"script {current!r}: {nested_reason}"
        return argv, chain, None
    return None, chain, "script resolution exceeded the maximum depth"


def _downgrade(confidence: ProfileConfidence) -> ProfileConfidence:
    return {
        ProfileConfidence.HIGH: ProfileConfidence.MEDIUM,
        ProfileConfidence.MEDIUM: ProfileConfidence.LOW,
        ProfileConfidence.LOW: ProfileConfidence.LOW,
        ProfileConfidence.UNKNOWN: ProfileConfidence.UNKNOWN,
    }[confidence]


def _classify_package_script(argv: list[str], context: ContextData | None, depth: int = 0) -> Classification | None:
    name, reason = _script_name_from_argv(argv, context)
    if name is None and reason is None:
        return None
    if depth > MAX_SCRIPT_DEPTH:
        return _unknown_rule(
            "package-script-depth",
            "package script resolution exceeded the maximum depth; reporting UNKNOWN",
            flags={"unresolved_script"},
        )
    if name is None:
        return _unknown_rule(
            "package-script-missing-name",
            f"could not determine which package script is invoked ({reason or 'missing name'})",
            flags={"unresolved_script"},
        )
    resolved, chain, error = _resolve_script_chain(context, name)
    if error is not None or resolved is None:
        c = _unknown_rule(
            "package-script-unresolved",
            f"cannot resolve package script {name!r} statically: {error}",
            flags={"unresolved_script"},
        )
        c.resolution_chain = chain
        c.add_evidence(SRC_RULE, "rule:package-script-resolution", f"npm/pnpm script {name!r} could not be resolved")
        return c
    exe = _exe(argv[0])
    c = _classify_argv_tokens(resolved, context, depth=depth + 1)
    if c.rule_id in {"no-static-rule", "package-script-unresolved"} and c.confidence == ProfileConfidence.UNKNOWN:
        c.rule_id = "package-script-unclassified"
        c.flags.add("unresolved_script")
        c.add_evidence(SRC_RULE, "rule:package-script-unclassified", f"script {name!r} resolved to a command that no static rule classifies")
    if depth > 0:
        c.confidence = _downgrade(c.confidence)
    c.add_evidence(SRC_CONTEXT, f"{context.package_file or 'package.json'}#scripts.{name}", chain[-1])
    c.add_evidence(SRC_RULE, "rule:package-script", f"{exe} run {name} resolved via package.json without executing the script")
    c.resolution_chain = chain + c.resolution_chain
    c.resolved_command = " ".join(resolved)
    return c


def _parse_recipe_line(line: str) -> list[str] | None:
    parsed = parse_command(line)
    if parsed.issues or not parsed.argv:
        return None
    return list(parsed.argv)


def _make_target(argv: list[str]) -> str | None:
    value_opts = {
        "-C", "--directory", "-f", "--file", "--makefile", "-I", "--include-dir",
        "-o", "--old-file", "--assume-old", "-W", "--what-if", "--new-file", "--assume-new",
        "-E", "--eval",
    }
    i = 1
    while i < len(argv):
        tok = argv[i]
        if tok == "--":
            return argv[i + 1] if i + 1 < len(argv) else None
        if tok in value_opts:
            i += 2
            continue
        if tok in ("-j", "--jobs"):
            if i + 1 < len(argv) and argv[i + 1].isdigit():
                i += 2
            else:
                i += 1
            continue
        if tok.startswith(("--directory=", "--file=", "--makefile=", "--include-dir=", "--old-file=", "--what-if=", "--eval=")):
            i += 1
            continue
        if tok.startswith("-j") and tok[2:].isdigit():
            i += 1
            continue
        if re.match(r"^-(C|f|I|o|W|E).+", tok):
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        return tok
    return None


def _classify_make(argv: list[str], context: ContextData | None, depth: int) -> Classification | None:
    if _exe(argv[0]) not in {"make", "gmake"}:
        return None
    if depth > MAX_SCRIPT_DEPTH:
        return _unknown_rule("make-depth", "make target resolution exceeded the maximum depth; reporting UNKNOWN", flags={"unresolved_script"})
    if _has_flag(argv[1:], ("--version", "-v", "--help", "-h")):
        return _bounded_rule("make-help", "make help/version exits quickly", confidence=ProfileConfidence.HIGH)
    target = _make_target(argv)
    if target is None:
        return _unknown_rule("make-no-target", "make target could not be determined statically", flags={"unresolved_script"})
    chain = [f"make {target}"]
    if context is None:
        c = _unknown_rule("make-unresolved", f"cannot resolve make target {target!r}: no --context was provided", flags={"unresolved_script"})
        c.resolution_chain = chain
        return c
    if context.makefile_file is None:
        c = _unknown_rule("make-unresolved", f"cannot resolve make target {target!r}: no Makefile was found in the provided context", flags={"unresolved_script"})
        c.resolution_chain = chain
        return c
    recipes = context.makefile_targets.get(target)
    if not recipes:
        c = _unknown_rule("make-unresolved", f"make target {target!r} was not found or has no parseable recipe in {context.makefile_file}", flags={"unresolved_script"})
        c.resolution_chain = chain
        return c
    for line in recipes[:MAX_MAKE_RECIPES]:
        recipe_argv = _parse_recipe_line(line)
        if not recipe_argv:
            continue
        c = _classify_argv_tokens(recipe_argv, context, depth=depth + 1)
        if c.rule_id not in {"no-static-rule", "package-script-unresolved", "package-script-unclassified"} and c.confidence != ProfileConfidence.UNKNOWN:
            c.confidence = _downgrade(c.confidence)
            c.add_evidence(SRC_CONTEXT, f"{context.makefile_file}#{target}", f"recipe: {line.strip()[:200]}")
            c.add_evidence(SRC_RULE, "rule:make-target", f"make target {target!r} resolved via {context.makefile_file} without executing it")
            c.resolution_chain = chain + [f"{context.makefile_file}#{target} = {line.strip()[:200]}"] + c.resolution_chain
            c.resolved_command = " ".join(recipe_argv)
            return c
    c = _unknown_rule("make-unresolved", f"make target {target!r} recipes could not be classified statically", flags={"unresolved_script"})
    c.resolution_chain = chain
    return c


def _uv_run_inner(argv: list[str]) -> list[str] | None:
    if _exe(argv[0]) != "uv":
        return None
    if len(argv) < 3 or argv[1] != "run":
        return None
    # Support simple `uv run <command...>`; options with values before the command are skipped conservatively.
    value_opts = {"--with", "--python", "-p", "--directory", "--project", "--extra", "--group", "--env-file"}
    i = 2
    while i < len(argv) and argv[i].startswith("-"):
        tok = argv[i]
        if tok in value_opts and i + 1 < len(argv):
            i += 2
            continue
        if tok == "--":
            i += 1
            break
        i += 1
    if i >= len(argv):
        return None
    return argv[i:]


# ---------------------------------------------------------------------------
# Direct command rules
# ---------------------------------------------------------------------------


def _classify_docker_compose(argv: list[str], context: ContextData | None) -> Classification | None:
    if _exe(argv[0]) != "docker" or len(argv) < 3 or argv[1] != "compose":
        return None
    action = argv[2]
    rest = _before_double_dash(argv[3:])
    compose_evidence: list[tuple[str, str, str]] = []
    if context is not None and context.compose_file is not None:
        services = ", ".join(context.compose_services) if context.compose_services else "none parsed"
        health = "yes" if context.compose_has_healthcheck else "no"
        compose_evidence.append((SRC_CONTEXT, f"{context.compose_file}#services", f"services: {services}; healthcheck: {health}"))
    if action == "up":
        detach = _has_flag(rest, ("-d", "--detach")) or _short_flag_present(rest, "d")
        wait = _has_flag(rest, ("--wait",))
        abort = _has_flag(rest, ("--abort-on-container-exit",))
        exit_from = _flag_value(argv[3:], ("--exit-code-from",))
        if detach:
            c = _make(
                "docker-compose-up-detached",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.NON_INTERACTIVE,
                output=OutputBehavior.BOUNDED,
                mode=RecommendedMode.FOREGROUND,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.HIGH,
                detail="docker compose up --detach starts containers and returns; containers keep running after the command exits",
                flags={"detached_service"},
            )
        elif wait:
            has_health = bool(context is not None and context.compose_has_healthcheck)
            c = _make(
                "docker-compose-up-wait",
                lifecycle=Lifecycle.LONG_RUNNING,
                interaction=Interaction.NON_INTERACTIVE,
                output=OutputBehavior.STREAMING,
                mode=RecommendedMode.FOREGROUND,
                completion=CompletionStrategy.HEALTH_CHECK if has_health else CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.MEDIUM,
                detail="docker compose up --wait waits for services to become ready and may exceed harness timeouts",
            )
        elif abort or exit_from is not None:
            c = _make(
                "docker-compose-up-attached-exit",
                lifecycle=Lifecycle.LONG_RUNNING,
                interaction=Interaction.NON_INTERACTIVE,
                output=OutputBehavior.STREAMING,
                mode=RecommendedMode.FOREGROUND,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.PROCESS_TREE,
                confidence=ProfileConfidence.MEDIUM,
                detail="docker compose up attached with exit-on-container-exit waits until a container exits",
            )
        else:
            c = _make(
                "docker-compose-up-attached",
                lifecycle=Lifecycle.PERSISTENT,
                interaction=Interaction.NON_INTERACTIVE,
                output=OutputBehavior.STREAMING,
                mode=RecommendedMode.BACKGROUND,
                completion=CompletionStrategy.USER_STOP,
                cleanup=CleanupRequirement.PROCESS_TREE,
                confidence=ProfileConfidence.HIGH,
                detail="docker compose up without --detach stays attached and streams logs until stopped",
            )
        for ev in compose_evidence:
            c.add_evidence(*ev)
        return c
    if action == "build":
        c = _long_build_rule(
            "docker-compose-build",
            "docker compose build runs an image build that can exceed harness timeouts",
            high_volume=_has_verbose(rest),
        )
        for ev in compose_evidence:
            c.add_evidence(*ev)
        return c
    if action == "watch":
        c = _persistent_server_rule(
            "docker-compose-watch",
            "docker compose watch stays running and rebuilds/syncs services on file changes",
            cleanup=CleanupRequirement.PROCESS_TREE,
        )
        for ev in compose_evidence:
            c.add_evidence(*ev)
        return c
    if action == "logs":
        follow = _has_flag(rest, ("-f", "--follow")) or _short_flag_present(rest, "f")
        if follow:
            c = _stream_follow_rule("docker-compose-logs-follow", "docker compose logs --follow streams logs until stopped")
        else:
            c = _make(
                "docker-compose-logs",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.NON_INTERACTIVE,
                output=OutputBehavior.HIGH_VOLUME,
                mode=RecommendedMode.FOREGROUND,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.MEDIUM,
                detail="docker compose logs without follow returns collected logs; output can be large without --tail",
            )
        for ev in compose_evidence:
            c.add_evidence(*ev)
        return c
    return None


_DOCKER_RUN_SHELLS = {"bash", "sh", "zsh", "fish", "/bin/bash", "/bin/sh", "/bin/zsh"}


def _classify_docker(argv: list[str]) -> Classification | None:
    if _exe(argv[0]) != "docker":
        return None
    if len(argv) >= 2 and argv[1] == "run":
        rest = _before_double_dash(argv[2:])
        if _has_flag(rest, ("-d", "--detach")) or _short_flag_present(rest, "d"):
            return _make(
                "docker-run-detached",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.NON_INTERACTIVE,
                output=OutputBehavior.BOUNDED,
                mode=RecommendedMode.FOREGROUND,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.HIGH,
                detail="docker run --detach starts a container in the background and returns; the container keeps running after the command exits",
                flags={"detached_service"},
            )
        if _has_it_flags(rest):
            command_tokens = [tok for tok in argv[2:] if tok in _DOCKER_RUN_SHELLS]
            persistent = bool(command_tokens) or len([t for t in argv[2:] if not t.startswith("-")]) <= 1
            # -it opens an interactive TTY. A shell command (or no command) keeps the container attached until stopped.
            if persistent:
                return _make(
                    "docker-run-interactive",
                    lifecycle=Lifecycle.PERSISTENT,
                    interaction=Interaction.TTY_REQUIRED,
                    output=OutputBehavior.STREAMING,
                    mode=RecommendedMode.INTERACTIVE,
                    completion=CompletionStrategy.USER_STOP,
                    cleanup=CleanupRequirement.PROCESS_GROUP,
                    confidence=ProfileConfidence.MEDIUM,
                    detail="docker run with interactive TTY flags opens an attached interactive session",
                )
            return _make(
                "docker-run-interactive-command",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.TTY_REQUIRED,
                output=OutputBehavior.BOUNDED,
                mode=RecommendedMode.INTERACTIVE,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.MEDIUM,
                detail="docker run with interactive TTY flags runs an attached one-shot command that still needs a TTY",
            )
    if len(argv) >= 2 and argv[1] == "build":
        rest = _before_double_dash(argv[2:])
        if _has_flag(rest, ("--help", "-h")):
            return _bounded_rule("docker-build-help", "docker build --help exits quickly")
        return _long_build_rule(
            "docker-build",
            "docker build can run for a long time and produce verbose build logs",
            high_volume=_has_verbose(rest),
        )
    if len(argv) >= 3 and argv[1] == "buildx" and argv[2] == "build":
        rest = _before_double_dash(argv[3:])
        return _long_build_rule(
            "docker-buildx-build",
            "docker buildx build can run for a long time and produce verbose build logs",
            high_volume=_has_verbose(rest),
        )
    if len(argv) >= 2 and argv[1] == "logs":
        rest = _before_double_dash(argv[2:])
        if _has_flag(rest, ("-f", "--follow")) or _short_flag_present(rest, "f"):
            return _stream_follow_rule("docker-logs-follow", "docker logs --follow streams container output until stopped")
        return None
    return None


def _classify_kubectl(argv: list[str]) -> Classification | None:
    if _exe(argv[0]) != "kubectl" or len(argv) < 2:
        return None
    action = argv[1]
    rest = _before_double_dash(argv[2:])
    if action in {"port-forward", "proxy"}:
        return _persistent_server_rule(
            "kubectl-" + action,
            f"kubectl {action} keeps a long-lived local proxy/forward running until stopped",
            cleanup=CleanupRequirement.PROCESS_GROUP,
        )
    if action == "logs" and (_has_flag(rest, ("-f", "--follow")) or _short_flag_present(rest, "f")):
        return _stream_follow_rule("kubectl-logs-follow", "kubectl logs --follow streams container logs until stopped")
    if action == "get" and (_has_flag(rest, ("-w", "--watch", "--watch-only")) or _short_flag_present_with_values(rest, "w", "olnfcs")):
        return _persistent_server_rule(
            "kubectl-get-watch",
            "kubectl get --watch streams resource updates until stopped",
            cleanup=CleanupRequirement.PROCESS_GROUP,
        )
    if action == "exec" and _has_it_flags(rest):
        return _persistent_server_rule(
            "kubectl-exec-interactive",
            "kubectl exec with interactive TTY flags opens an interactive session",
            cleanup=CleanupRequirement.PROCESS_GROUP,
            interaction=Interaction.TTY_REQUIRED,
            mode=RecommendedMode.INTERACTIVE,
            confidence=ProfileConfidence.MEDIUM,
        )
    return None


def _classify_tail_and_follow(argv: list[str], exe: str) -> Classification | None:
    rest = _before_double_dash(argv[1:])
    if exe == "tail":
        follow = _has_flag(rest, ("--follow", "--follow=name", "--follow=descriptor", "-f", "-F")) or _short_flag_present(rest, "fF")
        if follow:
            return _stream_follow_rule("tail-follow", "tail --follow keeps the output stream open until stopped")
        return None
    if exe == "journalctl":
        if _has_flag(rest, ("-f", "--follow")) or _short_flag_present(rest, "f"):
            return _stream_follow_rule("journalctl-follow", "journalctl --follow streams logs until stopped")
    return None


def _classify_uvicorn(argv: list[str]) -> Classification:
    rest = _before_double_dash(argv[1:])
    reload_flag = _has_flag(rest, ("--reload",))
    workers = _flag_value(argv[1:], ("--workers",))
    multi_worker = False
    if workers is not None:
        try:
            multi_worker = int(workers) > 1
        except ValueError:
            multi_worker = True
    cleanup = CleanupRequirement.PROCESS_TREE if (reload_flag or multi_worker) else CleanupRequirement.PROCESS_GROUP
    detail = "uvicorn serves HTTP until stopped"
    if reload_flag or multi_worker:
        detail += " (reload or multiple workers can spawn child processes)"
    return _persistent_server_rule("uvicorn-server", detail, cleanup=cleanup)


def _classify_python(argv: list[str]) -> Classification | None:
    exe = _exe(argv[0])
    if exe not in {"python", "python3", "py"}:
        return None
    rest = argv[1:]
    if rest and rest[0] in ("--version", "-V", "--help", "-h"):
        return _bounded_rule("python-help", "python version/help exits quickly", confidence=ProfileConfidence.HIGH)
    if len(rest) >= 1 and rest[0] == "-m" and len(rest) >= 2:
        module = rest[1]
        if module == "http.server":
            return _persistent_server_rule(
                "python-http-server",
                "python -m http.server serves HTTP until stopped",
                cleanup=CleanupRequirement.PROCESS_GROUP,
                confidence=ProfileConfidence.HIGH,
            )
        if module == "uvicorn":
            return _classify_uvicorn(["uvicorn", *rest[2:]])
        if module == "pytest":
            return _classify_pytest(["pytest", *rest[2:]])
    if len(rest) >= 2 and rest[0].endswith("manage.py") and rest[1] == "runserver":
        return _persistent_server_rule(
            "django-runserver",
            "Django runserver serves HTTP until stopped and may spawn a reloader child process",
            cleanup=CleanupRequirement.PROCESS_TREE,
            confidence=ProfileConfidence.HIGH,
        )
    if not rest or (len(rest) == 1 and rest[0] == "-i"):
        return _make(
            "python-repl",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.STREAMING,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_GROUP,
            confidence=ProfileConfidence.MEDIUM,
            detail="python without a script starts an interactive REPL that waits for input",
        )
    return None


def _classify_pytest(argv: list[str]) -> Classification:
    rest = _before_double_dash(argv[1:])
    if _has_flag(rest, _PYTEST_QUICK_FLAGS):
        return _bounded_rule("pytest-collect-or-help", "pytest collection/help mode exits after reporting", confidence=ProfileConfidence.HIGH)
    verbose = _has_flag(rest, ("-v", "--verbose")) or _short_flag_present(rest, "v")
    return _long_build_rule(
        "pytest-run",
        "pytest runs a test suite that can take longer than a default harness timeout",
        high_volume=verbose,
    )


def _classify_watchers(argv: list[str], exe: str) -> Classification | None:
    rest = _before_double_dash(argv[1:])
    if exe in {"nodemon", "ts-node-dev", "watchexec", "entr", "fswatch", "chokidar"}:
        return _persistent_server_rule(
            "watcher-" + exe,
            f"{exe} watches files and keeps running until stopped",
            cleanup=CleanupRequirement.PROCESS_TREE,
            confidence=ProfileConfidence.HIGH if exe in {"nodemon", "watchexec", "fswatch", "chokidar"} else ProfileConfidence.MEDIUM,
        )
    if exe == "tsx" and len(argv) >= 2 and argv[1] == "watch":
        return _persistent_server_rule("watcher-tsx", "tsx watch rebuilds and restarts the target on file changes", cleanup=CleanupRequirement.PROCESS_TREE)
    if exe == "cargo" and len(argv) >= 2 and argv[1] == "watch":
        return _persistent_server_rule("watcher-cargo", "cargo watch rebuilds and runs on file changes", cleanup=CleanupRequirement.PROCESS_TREE, confidence=ProfileConfidence.MEDIUM)
    if exe == "node" and _has_flag(_leading_flags(rest), ("--watch", "--watch-path")):
        return _persistent_server_rule("watcher-node", "node --watch restarts the process on file changes", cleanup=CleanupRequirement.PROCESS_TREE)
    if exe == "inotifywait" and (_has_flag(rest, ("-m", "--monitor")) or _short_flag_present(rest, "m")):
        return _persistent_server_rule("watcher-inotifywait", "inotifywait --monitor keeps watching files until stopped", cleanup=CleanupRequirement.PROCESS_GROUP, confidence=ProfileConfidence.HIGH)
    return None


def _classify_build_tool(argv: list[str], exe: str) -> Classification | None:
    rest = _before_double_dash(argv[1:])
    sub = _first_positional(argv, 1)
    if exe in {"tsc", "tsc.exe", "webpack", "vite"} and rest and rest[0] in ("--version", "-v", "--help", "-h"):
        return _bounded_rule(f"{exe}-version-help", f"{exe} version/help exits quickly", confidence=ProfileConfidence.HIGH)
    if exe in {"tsc", "tsc.exe"}:
        if _has_flag(rest, ("--watch", "-w")) or _short_flag_present(rest, "w"):
            return _persistent_server_rule(
                "watcher-tsc",
                "tsc --watch keeps compiling on file changes until stopped",
                cleanup=CleanupRequirement.PROCESS_GROUP,
                confidence=ProfileConfidence.HIGH,
            )
        return _long_build_rule("tsc-build", "TypeScript compilation is a bounded build that can exceed short harness timeouts", high_volume=_has_verbose(rest))
    if exe == "webpack":
        if sub == "serve":
            return _persistent_server_rule("webpack-serve", "webpack serve runs a development server until stopped", cleanup=CleanupRequirement.PROCESS_TREE)
        if _has_flag(rest, ("--watch", "-w")) or _short_flag_present(rest, "w"):
            return _persistent_server_rule("watcher-webpack", "webpack --watch stays running and rebuilds on changes", cleanup=CleanupRequirement.PROCESS_GROUP)
        return _long_build_rule("webpack-build", "webpack builds a bundle; large builds can exceed short harness timeouts", high_volume=_has_verbose(rest))
    if exe == "vite":
        if sub == "build" or sub == "optimize":
            return _long_build_rule("vite-build", "vite build/optimize is a bounded build operation", high_volume=_has_verbose(rest))
        if sub == "preview":
            return _persistent_server_rule("vite-preview", "vite preview serves the built bundle until stopped", cleanup=CleanupRequirement.PROCESS_GROUP)
        if sub in (None, "dev", "serve"):
            return _persistent_server_rule("vite-dev-server", "vite development server keeps running until stopped and may spawn child processes", cleanup=CleanupRequirement.PROCESS_TREE)
    if exe in _PERSISTENT_SERVERS:
        allowed = _PERSISTENT_SERVERS[exe]
        if exe in {"tsx", "cargo"}:
            watcher = _classify_watchers(argv, exe)
            if watcher is not None:
                return watcher
        if allowed is None or (sub in allowed):
            if exe in {"uvicorn", "gunicorn", "flask", "fastapi"}:
                cleanup = CleanupRequirement.PROCESS_TREE
                if exe == "uvicorn":
                    return _classify_uvicorn(argv)
                if exe == "flask" and _has_flag(rest, ("--no-reload",)):
                    cleanup = CleanupRequirement.PROCESS_GROUP
                return _persistent_server_rule(
                    f"server-{exe}",
                    f"{exe} starts a persistent development/application server",
                    cleanup=cleanup,
                )
            cleanup = CleanupRequirement.PROCESS_TREE
            if exe in {"nodemon", "ts-node-dev"}:
                return _classify_watchers(argv, exe)
            if exe in {"parcel"} and _has_flag(rest, ("--watch",)):
                pass
            return _persistent_server_rule(f"server-{exe}", f"{exe} starts a persistent development server/watch process", cleanup=cleanup)
        builds = _BUILD_SUBCOMMANDS.get(exe)
        if builds and sub in builds:
            return _long_build_rule(
                f"build-{exe}",
                f"{exe} {sub} is a bounded build/test operation that can exceed short harness timeouts",
                high_volume=_has_verbose(rest),
            )
    return None


def _classify_npm_family(argv: list[str], exe: str) -> Classification | None:
    if exe not in {"npm", "pnpm"}:
        return None
    if len(argv) < 2:
        return None
    sub = argv[1]
    rest = _before_double_dash(argv[2:])
    if sub in {"install", "i", "ci", "update", "upgrade", "add"}:
        if _has_flag(rest, ("--help", "-h", "--version", "-v")) and not _has_verbose(rest):
            return _bounded_rule(f"{exe}-install-help", f"{exe} {sub} help/version exits quickly")
        return _long_build_rule(
            f"{exe}-{sub}",
            f"{exe} {sub} installs dependencies and can take longer than a short harness timeout",
            high_volume=_has_verbose(rest),
        )
    if exe == "npm" and sub == "init":
        if _has_flag(rest, ("-y", "--yes")):
            return _bounded_rule("npm-init-yes", "npm init --yes writes a default package.json and exits", confidence=ProfileConfidence.HIGH)
        return _make(
            "npm-init-interactive",
            lifecycle=Lifecycle.BOUNDED,
            interaction=Interaction.MAY_PROMPT,
            output=OutputBehavior.BOUNDED,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.EXIT_CODE,
            cleanup=CleanupRequirement.HARNESS_MANAGED,
            confidence=ProfileConfidence.HIGH,
            detail="npm init prompts for package metadata unless -y/--yes is supplied",
        )
    return None


def _classify_docker_or_kubectl(argv: list[str], exe: str, context: ContextData | None) -> Classification | None:
    if exe == "docker":
        c = _classify_docker_compose(argv, context)
        if c is not None:
            return c
        return _classify_docker(argv)
    if exe == "kubectl":
        return _classify_kubectl(argv)
    return None


def _git_commit_has_message_option(tokens: Iterable[str]) -> bool:
    """True when git commit is given a message/edit-suppressing option (including -am / -mmsg)."""
    long_flags = ("--message", "--file", "--no-edit", "--reuse-message", "--reedit-message", "--fixup", "--squash")
    for tok in tokens:
        if _has_flag([tok], long_flags):
            return True
        if tok.startswith("-") and not tok.startswith("--") and len(tok) > 1:
            if any(ch in tok[1:] for ch in "mFCc"):
                return True
    return False


def _classify_interactive(argv: list[str], exe: str) -> Classification | None:
    rest = _before_double_dash(argv[1:])
    if exe in _TUI_EDITORS:
        return _make(
            f"interactive-editor-{exe}",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.STREAMING,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_GROUP,
            confidence=ProfileConfidence.HIGH,
            detail=f"{exe} is a full-screen interactive editor that requires a TTY",
        )
    if exe in _TUI_PAGERS:
        return _make(
            f"interactive-pager-{exe}",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.BOUNDED,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_GROUP,
            confidence=ProfileConfidence.HIGH,
            detail=f"{exe} is an interactive pager/reader that waits for terminal input",
        )
    if exe in _TUI_MONITORS:
        return _make(
            f"interactive-monitor-{exe}",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.STREAMING,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_GROUP,
            confidence=ProfileConfidence.HIGH,
            detail=f"{exe} is a full-screen interactive monitor that requires a TTY",
        )
    if exe == "watch":
        return _make(
            "watch-tui",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.STREAMING,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_TREE,
            confidence=ProfileConfidence.MEDIUM,
            detail="watch repeatedly runs a command and redraws a terminal screen; it is treated as TTY-oriented and persistent (statically inferred)",
        )
    if exe == "git" and len(argv) >= 2:
        sub = argv[1]
        if sub == "rebase" and (_has_flag(rest, ("-i", "--interactive")) or _short_flag_present(rest, "i")):
            return _make(
                "git-rebase-interactive",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.TTY_REQUIRED,
                output=OutputBehavior.BOUNDED,
                mode=RecommendedMode.INTERACTIVE,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.HIGH,
                detail="git rebase --interactive opens an editor and requires a TTY",
            )
        if sub == "add" and (_has_flag(rest, ("-p", "--patch", "-i", "--interactive")) or _short_flag_present(rest, "pi") or _short_flag_present(rest, "p")):
            return _make(
                "git-add-interactive",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.TTY_REQUIRED,
                output=OutputBehavior.BOUNDED,
                mode=RecommendedMode.INTERACTIVE,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.HIGH,
                detail="git add --patch/--interactive prompts for hunk choices and requires a TTY",
            )
        if sub == "commit" and not _git_commit_has_message_option(argv[2:]):
            return _make(
                "git-commit-editor",
                lifecycle=Lifecycle.BOUNDED,
                interaction=Interaction.TTY_REQUIRED,
                output=OutputBehavior.BOUNDED,
                mode=RecommendedMode.INTERACTIVE,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.MEDIUM,
                detail="git commit without a message option opens an editor, which requires a TTY",
            )
    if exe == "docker" and len(argv) >= 2 and argv[1] == "exec":
        if _has_it_flags(rest):
            return _make(
                "docker-exec-interactive",
                lifecycle=Lifecycle.PERSISTENT,
                interaction=Interaction.TTY_REQUIRED,
                output=OutputBehavior.STREAMING,
                mode=RecommendedMode.INTERACTIVE,
                completion=CompletionStrategy.USER_STOP,
                cleanup=CleanupRequirement.PROCESS_GROUP,
                confidence=ProfileConfidence.MEDIUM,
                detail="docker exec with interactive/TTY flags opens an interactive session",
            )
    if exe in {"bash", "sh", "zsh", "fish"} and not rest:
        return _make(
            "interactive-shell",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.STREAMING,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_TREE,
            confidence=ProfileConfidence.MEDIUM,
            detail=f"{exe} without -c/script starts an interactive shell",
        )
    if exe == "node" and not rest:
        return _make(
            "node-repl",
            lifecycle=Lifecycle.PERSISTENT,
            interaction=Interaction.TTY_REQUIRED,
            output=OutputBehavior.STREAMING,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.USER_STOP,
            cleanup=CleanupRequirement.PROCESS_GROUP,
            confidence=ProfileConfidence.MEDIUM,
            detail="node without a script starts an interactive REPL",
        )
    if exe == "ssh":
        positionals: list[str] = []
        skip_next = False
        value_opts = {"-p", "-i", "-l", "-o", "-F", "-J", "-L", "-R", "-D", "-W", "-b", "-c", "-e", "-m", "-O", "-Q", "-S", "-w"}
        for tok in rest:
            if skip_next:
                skip_next = False
                continue
            if tok in value_opts:
                skip_next = True
                continue
            if tok.startswith("-"):
                continue
            positionals.append(tok)
        if len(positionals) == 1:
            return _make(
                "ssh-interactive-shell",
                lifecycle=Lifecycle.PERSISTENT,
                interaction=Interaction.TTY_REQUIRED,
                output=OutputBehavior.STREAMING,
                mode=RecommendedMode.INTERACTIVE,
                completion=CompletionStrategy.USER_STOP,
                cleanup=CleanupRequirement.PROCESS_GROUP,
                confidence=ProfileConfidence.MEDIUM,
                detail="ssh with only a host opens an interactive remote shell",
            )
        return None
    if exe == "docker" and len(argv) >= 2 and argv[1] == "login":
        return _make(
            "docker-login-prompt",
            lifecycle=Lifecycle.BOUNDED,
            interaction=Interaction.MAY_PROMPT,
            output=OutputBehavior.BOUNDED,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.EXIT_CODE,
            cleanup=CleanupRequirement.HARNESS_MANAGED,
            confidence=ProfileConfidence.HIGH,
            detail="docker login prompts for credentials when they are not supplied non-interactively",
        )
    if exe == "gh" and len(argv) >= 3 and argv[1] == "auth" and argv[2] == "login":
        if _has_flag(rest, ("--with-token",)):
            return _bounded_rule("gh-auth-login-token", "gh auth login --with-token reads a token and exits", confidence=ProfileConfidence.MEDIUM)
        return _make(
            "gh-auth-login-prompt",
            lifecycle=Lifecycle.BOUNDED,
            interaction=Interaction.MAY_PROMPT,
            output=OutputBehavior.BOUNDED,
            mode=RecommendedMode.INTERACTIVE,
            completion=CompletionStrategy.EXIT_CODE,
            cleanup=CleanupRequirement.HARNESS_MANAGED,
            confidence=ProfileConfidence.MEDIUM,
            detail="gh auth login can prompt for authentication choices or a one-time code",
        )
    return None


def _classify_bounded_common(argv: list[str], exe: str) -> Classification | None:
    rest = _before_double_dash(argv[1:])
    if exe == "git" and len(argv) >= 2:
        sub = argv[1]
        if sub in {"status", "diff", "rev-parse", "describe", "show", "remote"}:
            return _bounded_rule(f"git-{sub}-bounded", f"git {sub} is normally a bounded read or summary command", confidence=ProfileConfidence.MEDIUM)
        if sub == "log":
            return _bounded_rule("git-log-bounded", "git log is normally a bounded history query", confidence=ProfileConfidence.MEDIUM)
        if sub == "commit" and _git_commit_has_message_option(argv[2:]):
            return _bounded_rule(
                "git-commit-noninteractive",
                "git commit with a message/file/no-edit option does not open an editor",
                confidence=ProfileConfidence.MEDIUM,
            )
        if sub in {"clone", "fetch", "pull", "push"}:
            # Network git operations may prompt for credentials or host keys regardless of URL scheme.
            return _make(
                f"git-{sub}-network",
                lifecycle=Lifecycle.LONG_RUNNING,
                interaction=Interaction.MAY_PROMPT,
                output=OutputBehavior.STREAMING,
                mode=RecommendedMode.FOREGROUND,
                completion=CompletionStrategy.EXIT_CODE,
                cleanup=CleanupRequirement.HARNESS_MANAGED,
                confidence=ProfileConfidence.MEDIUM,
                detail=f"git {sub} performs network/object work that can be long-running, stream progress and may prompt for credentials or host keys",
            )
    if exe == "kubectl" and len(argv) >= 2 and argv[1] in {"get", "describe"}:
        if not (_has_flag(rest, ("-w", "--watch", "--watch-only")) or _short_flag_present_with_values(rest, "w", "olnfcs")):
            return _bounded_rule(f"kubectl-{argv[1]}-bounded", f"kubectl {argv[1]} without --watch is normally a bounded query", confidence=ProfileConfidence.MEDIUM)
    if exe == "docker" and len(argv) >= 2 and argv[1] in {"ps", "images", "version", "info"}:
        return _bounded_rule(f"docker-{argv[1]}-bounded", f"docker {argv[1]} is normally a bounded query", confidence=ProfileConfidence.MEDIUM)
    if exe == "uv" and len(argv) >= 2 and argv[1] in {"--version", "-V", "--help"}:
        return _bounded_rule("uv-help", "uv version/help exits quickly")
    if exe == "uv" and len(argv) >= 2 and argv[1] == "sync":
        return _long_build_rule(
            "uv-sync",
            "uv sync installs/synchronizes Python dependencies and can take longer than a short harness timeout",
            high_volume=_has_verbose(rest),
        )
    return None


def _classify_argv_tokens(argv: list[str], context: ContextData | None, depth: int = 0, raw_command: str = "") -> Classification:
    if not argv:
        return _unknown_rule("empty-argv", "no command tokens are available for static classification")
    exe = _exe(argv[0])

    # Unwrap `uv run` into its target command while recording evidence.
    uv_inner = _uv_run_inner(argv)
    if uv_inner is not None:
        if context is not None and context.pyproject_file is not None and uv_inner[0] in context.pyproject_scripts:
            target = uv_inner[0]
            c = _unknown_rule(
                "uv-script-unclassified",
                f"uv run {target!r} maps to a project entry point whose behavior cannot be inferred statically",
                flags={"unresolved_script"},
            )
            c.add_evidence(SRC_CONTEXT, f"{context.pyproject_file}#project.scripts.{target}", f"{target} = {context.pyproject_scripts[target]}")
            return c
        inner = _classify_argv_tokens(uv_inner, context, depth=depth + 1)
        inner.add_evidence(SRC_RULE, "rule:uv-run", "uv run executes the target command in the project environment")
        if context is not None and context.pyproject_file is not None:
            inner.add_evidence(SRC_CONTEXT, context.pyproject_file, f"inspected {context.pyproject_file} (project.scripts: {', '.join(sorted(context.pyproject_scripts)) or 'none'})")
        return inner

    # Package scripts and Make targets.
    if exe in {"npm", "pnpm", "yarn"}:
        install = _classify_npm_family(argv, exe)
        if install is not None:
            return install
        script = _classify_package_script(argv, context, depth=depth)
        if script is not None:
            return script
    if exe in {"make", "gmake"}:
        make_result = _classify_make(argv, context, depth)
        if make_result is not None:
            return make_result

    for classifier in (
        lambda: _classify_interactive(argv, exe),
        lambda: _windows_shell_search(argv, exe, raw_command),
        lambda: _classify_search(argv, exe, raw_command),
        lambda: _classify_docker_or_kubectl(argv, exe, context),
        lambda: _classify_tail_and_follow(argv, exe),
        lambda: _classify_watchers(argv, exe),
        lambda: _classify_python(argv),
        lambda: _classify_pytest(argv) if exe == "pytest" else None,
        lambda: _classify_build_tool(argv, exe),
        lambda: _classify_bounded_common(argv, exe),
    ):
        result = classifier()
        if result is not None:
            return result

    detail = f"no static execution rule matches executable {exe!r}; reporting UNKNOWN instead of guessing"
    return _unknown_rule("no-static-rule", detail)


def _wrapper_prefix(full_argv: list[str], inner_argv: list[str]) -> list[str]:
    if inner_argv and len(full_argv) >= len(inner_argv) and full_argv[-len(inner_argv):] == inner_argv:
        return full_argv[: len(full_argv) - len(inner_argv)]
    return list(full_argv)


def _wrapper_effect(classification: Classification, wrapper_chain: list[str], full_argv: list[str], inner_argv: list[str]) -> None:
    """Apply conservative wrapper effects (sudo prompt, timeout, nohup) to a classification."""
    if not wrapper_chain:
        return
    chain_text = ", ".join(wrapper_chain)
    classification.add_evidence(SRC_WRAPPER, "wrapper:" + "+".join(wrapper_chain), f"command is wrapped by: {chain_text}")
    if "sudo" in wrapper_chain:
        prefix = _wrapper_prefix(full_argv, inner_argv)
        non_interactive = _wrapper_option_present(prefix, ("--non-interactive",), "n")
        if not non_interactive:
            if classification.interaction in (Interaction.NON_INTERACTIVE, Interaction.UNKNOWN):
                classification.interaction = Interaction.MAY_PROMPT
            if classification.recommended_mode in (RecommendedMode.FOREGROUND, RecommendedMode.UNKNOWN):
                classification.recommended_mode = RecommendedMode.INTERACTIVE
            classification.confidence = _downgrade(classification.confidence)
            classification.add_evidence(SRC_WRAPPER, "wrapper:sudo-prompt", "sudo may prompt for a password unless -n/--non-interactive is used or credentials are cached")
    if "timeout" in wrapper_chain:
        classification.flags.add("wrapper_timeout")
        classification.add_evidence(SRC_WRAPPER, "wrapper:timeout", "timeout wrapper supplies a user-defined timeout; termination and descendant cleanup are not guaranteed")
    if "nohup" in wrapper_chain:
        classification.add_evidence(SRC_WRAPPER, "wrapper:nohup", "nohup ignores SIGHUP; a persistent process still requires explicit stopping")


def classify(command_validity: object, context: ContextData | None) -> Classification:
    """Classify a validated command. ``command_validity`` is a ValidationResult-like object."""
    status = getattr(getattr(command_validity, "status", None), "value", None)
    argv = getattr(command_validity, "argv", None)
    wrapper_chain = list(getattr(command_validity, "wrapper_chain", None) or [])
    if status == "UNSUPPORTED" or not argv:
        c = _unknown_rule(
            "unsupported-shell-syntax",
            "command uses shell syntax outside the simple POSIX subset; execution profile is UNKNOWN (abstention)",
            source=SRC_VALIDATION,
            flags={"unsupported_shell"},
        )
        return c
    if wrapper_chain:
        inner = list(strip_wrappers(list(argv)).inner or [])
    else:
        inner = list(argv)
    if not inner:
        return _unknown_rule("no-inner-command", "could not determine the wrapped command tokens")
    raw_command = getattr(command_validity, "original_command", None) or ""
    c = _classify_argv_tokens(inner, context, depth=0, raw_command=str(raw_command))
    _wrapper_effect(c, wrapper_chain, list(argv), inner)
    return c


# ---------------------------------------------------------------------------
# Risk findings and evidence assembly
# ---------------------------------------------------------------------------

RISK_ORDER = (
    "PERSISTENT_FOREGROUND",
    "INHERITED_OUTPUT_HANDLE",
    "TTY_REQUIRED",
    "PROCESS_TREE_CLEANUP",
    "TIMEOUT_AMBIGUITY",
    "UNBOUNDED_RECURSIVE_SEARCH",
    "UNBOUNDED_OUTPUT",
    "STREAMING_OUTPUT",
    "HIGH_VOLUME_OUTPUT",
    "MAY_PROMPT",
    "UNRESOLVED_SCRIPT",
    "DETACHED_SERVICE_LEFTOVER",
    "UNSUPPORTED_SHELL_SYNTAX",
    "UNKNOWN_BEHAVIOR",
)


def derive_risks(classification: Classification, *, validity_status: str | None) -> list[tuple[str, str, str]]:
    """Return deterministic (code, severity, message) tuples derived from the profile."""
    profile = classification.profile()
    codes: set[str] = set()
    if profile.recommended_mode == RecommendedMode.BACKGROUND:
        codes.add("PERSISTENT_FOREGROUND")
    if profile.cleanup_requirement == CleanupRequirement.PROCESS_TREE and profile.lifecycle == Lifecycle.PERSISTENT:
        codes.add("INHERITED_OUTPUT_HANDLE")
    if profile.interaction == Interaction.TTY_REQUIRED:
        codes.add("TTY_REQUIRED")
    if profile.cleanup_requirement == CleanupRequirement.PROCESS_TREE:
        codes.add("PROCESS_TREE_CLEANUP")
    if profile.lifecycle == Lifecycle.LONG_RUNNING or profile.output == OutputBehavior.UNBOUNDED:
        codes.add("TIMEOUT_AMBIGUITY")
    if "wrapper_timeout" in classification.flags and profile.lifecycle != Lifecycle.BOUNDED:
        codes.add("TIMEOUT_AMBIGUITY")
    if "recursive_search_broad" in classification.flags:
        codes.add("UNBOUNDED_RECURSIVE_SEARCH")
    if profile.output == OutputBehavior.UNBOUNDED:
        codes.add("UNBOUNDED_OUTPUT")
    if profile.output == OutputBehavior.STREAMING:
        codes.add("STREAMING_OUTPUT")
    if profile.output == OutputBehavior.HIGH_VOLUME:
        codes.add("HIGH_VOLUME_OUTPUT")
    if profile.interaction == Interaction.MAY_PROMPT:
        codes.add("MAY_PROMPT")
    if "unresolved_script" in classification.flags:
        codes.add("UNRESOLVED_SCRIPT")
    if "detached_service" in classification.flags:
        codes.add("DETACHED_SERVICE_LEFTOVER")
    if "unsupported_shell" in classification.flags:
        codes.add("UNSUPPORTED_SHELL_SYNTAX")
    if _is_unknown_profile(classification) and "unsupported_shell" not in classification.flags:
        codes.add("UNKNOWN_BEHAVIOR")

    messages: dict[str, tuple[str, str]] = {
        "PERSISTENT_FOREGROUND": ("HIGH", "The command is expected to keep running; a foreground agent tool call can block until a timeout or hang."),
        "INHERITED_OUTPUT_HANDLE": ("HIGH", "Persistent commands that spawn descendants may leave child processes holding inherited stdout/stderr handles after the parent is stopped."),
        "TTY_REQUIRED": ("HIGH", "The command requires an interactive TTY and can hang or fail in a non-interactive agent shell."),
        "PROCESS_TREE_CLEANUP": ("MEDIUM", "Stopping only the parent shell may leave descendant processes running; plan process-tree cleanup and verify it."),
        "TIMEOUT_AMBIGUITY": ("MEDIUM", "The command can take longer than harness timeouts or run without a clear bound; after timeout, termination state may be ambiguous."),
        "UNBOUNDED_RECURSIVE_SEARCH": ("HIGH", "A recursive search over a broad root can run far longer than expected and keep consuming CPU/disk after a timeout."),
        "UNBOUNDED_OUTPUT": ("HIGH", "Output may be effectively unbounded; it can overflow agent context or block on stream reads."),
        "STREAMING_OUTPUT": ("MEDIUM", "Output streams continuously; a foreground call can collect or truncate an endless stream."),
        "HIGH_VOLUME_OUTPUT": ("MEDIUM", "Output may be large; expect truncation or context pressure and redirect to a file when full output matters."),
        "MAY_PROMPT": ("MEDIUM", "The command may prompt for input or credentials; in an agent shell without a TTY it can wait or fail."),
        "UNRESOLVED_SCRIPT": ("MEDIUM", "The invoked script/target could not be resolved statically; execution behavior is reported as UNKNOWN."),
        "DETACHED_SERVICE_LEFTOVER": ("MEDIUM", "The command starts detached services/containers that keep running after the command exits; plan how to stop them."),
        "UNSUPPORTED_SHELL_SYNTAX": ("INFO", "Shell syntax is outside CmdProof's simple-command parser; the execution profile abstains as UNKNOWN."),
        "UNKNOWN_BEHAVIOR": ("INFO", "Insufficient static evidence to classify lifecycle, interaction or output; CmdProof does not guess."),
    }
    out: list[tuple[str, str, str]] = []
    for code in RISK_ORDER:
        if code in codes:
            severity, message = messages[code]
            out.append((code, severity, message))
    return out
