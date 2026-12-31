#!/usr/bin/env python3
"""Developer tool: capture CLI help output and build the built-in specs.

This script is NOT used at validation time. It is run by maintainers on a
machine where the target CLIs are installed (or downloaded to an external tools
directory) to produce ``specs/<tool>/spec.json`` plus raw help snapshots under
``specs/<tool>/help/`` that serve as provenance evidence.

Usage:
    python scripts/build_specs.py [--only git,docker,...] [--no-capture]

The old snapshot files are only overwritten for tools that are rebuilt.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cmdproof.models import CommandSpec  # noqa: E402

SPECS = ROOT / "specs"
TOOLS_DIR = Path(os.environ.get("CMDPROOF_TOOLS_DIR", Path.home() / "AppData/Local/Temp/opencode/cmdproof-tools"))
CAPTURE_DATE = "2026-12-31"


# ---------------------------------------------------------------------------
# capture helpers
# ---------------------------------------------------------------------------

def run_capture(cmd: list[str], timeout: int = 30) -> str:
    env = dict(os.environ)
    env.update({"NO_COLOR": "1", "CLICOLOR": "0", "COLUMNS": "160", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"})
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            env=env,
            shell=False,
        )
        raw = proc.stdout or b""
    except subprocess.TimeoutExpired as exc:
        raw = (exc.stdout or b"") + b"\n[TIMEOUT]"
    except OSError as exc:
        return f"[CAPTURE ERROR] {exc}"
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


class Snap:
    """Captures help output and stores snapshots under specs/<tool>/help/."""

    def __init__(self, tool: str) -> None:
        self.tool = tool
        self.dir = SPECS / tool / "help"
        self.cache: dict[str, str] = {}

    def capture(self, rel: str, cmd: list[str]) -> str:
        # Root help snapshots are stored as "_root.txt" so they never collide
        # with subcommands literally named "root" (npm root, pnpm root).
        path = self.dir / f"{rel}.txt"
        if os.environ.get("CMDPROOF_REUSE_SNAPSHOTS") == "1" and path.is_file():
            text = path.read_text(encoding="utf-8")
            self.cache[rel] = text
            return text
        text = run_capture(cmd)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.cache[rel] = text
        return text

    def rel(self, rel: str) -> str:
        return f"specs/{self.tool}/help/{rel}.txt"


def opt(long: str | None = None, short: str | None = None, **kw) -> dict:
    d: dict = {}
    if long:
        d["long"] = long
    if short:
        d["short"] = short
    for k, v in kw.items():
        if v not in (None, False, [], ""):
            d[k] = v
        elif k in ("deprecated", "negatable", "accepts_bool_literal", "repeatable", "value_optional", "terminates_parsing") and v is True:
            d[k] = v
    return d


def opt_args(name: str = "args", min_count: int = 0, max_count: int | None = None, **kw) -> dict:
    return {"name": name, "min_count": min_count, "max_count": max_count, "description": "", **kw}


def dedupe_options(options: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for o in options:
        key = o.get("long") or o.get("short") or ""
        if key in seen:
            # merge missing short/aliases into existing
            for existing in out:
                if (existing.get("long") or existing.get("short")) == key:
                    if o.get("short") and not existing.get("short") and o.get("short") != key:
                        existing["short"] = o["short"]
                    for a in o.get("aliases", []):
                        existing.setdefault("aliases", [])
                        if a not in existing["aliases"]:
                            existing["aliases"].append(a)
            continue
        seen.add(key)
        out.append(o)
    return out


# ---------------------------------------------------------------------------
# pflag / cobra based parsers (docker, docker compose, gh, kubectl)
# ---------------------------------------------------------------------------

REPEATABLE_TYPES = {
    "list", "map", "strings", "stringArray", "stringSlice", "stringToString",
    "intSlice", "durationSlice", "stringToInt64", "float64Slice", "[]", "string[]",
}


def _split_double_space(text: str) -> list[str]:
    return re.split(r"\s{2,}", text.strip(), maxsplit=1)


def parse_colon_sections(text: str) -> dict[str, list[str]]:
    """Split docker/compose/kubectl style help into sections keyed by header."""
    sections: dict[str, list[str]] = {}
    cur = "_preamble"
    sections[cur] = []
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Za-z ()]+):\s*$", line)
        if m:
            cur = m.group(1).strip()
            sections.setdefault(cur, [])
            continue
        if re.match(r"^[A-Z][A-Za-z ()]+$", line) and not line.startswith(" ") and len(line) < 60:
            # header without colon (e.g. "Options inherited from parent commands")
            cur = line.strip()
            sections.setdefault(cur, [])
            continue
        sections[cur].append(line)
    return sections


def parse_pflag_lines(lines: list[str]) -> list[dict]:
    """Parse pflag-style option lines (docker / compose / gh)."""
    opts: list[dict] = []
    for line in lines:
        if not line.startswith("  ") or line.startswith("   "):
            # pflag option lines start with 2-6 spaces; detect flags after spaces
            pass
        m = re.match(r"^ {2,7}(?:-(?P<short>[A-Za-z0-9?]),?\s+)?(?P<long>--[a-z0-9][a-z0-9-]*)(?P<rest>.*)$", line)
        if not m:
            m2 = re.match(r"^ {2,7}(?P<short>-[A-Za-z0-9?])(?P<rest>\s{2,}.*)$", line)
            if not m2:
                continue
            opts.append(opt(None, m2.group("short")))
            continue
        short = m.group("short")
        long_ = m.group("long")
        rest = m.group("rest")
        takes_value = False
        value_name = None
        repeatable = False
        desc = ""
        if rest.strip():
            gap = len(rest) - len(rest.lstrip(" "))
            if gap >= 2:
                desc = rest.strip()
            else:
                parts = _split_double_space(rest)
                type_token = parts[0].strip()
                desc = parts[1].strip() if len(parts) > 1 else ""
                if type_token:
                    takes_value = True
                    value_name = type_token
                    repeatable = type_token in REPEATABLE_TYPES or type_token.endswith("Slice") or type_token.endswith("Array")
        deprecated = bool(re.search(r"(?i)\(deprecated|^deprecated\b|deprecated:", desc))
        o = opt(long_, ("-" + short) if short else None, takes_value=takes_value, value_name=value_name,
                repeatable=repeatable, deprecated=deprecated, description=desc[:300])
        if deprecated:
            o["deprecated_message"] = desc[:200]
        opts.append(o)
    return dedupe_options(opts)


def parse_kubectl_option_lines(lines: list[str]) -> list[dict]:
    opts: list[dict] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^\s+(?:-(?P<short>[A-Za-z0-9]),?\s+)?(?P<long>--[a-z0-9][a-z0-9-]*)(?:=(?P<default>[^:]*))?:\s*$", line)
        if not m:
            i += 1
            continue
        default = m.group("default")
        description = ""
        j = i + 1
        while j < len(lines) and lines[j].startswith("\t"):
            description += " " + lines[j].strip()
            j += 1
        if default in (None, "false", "true"):
            takes_value = False
            repeatable = False
        else:
            takes_value = True
            repeatable = default in ("[]", "map[]") or default.startswith("[")
        o = opt(m.group("long"), ("-" + m.group("short")) if m.group("short") else None,
                takes_value=takes_value, repeatable=repeatable, description=description.strip()[:300])
        opts.append(o)
        i = j
    return dedupe_options(opts)


def parse_docker_commands(sections: dict[str, list[str]]) -> list[tuple[str, str]]:
    cmds: list[tuple[str, str]] = []
    for header, lines in sections.items():
        if "commands" not in header.lower():
            continue
        for line in lines:
            m = re.match(r"^  ([a-z][a-z0-9-]*)\s{2,}(.*)$", line)
            if m:
                cmds.append((m.group(1), m.group(2).strip()))
    # de-dup preserving order
    seen = set()
    out = []
    for name, desc in cmds:
        if name not in seen:
            seen.add(name)
            out.append((name, desc))
    return out


def parse_gh_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    cur = "_preamble"
    sections[cur] = []
    for line in text.splitlines():
        if line and not line.startswith(" ") and re.match(r"^[A-Z][A-Z ]+$", line):
            cur = line.strip()
            sections.setdefault(cur, [])
            continue
        sections[cur].append(line)
    return sections


def parse_gh_commands(sections: dict[str, list[str]], *, root: bool) -> list[tuple[str, str]]:
    cmds: list[tuple[str, str]] = []
    allowed_headers = {"CORE COMMANDS", "GITHUB ACTIONS COMMANDS", "ADDITIONAL COMMANDS"} if root else None
    for header, lines in sections.items():
        if "COMMANDS" not in header:
            continue
        if root and header not in allowed_headers:
            continue
        for line in lines:
            m = re.match(r"^  ([a-z][a-z0-9-]*):?\s{2,}(.*)$", line)
            if m:
                cmds.append((m.group(1), m.group(2).strip()))
    seen = set()
    out = []
    for name, desc in cmds:
        if name not in seen:
            seen.add(name)
            out.append((name, desc))
    return out


def parse_kubectl_commands(sections: dict[str, list[str]]) -> list[tuple[str, str]]:
    cmds: list[tuple[str, str]] = []
    for header, lines in sections.items():
        if "commands" not in header.lower():
            continue
        for line in lines:
            m = re.match(r"^  ([a-z][a-z0-9-]*)\s{2,}(.*)$", line)
            if m:
                cmds.append((m.group(1), m.group(2).strip()))
    seen = set()
    out = []
    for name, desc in cmds:
        if name not in seen:
            seen.add(name)
            out.append((name, desc))
    return out


# ---------------------------------------------------------------------------
# clap based parser (uv, pnpm)
# ---------------------------------------------------------------------------

def parse_clap_commands(sections: dict[str, list[str]]) -> list[dict]:
    cmds: list[dict] = []
    for header, lines in sections.items():
        if header.strip().lower() != "commands":
            continue
        for line in lines:
            m = re.match(r"^  ([a-z0-9][a-z0-9_-]*)\s{2,}(.*)$", line)
            if not m:
                continue
            name, desc = m.group(1), m.group(2).strip()
            aliases: list[str] = []
            am = re.search(r"\[alias(?:es)?: ([^\]]+)\]", desc)
            if am:
                aliases = [a.strip() for a in am.group(1).split(",") if a.strip()]
                desc = (desc[: am.start()] + desc[am.end():]).strip()
            cmds.append({"name": name, "description": desc[:300], "aliases": aliases})
    return cmds


def parse_clap_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"_preamble": []}
    cur = "_preamble"
    for line in text.splitlines():
        if line and not line.startswith(" ") and line.rstrip().endswith(":") and len(line) < 60:
            cur = line.rstrip()[:-1].strip()
            sections.setdefault(cur, [])
            continue
        sections[cur].append(line)
    return sections


def parse_clap_options(sections: dict[str, list[str]], *, skip_global_sections: bool) -> list[dict]:
    # "Python options" / "Index options" / "Resolver options" are command
    # specific in subcommand help (e.g. `uv venv --python`), so only the
    # global/cache sections are skipped for subcommands.
    skip = {"global options", "cache options"} if skip_global_sections else set()
    opts: list[dict] = []
    for header, lines in sections.items():
        if header == "_preamble":
            continue
        if "option" not in header.lower():
            continue
        if header.strip().lower() in skip:
            continue
        current: dict | None = None
        desc_lines: list[str] = []

        def finalize() -> None:
            nonlocal current, desc_lines
            if current is None:
                return
            desc = " ".join(x.strip() for x in desc_lines if x.strip())
            desc = re.sub(r"\s+", " ", desc).strip()
            pm = re.search(r"\[possible values: ([^\]]+)\]", desc)
            if pm:
                vals = [v.strip() for v in pm.group(1).split(",") if v.strip()]
                if vals:
                    current["value_choices"] = vals
                    current.setdefault("takes_value", True)
            am = re.search(r"\[alias(?:es)?: ([^\]]+)\]", desc)
            if am:
                for a in am.group(1).split(","):
                    a = a.strip()
                    if a.startswith("-") and not current.get("short") and not a.startswith("--") and len(a) == 2:
                        current["short"] = a
                    elif a.startswith("-"):
                        current.setdefault("aliases", [])
                        if a not in current["aliases"] and a != current.get("long"):
                            current["aliases"].append(a)
            if re.search(r"\(Deprecated|\[deprecated\]|Deprecated:", desc, re.I):
                current["deprecated"] = True
                dm = re.search(r"\(Deprecated[^)]*\)", desc)
                if dm:
                    current["deprecated_message"] = dm.group(0)[:200]
            current["description"] = desc[:300] or current.get("description", "")
            opts.append(current)
            current = None
            desc_lines = []

        for line in lines:
            hm = None
            if line.startswith("  -") or line.startswith("      --"):
                hm = re.match(
                    r"^(?P<indent> {2,6})(?:-(?P<short>[A-Za-z0-9?]),?\s+)?--(?P<long>[a-z0-9][a-z0-9-]*)(?P<rest>.*)$",
                    line,
                )
                if hm is None:
                    hm_s = re.match(r"^(?P<indent> {2,6})-(?P<short>[A-Za-z0-9?])(?P<rest>\s+.*)$", line)
                    if hm_s and (hm_s.group("rest").strip() == "" or len(hm_s.group("rest").lstrip(" ")) > 0):
                        hm = hm_s
            if hm is not None:
                finalize()
                short = hm.groupdict().get("short")
                long_ = hm.groupdict().get("long")
                rest = (hm.group("rest") or "").strip()
                takes_value = False
                value_optional = False
                repeatable = False
                value_name = None
                # split value spec from inline description
                value_part = rest
                inline_desc = ""
                if rest:
                    vsplit = re.split(r"\s{2,}", rest, maxsplit=1)
                    value_part = vsplit[0].strip()
                    inline_desc = vsplit[1].strip() if len(vsplit) > 1 else ""
                if value_part.endswith("..."):
                    repeatable = True
                    value_part = value_part[:-3].strip()
                if value_part:
                    mval = re.match(r"^\[?=?<([^>]+)>\]?(\.\.\.)?$", value_part)
                    if mval:
                        takes_value = True
                        value_name = mval.group(1)
                        if value_part.startswith("[") or value_part.startswith("="):
                            value_optional = value_part.startswith("[")
                        if mval.group(2):
                            repeatable = True
                    elif value_part == "...":
                        repeatable = True
                current = opt(
                    ("--" + long_) if long_ else None,
                    ("-" + short) if short else None,
                    takes_value=takes_value,
                    value_optional=value_optional,
                    value_name=value_name,
                    repeatable=repeatable,
                )
                if inline_desc:
                    desc_lines = [inline_desc]
                else:
                    desc_lines = []
                continue
            if current is not None:
                if line.strip() == "":
                    continue
                if line.startswith("          ") or line.startswith("    "):
                    desc_lines.append(line)
                else:
                    finalize()
        finalize()
    cleaned: list[dict] = []
    for o in dedupe_options(opts):
        if o.get("value_name") is None:
            o.pop("value_name", None)
        if o.get("value_choices"):
            o["takes_value"] = True
        cleaned.append(o)
    return cleaned


# ---------------------------------------------------------------------------
# argparse parser (pytest)
# ---------------------------------------------------------------------------

def parse_argparse_options(text: str) -> list[dict]:
    lines = text.splitlines()
    desc_col = None
    for line in lines:
        if re.match(r"^  -{1,2}[A-Za-z0-9]", line):
            m = re.search(r"\s{2,}(\S.*)$", line[3:])
            if m:
                col = 3 + m.start() + (len(m.group(0)) - len(m.group(1)))
                if desc_col is None or col < desc_col:
                    desc_col = col
    if desc_col is None:
        desc_col = 26
    opts: list[dict] = []
    for line in lines:
        if not re.match(r"^  -{1,2}[A-Za-z0-9]", line):
            continue
        spec = line[2:desc_col].strip() if len(line) > desc_col and line[desc_col - 1 : desc_col] == " " else line[2:].strip()
        spec = spec.strip()
        # Split aliases on commas that introduce another option ("-k, --foo"),
        # never inside choice braces like "--import-mode={prepend,append,importlib}".
        parts = [p.strip() for p in re.split(r",\s*(?=-)", spec) if p.strip()]
        long_ = None
        short = None
        aliases: list[str] = []
        takes_value = False
        value_optional = False
        value_name = None
        choices: list[str] | None = None
        ok = True
        for p in parts:
            m = re.match(r"^(-{1,2}[A-Za-z0-9][A-Za-z0-9-]*)(?:[= ](.+))?$", p)
            if not m:
                ok = False
                break
            name, val = m.group(1), m.group(2)
            if name.startswith("--"):
                if long_ is None:
                    long_ = name
                elif name != long_:
                    aliases.append(name)
            else:
                if short is None:
                    short = name
                elif name != short:
                    aliases.append(name)
            if val is not None:
                takes_value = True
                v = val.strip()
                if v.startswith("[") and v.endswith("]"):
                    value_optional = True
                    v = v[1:-1]
                if v.startswith("{") and v.endswith("}"):
                    choices = [c.strip() for c in v[1:-1].split(",") if c.strip()]
                    value_name = "choice"
                else:
                    value_name = v
        if not ok or not (long_ or short):
            continue
        opts.append(
            opt(long_, short, aliases=aliases, takes_value=takes_value, value_optional=value_optional,
                value_name=value_name, value_choices=choices)
        )
    # aliases field may be missing; normalise
    for o in opts:
        if not o.get("aliases"):
            o.pop("aliases", None)
    return dedupe_options(opts)


# ---------------------------------------------------------------------------
# git parser
# ---------------------------------------------------------------------------

def parse_git_options(text: str) -> list[dict]:
    """Parse `git <cmd> -h` style option tables (2- or 4-space indented)."""
    opts: list[dict] = []
    cur: dict | None = None
    desc_lines: list[str] = []

    def finalize() -> None:
        nonlocal cur, desc_lines
        if cur is None:
            return
        desc = " ".join(d.strip() for d in desc_lines if d.strip())
        cur["description"] = desc[:300]
        if "(deprecated)" in desc.lower():
            cur["deprecated"] = True
            cur["deprecated_message"] = desc[:200]
        opts.append(cur)
        cur = None
        desc_lines = []

    for line in text.splitlines():
        m = re.match(r"^ {2,4}(-[^\s].*)$", line)
        if not m:
            if cur is not None and line.startswith(" " * 8) and line.strip():
                desc_lines.append(line)
            continue
        body = m.group(1).rstrip()
        parts = re.split(r"\s{2,}", body, maxsplit=1)
        spec = parts[0].strip()
        inline = parts[1].strip() if len(parts) > 1 else ""
        short = None
        long_name = None
        negatable = False
        optional = False
        takes_value = False
        value_name = None
        if re.match(r"^-[A-Za-z0-9?],\s+--", spec):
            short = spec[0:2]
            spec = spec[4:].strip()
        if spec.startswith("--"):
            lm = re.match(r"^--(?:\[no-\])?(?P<name>[a-z0-9][a-z0-9-]*)(?P<rest>.*)$", spec)
            if not lm:
                continue
            if spec.startswith("--[no-]"):
                negatable = True
            long_name = lm.group("name")
            rest = lm.group("rest").strip()
            if rest:
                takes_value = True
                if rest.startswith("[="):
                    optional = True
                if rest.startswith("[=<"):
                    value_name = rest[3:-2] if rest.endswith(">]") else rest[3:]
                elif rest.startswith("<") and ">" in rest:
                    value_name = rest[1 : rest.index(">")]
                else:
                    value_name = rest[:40]
        elif re.match(r"^-[A-Za-z0-9?]", spec) and short is None:
            short = spec[0:2]
            rest = spec[2:].strip()
            if rest:
                takes_value = True
                if rest.startswith("<") and ">" in rest:
                    value_name = rest[1 : rest.index(">")]
                else:
                    value_name = rest[:40]
        else:
            continue
        finalize()
        if value_name:
            value_name = re.sub(r"[<>\[\]=]|\.\.\.", "", value_name).strip() or None
        cur = opt(
            ("--" + long_name) if long_name else None,
            short,
            takes_value=takes_value,
            value_optional=optional,
            value_name=value_name,
            negatable=negatable and not takes_value,
        )
        desc_lines = [inline] if inline else []
    finalize()
    return dedupe_options(opts)


NPM_BOOL_KEYS = {"accepts_bool_literal": True, "value_optional": True, "negatable": True}


def parse_npm_help(text: str) -> tuple[list[dict], list[str]]:
    lines = text.splitlines()
    # description = first non-empty line
    desc = next((l.strip() for l in lines if l.strip()), "")
    # synopsis block
    syn = ""
    try:
        idx = next(i for i, l in enumerate(lines) if l.strip() == "Options:")
        block = []
        for l in lines[idx + 1 :]:
            if not l.strip():
                break
            block.append(l.strip())
        syn = " ".join(block)
    except StopIteration:
        syn = ""
    names: dict[str, dict] = {}
    # header entries
    for line in lines:
        hm = re.match(r"^  (-[A-Za-z])(?:\|(--[a-z0-9-]+))?$", line) or re.match(r"^  (--[a-z0-9-]+)$", line)
        if hm:
            if hm.lastindex == 2 and hm.group(2):
                names.setdefault(hm.group(2), {})["short"] = hm.group(1)
            else:
                names.setdefault(hm.group(1), {})
    # synopsis details
    for m in re.finditer(r"(-[A-Za-z])\|(--[a-z0-9-]+)", syn):
        names.setdefault(m.group(2), {}).setdefault("short", m.group(1))
    for m in re.finditer(r"(--[a-z0-9-]+)", syn):
        flag = m.group(1)
        entry = names.setdefault(flag, {})
        tail = syn[m.end() : m.end() + 200]
        vm = re.match(r"\s*<([^>]+)>", tail)
        if vm:
            entry["value"] = vm.group(1)
    counts: dict[str, int] = {}
    for m in re.finditer(r"--[a-z0-9-]+", syn):
        counts[m.group(0)] = counts.get(m.group(0), 0) + 1
    # aliases line
    aliases: list[str] = []
    for line in lines:
        am = re.match(r"^aliases:\s*(.+)$", line.strip())
        if am:
            aliases = [a.strip() for a in am.group(1).split(",") if a.strip()]
    out: list[dict] = []
    used_shorts: set[str] = set()
    no_flags = {n for n in names if n.startswith("--no-")}
    for name, info in names.items():
        short = info.get("short")
        if short in used_shorts:
            short = None
        if short:
            used_shorts.add(short)
        val = info.get("value")
        if val:
            choices = None
            v = val.strip()
            if "|" in v and "..." not in v and not v.startswith("package-spec"):
                parts = [p.strip() for p in v.split("|") if p.strip()]
                if len(parts) > 1:
                    choices = parts
            o = opt(name, short, takes_value=True, value_name=",".join(v.split("|"))[:40], value_choices=choices,
                    repeatable=counts.get(name, 0) > 1)
        else:
            o = opt(name, short, **NPM_BOOL_KEYS)
            if counts.get(name, 0) > 1:
                o["repeatable"] = True
        out.append(o)
    # fold --no-X into negatable X for booleans
    positives = {o.get("long") for o in out}
    final: list[dict] = []
    for o in out:
        long_ = o.get("long")
        if long_ and long_.startswith("--no-") and ("--" + long_[5:]) in positives:
            continue
        final.append(o)
    return dedupe_options(final), aliases


# ---------------------------------------------------------------------------
# shared recursive help capture
# ---------------------------------------------------------------------------

def capture_tree(
    snap: Snap,
    help_cmd: Callable[[list[str]], list[str]],
    parse_children: Callable[[str, bool], list[dict]],
    *,
    max_depth: int = 1,
    snap_name: Callable[[list[str]], str] = lambda p: "_".join(p),
    root_text: str,
) -> list[dict]:
    """Recursively capture subcommand help. Returns a list of node dicts with '_text'."""

    def walk(path: list[str], text: str, depth: int) -> list[dict]:
        children = parse_children(text, depth == 0)
        nodes: list[dict] = []
        for ch in children:
            name = ch["name"]
            child_path = path + [name]
            child_text = snap.capture(snap_name(child_path), help_cmd(child_path))
            node = dict(ch)
            node["_text"] = child_text
            if depth < max_depth:
                sub = walk(child_path, child_text, depth + 1)
                if sub:
                    node["subcommands"] = sub
            nodes.append(node)
        return nodes

    return walk([], root_text, 0)


def nodes_to_subcommands(nodes: list[dict], parse_options: Callable[[str], list[dict]], *,
                         parse_children: Callable[[str, bool], list[dict]],
                         force_positionals: Callable[[list[str]], list[dict] | None] | None = None,
                         path: list[str] | None = None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    path = path or []
    for node in nodes:
        name = node["name"]
        text = node["_text"]
        cur_path = path + [name]
        options = parse_options(text)
        subs = node.get("subcommands", [])
        sub: dict = {
            "name": name,
            "description": (node.get("description") or "").strip()[:300],
            "options": options,
        }
        if node.get("aliases"):
            sub["aliases"] = node["aliases"]
        if subs:
            sub["subcommands"] = nodes_to_subcommands(subs, parse_options, parse_children=parse_children,
                                                      force_positionals=force_positionals, path=cur_path)
            pos = force_positionals(cur_path) if force_positionals else None
            sub["positionals"] = pos or []
            if not options:
                sub["unknown_option_policy"] = "open"
        else:
            pos = force_positionals(cur_path) if force_positionals else None
            sub["positionals"] = pos if pos is not None else [opt_args()]
            if not options:
                # Only treat an empty option table as "opaque" when the help
                # text does not even look like a usage page (capture/format
                # failure). A parsed usage page with no local options is a
                # genuine zero-option command (e.g. `docker tag`).
                looks_parsed = "usage" in text.lower()
                if not looks_parsed:
                    sub["opaque"] = True
        if any(c.get("_has_children") for c in subs):
            sub["unknown_subcommand_policy"] = "open"
        out[name] = sub
    return out


# ---------------------------------------------------------------------------
# tool builders
# ---------------------------------------------------------------------------

def first_line(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def git_global_options() -> list[dict]:
    return [
        opt("--version", "-v", description="Print the Git suite version"),
        opt("--help", "-h", description="Print usage information"),
        opt(None, "-C", takes_value=True, value_name="path", repeatable=True, description="Run as if git was started in <path>"),
        opt(None, "-c", takes_value=True, value_name="name=value", repeatable=True, description="Pass a configuration parameter"),
        opt("--exec-path", takes_value=True, value_optional=True, value_name="path"),
        opt("--html-path"),
        opt("--man-path"),
        opt("--info-path"),
        opt("--paginate", "-p"),
        opt("--no-pager", "-P"),
        opt("--no-replace-objects"),
        opt("--no-lazy-fetch"),
        opt("--no-optional-locks"),
        opt("--no-advice"),
        opt("--bare"),
        opt("--git-dir", takes_value=True, value_name="path"),
        opt("--work-tree", takes_value=True, value_name="path"),
        opt("--namespace", takes_value=True, value_name="name"),
        opt("--config-env", takes_value=True, value_name="name=envvar", repeatable=True),
        opt("--super-prefix", takes_value=True, value_name="path"),
        opt("--list-cmds", takes_value=True, value_name="group"),
    ]


def git_stash_subcommands() -> dict[str, dict]:
    common_push = [
        opt("--patch", "-p"), opt("--staged", "-S"), opt("--keep-index", "-k", negatable=True),
        opt("--quiet", "-q", negatable=True), opt("--include-untracked", "-u", negatable=True),
        opt("--all", "-a", negatable=True), opt("--message", "-m", takes_value=True, value_name="message"),
        opt("--pathspec-from-file", takes_value=True, value_name="file"), opt("--pathspec-file-nul"),
    ]
    pop_apply = [opt("--index"), opt("--quiet", "-q")]
    return {
        "push": {"name": "push", "description": "Push a new stash entry", "options": list(common_push),
                 "positionals": [opt_args("pathspec")]},
        "save": {"name": "save", "description": "Save your local modifications (deprecated)", "options": [o for o in common_push if o.get("long") not in ("--staged", "--message")],
                 "deprecated": True, "deprecated_message": "use 'git stash push' instead", "positionals": [opt_args("message")]},
        "pop": {"name": "pop", "description": "Remove a single stash and apply it", "options": list(pop_apply),
                "positionals": [opt_args("stash", 0, 1)]},
        "apply": {"name": "apply", "description": "Apply the changes recorded in a stash", "options": list(pop_apply),
                  "positionals": [opt_args("stash", 0, 1)]},
        "drop": {"name": "drop", "description": "Remove a single stash entry", "options": [opt("--quiet", "-q")],
                 "positionals": [opt_args("stash", 0, 1)]},
        "list": {"name": "list", "description": "List stash entries", "options": [],
                 "positionals": [opt_args("log-options")]},
        "show": {"name": "show", "description": "Show changes recorded in the stash", "options": [
            opt("--include-untracked", "-u"), opt("--only-untracked"), opt("--patch", "-p"), opt("--stat")],
                 "positionals": [opt_args("stash", 0, 1)]},
        "clear": {"name": "clear", "description": "Remove all stash entries", "options": [], "positionals": []},
        "branch": {"name": "branch", "description": "Create a branch from a stash", "options": [],
                   "positionals": [opt_args("branchname", 1, 1), opt_args("stash", 0, 1)]},
        "create": {"name": "create", "description": "Create a stash commit without storing it", "options": [], "positionals": [opt_args("message", 0, 1)]},
        "store": {"name": "store", "description": "Store a stash commit", "options": [
            opt("--message", "-m", takes_value=True, value_name="message"), opt("--quiet", "-q")],
                  "positionals": [opt_args("commit", 1, 1)]},
    }


def git_remote_subcommands() -> dict[str, dict]:
    return {
        "add": {"name": "add", "description": "Add a remote", "options": [
            opt("--track", "-t", takes_value=True, value_name="branch", repeatable=True),
            opt("--mirror", "-m"), opt("--tags", negatable=True), opt("--master", takes_value=True, value_name="branch"),
        ], "positionals": [opt_args("name", 1, 1), opt_args("url", 1, 1)]},
        "remove": {"name": "remove", "aliases": ["rm"], "description": "Remove a remote", "options": [],
                   "positionals": [opt_args("name", 1, 1)]},
        "rename": {"name": "rename", "description": "Rename a remote", "options": [],
                   "positionals": [opt_args("old", 1, 1), opt_args("new", 1, 1)]},
        "set-url": {"name": "set-url", "description": "Change the URL of a remote", "options": [
            opt("--push"), opt("--add"), opt("--delete")],
                    "positionals": [opt_args("name", 1, 1), opt_args("newurl", 2, 2)]},
        "get-url": {"name": "get-url", "description": "Print the URL of a remote", "options": [opt("--push"), opt("--all")],
                    "positionals": [opt_args("name", 1, 1)]},
        "show": {"name": "show", "description": "Show information about a remote", "options": [
            opt(None, "-n")], "positionals": [opt_args("remote", 1, 1)]},
        "prune": {"name": "prune", "description": "Delete stale remote-tracking branches", "options": [
            opt("--dry-run", "-n"), opt("--verbose", "-v")], "positionals": [opt_args("remote", 0, 1)]},
        "update": {"name": "update", "description": "Fetch updates for remotes", "options": [
            opt("--prune", "-p"), opt("--verbose", "-v")], "positionals": [opt_args("group", 0, None)]},
        "set-head": {"name": "set-head", "description": "Set or delete the default branch of a remote", "options": [
            opt("--auto", "-a"), opt("--delete", "-d")],
                     "positionals": [opt_args("remote", 1, 1), opt_args("branch", 0, 1)]},
    }


GIT_EXTRA_COMMANDS = {
    "add", "am", "apply", "archive", "bisect", "blame", "branch", "bundle", "cat-file", "check-ignore", "checkout",
    "cherry", "cherry-pick", "clean", "clone", "commit", "config", "describe", "diff", "fetch", "for-each-ref",
    "format-patch", "fsck", "gc", "grep", "help", "init", "log", "ls-files", "ls-remote", "ls-tree", "maintenance",
    "merge", "merge-base", "mv", "notes", "pull", "push", "range-diff", "rebase", "reflog", "remote", "reset",
    "restore", "rev-list", "rev-parse", "revert", "rm", "shortlog", "show", "show-ref", "sparse-checkout", "stash",
    "status", "submodule", "switch", "symbolic-ref", "tag", "version", "worktree",
}

# git log/show read most of their flags from the man page, not from `-h`; these
# curated entries cover the commonly used options printed by `git log --help`.
GIT_LOG_EXTRA_OPTIONS: list[dict] = [
    opt("--oneline"), opt("--graph"), opt("--decorate", takes_value=True, value_optional=True, value_name="style"),
    opt("--no-decorate"), opt("--pretty", takes_value=True, value_optional=True, value_name="format"),
    opt("--format", takes_value=True, value_name="format"), opt("--abbrev-commit"), opt("--no-abbrev-commit"),
    opt("--stat", takes_value=True, value_optional=True, value_name="width"), opt("--numstat"), opt("--shortstat"),
    opt("--date", takes_value=True, value_name="format"), opt("--author", takes_value=True, value_name="pattern"),
    opt("--committer", takes_value=True, value_name="pattern"), opt("--grep", takes_value=True, value_name="pattern", repeatable=True),
    opt("--grep-reflog", takes_value=True, value_name="pattern", repeatable=True),
    opt("--all-match"), opt("--invert-grep"), opt("--regexp-ignore-case", "-i"), opt("--basic-regexp"),
    opt("--extended-regexp", "-E"), opt("--fixed-strings", "-F"), opt("--perl-regexp"),
    opt("--all"), opt("--branches", takes_value=True, value_optional=True, value_name="pattern"),
    opt("--tags", takes_value=True, value_optional=True, value_name="pattern"),
    opt("--remotes", takes_value=True, value_optional=True, value_name="pattern"),
    opt("--glob", takes_value=True, value_name="glob", repeatable=True), opt("--exclude", takes_value=True, value_name="glob", repeatable=True),
    opt("--max-count", "-n", takes_value=True, value_name="number"), opt("--skip", takes_value=True, value_name="number"),
    opt("--since", takes_value=True, value_name="date"), opt("--after", takes_value=True, value_name="date"),
    opt("--until", takes_value=True, value_name="date"), opt("--before", takes_value=True, value_name="date"),
    opt("--reverse"), opt("--first-parent"), opt("--merges"), opt("--no-merges"),
    opt("--min-parents", takes_value=True, value_name="number"), opt("--max-parents", takes_value=True, value_name="number"),
    opt("--follow"), opt("--full-history"), opt("--simplify-merges"), opt("--no-renames"), opt("--renames"),
    opt("--source"), opt("--patch", "-p"), opt("--no-patch", "-s"), opt("--word-diff", takes_value=True, value_optional=True, value_name="mode"),
    opt("--color", takes_value=True, value_optional=True, value_name="when"), opt("--no-color"), opt("--abbrev", takes_value=True, value_optional=True, value_name="n"),
    opt("--relative-date"), opt("--show-signature"), opt("--left-right"), opt("--cherry-pick"), opt("--ancestry-path"),
    opt("--boundary"), opt("--topo-order"), opt("--date-order"), opt("--author-date-order"), opt("--no-walk", takes_value=True, value_optional=True, value_name="mode"),
    opt("--walk-reflogs", "-g"), opt("--decorate-refs", takes_value=True, value_name="pattern"), opt("--decorate-refs-exclude", takes_value=True, value_name="pattern"),
    opt("--clear-decorations"), opt("--line-prefix", takes_value=True, value_name="prefix"), opt("--no-notes"), opt("--notes", takes_value=True, value_optional=True, value_name="ref"),
    opt("--show-notes", takes_value=True, value_optional=True, value_name="ref"), opt("--raw"), opt("--dirstat", takes_value=True, value_optional=True, value_name="param"),
    opt("--compact-summary"), opt("--summary"), opt("--name-only"), opt("--name-status"), opt("--check"), opt("--cc"), opt("--combine"),
]


GIT_CONFIG_OPTIONS: list[dict] = [
    opt("--global"), opt("--system"), opt("--local"), opt("--worktree"),
    opt("--file", "-f", takes_value=True, value_name="file"), opt("--blob", takes_value=True, value_name="blob"),
    opt("--includes"), opt("--no-includes"), opt("--show-origin"), opt("--show-scope"),
    opt("--get"), opt("--get-all"), opt("--get-regexp"), opt("--get-urlmatch", takes_value=True, value_name="name"),
    opt("--add"), opt("--replace-all"), opt("--unset"), opt("--unset-all"),
    opt("--rename-section"), opt("--remove-section"), opt("--list", "-l"), opt("--edit", "-e"),
    opt("--type", takes_value=True, value_name="type", value_choices=["bool", "int", "bool-or-int", "path", "expiry-date", "color"]),
    opt("--bool"), opt("--int"), opt("--bool-or-int"), opt("--path"), opt("--expiry-date"),
    opt("--default", takes_value=True, value_name="value"), opt("--comment", takes_value=True, value_name="message"),
    opt("--fixed-value"), opt("--null", "-z"), opt("--name-only"), opt("--value", takes_value=True, value_name="value"),
    opt("--all"), opt("--regexp"), opt("--get-colorbool", takes_value=True, value_name="name"),
    opt("--get-color", takes_value=True, value_name="name"), opt("--stdin"),
]

GIT_REV_PARSE_OPTIONS: list[dict] = [
    opt("--parseopt"), opt("--sq-quote"), opt("--verify"), opt("--quiet", "-q"),
    opt("--short", takes_value=True, value_optional=True, value_name="length"),
    opt("--abbrev-ref", takes_value=True, value_optional=True, value_name="mode"),
    opt("--symbolic"), opt("--symbolic-full-name"), opt("--all"),
    opt("--branches", takes_value=True, value_optional=True, value_name="pattern"),
    opt("--tags", takes_value=True, value_optional=True, value_name="pattern"),
    opt("--remotes", takes_value=True, value_optional=True, value_name="pattern"),
    opt("--glob", takes_value=True, value_name="pattern", repeatable=True),
    opt("--exclude", takes_value=True, value_name="pattern", repeatable=True),
    opt("--disambiguate", takes_value=True, value_name="prefix"), opt("--default", takes_value=True, value_name="arg"),
    opt("--prefix", takes_value=True, value_name="arg"), opt("--git-dir"), opt("--git-common-dir"),
    opt("--resolve-git-dir", takes_value=True, value_name="path"), opt("--is-inside-git-dir"),
    opt("--is-inside-work-tree"), opt("--is-bare-repository"), opt("--show-toplevel"), opt("--show-prefix"),
    opt("--show-cdup"), opt("--absolute-git-dir"), opt("--revs-only"), opt("--no-revs"), opt("--flags"),
    opt("--no-flags"), opt("--not"), opt("--local-env-vars"), opt("--shared-index-path"),
    opt("--path-format", takes_value=True, value_optional=True, value_name="format"),
    opt("--show-object-format", takes_value=True, value_optional=True, value_name="format"),
]

GIT_WORKTREE_SUBS = ["add", "list", "lock", "move", "prune", "remove", "repair", "unlock"]

GIT_DIFF_EXTRA_OPTIONS: list[dict] = [
    opt("--staged", takes_value=True, value_optional=True, value_name="pathspec"),
    opt("--no-index"), opt("--merge-base"), opt("--stat", takes_value=True, value_optional=True, value_name="width"),
    opt("--numstat"), opt("--shortstat"), opt("--name-only"), opt("--name-status"),
    opt("--word-diff", takes_value=True, value_optional=True, value_name="mode"), opt("--color", takes_value=True, value_optional=True, value_name="when"),
    opt("--no-color"), opt("--output", takes_value=True, value_name="file"),
    opt("--src-prefix", takes_value=True, value_name="prefix"), opt("--dst-prefix", takes_value=True, value_name="prefix"),
    opt("--ignore-space-change", "-b"), opt("--ignore-all-space", "-w"), opt("--ignore-blank-lines"),
    opt("--function-context", "-W"), opt("--find-renames", "-M", takes_value=True, value_optional=True, value_name="n"),
    opt("--find-copies", "-C", takes_value=True, value_optional=True, value_name="n"),
    opt("--check"), opt("--summary"), opt("--histogram"), opt("--patience"), opt("--minimal"),
]


def _merge_options(opts: list[dict], extras: list[dict]) -> None:
    existing = {o.get("long") for o in opts if o.get("long")}
    existing_short = {o.get("short") for o in opts if o.get("short")}
    for extra in extras:
        if extra.get("long") in existing:
            continue
        if extra.get("short") and extra.get("short") in existing_short:
            extra = dict(extra)
            extra.pop("short", None)
        opts.append(dict(extra))
        if extra.get("long"):
            existing.add(extra["long"])


def build_git() -> CommandSpec:
    snap = Snap("git")
    root_text = snap.capture("_root", ["git", "-h"])
    commands = sorted(GIT_EXTRA_COMMANDS)
    subs: dict[str, dict] = {}
    for c in commands:
        text = snap.capture(c, ["git", c, "-h"])
        opts = parse_git_options(text)
        if c in ("log", "show"):
            _merge_options(opts, GIT_LOG_EXTRA_OPTIONS)
        elif c == "diff":
            _merge_options(opts, GIT_DIFF_EXTRA_OPTIONS)
        elif c == "config":
            _merge_options(opts, GIT_CONFIG_OPTIONS)
        elif c == "rev-parse":
            _merge_options(opts, GIT_REV_PARSE_OPTIONS)
        useful = [o for o in opts if o.get("long") != "--help"]
        has_help = any(o.get("long") == "--help" for o in opts)
        if not has_help:
            opts.append(opt("--help", "-h", description="Print usage information"))
        pos = [opt_args()]
        if c == "clone":
            pos = [opt_args("repository", 1, 1), opt_args("directory", 0, 1)]
        elif c == "init":
            pos = [opt_args("directory", 0, 1)]
        sub: dict = {"name": c, "description": first_line(text)[:200], "options": opts, "positionals": pos}
        if not useful:
            sub["opaque"] = True
        subs[c] = sub

    # stash: curated nested subcommands + push options at the parent node
    stash_subs = git_stash_subcommands()
    stash_push_opts = list(stash_subs["push"]["options"])
    subs["stash"].update(
        {
            "subcommands": stash_subs,
            "positionals": [],
            "description": "Stash the changes in a dirty working directory away",
            "options": stash_push_opts + [opt("--help", "-h", description="Print usage information")],
            "unknown_subcommand_policy": "closed",
            "opaque": False,
        }
    )
    # remote: curated nested subcommands
    subs["remote"].update(
        {
            "subcommands": git_remote_subcommands(),
            "positionals": [],
            "description": "Manage set of tracked repositories",
            "unknown_subcommand_policy": "closed",
            "opaque": False,
        }
    )
    # config and rev-parse use curated option tables on top of captured help
    subs["config"]["opaque"] = False
    subs["rev-parse"]["opaque"] = False

    # worktree: capture each nested subcommand's own help
    wt_subs: dict[str, dict] = {}
    for sname in GIT_WORKTREE_SUBS:
        wt_text = snap.capture(f"worktree_{sname}", ["git", "worktree", sname, "-h"])
        wopts = parse_git_options(wt_text)
        wuseful = [o for o in wopts if o.get("long") != "--help"]
        if not any(o.get("long") == "--help" for o in wopts):
            wopts.append(opt("--help", "-h", description="Print usage information"))
        wsub: dict = {
            "name": sname,
            "description": first_line(wt_text)[:200],
            "options": wopts,
            "positionals": [opt_args()],
        }
        if not wuseful:
            wsub["opaque"] = True
        wt_subs[sname] = wsub
    subs["worktree"].update(
        {
            "subcommands": wt_subs,
            "positionals": [],
            "unknown_subcommand_policy": "closed",
            "opaque": False,
        }
    )

    return CommandSpec.model_validate({
        "name": "git",
        "executable": "git",
        "aliases": [],
        "description": "Distributed version control system",
        "version_tested": "2.49.0",
        "version_range": ">=2.30,<3",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://git-scm.com/docs", "https://git-scm.com/docs/git#_options"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": "2.49.0.windows.1",
            "notes": "Subcommand option tables are generated from `git <cmd> -h` output captured on the maintainer's machine. Global options, git config, git rev-parse, and the nested stash/remote subcommand tables are curated from the official git documentation; worktree subcommands are captured from `git worktree <cmd> -h`.",
        },
        "confidence": "high",
        "global_options": git_global_options(),
        "subcommands": subs,
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "open",
        "notes": "git supports aliases and external git-<name> commands, so unknown subcommands are reported as UNVERIFIED unless they are a close typo of a known subcommand. Deprecated options are marked from `(deprecated)` notes in help output.",
    })


def _docker_like_family(
    *,
    name: str,
    executable: str,
    snap: Snap,
    help_cmd: Callable[[list[str]], list[str]],
    root_text: str,
    root_globals: list[dict],
    parse_children: Callable[[str, bool], list[dict]],
    parse_options: Callable[[str], list[dict]],
    positionals_fn: Callable[[list[str]], list[dict] | None],
    max_depth: int,
    docs: list[str],
    version: str,
    version_raw: str,
    version_range: str,
    description: str,
    unknown_subcommand_policy: str = "open",
    notes: str | None = None,
    snapshot_root: str = "_root",
) -> CommandSpec:
    nodes = capture_tree(snap, help_cmd, parse_children, max_depth=max_depth, root_text=root_text)
    subs = nodes_to_subcommands(nodes, parse_options, parse_children=parse_children, force_positionals=positionals_fn)
    return CommandSpec.model_validate({
        "name": name,
        "executable": executable,
        "aliases": [],
        "description": description,
        "version_tested": version,
        "version_range": version_range,
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": docs,
            "snapshot": snap.rel(snapshot_root),
            "verified_at": CAPTURE_DATE,
            "verified_version": version_raw,
            "notes": notes or "Subcommand and option tables are generated from the CLI's own --help output captured on the maintainer's machine.",
        },
        "confidence": "high",
        "global_options": root_globals,
        "subcommands": subs,
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": unknown_subcommand_policy,
    })


def build_docker() -> CommandSpec:
    docker = str(TOOLS_DIR / "docker" / "docker.exe")
    compose_bin = str(TOOLS_DIR / "docker-compose.exe")
    snap = Snap("docker")
    root_text = snap.capture("_root", [docker, "--help"])
    root_sections = parse_colon_sections(root_text)
    root_globals = parse_pflag_lines(root_sections.get("Global Options", []))

    def parse_children(text: str, is_root: bool) -> list[dict]:
        if is_root:
            return [{"name": n, "description": d} for n, d in parse_docker_commands(parse_colon_sections(text))]
        secs = parse_colon_sections(text)
        return [{"name": n, "description": d} for n, d in parse_docker_commands(secs)]

    def parse_options(text: str) -> list[dict]:
        secs = parse_colon_sections(text)
        return parse_pflag_lines(secs.get("Options", []))

    def positionals(path: list[str]) -> list[dict] | None:
        if len(path) == 1 and path[0] in DOCKER_POSITIONALS:
            return DOCKER_POSITIONALS[path[0]]
        if path[-1] in ("run", "create") and len(path) >= 1 and "compose" not in path:
            return [opt_args("image", 1, 1), opt_args("command", 0, None, pass_through_rest=True)]
        if path[-1] == "exec" and "compose" not in path:
            return [opt_args("container", 1, 1), opt_args("command", 1, None, pass_through_rest=True)]
        if path[0] == "compose":
            return COMPOSE_POSITIONALS.get(path[-1])
        return None

    spec = _docker_like_family(
        name="docker",
        executable="docker",
        snap=snap,
        help_cmd=lambda p: [docker, *p, "--help"],
        root_text=root_text,
        root_globals=root_globals,
        parse_children=parse_children,
        parse_options=parse_options,
        positionals_fn=positionals,
        max_depth=2,
        docs=["https://docs.docker.com/reference/cli/docker/"],
        version="29.10.2",
        version_raw="Docker version 29.10.2",
        version_range=">=24.0,<30",
        description="Docker CLI",
        notes="Subcommand and option tables generated from `docker <cmd> --help` output (Docker CLI 29.10.2 and Docker Compose v5.8.1). The compose subcommand tree is captured from the docker-compose binary.",
    )
    data = spec.model_dump(exclude_none=True)
    # Compose is a plugin/standalone binary but exposed as `docker compose`.
    compose_spec = _build_compose_tree(compose_bin)
    data["subcommands"]["compose"] = compose_spec
    # buildx ships as a separate CLI plugin and is not covered by the static
    # docker CLI help snapshot; mark it opaque so its arguments are UNVERIFIED.
    data["subcommands"]["buildx"] = {
        "name": "buildx",
        "description": "Docker Buildx plugin (external plugin; arguments are not verified)",
        "opaque": True,
    }
    return CommandSpec.model_validate(data)


def _build_compose_tree(compose_bin: str) -> dict:
    snap = Snap("docker-compose")

    def parse_children(text: str, is_root: bool) -> list[dict]:
        secs = parse_colon_sections(text)
        out = []
        for header, lines in secs.items():
            if "commands" not in header.lower():
                continue
            for line in lines:
                m = re.match(r"^  ([a-z][a-z0-9-]*)\s{2,}(.*)$", line)
                if m:
                    out.append({"name": m.group(1), "description": m.group(2).strip()})
        seen = set()
        res = []
        for c in out:
            if c["name"] not in seen:
                seen.add(c["name"])
                res.append(c)
        return res

    def parse_options(text: str) -> list[dict]:
        secs = parse_colon_sections(text)
        return parse_pflag_lines(secs.get("Options", []))

    root_text = snap.capture("_root", [compose_bin, "--help"])
    nodes = capture_tree(snap, lambda p: [compose_bin, *p, "--help"], parse_children, max_depth=1, root_text=root_text)
    subs = nodes_to_subcommands(nodes, parse_options, parse_children=parse_children,
                                force_positionals=lambda path: COMPOSE_POSITIONALS.get(path[-1]) if len(path) == 1 else None)
    return {
        "name": "compose",
        "description": "Define and run multi-container applications with Docker",
        "options": parse_options(root_text),
        "subcommands": subs,
        "positionals": [],
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "open",
        "doc_ref": "https://docs.docker.com/reference/cli/docker/compose/",
    }


DOCKER_POSITIONALS: dict[str, list[dict]] = {
    "run": [opt_args("image", 1, 1), opt_args("command", 0, None, pass_through_rest=True)],
    "create": [opt_args("image", 1, 1), opt_args("command", 0, None, pass_through_rest=True)],
    "exec": [opt_args("container", 1, 1), opt_args("command", 1, None, pass_through_rest=True)],
    "build": [opt_args("path", 0, 1)],
    "tag": [opt_args("source", 1, 1), opt_args("target", 1, 1)],
    "login": [opt_args("server", 0, 1)],
    "logout": [opt_args("server", 0, 1)],
    "rm": [opt_args("container", 1, None)],
    "rmi": [opt_args("image", 1, None)],
    "stop": [opt_args("container", 1, None)],
    "start": [opt_args("container", 1, None)],
    "restart": [opt_args("container", 1, None)],
    "kill": [opt_args("container", 1, None)],
    "pause": [opt_args("container", 1, None)],
    "unpause": [opt_args("container", 1, None)],
    "inspect": [opt_args("object", 1, None)],
    "pull": [opt_args("image", 1, 1)],
    "push": [opt_args("image", 1, 1)],
    "logs": [opt_args("container", 1, 1)],
    "save": [opt_args("image", 1, None)],
    "history": [opt_args("image", 1, 1)],
    "top": [opt_args("container", 0, 1)],
    "wait": [opt_args("container", 1, None)],
    "attach": [opt_args("container", 1, 1)],
    "diff": [opt_args("container", 1, 1)],
    "port": [opt_args("container", 1, 1)],
    "export": [opt_args("container", 1, 1)],
    "import": [opt_args("source", 1, 1), opt_args("destination", 0, 1)],
    "commit": [opt_args("container", 1, 1), opt_args("repository", 0, 1)],
    "rename": [opt_args("container", 1, 1), opt_args("new-name", 1, 1)],
    "update": [opt_args("container", 1, None)],
    "disable": [], "enable": [],
}

COMPOSE_POSITIONALS: dict[str, list[dict]] = {
    "up": [opt_args("service", 0, None)],
    "down": [opt_args("service", 0, None)],
    "logs": [opt_args("service", 0, None)],
    "ps": [opt_args("service", 0, None)],
    "build": [opt_args("service", 0, None)],
    "pull": [opt_args("service", 0, None)],
    "push": [opt_args("service", 0, None)],
    "restart": [opt_args("service", 0, None)],
    "stop": [opt_args("service", 0, None)],
    "start": [opt_args("service", 0, None)],
    "rm": [opt_args("service", 0, None)],
    "watch": [opt_args("service", 0, None)],
    "wait": [opt_args("service", 0, None)],
    "pause": [opt_args("service", 0, None)],
    "unpause": [opt_args("service", 0, None)],
    "scale": [opt_args("service", 0, None)],
    "exec": [opt_args("service", 1, 1), opt_args("command", 1, None, pass_through_rest=True)],
    "run": [opt_args("service", 1, 1), opt_args("command", 0, None, pass_through_rest=True)],
    "create": [opt_args("service", 0, None)],
    "publish": [opt_args("service", 0, None)],
    "top": [opt_args("service", 0, None)],
    "cp": [opt_args("args", 2, None)],
    "exec_": [],
}


KUBECTL_PURE_GROUPS = {"config", "set", "rollout", "auth", "top", "certificate"}


def build_kubectl() -> CommandSpec:
    kubectl = str(TOOLS_DIR / "kubectl.exe")
    snap = Snap("kubectl")
    root_text = snap.capture("_root", [kubectl, "--help"])
    options_text = snap.capture("root-options", [kubectl, "options"])
    root_globals = parse_kubectl_option_lines(options_text.splitlines())

    def parse_children(text: str, is_root: bool) -> list[dict]:
        return [{"name": n, "description": d} for n, d in parse_kubectl_commands(parse_colon_sections(text))]

    def parse_options(text: str) -> list[dict]:
        secs = parse_colon_sections(text)
        return parse_kubectl_option_lines(secs.get("Options", []))

    def positionals(path: list[str]) -> list[dict] | None:
        if len(path) == 1 and path[0] in KUBECTL_PURE_GROUPS:
            return None  # pure command groups have no positional arguments
        if path[0] in KUBECTL_PURE_GROUPS:
            return None  # leaf commands get the default args slot
        if len(path) == 2 and path[0] == "config" and path[1] in ("set-credentials",):
            return [opt_args("name", 1, 1)]
        return [opt_args()]

    spec = _docker_like_family(
        name="kubectl",
        executable="kubectl",
        snap=snap,
        help_cmd=lambda p: [kubectl, *p, "--help"],
        root_text=root_text,
        root_globals=root_globals,
        parse_children=parse_children,
        parse_options=parse_options,
        positionals_fn=positionals,
        max_depth=2,
        docs=["https://kubernetes.io/docs/reference/kubectl/", "https://kubernetes.io/docs/reference/kubectl/generated/"],
        version="1.38.0",
        version_raw="kubectl v1.38.0",
        version_range=">=1.28,<2",
        description="Kubernetes command-line tool",
        notes="Subcommand and option tables generated from `kubectl <cmd> --help`; global options from `kubectl options` (kubectl v1.38.0). Resource subcommands of `kubectl top` carry the kubectl resource aliases (`pod`/`pods`, `node`/`nodes`).",
        snapshot_root="_root",
    )
    data = spec.model_dump(exclude_none=True)
    top_subs = data.get("subcommands", {}).get("top", {}).get("subcommands", {})
    if "pod" in top_subs:
        top_subs["pod"]["aliases"] = ["pods", "po"]
    if "node" in top_subs:
        top_subs["node"]["aliases"] = ["nodes", "no"]
    return CommandSpec.model_validate(data)


def build_gh() -> CommandSpec:
    snap = Snap("gh")
    root_text = snap.capture("_root", ["gh", "--help"])
    root_sections = parse_gh_sections(root_text)
    root_globals = parse_pflag_lines(root_sections.get("FLAGS", []))

    def parse_children(text: str, is_root: bool) -> list[dict]:
        sections = parse_gh_sections(text)
        return [{"name": n, "description": d} for n, d in parse_gh_commands(sections, root=is_root)]

    def parse_options(text: str) -> list[dict]:
        sections = parse_gh_sections(text)
        opts = parse_pflag_lines(sections.get("FLAGS", []))
        return opts

    def parse_aliases(text: str) -> list[str]:
        sections = parse_gh_sections(text)
        out: list[str] = []
        for line in sections.get("ALIASES", []):
            parts = line.strip().split()
            if parts:
                out.append(parts[-1])
        return out

    # gh group commands are two-level; recurse and collect aliases from child help text.
    nodes = capture_tree(snap, lambda p: ["gh", *p, "--help"], parse_children, max_depth=2, root_text=root_text)
    # collect inherited global flags from first leaf help
    inherited: list[dict] = []
    for node in nodes:
        for sub in node.get("subcommands", []) or [node]:
            secs = parse_gh_sections(sub["_text"])
            if "INHERITED FLAGS" in secs:
                inherited = parse_pflag_lines(secs["INHERITED FLAGS"])
                break
        if inherited:
            break
    merged_globals = dedupe_options(root_globals + inherited)

    def annotate(nodes_list: list[dict]) -> None:
        for node in nodes_list:
            node["aliases"] = parse_aliases(node["_text"])
            if node.get("subcommands"):
                annotate(node["subcommands"])

    annotate(nodes)
    subs = nodes_to_subcommands(nodes, parse_options, parse_children=parse_children)
    return CommandSpec.model_validate({
        "name": "gh",
        "executable": "gh",
        "aliases": [],
        "description": "GitHub CLI",
        "version_tested": "2.96.0",
        "version_range": ">=2.40,<3",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://cli.github.com/manual/"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": "2.96.0 (2026-07-02)",
            "notes": "Subcommand, alias and flag tables generated from `gh <cmd> --help` output captured on the maintainer's machine.",
        },
        "confidence": "high",
        "global_options": merged_globals,
        "subcommands": subs,
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "open",
        "notes": "gh supports extensions and aliases (`gh extension`, `gh alias`), so unknown subcommands are reported as UNVERIFIED unless they are a close typo of a known subcommand.",
    })


def build_pytest() -> CommandSpec:
    pytest_bin = str(TOOLS_DIR / "pytest-venv" / "Scripts" / "pytest.exe")
    snap = Snap("pytest")
    text = snap.capture("_root", [pytest_bin, "--help"])
    version_text = snap.capture("version", [pytest_bin, "--version"])
    opts = parse_argparse_options(text)
    choice_overrides = {
        "--tb": ["auto", "long", "short", "line", "native", "no"],
        "--color": ["yes", "no", "auto"],
        "--pastebin": ["failed", "all"],
        "--capture": ["fd", "sys", "no", "tee-sys"],
        "--assert": ["plain", "rewrite"],
        "--log-level": ["NOTSET", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        "--log-cli-level": ["NOTSET", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
    }
    for o in opts:
        lname = o.get("long")
        if lname in choice_overrides:
            o["value_choices"] = choice_overrides[lname]
            o["takes_value"] = True
    # repeatable markers from help text
    for o in opts:
        if o.get("long") in ("-p",):
            pass
    for o in opts:
        if o.get("short") == "-p":
            o["repeatable"] = True
    repeatable_long = {"--ignore", "--ignore-glob", "--deselect", "--override-ini", "-o", "--durations", "--log-cli-level", "--log-level"}
    for o in opts:
        if o.get("long") in ("--ignore", "--ignore-glob", "--deselect", "--override-ini", "--durations"):
            o["repeatable"] = True
    return CommandSpec.model_validate({
        "name": "pytest",
        "executable": "pytest",
        "aliases": ["py.test"],
        "description": "Python testing framework command line",
        "version_tested": "9.0.2",
        "version_range": ">=8.0,<10",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://docs.pytest.org/en/stable/reference/reference.html#command-line-flags"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": "pytest 9.0.2",
            "notes": "Option table generated from `pytest --help` (pytest 9.0.2). Closed value choices for --tb, --color, --pastebin, --capture, --assert and log levels are curated from the same help text.",
        },
        "confidence": "high",
        "global_options": opts,
        "subcommands": {},
        "positionals": [opt_args("file_or_dir")],
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "closed",
        "notes": "pytest options can also be supplied through addopts/ini files; CmdProof only validates the command line.",
    })


def build_python() -> CommandSpec:
    snap = Snap("python")
    text = snap.capture("_root", [sys.executable, "--help"])
    version_text = run_capture([sys.executable, "--version"])
    m = re.search(r"(\d+\.\d+\.\d+)", version_text)
    pyver = m.group(1) if m else "3.14.0"
    opts = [
        opt(None, "-b", repeatable=True, description="Issue warnings about str(bytes_instance), str(bytearray_instance) and comparing bytes/bytearray with str"),
        opt(None, "-B", description="Don't write .pyc files on import"),
        opt(None, "-c", takes_value=True, value_name="cmd", terminates_parsing=True, description="Program passed in as string (terminates option list)"),
        opt(None, "-d", description="Turn on parser debugging output"),
        opt(None, "-E", description="Ignore PYTHON* environment variables"),
        opt("--help", "-h", description="Print this help message and exit"),
        opt(None, "-i", description="Inspect interactively after running script"),
        opt(None, "-I", description="Isolate Python from the user's environment (implies -E, -P and -s)"),
        opt(None, "-m", takes_value=True, value_name="mod", terminates_parsing=True, description="Run library module as a script (terminates option list)"),
        opt(None, "-O", repeatable=True, description="Remove assert and __debug__-dependent statements"),
        opt(None, "-P", description="Don't prepend a potentially unsafe path to sys.path"),
        opt(None, "-q", description="Don't print version and copyright messages on interactive startup"),
        opt(None, "-R", description="Turn on hash randomization (default)"),
        opt(None, "-s", description="Don't add user site directory to sys.path"),
        opt(None, "-S", description="Don't imply 'import site' on initialization"),
        opt(None, "-u", description="Force the stdout and stderr streams to be unbuffered"),
        opt(None, "-v", repeatable=True, description="Print a message each time a module is initialized"),
        opt("--version", "-V", description="Print the Python version number and exit"),
        opt(None, "-W", takes_value=True, value_name="arg", repeatable=True, description="Warning control"),
        opt(None, "-x", description="Skip first line of source, allowing use of non-Unix forms of #!cmd"),
        opt(None, "-X", takes_value=True, value_name="opt", repeatable=True, description="Set implementation-specific option"),
        opt("--check-hash-based-pycs", takes_value=True, value_name="mode", value_choices=["always", "default", "never"], description="Control hash-based .pyc files"),
    ]
    return CommandSpec.model_validate({
        "name": "python",
        "executable": "python",
        "aliases": ["python3"],
        "description": "CPython interpreter command line",
        "version_tested": pyver,
        "version_range": ">=3.10,<4",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://docs.python.org/3/using/cmdline.html"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": f"Python {pyver}",
            "notes": "Option table curated from `python --help` (Python 3.14.3). Python 2 is intentionally not covered by the version range.",
        },
        "confidence": "high",
        "global_options": opts,
        "subcommands": {},
        "positionals": [opt_args("script", 0, 1, pass_through_rest=True)],
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "closed",
        "notes": "Arguments after -c CODE, -m MODULE or the script path belong to the program being run and are passed through without validation.",
    })


def build_npm() -> CommandSpec:
    node = shutil.which("node") or "node"
    npm_cli = Path(r"C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js")
    npm_cmd = [node, str(npm_cli)]
    snap = Snap("npm")
    root_text = snap.capture("_root", npm_cmd + ["--help"])
    # All commands list spans several lines after "All commands:"
    commands: list[str] = []
    grab = False
    for line in root_text.splitlines():
        if line.strip() == "All commands:":
            grab = True
            continue
        if grab:
            if not line.strip():
                if commands:
                    break
                continue
            commands.extend(x.strip() for x in line.split(",") if x.strip())
    commands = sorted(set(commands))
    all_opts: list[dict] = []
    subs: dict[str, dict] = {}
    pass_through_cmds = {"run", "test", "start", "stop", "restart"}
    for c in commands:
        text = snap.capture(c, npm_cmd + [c, "--help"])
        opts, aliases = parse_npm_help(text)
        all_opts.extend(opts)
        desc = first_line(text)[:200]
        pos = [opt_args()]
        if c in pass_through_cmds:
            pos = [opt_args("script", 0, 1), opt_args("args", 0, None, pass_through_rest=True)]
        elif c in ("exec", "x"):
            pos = [opt_args("command", 0, None, pass_through_rest=True)]
        elif c in ("install", "ci", "uninstall", "update", "pack", "link", "audit"):
            pos = [opt_args("package", 0, None)]
        sub: dict = {"name": c, "description": desc, "options": [], "positionals": pos}
        if aliases:
            sub["aliases"] = aliases
        subs[c] = sub
    # Short aliases documented in npm's install/config docs but not printed in
    # the command help synopsis.
    manual_shorts = {"--save-dev": "-D", "--save-prod": "-P", "--save-optional": "-O"}
    for o in all_opts:
        if o.get("long") in manual_shorts and not o.get("short"):
            o["short"] = manual_shorts[o["long"]]
    global_opts = dedupe_options(
        [
            opt("--version", "-v", description="Print the npm version"),
            opt("--help", "-h", description="Display help"),
            opt("--long", "-l", description="Display usage info for all commands"),
            *all_opts,
        ]
    )
    return CommandSpec.model_validate({
        "name": "npm",
        "executable": "npm",
        "aliases": [],
        "description": "Node package manager CLI",
        "version_tested": "11.21.3",
        "version_range": ">=9.0,<12",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://docs.npmjs.com/cli/v11/commands/", "https://docs.npmjs.com/cli/v11/using-npm/config"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": "npm 11.21.3",
            "notes": "Command list from `npm --help`; config options merged from `npm <command> --help` output for every command.",
        },
        "confidence": "high",
        "global_options": global_opts,
        "subcommands": subs,
        "unknown_option_policy": "open",
        "unknown_subcommand_policy": "closed",
        "option_style": "npm",
        "notes": "npm accepts configuration keys as --key=value options, so unknown options are reported as UNVERIFIED unless they are a close typo of a known config option. Boolean config keys are negatable (--no-X) and accept =true/=false.",
    })


def build_pnpm() -> CommandSpec:
    node = shutil.which("node") or "node"
    snap = Snap("pnpm")

    def help_cmd(path: list[str]) -> list[str]:
        if os.name == "nt":
            return ["cmd.exe", "/c", "pnpm", *path, "--help"]
        return ["pnpm", *path, "--help"]

    root_text = snap.capture("_root", help_cmd([]))
    root_sections = parse_clap_sections(root_text)
    root_commands = parse_clap_commands(root_sections)
    root_opts = parse_clap_options(root_sections, skip_global_sections=False)
    subs: dict[str, dict] = {}
    pass_through_cmds = {"run", "test", "start", "stop", "restart", "exec", "dlx"}
    for cmd in root_commands:
        cname = cmd["name"]
        text = snap.capture(cname, help_cmd([cname]))
        secs = parse_clap_sections(text)
        opts = parse_clap_options(secs, skip_global_sections=True)
        if cname in pass_through_cmds:
            pos = [opt_args("command", 0, None, pass_through_rest=True)]
            if cname == "run":
                pos = [opt_args("script", 0, 1), opt_args("args", 0, None, pass_through_rest=True)]
        else:
            pos = [opt_args()]
        sub: dict = {"name": cname, "description": cmd["description"], "options": opts, "positionals": pos}
        if cmd.get("aliases"):
            sub["aliases"] = cmd["aliases"]
        if not opts:
            sub["unknown_option_policy"] = "open"
        subs[cname] = sub
    return CommandSpec.model_validate({
        "name": "pnpm",
        "executable": "pnpm",
        "aliases": [],
        "description": "Fast, disk space efficient package manager",
        "version_tested": "12.19.0",
        "version_range": ">=9.0,<13",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://pnpm.io/cli/"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": "pnpm 12.19.0",
            "notes": "Commands, aliases and options generated from `pnpm --help` and `pnpm <command> --help` output captured on the maintainer's machine.",
        },
        "confidence": "high",
        "global_options": root_opts,
        "subcommands": subs,
        "unknown_option_policy": "open",
        "unknown_subcommand_policy": "open",
        "notes": "pnpm accepts universal rc-options on every command and runs package scripts via `pnpm <script>`, so unknown options and unknown subcommands are reported as UNVERIFIED unless they are a close typo of a known option or command.",
    })


def build_uv() -> CommandSpec:
    base = [sys.executable, "-m", "uv"]
    snap = Snap("uv")
    root_text = snap.capture("_root", base + ["--help"])
    version_text = run_capture(base + ["--version"])
    vm = re.search(r"(\d+\.\d+\.\d+)", version_text)
    version = vm.group(1) if vm else "0.14.0"
    root_sections = parse_clap_sections(root_text)
    root_opts = parse_clap_options(root_sections, skip_global_sections=False)

    def help_cmd(path: list[str]) -> list[str]:
        return base + list(path) + ["--help"]

    def parse_children(text: str, is_root: bool) -> list[dict]:
        secs = parse_clap_sections(text)
        return parse_clap_commands(secs)

    def parse_options(text: str) -> list[dict]:
        secs = parse_clap_sections(text)
        return parse_clap_options(secs, skip_global_sections=True)

    nodes = capture_tree(snap, help_cmd, parse_children, max_depth=2, root_text=root_text)

    def positionals(path: list[str]) -> list[dict] | None:
        if path[-1] == "run" and len(path) >= 1:
            return [opt_args("command", 0, None, pass_through_rest=True)]
        if len(path) >= 2 and path[-2:] == ["tool", "run"]:
            return [opt_args("command", 0, None, pass_through_rest=True)]
        if len(path) >= 2 and path[0] == "tool" and path[1] == "uvx":
            return [opt_args("command", 0, None, pass_through_rest=True)]
        return None

    subs = nodes_to_subcommands(nodes, parse_options, parse_children=parse_children, force_positionals=positionals)
    return CommandSpec.model_validate({
        "name": "uv",
        "executable": "uv",
        "aliases": [],
        "description": "An extremely fast Python package and project manager",
        "version_tested": version,
        "version_range": ">=0.8,<1",
        "platforms": ["cross-platform"],
        "source": {
            "type": "local-help-snapshot",
            "references": ["https://docs.astral.sh/uv/reference/cli/"],
            "snapshot": snap.rel("_root"),
            "verified_at": CAPTURE_DATE,
            "verified_version": f"uv {version}",
            "notes": "Commands and options generated from `uv --help` and `uv <command> --help` output captured on the maintainer's machine. Arguments after the COMMAND of `uv run` / `uv tool run` are passed through without validation.",
        },
        "confidence": "high",
        "global_options": root_opts,
        "subcommands": subs,
        "unknown_option_policy": "closed",
        "unknown_subcommand_policy": "closed",
    })


BUILDERS: dict[str, Callable[[], CommandSpec]] = {
    "git": build_git,
    "docker": build_docker,
    "kubectl": build_kubectl,
    "gh": build_gh,
    "npm": build_npm,
    "pnpm": build_pnpm,
    "pytest": build_pytest,
    "uv": build_uv,
    "python": build_python,
}


def summarize(spec: CommandSpec) -> dict:
    def count(node: dict, depth: int = 0) -> tuple[int, int, int]:
        opts = len(node.get("options", [])) + (len(node.get("global_options", [])) if depth == 0 else 0)
        subs = node.get("subcommands", {})
        leaves = 0 if subs else 1
        for s in subs.values():
            o, l, _ = count(s, depth + 1)
            opts += o
            leaves += l
        return opts, leaves, 0

    total_opts, leaves, _ = count(spec.model_dump())
    return {"name": spec.name, "version": spec.version_tested, "root_subcommands": len(spec.subcommands),
            "leaf_commands": leaves, "option_entries": total_opts}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    names = [n.strip() for n in args.only.split(",") if n.strip()] or list(BUILDERS)
    for name in names:
        builder = BUILDERS.get(name)
        if builder is None:
            print(f"unknown tool: {name}")
            continue
        print(f"[build] {name} ...", flush=True)
        spec = builder()
        out = SPECS / name / "spec.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(spec.model_dump(exclude_none=True), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("        ", summarize(spec))
    write_index()
    return 0


def write_index() -> None:
    """Write specs/index.json: executable/name/alias -> spec file (relative)."""
    index: dict[str, str] = {}
    for spec_path in sorted(SPECS.glob("*/spec.json")):
        try:
            data = json.loads(spec_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rel = f"{spec_path.parent.name}/spec.json"
        keys = {data.get("name", ""), data.get("executable", ""), *data.get("aliases", [])}
        for k in keys:
            if k:
                index.setdefault(k.strip().lower(), rel)
    (SPECS / "index.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
