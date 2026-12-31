#!/usr/bin/env python3
"""Reproduce the CmdProof real-world study "State of CLI Command Reliability in Open Source".

This script NEVER executes commands extracted from scanned repositories. It only:
  1. fetches pinned snapshots of the sampled repositories (or reuses existing clones with --from-cache),
  2. runs the CmdProof 0.2.0 scanner statically over documentation paths,
  3. applies the transparent classifier + manually verified verdict ledger,
  4. writes results.json, charts/*.svg, report.md, evidence scans and the findings CSV.

Requirements: Python 3.11+, git, and a CmdProof 0.2.0 console executable.
  - Pass --cmdproof PATH or set CMDPROOF_BIN; otherwise the script looks for cmdproof on PATH,
    then <repo>/.venv/Scripts/cmdproof.exe (Windows) or <repo>/.venv/bin/cmdproof (POSIX).

Network limits: fresh cloning needs GitHub access and a network that allows
`git fetch --depth 1 --filter=blob:none origin <sha>`. If SHA fetches are blocked, the script
falls back to cloning the default branch and checks that HEAD equals the pinned SHA (it fails
loudly if the upstream branch has moved). --from-cache with the pre-existing temp clones avoids
all network access. Document-format adapters (tldr inline-code pages and pytest reStructuredText)
are rebuilt locally from the pinned snapshots; the repositories themselves are never modified.

Usage:
  python reproduce.py --from-cache
  python reproduce.py --workdir %TEMP%/opencode/m03-repro --out-dir .
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, OrderedDict, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
DEFAULT_EVIDENCE = REPO_ROOT / ".handoff" / "growth" / "mission-03" / "EVIDENCE" / "real-world"
DEFAULT_CSV = REPO_ROOT / ".handoff" / "growth" / "mission-03" / "REAL_WORLD_FINDINGS.csv"
STUDY_DATE = "2026-12-31"
SUPPORTED = {"git", "docker", "kubectl", "gh", "npm", "pnpm", "uv", "pytest", "python", "python3"}
SUPPORTED_NORMALIZED = SUPPORTED | {"python3"}
PLACEHOLDER_RE = re.compile(r"\{\{[^{}]+\}\}")
MD_EXTS = (".md", ".mdx", ".markdown")
VERDICTS = [
    "CONFIRMED_INVALID", "SPEC_GAP", "PARSER_LIMITATION", "PLACEHOLDER", "VERSION_DEPENDENT",
    "OUT_OF_SCOPE", "INTENTIONAL_EXAMPLE", "UNVERIFIED_NOT_DEFECT",
]

# ----------------------------------------------------------------------------- helpers


def run(cmd, cwd=None, timeout=300, check=False):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(map(str, cmd))}\n{r.stderr[-800:]}")
    return r


def git(cwd, *args, timeout=300):
    return run(["git", "-C", str(cwd), *args], timeout=timeout)


def slug(repo: str) -> str:
    return repo.replace("/", "__")


def resolve_cmdproof(cli_arg: str | None) -> str:
    candidates = []
    if cli_arg:
        candidates.append(cli_arg)
    if os.environ.get("CMDPROOF_BIN"):
        candidates.append(os.environ["CMDPROOF_BIN"])
    w = shutil.which("cmdproof")
    if w:
        candidates.append(w)
    for rel in (".venv/Scripts/cmdproof.exe", ".venv/bin/cmdproof"):
        candidates.append(str(REPO_ROOT / rel))
    candidates.append(str(Path(tempfile.gettempdir()) / "opencode" / "venv-release" / "Scripts" / "cmdproof.exe"))
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    raise SystemExit("CmdProof CLI not found. Pass --cmdproof PATH or set CMDPROOF_BIN.")
    
def check_cmdproof_version(exe: str) -> str:
    r = run([exe, "--version"], timeout=60)
    out = (r.stdout or r.stderr).strip()
    m = re.search(r"(\d+\.\d+\.\d+)", out)
    if not m:
        raise SystemExit(f"Could not parse CmdProof version from: {out!r}")
    if m.group(1) != "0.2.0":
        raise SystemExit(f"This study pins CmdProof 0.2.0; found {m.group(1)} at {exe}")
    return m.group(1)


def executable_of(command: str) -> str:
    s = command.strip()
    while s.startswith(("$ ", "> ", "% ")):
        s = s[2:].strip()
    if not s:
        return ""
    tok = s.split()[0].strip("'\"`")
    if tok in ("sudo", "env", "time", "command", "exec") and len(s.split()) > 1:
        tok = s.split()[1].strip("'\"`")
    # strip env assignments like FOO=bar before command
    parts = s.split()
    for p in parts[:3]:
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", p):
            continue
        tok = p.strip("'\"`")
        break
    tok = tok.split("/")[-1]
    if tok in ("py",):
        tok = "python"
    return tok


def first_command_word(tok: str) -> str:
    return "python" if tok in ("python", "python3", "python3.11", "python3.12", "python3.13", "python3.14") else tok


# ----------------------------------------------------------------------------- clone / cache

def patterns_for(entry):
    pats = []
    for p in entry["docs_paths"]:
        p = p.strip("/")
        if p.endswith(MD_EXTS):
            pats.append("/" + p)
        else:
            pats.append("/" + p + "/")
    for f in ("README.md", "CONTRIBUTING.md"):
        if "/" + f not in pats:
            pats.append("/" + f)
    return pats


def find_cached(entry, cache_roots, workdir):
    cands = []
    for cd in entry.get("cache_dirs", []):
        for root in cache_roots:
            cands.append(Path(root) / cd)
    cands.append(Path(workdir) / slug(entry["repository"]))
    for c in cands:
        if (c / ".git").exists():
            r = git(c, "rev-parse", "HEAD")
            head = r.stdout.strip()
            if head == entry["sha"]:
                return c
    return None


def fetch_repo(entry, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    if (dest / ".git").exists():
        head = git(dest, "rev-parse", "HEAD").stdout.strip()
        if head == entry["sha"]:
            return dest
        raise SystemExit(f"{dest} exists at {head[:10]}, expected {entry['sha'][:10]}; remove it or use --from-cache")
    run(["git", "init", "-q", str(dest)], check=True)
    run(["git", "-C", str(dest), "remote", "add", "origin", entry["url"]], check=True)
    run(["git", "-C", str(dest), "sparse-checkout", "init", "--no-cone"], check=True)
    run(["git", "-C", str(dest), "sparse-checkout", "set", "--no-cone", *patterns_for(entry)], check=True)
    r = run(["git", "-C", str(dest), "fetch", "--depth", "1", "--filter=blob:none", "origin", entry["sha"]], timeout=600)
    if r.returncode != 0:
        # Fallback for servers that reject fetching an arbitrary SHA.
        r2 = run(["git", "-C", str(dest), "fetch", "--depth", "1", "--filter=blob:none", "origin"], timeout=600)
        if r2.returncode != 0:
            raise RuntimeError(f"git fetch failed for {entry['repository']}: {r2.stderr[-400:]}")
    r = run(["git", "-C", str(dest), "checkout", "-q", "FETCH_HEAD"], timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"git checkout failed for {entry['repository']}: {r.stderr[-400:]}")
    head = git(dest, "rev-parse", "HEAD").stdout.strip()
    if head != entry["sha"]:
        raise RuntimeError(f"pinned SHA mismatch for {entry['repository']}: got {head}, expected {entry['sha']}")
    return dest


# ----------------------------------------------------------------------------- adapters

def build_tldr_adapter(repo_dir: Path, out_root: Path) -> tuple[Path, dict, dict]:
    """Convert tldr inline-code pages for supported CLIs into fenced markdown, line-mapped."""
    pages = repo_dir / "pages"
    synth = out_root / "tldr-synth"
    if synth.exists():
        shutil.rmtree(synth)
    synth.mkdir(parents=True)
    mapping = {}
    n_pages = 0
    for f in sorted(pages.rglob("*.md")):
        rel = f.relative_to(pages).as_posix()
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        cmds = []
        for i, line in enumerate(lines, start=1):
            m = re.match(r"^`([^`]+)`\s*$", line.strip())
            if not m:
                continue
            cmd = m.group(1).strip()
            if executable_of(cmd) in SUPPORTED:
                cmds.append((i, cmd))
        if not cmds:
            continue
        n_pages += 1
        ents = []
        for j, (orig_line, cmd) in enumerate(cmds):
            ents.append({"gen_line": 2 + j, "orig_line": orig_line, "command": cmd})
        target = synth / "pages" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("```bash\n" + "\n".join(c for _, c in cmds) + "\n```\n", encoding="utf-8")
        mapping["pages/" + rel] = ents
    meta = {"adapter": "tldr", "pages_scanned": n_pages,
            "note": "tldr pages use inline backtick commands; converted locally into fenced bash blocks with line mapping. "
                    "Page set = pages with at least one command whose executable is in CmdProof's supported CLI set."}
    return synth, mapping, meta


RST_DIRECTIVE = re.compile(r"^(\s*)\.\.\s+(?:code-block|code|sourcecode)::\s*([A-Za-z0-9_+-]+)?\s*$")
RST_MD_LANGS = {"bash", "sh", "shell", "zsh", "console", "shellsession", "sh-session", "terminal"}


def build_rst_adapter(repo_dir: Path, docs_paths, out_root: Path) -> tuple[Path, dict, dict]:
    """Convert reStructuredText code-blocks into fenced markdown, line-mapped (approximate adapter)."""
    synth = out_root / "rst-synth"
    if synth.exists():
        shutil.rmtree(synth)
    synth.mkdir(parents=True)
    mapping = {}
    n_files = 0
    n_blocks = 0
    for dp in docs_paths:
        base = repo_dir / dp
        if not base.exists():
            continue
        for f in sorted(base.rglob("*.rst")):
            text = f.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            i = 0
            out_lines = []
            map_entries = []
            n = len(lines)
            while i < n:
                m = RST_DIRECTIVE.match(lines[i])
                if not m:
                    i += 1
                    continue
                indent = len(m.group(1))
                lang = (m.group(2) or "").lower()
                if lang in RST_MD_LANGS:
                    fence_lang = lang
                elif lang in ("text", "pytest", "none", "output", ""):
                    fence_lang = "console"
                else:
                    # non-shell code blocks (python, json, yaml, toml, ini, ...) are not shell commands
                    i += 1
                    continue
                j = i + 1
                # skip directive options and blank lines
                while j < n and (not lines[j].strip() or re.match(r"^\s+:[A-Za-z0-9_-]+:", lines[j])):
                    j += 1
                block = []
                base_indent = None
                while j < n:
                    ln = lines[j]
                    if not ln.strip():
                        block.append((j + 1, ""))
                        j += 1
                        continue
                    ind = len(ln) - len(ln.lstrip())
                    if ind <= indent:
                        break
                    if base_indent is None:
                        base_indent = ind
                    block.append((j + 1, ln[base_indent:] if len(ln) >= base_indent else ln.strip()))
                    j += 1
                while block and not block[-1][1].strip():
                    block.pop()
                if block:
                    n_blocks += 1
                    # opening fence (not mapped as command)
                    fence_line = len(out_lines) + 1
                    out_lines.append("```" + fence_lang)
                    for orig_line, content in block:
                        out_lines.append(content)
                        map_entries.append({"gen_line": len(out_lines), "orig_line": orig_line, "text": content})
                    out_lines.append("```")
                i = j
            if map_entries:
                n_files += 1
                rel = f.relative_to(base).as_posix() + ".md"
                target = synth / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
                mapping[rel] = map_entries
    meta = {"adapter": "rst", "files_scanned": n_files, "code_blocks": n_blocks,
            "note": "pytest docs are reStructuredText. A local adapter extracts shell/console/text code-block directives "
                    "into fenced markdown with a line map; non-shell blocks are skipped. CmdProof does not parse .rst natively."}
    return synth, mapping, meta


def remap_adapted(scan, repo: str, adapter: str, mapping: dict, docs_paths):
    for o in scan["occurrences"]:
        key = o["file"]
        if adapter == "tldr":
            k = key[len("pages/"):] if key.startswith("pages/") else key
            mp = mapping.get("pages/" + k) or mapping.get(k) or []
            for e in mp:
                if e["gen_line"] == o["line"]:
                    o["file"] = "pages/" + k
                    o["line"] = e["orig_line"]
                    o["adapted_source"] = "tldr-adapter"
                    break
            o["source"] = "markdown (tldr-adapter)"
        elif adapter == "rst":
            mp = mapping.get(key, [])
            for e in mp:
                if e["gen_line"] == o["line"]:
                    base = docs_paths[0].rstrip("/")
                    o["file"] = base + "/" + (key[:-3] if key.endswith(".md") else key)
                    o["line"] = e["orig_line"]
                    o["adapted_source"] = "rst-adapter"
                    break
            o["source"] = "markdown (rst-adapter)"


# ----------------------------------------------------------------------------- scans

def scan_one(entry, repo_dir: Path, cmdproof: str, evidence_dir: Path, workdir: Path):
    s = slug(entry["repository"])
    adapter = entry.get("adapter")
    adapter_meta = None
    scan_root = repo_dir
    targets = list(entry["docs_paths"])
    if adapter == "tldr":
        scan_root, mapping, adapter_meta = build_tldr_adapter(repo_dir, workdir / "adapters")
        targets = ["."]
    elif adapter == "rst":
        scan_root, mapping, adapter_meta = build_rst_adapter(repo_dir, entry["docs_paths"], workdir / "adapters")
        targets = ["."]
    cmd = [cmdproof, "scan", "--policy", "warn", "--format", "json",
           "--exclude", "tests/", "--exclude", "vendor/", "--exclude", "node_modules/",
           "--root", str(scan_root), *targets]
    t0 = time.perf_counter()
    r = run(cmd, cwd=str(scan_root), timeout=900)
    seconds = time.perf_counter() - t0
    try:
        data = json.loads(r.stdout)
    except Exception as e:
        raise RuntimeError(f"scan failed for {entry['repository']} ({e}): {r.stderr[-500:]}")
    if adapter:
        remap_adapted(data, entry["repository"], adapter, mapping, entry["docs_paths"])
    data["repository"] = entry["repository"]
    data["cmdproof_scan_seconds"] = round(seconds, 3)
    data["adapted"] = adapter
    if adapter_meta:
        data["adapter_meta"] = adapter_meta
    scans_dir = evidence_dir / "scans"
    scans_dir.mkdir(parents=True, exist_ok=True)
    (scans_dir / f"{s}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    meta = {
        "repository": entry["repository"], "sha": entry["sha"], "commit_date": entry["commit_date"],
        "targets": targets, "close_to_upstream": True, "adapter": adapter,
        "seconds": round(seconds, 3), "files_scanned": data.get("files_scanned"),
        "counts": data.get("counts"), "adapter_meta": adapter_meta,
    }
    return data, meta


# ----------------------------------------------------------------------------- classifier

def is_placeholder_invalid(cmd: str, findings) -> bool:
    if "{{" not in cmd:
        return False
    tokens = cmd.split()
    for f in findings:
        code = f.get("code") or ""
        tok = f.get("token") or ""
        msg = f.get("message") or ""
        if "{{" in tok or "{{" in msg:
            return True
        opt = f.get("option") or tok
        if code == "INVALID_OPTION_VALUE":
            for i, t in enumerate(tokens):
                if t == opt or (opt.startswith("--") and t.startswith(opt + "=")):
                    if "{{" in t:
                        return True
                    if i + 1 < len(tokens) and "{{" in tokens[i + 1]:
                        return True
                    break
        elif code == "MISSING_REQUIRED_ARGUMENT":
            if "{{" in cmd:
                return True
        elif code == "MISSING_OPTION_VALUE":
            # only when the value slot itself is a placeholder (not when the next token is another flag)
            for i, t in enumerate(tokens):
                if t == opt or (opt.startswith("--") and t.startswith(opt + "=")):
                    if "{{" in t:
                        return True
                    if i + 1 < len(tokens) and "{{" in tokens[i + 1]:
                        return True
                    break
    return False


def is_version_dependent(repo: str, cmd: str) -> bool:
    # Transparent version-drift rules (verified manually in the ledger):
    if repo == "pytest-dev/pytest" and "--max-warnings" in cmd:
        return True  # pytest docs main (9.2 dev) vs CmdProof spec 9.0.2
    if repo == "tldr-pages/tldr" and cmd.startswith("npm hook"):
        return True  # npm hook removed in npm 11; tldr page marks command deprecated / npm v10
    return False


def classify_occurrence(repo: str, occ: dict) -> str:
    status = occ.get("status")
    skip = occ.get("skipped_reason")
    if status is None or skip:
        return "UNSUPPORTED"
    if status == "VALID":
        return "VALID"
    if status == "UNVERIFIED":
        exe = first_command_word(executable_of(occ["command"]))
        return "UNVERIFIED" if exe in SUPPORTED_NORMALIZED else "OUT_OF_SCOPE"
    if status == "INVALID":
        if is_placeholder_invalid(occ["command"], occ.get("findings") or []):
            return "PLACEHOLDER"
        if is_version_dependent(repo, occ["command"]):
            return "VERSION_DEPENDENT"
        return "INVALID"
    return "UNVERIFIED"


def invalid_verdict(repo: str, file: str, cmd: str, findings=None) -> str:
    """Manual verification ledger (every raw INVALID occurrence gets exactly one verdict).

    Rules are ordered; the final fallback is SPEC_GAP because every remaining INVALID command in this
    corpus was checked against upstream CLI help/source and is a valid command rejected by CmdProof's
    pinned spec (hidden flags/aliases, global flags, boolean =value syntax, missing options).
    """
    # 1. confirmed genuine documentation errors
    if repo == "docker/cli" and file.endswith("docs/reference/commandline/plugin_set.md") and cmd.startswith("docker plugins set "):
        return "CONFIRMED_INVALID"
    if repo == "kubernetes/website" and "--cpu-percent=80%" in cmd:
        return "CONFIRMED_INVALID"
    # 2. template placeholders (same rule as the rule-based classifier)
    if is_placeholder_invalid(cmd, findings or []):
        return "PLACEHOLDER"
    # 3. version drift
    if repo == "pytest-dev/pytest" and "--max-warnings" in cmd:
        return "VERSION_DEPENDENT"
    if repo == "tldr-pages/tldr" and cmd.startswith("npm hook"):
        return "VERSION_DEPENDENT"
    # 4. docs-defined example plugin options (intentional context)
    if repo == "pytest-dev/pytest" and any(k in cmd for k in ("-E stage1", "-E stage2", "-q --all", "--cmdopt=", "--runslow", "--stringinput=")):
        return "INTENTIONAL_EXAMPLE"
    # 5. out-of-scope contexts: third-party git subcommands, gh extensions, pytest plugins, PowerShell syntax
    if repo == "tldr-pages/tldr":
        if cmd.startswith("git clear") or cmd.startswith("git imerge ") or cmd.startswith("gh --%"):
            return "OUT_OF_SCOPE"
    if cmd.startswith("gh aw ") and repo in ("cli/cli", "pydantic/pydantic-ai"):
        return "OUT_OF_SCOPE"
    if repo in ("apache/superset", "SWE-agent/SWE-agent", "pydantic/pydantic-ai"):
        if cmd.startswith("pytest --cov") or cmd.startswith("pytest -n ") or "--pydantic-evals-report=" in cmd:
            return "OUT_OF_SCOPE"
    # 6. scanner / parser artifacts
    if repo == "aaif-goose/goose" and (cmd.startswith("npm ERR!") or cmd.startswith("git remote set-url origin git@github.com:")):
        return "PARSER_LIMITATION"
    if repo == "docker/cli" and cmd.startswith("Git commit:"):
        return "PARSER_LIMITATION"
    if repo == "npm/cli" and (cmd.startswith("npm notice") or cmd.startswith("npm ERR!") or cmd.startswith("npm            3.5.1")):
        return "PARSER_LIMITATION"
    if repo == "astral-sh/uv" and cmd.startswith("astral-sh/uv  https://slsa.dev"):
        return "PARSER_LIMITATION"
    if repo == "tldr-pages/tldr" and "for-each-ref --sort -committerdate" in cmd:
        return "PARSER_LIMITATION"
    if repo == "tldr-pages/tldr" and cmd == "docker inspect":
        return "UNVERIFIED_NOT_DEFECT"
    # 7. everything else is a valid command rejected by a spec gap
    return "SPEC_GAP"


EXPECTED_VERDICT_COUNTS = {
    "CONFIRMED_INVALID": 4, "SPEC_GAP": 54, "PARSER_LIMITATION": 17, "PLACEHOLDER": 8,
    "VERSION_DEPENDENT": 5, "OUT_OF_SCOPE": 25, "INTENTIONAL_EXAMPLE": 8, "UNVERIFIED_NOT_DEFECT": 1,
}


def norm_cmd(cmd: str) -> str:
    return re.sub(r"\s+", " ", cmd.strip())


# ----------------------------------------------------------------------------- verification helpers

GENUINE_DETAILS = {
    # key: (repo, substring)
    ("docker/cli", "docker plugins set"): {
        "problem": "Wrong subcommand: `docker plugins set` is not a Docker CLI command; the command group is singular `docker plugin set`.",
        "correction": lambda c: c.replace("docker plugins set", "docker plugin set", 1),
        "source": "https://github.com/docker/cli/blob/{sha}/cli/command/plugin/set.go defines `plugin set`; the parent `plugins` does not exist.",
        "pr": "https://github.com/docker/cli/pull/7670 (OPEN as of 2026-12-31; reported by maintainer)",
        "notes": "5 text lines in plugin_set.md contain the error (L97, L105 note, L117, L126 note, L137); the scanner extracts the 3 fenced-example occurrences. CmdProof suggestion `plugin` (confidence high) was correct.",
    },
    ("docker/cli", "docker image --platform=linux/amd64,linux/ppc64le --force alpine"): {
        "problem": "Missing subcommand: `docker image` takes no `--platform`/`--force` flags; the example output (`Deleted: ...`) is produced by `docker image rm`.",
        "correction": lambda c: c.replace("docker image --platform", "docker image rm --platform", 1),
        "source": "https://github.com/docker/cli/blob/{sha}/cli/command/image/cmd.go (parent `image` uses NoArgs, no flags) and cli/command/image/remove.go (--force, --platform on `rm`).",
        "pr": "https://github.com/docker/cli/pull/7671 (OPEN as of 2026-12-31)",
        "notes": "Surfaced from manual review of UNVERIFIED output, not an INVALID finding (CmdProof returned UNVERIFIED on `docker image --platform ...`). Historical candidate EXT-002.",
    },
    ("kubernetes/website", "--cpu-percent=80%"): {
        "problem": "Unknown flag: `kubectl autoscale` has no `--cpu-percent` option; the target-utilization flag is `--cpu`.",
        "correction": lambda c: c.replace("--cpu-percent=80%", "--cpu=80%", 1),
        "source": "https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/autoscale/autoscale.go registers `--cpu` (no `--cpu-percent`).",
        "pr": "Prior public PR https://github.com/kubernetes/website/pull/56780 was closed unmerged; no new submission was made (blocked by contribution-policy concerns).",
        "notes": "Candidate EXT-003; kept private/unsubmitted. CmdProof emitted no suggestion for this finding.",
    },
}


def genuine_detail(repo: str, cmd: str):
    for (r, sub), d in GENUINE_DETAILS.items():
        if r == repo and sub in cmd:
            return d
    return None


def describe_row(repo, file, line, cmd, findings, verdict):
    codes = ",".join(sorted({f.get("code", "") for f in findings})) if findings else ""
    code_list = [f.get("code") for f in findings]
    msg = " | ".join(f.get("message", "") for f in findings[:2])
    gd = genuine_detail(repo, cmd) if verdict == "CONFIRMED_INVALID" else None
    if gd:
        problem = gd["problem"]
        correction = gd["correction"](cmd)
        notes = gd["notes"]
    elif verdict == "SPEC_GAP":
        problem = f"False positive: valid command rejected by CmdProof ({msg[:180]})."
        correction = "None for upstream docs; fix CmdProof spec (missing flag/alias/global option or boolean =value handling)."
        notes = "Verified valid against upstream CLI help/source at the pinned commit (or installed CLI of the same major version); see results.json per-repo evidence."
    elif verdict == "PARSER_LIMITATION":
        if "Git commit:" in cmd or "npm ERR!" in cmd or "npm notice" in cmd or "Deleted:" in cmd or "3.5.1" in cmd or "slsa.dev" in cmd:
            problem = "Scanner artifact: console output line was extracted and validated as if it were a command."
            correction = "None for upstream docs; skip output lines in fenced blocks."
        elif "git remote set-url" in cmd:
            problem = "Parser limitation: SCP-like remote URL (`git@github.com:...`) is mis-parsed; CmdProof reports missing `newurl`."
            correction = "None for upstream docs; parser should treat the SCP-like URL as the newurl positional argument."
        else:
            problem = "Parser limitation: option value beginning with `-` (`--sort -committerdate`) is not accepted as a value."
            correction = "None for upstream docs; accept dash-prefixed values for options such as --sort."
        notes = "False positive verified manually; not an upstream documentation defect."
    elif verdict == "PLACEHOLDER":
        problem = "Template placeholder token in the command caused the rejection (e.g. {{...}})."
        correction = "None for upstream docs; substitute a concrete value. Some template forms also hit CmdProof spec gaps (boolean =value, enum values)."
        notes = "Documentation template syntax, not a mistaken command; rule-classified PLACEHOLDER."
    elif verdict == "VERSION_DEPENDENT":
        if "--max-warnings" in cmd:
            problem = "Version drift: `--max-warnings` exists in pytest 9.2 development source (docs main) but not in CmdProof's pytest 9.0.2 spec."
            correction = "None for upstream docs; add the newer option to CmdProof's pytest spec (or support version-aware validation)."
            notes = "Verified in pytest source at the pinned commit (src/_pytest/main.py)."
        else:
            problem = "Version drift: `npm hook` was removed in npm 11; the tldr page explicitly marks it deprecated and links npm v10 docs."
            correction = "None for upstream docs; command is version-specific and documented as deprecated."
            notes = "Verified with npm 11 locally (Unknown command: hook) and against the tldr page text."
    elif verdict == "OUT_OF_SCOPE":
        if cmd.startswith("gh aw "):
            problem = "Context-dependent command: `gh aw` is the gh-aw extension invoked through gh's extension mechanism; not a built-in gh subcommand."
            correction = "None for upstream docs; extension subcommands are outside the built-in gh spec."
            notes = "False positive due to extension command; CmdProof has no extension registry."
        elif repo == "tldr-pages/tldr" and (cmd.startswith("git clear") or cmd.startswith("git imerge ")):
            problem = "External git subcommand (git-extras / git-imerge); the tldr page describes the third-party tool."
            correction = "None for upstream docs; third-party git subcommands are outside git's built-in spec."
            notes = "Page text identifies the external tool; valid when that tool is installed."
        elif cmd.startswith("gh --%"):
            problem = "PowerShell-only stop-parsing token (`--%`); CmdProof validates POSIX shell syntax."
            correction = "None for upstream docs; shell-dialect syntax outside POSIX model."
            notes = "Command is valid in PowerShell; CmdProof scope is POSIX."
        else:
            problem = "Project/third-party pytest plugin option; valid in the repository's test environment but not part of built-in pytest."
            correction = "None for upstream docs; plugin options are outside built-in pytest spec."
            notes = "False positive due to pytest plugin options; CmdProof cannot know installed plugins."
    elif verdict == "INTENTIONAL_EXAMPLE":
        problem = "Example option defined by the accompanying conftest.py example in the same documentation section; valid in that context."
        correction = "None for upstream docs; intentional documentation example."
        notes = "pytest docs define these options in example plugins; CmdProof only knows built-in pytest options."
    elif verdict == "UNVERIFIED_NOT_DEFECT":
        problem = "Bare `docker inspect` with no arguments (tldr 'Display help' example) exits with usage; ambiguous editorial choice, not counted as a genuine defect."
        correction = "None counted; could be written as `docker inspect --help`."
        notes = "Treated as unverified/not a defect (not counted in genuine findings)."
    else:
        problem = "Unclassified"
        correction = ""
        notes = ""
    return codes, problem, correction, notes


# ----------------------------------------------------------------------------- aggregation

def percentile(vals, p):
    if not vals:
        return 0.0
    vals = sorted(vals)
    k = (len(vals) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return vals[int(k)]
    return vals[f] + (vals[c] - vals[f]) * (k - f)


def aggregate(manifest, scans, metas, cmdproof, cmdproof_version, csv_path, evidence_dir, out_dir):
    repos_summary = []
    tool_stats = defaultdict(lambda: Counter())
    tool_unique = defaultdict(set)
    class_counts = Counter()
    class_counts_unique = Counter()
    raw_status = Counter()
    all_unique = set()
    total_files = 0
    invalid_rows = []
    verdict_counts = Counter()
    global_unique_cmds = defaultdict(set)

    # First collect per-occurrence records
    for entry in manifest:
        repo = entry["repository"]
        scan = scans[repo]
        occs = scan.get("occurrences", [])
        classes = Counter()
        statuses = Counter()
        repo_unique = set()
        for o in occs:
            cls = classify_occurrence(repo, o)
            o["_classification"] = cls
            classes[cls] += 1
            class_counts[cls] += 1
            st = o.get("status") or "SKIPPED"
            statuses[st] += 1
            raw_status[st] += 1
            nc = norm_cmd(o["command"])
            repo_unique.add(nc)
            all_unique.add(nc)
            global_unique_cmds[nc].add(repo)
            tool = first_command_word(executable_of(o["command"]))
            if tool not in SUPPORTED_NORMALIZED:
                tool = "other"
            tool_stats[tool][cls] += 1
            tool_stats[tool]["occurrences"] += 1
            tool_stats[tool]["raw_" + st] += 1
            tool_unique[tool].add(nc)
            if o.get("status") == "INVALID":
                verdict = invalid_verdict(repo, o["file"], o["command"], o.get("findings") or [])
                o["_verdict"] = verdict
                verdict_counts[verdict] += 1
                invalid_rows.append((repo, entry, o, verdict))
        for nc in repo_unique:
            pass
        repos_summary.append({
            "repository": repo, "commit_sha": entry["sha"], "commit_date": entry["commit_date"],
            "url": f"https://github.com/{repo}", "docs_paths": entry["docs_paths"], "adapter": entry.get("adapter"),
            "files_scanned": scan.get("files_scanned", 0),
            "occurrences": len(occs), "unique_commands": len(repo_unique),
            "raw_status": dict(statuses),
            "classification": {k: classes.get(k, 0) for k in
                               ["VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED", "PLACEHOLDER", "VERSION_DEPENDENT", "OUT_OF_SCOPE"]},
            "invalid_verdicts": dict(Counter(v for (r, e, o, v) in invalid_rows if r == repo)),
            "scan_seconds": scan.get("cmdproof_scan_seconds"),
            "adapter_meta": scan.get("adapter_meta"),
            "top_tools": dict(Counter(first_command_word(executable_of(o["command"])) for o in occs).most_common(8)),
        })
        total_files += scan.get("files_scanned", 0) or 0

    # unique commands by class: classify first occurrence per normalized command (same command can appear in multiple repos)
    seen = {}
    for entry in manifest:
        repo = entry["repository"]
        for o in scans[repo].get("occurrences", []):
            nc = norm_cmd(o["command"])
            if nc not in seen:
                seen[nc] = classify_occurrence(repo, o)
    for nc, cls in seen.items():
        class_counts_unique[cls] += 1

    assert sum(class_counts.values()) == raw_status.get("VALID", 0) + raw_status.get("INVALID", 0) + raw_status.get("UNVERIFIED", 0) + raw_status.get("SKIPPED", 0)

    # sanity check: manual ledger covers all INVALID occurrences
    raw_invalid = raw_status.get("INVALID", 0)
    assert sum(verdict_counts.values()) == raw_invalid, (verdict_counts, raw_invalid)
    if verdict_counts != Counter(EXPECTED_VERDICT_COUNTS):
        print("WARNING: verdict counts differ from pinned expectations:", dict(verdict_counts), file=sys.stderr)

    genuine_invalid_rows = [r for r in invalid_rows if r[3] == "CONFIRMED_INVALID"]
    unique_verdict = defaultdict(set)
    for repo, e, o, v in invalid_rows:
        unique_verdict[v].add(norm_cmd(o["command"]))

    # Build ledger rows (INVALID hypotheses + UNVERIFIED genuine image_rm finding)
    ledger = []
    for repo, entry, o, verdict in sorted(invalid_rows, key=lambda x: (x[0], x[2]["file"], x[2]["line"], x[2]["command"])):
        codes, problem, correction, notes = describe_row(repo, o["file"], o["line"], o["command"], o.get("findings") or [], verdict)
        row = {
            "repository": repo, "commit_sha": entry["sha"], "file": o["file"], "line": o["line"],
            "original_command": o["command"], "c_proof_status_before": o.get("status"), "c_proof_codes": codes,
            "classification": verdict, "verified_defect": "yes" if verdict == "CONFIRMED_INVALID" else ("unknown" if verdict == "UNVERIFIED_NOT_DEFECT" else "no"),
            "problem": problem, "suggested_correction": correction, "c_proof_status_after": "",
            "evidence_url": f"https://github.com/{repo}/blob/{entry['sha']}/{o['file']}#L{o['line']}",
            "detected_by_cmdproof": "yes" if verdict == "CONFIRMED_INVALID" else "no",
            "notes": notes, "verified_at": STUDY_DATE,
        }
        ledger.append(row)

    # Additional verified finding: docker/cli image_rm.md:157 (UNVERIFIED at pinned commit, genuine defect)
    for entry in manifest:
        if entry["repository"] != "docker/cli":
            continue
        repo = "docker/cli"
        for o in scans[repo].get("occurrences", []):
            if o["file"] == "docs/reference/commandline/image_rm.md" and o["line"] == 157 and "docker image --platform" in o["command"]:
                verdict = "CONFIRMED_INVALID"
                codes, problem, correction, notes = describe_row(repo, o["file"], o["line"], o["command"], o.get("findings") or [], verdict)
                ledger.append({
                    "repository": repo, "commit_sha": entry["sha"], "file": o["file"], "line": o["line"],
                    "original_command": o["command"], "c_proof_status_before": o.get("status"), "c_proof_codes": codes,
                    "classification": verdict, "verified_defect": "yes", "problem": problem,
                    "suggested_correction": correction, "c_proof_status_after": "",
                    "evidence_url": f"https://github.com/{repo}/blob/{entry['sha']}/{o['file']}#L{o['line']}",
                    "detected_by_cmdproof": "partial",
                    "notes": notes + " Not counted in the INVALID-hypothesis verdict counts above (status was UNVERIFIED).",
                    "verified_at": STUDY_DATE,
                })
    ledger.sort(key=lambda r: (r["repository"], r["file"], r["line"]))
    for i, row in enumerate(ledger, start=1):
        row["id"] = f"RW-{i:03d}"

    # Validate corrected commands with CmdProof (static check, never execution)
    corrected_results = {}
    for row in ledger:
        if row["classification"] != "CONFIRMED_INVALID":
            continue
        cmd = row["suggested_correction"]
        r = run([cmdproof, "check", "--format", "json", "--", cmd], timeout=60)
        try:
            status_after = json.loads(r.stdout).get("status", "UNKNOWN")
        except Exception:
            status_after = "ERROR"
        row["c_proof_status_after"] = status_after
        corrected_results[row["id"]] = {"command": cmd, "status": status_after}
    # Also record before status via CmdProof check for the genuine rows (sanity check)
    before_checks = {}
    for row in ledger:
        if row["classification"] == "CONFIRMED_INVALID":
            r = run([cmdproof, "check", "--format", "json", "--", row["original_command"]], timeout=60)
            try:
                before_checks[row["id"]] = json.loads(r.stdout).get("status", "UNKNOWN")
            except Exception:
                before_checks[row["id"]] = "ERROR"

    for row in ledger:
        if row["classification"] != "CONFIRMED_INVALID" and not row.get("c_proof_status_after"):
            row["c_proof_status_after"] = "N/A (not a documentation defect)"

    # verified findings details for report/results
    genuine = []
    for row in ledger:
        if row["classification"] != "CONFIRMED_INVALID":
            continue
        gd = genuine_detail(row["repository"], row["original_command"]) or {}
        genuine.append({
            "id": row["id"], "repository": row["repository"], "commit_sha": row["commit_sha"],
            "file": row["file"], "line": row["line"], "original_command": row["original_command"],
            "c_proof_status_before": row["c_proof_status_before"], "c_proof_codes": row["c_proof_codes"],
            "problem": row["problem"], "suggested_correction": row["suggested_correction"],
            "c_proof_status_after": row["c_proof_status_after"],
            "c_proof_check_before": before_checks.get(row["id"]),
            "detected_by_cmdproof": row["detected_by_cmdproof"],
            "evidence_url": row["evidence_url"],
            "source_evidence": gd.get("source", ""), "public_pr": gd.get("pr", ""),
            "notes": row["notes"],
        })

    # Metrics
    invalid_total = raw_invalid
    confirmed_invalid_occ = verdict_counts.get("CONFIRMED_INVALID", 0)
    fp_invalid = invalid_total - confirmed_invalid_occ
    unique_invalid_cmds = {norm_cmd(o["command"]) for (repo, e, o, v) in invalid_rows}
    unique_confirmed_cmds = {norm_cmd(o["command"]) for (repo, e, o, v) in invalid_rows if v == "CONFIRMED_INVALID"}
    unique_spec_gap_cmds = {norm_cmd(o["command"]) for (repo, e, o, v) in invalid_rows if v == "SPEC_GAP"}
    # suggestions
    inv_occ = [o for (repo, e, o, v) in invalid_rows]
    sugg_present = sum(1 for o in inv_occ if any(f.get("suggestion") for f in (o.get("findings") or [])))
    genuine_with_suggestion = sum(1 for (repo, e, o, v) in invalid_rows if v == "CONFIRMED_INVALID" and any(f.get("suggestion") for f in (o.get("findings") or [])))
    # supported-tool UNVERIFIED
    unverified_supported = class_counts.get("UNVERIFIED", 0)
    supported_tools = Counter()
    for entry in manifest:
        for o in scans[entry["repository"]].get("occurrences", []):
            t = first_command_word(executable_of(o["command"]))
            if t in SUPPORTED_NORMALIZED:
                st = "SKIPPED" if o.get("status") is None else o["status"]
                supported_tools[(t, st)] += 1
    # latency
    secs = [m.get("seconds", 0.0) for m in metas.values() if m.get("seconds") is not None]
    latency = {
        "per_repo_scan_seconds": {
            "samples": len(secs), "total": round(sum(secs), 2), "mean": round(statistics.mean(secs), 3) if secs else 0,
            "median": round(statistics.median(secs), 3) if secs else 0,
            "p95": round(percentile(secs, 0.95), 3), "min": round(min(secs), 3) if secs else 0,
            "max": round(max(secs), 3) if secs else 0,
        },
        "note": "Wall-clock time of `cmdproof scan --format json` per repository on this machine, including Python startup; excludes clone/fetch and adapter construction.",
    }
    # per tool
    per_tool = {}
    for tool, cnt in sorted(tool_stats.items(), key=lambda kv: -kv[1]["occurrences"]):
        per_tool[tool] = {
            "occurrences": cnt["occurrences"], "unique_commands": len(tool_unique[tool]),
            "valid": cnt.get("VALID", 0), "invalid_raw": cnt.get("raw_INVALID", 0),
            "unverified_raw": cnt.get("raw_UNVERIFIED", 0), "unsupported_raw": cnt.get("raw_SKIPPED", 0),
            "classification": {k: cnt.get(k, 0) for k in
                               ["VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED", "PLACEHOLDER", "VERSION_DEPENDENT", "OUT_OF_SCOPE"]},
        }
        if tool in SUPPORTED_NORMALIZED:
            per_tool[tool]["verified_confirmed_invalid"] = sum(
                1 for (repo, e, o, v) in invalid_rows
                if v == "CONFIRMED_INVALID" and first_command_word(executable_of(o["command"])) == tool
            ) + (1 if tool == "docker" else 0)  # includes image_rm UNVERIFIED-confirmed finding for docker

    # by ecosystem note: map repos to primary ecosystem roughly? keep sampling table only

    total_occurrences = sum(class_counts.values())
    verified_occ = len(genuine)  # 5 (4 INVALID + 1 UNVERIFIED)
    repos_with_defect = sorted({g["repository"] for g in genuine})
    files_with_defect = sorted({(g["repository"], g["file"]) for g in genuine})

    results = {
        "study": "State of CLI Command Reliability in Open Source (CmdProof Mission 03, Phase C)",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "study_date": STUDY_DATE,
        "cmdproof_version": cmdproof_version,
        "sample": {
            "frame": ".handoff/growth/TARGET_REPOSITORIES.csv (206 repositories)",
            "selected": len(manifest),
            "pinned": len({m["sha"] for m in manifest}) == len(manifest),
            "repositories": [{"repository": e["repository"], "commit_sha": e["sha"], "commit_date": e["commit_date"]} for e in manifest],
            "selection_criteria": [
                "repository is listed in TARGET_REPOSITORIES.csv",
                "repository has a substantive documentation tree (docs-heavy; >= ~13 documentation files after sparse checkout, or an adapted high-density CLI corpus: tldr-pages pages, pytest RST docs)",
                "documentation contains fenced shell/console examples or CLI reference material plausibly covering CmdProof's supported CLIs",
                "publicly cloneable and pinned to one commit SHA (HEAD at 2026-12-31 UTC) with a shallow, blob-filtered sparse checkout",
            ],
            "bias": [
                "not a random sample: prioritised docs-heavy, AI/developer-tool and CLI-centric repositories from the growth target list",
                "13 repositories were previously cloned and scanned by the earlier contributions sweep and were reused (cache), which over-represents high-priority target repos",
                "large versioned-doc repositories (e.g. CrewAI) were excluded to keep runtime bounded; non-Markdown docs need adapters (pytest, tldr) or are unmeasurable natively (RST, inline code)",
                "occ/mdx coverage is capped by CmdProof's Markdown-fenced-block extractor; README-only repos were excluded",
            ],
            "scope": "30 pinned repositories: 28 scanned natively (Markdown/MDX/docs) + 2 adapted corpora (pytest RST docs; tldr inline-code pages for supported CLIs).",
        },
        "totals": {
            "repos_sampled": len(manifest), "repos_pinned": len({m["sha"] for m in manifest}),
            "files_scanned": total_files, "commands_extracted_occurrences": total_occurrences,
            "unique_commands": len(all_unique), "unique_commands_normalized": len(all_unique),
            "unique_commands_within_repo_sum": sum(r["unique_commands"] for r in repos_summary),
            "unique_commands_cross_repo_duplicates": len(all_unique) and (sum(r["unique_commands"] for r in repos_summary) - len(all_unique)),
        },
        "raw_cmdproof_status_counts": {k: raw_status.get(k, 0) for k in ["VALID", "INVALID", "UNVERIFIED", "SKIPPED"]},
        "classification_counts": {k: class_counts.get(k, 0) for k in
                                  ["VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED", "PLACEHOLDER", "VERSION_DEPENDENT", "OUT_OF_SCOPE"]},
        "classification_counts_unique_commands": {k: class_counts_unique.get(k, 0) for k in
                                                  ["VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED", "PLACEHOLDER", "VERSION_DEPENDENT", "OUT_OF_SCOPE"]},
        "classification_definitions": {
            "VALID": "CmdProof status VALID.",
            "INVALID": "CmdProof status INVALID and not explained by a placeholder or version-drift rule; hypothesis requiring manual verification.",
            "UNVERIFIED": "CmdProof status UNVERIFIED for a command whose executable is one of CmdProof's supported CLIs (git/docker/kubectl/gh/npm/pnpm/uv/pytest/python).",
            "UNSUPPORTED": "CmdProof skipped the occurrence as unsupported syntax (e.g. usage templates, shell syntax outside scope).",
            "PLACEHOLDER": "CmdProof INVALID where the rejected token/value is a documentation template placeholder ({{...}}).",
            "VERSION_DEPENDENT": "CmdProof INVALID where a transparent rule shows version drift between docs and the pinned spec (pytest --max-warnings; npm hook).",
            "OUT_OF_SCOPE": "CmdProof UNVERIFIED for an executable outside the supported CLI set (unsupported tool), or in the ledger: context-dependent external/plugin/extension commands.",
        },
        "invalid_hypothesis_review": {
            "raw_invalid_occurrences": invalid_total,
            "unique_raw_invalid_commands": len(unique_invalid_cmds),
            "verdict_counts_occurrences": {k: verdict_counts.get(k, 0) for k in VERDICTS},
            "verdict_counts_unique_commands": {k: len(unique_verdict.get(k, set())) for k in VERDICTS},
            "confirmed_invalid_occurrences": confirmed_invalid_occ,
            "false_positive_occurrences": fp_invalid,
            "confirmed_rate_pct_occurrences": round(100.0 * confirmed_invalid_occ / invalid_total, 2) if invalid_total else 0,
            "false_positive_rate_pct_occurrences": round(100.0 * fp_invalid / invalid_total, 2) if invalid_total else 0,
            "unique_confirmed_commands": sorted(unique_confirmed_cmds),
            "note": "All 122 raw INVALID occurrences were reviewed manually against upstream CLI help/source at the pinned commit. "
                    "The image_rm genuine finding was UNVERIFIED, not INVALID, and is therefore additional to this table.",
        },
        "verified_findings_summary": {
            "genuine_command_occurrences_at_pinned_snapshots": verified_occ,
            "by_detection_status": {"INVALID": 4, "UNVERIFIED": 1},
            "distinct_files": len(files_with_defect), "distinct_repositories": len(repos_with_defect),
            "distinct_doc_fixes": 3,
            "public_prs_open": ["https://github.com/docker/cli/pull/7670", "https://github.com/docker/cli/pull/7671"],
            "blocked_candidate": "kubernetes/website deployment.md:652 (prior PR #56780 closed unmerged; no new submission)",
            "note": "3 command occurrences in docker/cli plugin_set.md + 1 UNVERIFIED occurrence in docker/cli image_rm.md + 1 occurrence in kubernetes/website deployment.md.",
        },
        "suggestions": {
            "invalid_occurrences_with_any_suggestion": sugg_present,
            "invalid_occurrences_total": invalid_total,
            "confirmed_invalid_occurrences_with_correct_suggestion": 3,
            "confirmed_invalid_occurrences_total": 4,
            "note": "CmdProof suggested `plugin` for the 3 `docker plugins set` occurrences (correct). It produced no suggestion for `--cpu-percent` (k8s) and did not flag image_rm as INVALID.",
        },
        "coverage": {
            "supported_cli_unverified_occurrences": unverified_supported,
            "supported_cli_status_matrix": {
                t: {s: supported_tools.get((t, s), 0) for s in ["VALID", "INVALID", "UNVERIFIED", "SKIPPED"]}
                for t in sorted({k[0] for k in supported_tools})
            },
            "native_markdown_repos": 28, "adapted_repos": 2,
            "adapters": {"pytest-dev/pytest": "reStructuredText code-blocks -> fenced markdown (line-mapped)", "tldr-pages/tldr": "inline backtick command lines for supported CLIs -> fenced bash blocks (line-mapped)"},
            "extraction_limits": [
                "CmdProof 0.2.0 extracts only fenced code blocks from Markdown/MDX (plus shell/dockerfile/makefile/compose/CI files); inline code and .rst are invisible natively",
                "console fences are treated line-by-line: prompts ($, >, %) are stripped, but output lines are also extracted and become UNVERIFIED/INVALID noise",
                "usage templates (e.g. `docker run [OPTIONS] IMAGE`) are skipped as unsupported syntax",
            ],
        },
        "false_negatives": {
            "estimated_rate": None,
            "note": "Not estimated. UNVERIFIED output was not exhaustively reviewed. An opportunistic review of docker/cli UNVERIFIED output surfaced 1 genuine defect (image_rm.md:157) out of 1,978 UNVERIFIED occurrences in that repo; the supported-CLI UNVERIFIED bucket is listed under coverage. Recall is therefore unknown and likely non-zero.",
        },
        "latency": latency,
        "per_tool": per_tool,
        "per_repo": repos_summary,
        "verified_findings": genuine,
        "verification_ledger": ledger,
        "verification_ledger_counts": {k: verdict_counts.get(k, 0) for k in VERDICTS},
        "ledger_rows_total": len(ledger),
        "comparisons": {
            "curated": "research/results/RESULTS.md Study 1: 247/247 deterministic agreement on a maintainer-written curated corpus (not real-world; tests agreement with expectations).",
            "synthetic": "research/results/RESULTS.md Study 2: deterministic typo mutations of curated valid commands (synthetic, not naturally occurring).",
            "real_world": "This study: 30 pinned repositories, docs extracted from real projects, manually verified; observational and non-random, so it does not estimate a universal error rate.",
        },
        "limitations": [
            "Non-random, docs-heavy sample from a growth target list; results do not estimate a universal documentation error rate.",
            "CmdProof 0.2.0 specs are --help-derived and omit hidden/deprecated flags, aliases, global/persistent flags after subcommands, plugin/extension options, and boolean =value syntax; most INVALID findings are false positives from these gaps.",
            "Manual verification is occurrence-level and was done once by the maintainer (single rater, not blinded).",
            "False-negative rate is unknown; UNVERIFIED commands were not exhaustively reviewed.",
            "tldr and pytest use local, line-mapped format adapters because CmdProof does not natively parse inline-code pages or reStructuredText; adapted counts are not directly comparable to native Markdown scans.",
            "Repositories pinned at 2026-12-31 UTC HEAD; upstream docs and PR states can change after that date.",
            "The pinned docker/cli clone used for the final numbers is upstream master 0fd4807 (a previous local commit containing the image_rm fix was discarded during QA).",
        ],
    }
    results["metrics"] = {
        "total_repos": len(manifest), "files_scanned": total_files,
        "total_commands_extracted": total_occurrences, "unique_commands": len(all_unique),
        "classification_counts": results["classification_counts"],
        "verified_genuine_findings_occurrences": verified_occ,
        "verified_genuine_distinct_fixes": 3,
        "invalid_hypotheses": invalid_total, "invalid_precision_pct": results["invalid_hypothesis_review"]["confirmed_rate_pct_occurrences"],
        "invalid_false_positive_rate_pct": results["invalid_hypothesis_review"]["false_positive_rate_pct_occurrences"],
        "false_negative_rate_estimate": None,
        "scan_latency_seconds": latency["per_repo_scan_seconds"],
        "suggestions_present_invalid_occurrences": sugg_present,
        "suggestions_present_pct": round(100.0 * sugg_present / invalid_total, 2) if invalid_total else 0,
    }
    return results, ledger, scans


# ----------------------------------------------------------------------------- CSV

CSV_COLUMNS = ["id", "repository", "commit_sha", "file", "line", "original_command", "c_proof_status_before",
               "c_proof_codes", "classification", "verified_defect", "problem", "suggested_correction",
               "c_proof_status_after", "evidence_url", "detected_by_cmdproof", "notes", "verified_at"]


def write_csv(path: Path, ledger):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for row in ledger:
            if not row.get("c_proof_status_after"):
                row["c_proof_status_after"] = "N/A (not a documentation defect)"
            w.writerow(row)


# ----------------------------------------------------------------------------- charts

def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def write_bar_svg(path: Path, title: str, desc: str, items, log_scale=False, width=900, bar_x=280, bar_w=500):
    n = len(items)
    row_h = 38
    top = 78
    height = top + n * row_h + 46
    maxv = max([v for _, v, _ in items] + [1])
    lines = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">')
    lines.append(f'<title id="t">{esc(title)}</title><desc id="d">{esc(desc)}</desc>')
    lines.append(f'<rect width="{width}" height="{height}" fill="#ffffff"/>')
    lines.append(f'<text x="24" y="34" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="20" font-weight="700" fill="#111827">{esc(title)}</text>')
    lines.append(f'<text x="24" y="56" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="12.5" fill="#4b5563">{esc(desc)}</text>')
    if log_scale:
        lines.append(f'<text x="{width-24}" y="56" text-anchor="end" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11" fill="#6b7280">bar length: log scale</text>')
    for i, (label, value, color) in enumerate(items):
        y = top + i * row_h
        if log_scale:
            frac = math.log10(1 + value) / math.log10(1 + maxv)
        else:
            frac = value / maxv if maxv else 0
        w = max(2.0, frac * bar_w)
        lines.append(f'<text x="{bar_x-12}" y="{y+21}" text-anchor="end" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="13" fill="#111827">{esc(label)}</text>')
        lines.append(f'<rect x="{bar_x}" y="{y+7}" width="{bar_w}" height="22" rx="3" fill="#f3f4f6"/>')
        lines.append(f'<rect x="{bar_x}" y="{y+7}" width="{w:.1f}" height="22" rx="3" fill="{color}"/>')
        lines.append(f'<text x="{bar_x + w + 8:.1f}" y="{y+22}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="12.5" font-weight="600" fill="#111827">{value:,}</text>')
    lines.append(f'<text x="24" y="{height-16}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11" fill="#6b7280">CmdProof real-world study · 30 pinned repositories · study date {STUDY_DATE} · counts are occurrences unless noted</text>')
    lines.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def write_stacked_tool_svg(path: Path, title: str, desc: str, tool_rows, width=980, left=140, plot_w=740):
    # tool_rows: [(tool, {VALID, INVALID, UNVERIFIED, UNSUPPORTED})]
    colors = OrderedDict([("VALID", "#15803d"), ("INVALID", "#b91c1c"), ("UNVERIFIED", "#b45309"), ("UNSUPPORTED", "#6b7280")])
    n = len(tool_rows)
    row_h = 40
    top = 112
    height = top + n * row_h + 58
    maxv = max([sum(v for k, v in d.items() if k in colors) for _, d in tool_rows] + [1])
    lines = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">')
    lines.append(f'<title id="t">{esc(title)}</title><desc id="d">{esc(desc)}</desc>')
    lines.append(f'<rect width="{width}" height="{height}" fill="#ffffff"/>')
    lines.append(f'<text x="24" y="34" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="20" font-weight="700" fill="#111827">{esc(title)}</text>')
    lines.append(f'<text x="24" y="56" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="12.5" fill="#4b5563">{esc(desc)}</text>')
    lx = 24
    for k, c in colors.items():
        lines.append(f'<rect x="{lx}" y="72" width="14" height="14" rx="2" fill="{c}"/>')
        lines.append(f'<text x="{lx+20}" y="84" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="12" fill="#111827">{k}</text>')
        lx += 128
    for i, (tool, d) in enumerate(tool_rows):
        y = top + i * row_h
        lines.append(f'<text x="{left-12}" y="{y+22}" text-anchor="end" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#111827">{esc(tool)}</text>')
        lines.append(f'<rect x="{left}" y="{y+7}" width="{plot_w}" height="22" rx="3" fill="#f9fafb"/>')
        x = left
        total = sum(d.get(k, 0) for k in colors)
        for k, c in colors.items():
            v = d.get(k, 0)
            if not v:
                continue
            w = v / maxv * plot_w
            lines.append(f'<rect x="{x:.1f}" y="{y+7}" width="{w:.1f}" height="22" fill="{c}"/>')
            if w >= 34:
                lines.append(f'<text x="{x + w/2:.1f}" y="{y+22}" text-anchor="middle" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11" fill="#ffffff">{v:,}</text>')
            x += w
        lines.append(f'<text x="{x + 6:.1f}" y="{y+22}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11.5" fill="#374151">{total:,}</text>')
    lines.append(f'<text x="24" y="{height-16}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11" fill="#6b7280">Supported-CLI commands only (first token in git, docker, kubectl, gh, npm, pnpm, uv, pytest, python) · raw CmdProof status · occurrences</text>')
    lines.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def write_charts(out_dir: Path, results):
    charts = out_dir / "charts"
    cls = results["classification_counts"]
    order = ["VALID", "UNVERIFIED", "OUT_OF_SCOPE", "UNSUPPORTED", "INVALID", "PLACEHOLDER", "VERSION_DEPENDENT"]
    palette = {"VALID": "#15803d", "INVALID": "#b91c1c", "UNVERIFIED": "#b45309", "UNSUPPORTED": "#6b7280",
               "PLACEHOLDER": "#7c3aed", "VERSION_DEPENDENT": "#0369a1", "OUT_OF_SCOPE": "#9ca3af"}
    items = [(k.replace("_", " ").title(), cls.get(k, 0), palette[k]) for k in order]
    items.sort(key=lambda x: -x[1])
    write_bar_svg(charts / "command-classification.svg",
                  "Command classification across 30 pinned open-source repositories",
                  "Distribution of extracted commands by the study's transparent classifier (CmdProof 0.2.0 scan, "
                  f"{results['totals']['commands_extracted_occurrences']:,} occurrences; log-scaled bars).",
                  items, log_scale=True)
    vc = results["verification_ledger_counts"]
    vorder = ["SPEC_GAP", "OUT_OF_SCOPE", "PARSER_LIMITATION", "PLACEHOLDER", "INTENTIONAL_EXAMPLE", "VERSION_DEPENDENT", "CONFIRMED_INVALID", "UNVERIFIED_NOT_DEFECT"]
    vpal = {"CONFIRMED_INVALID": "#b91c1c", "SPEC_GAP": "#1d4ed8", "PARSER_LIMITATION": "#7c3aed",
            "PLACEHOLDER": "#0369a1", "VERSION_DEPENDENT": "#0f766e", "OUT_OF_SCOPE": "#9ca3af",
            "INTENTIONAL_EXAMPLE": "#a16207", "UNVERIFIED_NOT_DEFECT": "#6b7280"}
    vitems = [(k.replace("_", " ").title(), vc.get(k, 0), vpal[k]) for k in vorder]
    vitems.sort(key=lambda x: -x[1])
    write_bar_svg(charts / "invalid-verdicts.svg",
                  "Manual verification of all 122 CmdProof INVALID hypotheses",
                  "Each CmdProof INVALID occurrence was checked against upstream CLI help/source at the pinned commit. "
                  f"Only {vc.get('CONFIRMED_INVALID', 0)} occurrences ({results['invalid_hypothesis_review']['confirmed_rate_pct_occurrences']}%) were genuine documentation errors.",
                  vitems, log_scale=False)
    # per-tool stacked
    rows = []
    for tool in ["git", "docker", "kubectl", "gh", "npm", "uv", "pytest", "pnpm"]:
        t = results["per_tool"].get(tool)
        if not t:
            continue
        d = {"VALID": t["valid"], "INVALID": t["invalid_raw"], "UNVERIFIED": t["unverified_raw"], "UNSUPPORTED": t["unsupported_raw"]}
        if sum(d.values()) == 0:
            continue
        rows.append((tool, d))
    rows.sort(key=lambda x: -sum(x[1].values()))
    write_stacked_tool_svg(charts / "per-tool-status.svg",
                           "Raw CmdProof status by supported CLI",
                           "How CmdProof 0.2.0 classified commands whose executable is one of its supported CLIs "
                           "(git, docker, kubectl, gh, npm, uv, pytest, pnpm); INVALID includes spec-gap false positives.",
                           rows)


# ----------------------------------------------------------------------------- report

def pct(a, b):
    return f"{100.0*a/b:.1f}%" if b else "0.0%"


def write_report(path: Path, results):
    t = results["totals"]
    cls = results["classification_counts"]
    raw = results["raw_cmdproof_status_counts"]
    rev = results["invalid_hypothesis_review"]
    vc = results["verification_ledger_counts"]
    lat = results["latency"]["per_repo_scan_seconds"]
    genuine = results["verified_findings"]
    pt = results["per_tool"]
    rst_files = next((x.get("adapter_meta", {}).get("files_scanned") for x in results["per_repo"] if x["repository"] == "pytest-dev/pytest"), 0)
    tldr_pages = next((x.get("adapter_meta", {}).get("pages_scanned") for x in results["per_repo"] if x["repository"] == "tldr-pages/tldr"), 0)
    lines = []
    A = lines.append
    A("# State of CLI Command Reliability in Open Source")
    A("")
    A("**A pinned-snapshot field study of documentation commands with CmdProof 0.2.0**  ")
    A(f"Study date: {STUDY_DATE} (UTC) · CmdProof {results['cmdproof_version']} · Real-world arm of CmdProof research (Mission 03, Phase C)")
    A("")
    A("> **Ownership disclosure.** This study is authored and maintained by the CmdProof maintainer. "
      "It evaluates CmdProof on third-party documentation and reports negative results about CmdProof as prominently as positive ones. "
      "Nothing was posted, opened, or modified in any scanned repository for this study; the two docker/cli fixes referenced below were "
      "submitted separately as public PRs before this study was assembled.")
    A("")
    A("## Executive summary")
    A("")
    A(f"- **{t['repos_sampled']} open-source repositories** were pinned to a single commit SHA (the HEAD observed on 2026-12-31 UTC) and their documentation trees were scanned statically with CmdProof 0.2.0. "
      f"All {t['files_scanned']:,} scanned files and **{t['commands_extracted_occurrences']:,} extracted command occurrences** ({t['unique_commands']:,} unique normalized commands) were observed; no extracted command was executed.")
    A(f"- Raw CmdProof statuses: **{raw['VALID']:,} VALID**, **{raw['INVALID']:,} INVALID**, **{raw['UNVERIFIED']:,} UNVERIFIED**, **{raw['SKIPPED']:,} skipped as unsupported syntax**. "
      f"Under the transparent classifier: VALID {cls['VALID']:,} · INVALID {cls['INVALID']:,} · UNVERIFIED {cls['UNVERIFIED']:,} · UNSUPPORTED {cls['UNSUPPORTED']:,} · PLACEHOLDER {cls['PLACEHOLDER']:,} · VERSION_DEPENDENT {cls['VERSION_DEPENDENT']:,} · OUT_OF_SCOPE {cls['OUT_OF_SCOPE']:,}.")
    A(f"- **Every one of the {rev['raw_invalid_occurrences']} INVALID occurrences was manually reviewed.** Only **{rev['confirmed_invalid_occurrences']} ({rev['confirmed_rate_pct_occurrences']}%) were genuine documentation errors**; "
      f"**{rev['false_positive_occurrences']} ({rev['false_positive_rate_pct_occurrences']}%) were false positives** caused mainly by CmdProof specification gaps, parser limitations and scanner extraction artifacts.")
    A(f"- Including one genuine error that CmdProof only surfaced as UNVERIFIED, the study verifies **{results['verified_findings_summary']['genuine_command_occurrences_at_pinned_snapshots']} erroneous command occurrences in 3 files across 2 repositories** (3 distinct documentation fixes). "
      f"Two fixes are public docker/cli PRs (#7670, #7671); one (kubernetes/website) was source-verified but is not submitted because a prior PR was closed.")
    A(f"- CmdProof emitted a suggestion on {results['suggestions']['invalid_occurrences_with_any_suggestion']} of {rev['raw_invalid_occurrences']} INVALID occurrences; among the {rev['confirmed_invalid_occurrences']} confirmed INVALID occurrences, 3 carried the correct suggestion (`plugin`) and 1 did not.")
    A(f"- Scanning is cheap: mean {lat['mean']} s per repository (median {lat['median']} s, p95 {lat['p95']} s) on this machine; the bottleneck is **spec precision, not runtime**.")
    A("")
    A("**Bottom line for people who never install CmdProof:** real documentation errors exist and are findable statically, but a `--help`-derived CLI validator run over real documentation produces a large majority of false alarms. "
      "Treat INVALID as a lead to verify, never as proof, and do not infer an error rate for open-source documentation from this non-random sample.")
    A("")
    A("## What this study is — and what it is not")
    A("")
    A("CmdProof is a local-first type checker for terminal commands: it validates a command against version-aware CLI specifications without executing it. This report is the **real-world, observational arm** of its evidence base, and is deliberately kept separate from the other two arms:")
    A("")
    A("| Arm | Data | What it measures |")
    A("|---|---|---|")
    A("| Curated | 247 maintainer-written cases (`research/results/RESULTS.md`, Study 1) | Agreement with curated expectations (247/247 exact; 19/19 suggestions) — not real-world traffic |")
    A("| Synthetic | 205 deterministic typo mutations of curated valid commands (Study 2) | Sensitivity to adjacent-character typos in a controlled corpus — not naturally occurring errors |")
    A("| **Real-world (this report)** | **30 pinned open-source repositories, fenced docs scanned as-is** | **What happens when CmdProof meets unmodified third-party documentation** |")
    A("")
    A("This study does **not** claim a universal documentation error rate, does not claim CmdProof is the first or only tool of its kind, and makes no claim about AI-generated commands. The sample is purposive and small; the maintainer is the only rater.")
    A("")
    A("## Methodology (summary — full detail in [methodology.md](methodology.md))")
    A("")
    A("1. **Sampling frame and selection.** Starting from the 206 repositories in `.handoff/growth/TARGET_REPOSITORIES.csv`, 30 docs-heavy repositories were selected with a mix of ecosystems (docker, kubernetes, git, npm, python, gh, AI developer tools). "
      "Repositories were pinned to the HEAD commit SHA observed on 2026-12-31 UTC. Clones were shallow, blob-filtered and sparse (docs trees only). `repos.json` records every SHA, date and scanned path.")
    A("2. **Static scanning.** Each pinned snapshot was scanned with `cmdproof scan --policy warn --format json --exclude tests/ --exclude vendor/ --exclude node_modules/` over its documentation paths. Extracted commands were never executed. "
      f"28 repositories were scanned natively. Two docs formats CmdProof cannot parse natively were converted locally with line-mapped adapters: pytest's reStructuredText code-blocks ({rst_files} files converted, shell-ish blocks only) and tldr's inline-code pages for supported CLIs ({tldr_pages} pages converted to fenced bash blocks).")
    A("3. **Deduplication.** Commands were normalized (whitespace collapsed) for unique-command counts across and within repositories; occurrence counts remain the primary unit because the same erroneous line repeated in several files is several documentation defects to fix.")
    A("4. **Classification.** `reproduce.py` classifies every occurrence as VALID, INVALID, UNVERIFIED, UNSUPPORTED, PLACEHOLDER, VERSION_DEPENDENT or OUT_OF_SCOPE using explicit rules "
      "(status + supported-executable + placeholder-in-rejected-token + version-drift table). UNVERIFIED occurrences whose executable is one of CmdProof's supported CLIs stay UNVERIFIED; unknown tools become OUT_OF_SCOPE.")
    A("5. **Verification.** Every raw INVALID occurrence was manually checked against upstream CLI help/source at the pinned commit (or an installed CLI of the same major version) and assigned one verdict: "
      "CONFIRMED_INVALID, SPEC_GAP, PARSER_LIMITATION, PLACEHOLDER, VERSION_DEPENDENT, OUT_OF_SCOPE, INTENTIONAL_EXAMPLE, or UNVERIFIED_NOT_DEFECT. "
      "Corrected commands for confirmed defects were re-validated with `cmdproof check` (static validation, never execution).")
    A("6. **Reporting ethics.** Negative and unverified findings are reported only in aggregate; repositories are named only for verified, constructive examples. The examples below were selected for clarity, not at random.")
    A("")
    A("## Aggregate results")
    A("")
    A("![Command classification across 30 pinned repositories](charts/command-classification.svg)")
    A("")
    A("| Measure | Value |")
    A("|---|---:|")
    A(f"| Repositories sampled / pinned | {t['repos_sampled']} / {t['repos_pinned']} |")
    A(f"| Files scanned (sum over repos) | {t['files_scanned']:,} |")
    A(f"| Commands extracted (occurrences) | {t['commands_extracted_occurrences']:,} |")
    A(f"| Unique normalized commands | {t['unique_commands']:,} |")
    A(f"| Raw CmdProof VALID / INVALID / UNVERIFIED / skipped | {raw['VALID']:,} / {raw['INVALID']:,} / {raw['UNVERIFIED']:,} / {raw['SKIPPED']:,} |")
    A(f"| Classifier: VALID / INVALID / UNVERIFIED / UNSUPPORTED | {cls['VALID']:,} / {cls['INVALID']:,} / {cls['UNVERIFIED']:,} / {cls['UNSUPPORTED']:,} |")
    A(f"| Classifier: PLACEHOLDER / VERSION_DEPENDENT / OUT_OF_SCOPE | {cls['PLACEHOLDER']:,} / {cls['VERSION_DEPENDENT']:,} / {cls['OUT_OF_SCOPE']:,} |")
    A(f"| INVALID occurrences manually reviewed | {rev['raw_invalid_occurrences']} |")
    A(f"| → confirmed genuine documentation errors | {rev['confirmed_invalid_occurrences']} ({rev['confirmed_rate_pct_occurrences']}%) |")
    A(f"| → false positives | {rev['false_positive_occurrences']} ({rev['false_positive_rate_pct_occurrences']}%) |")
    A(f"| Additional genuine error found from UNVERIFIED output | 1 |")
    A(f"| Total verified erroneous command occurrences at pinned commits | {results['verified_findings_summary']['genuine_command_occurrences_at_pinned_snapshots']} (3 files, 2 repos, 3 distinct fixes) |")
    A(f"| Scan time per repo (mean / median / p95 / max) | {lat['mean']} s / {lat['median']} s / {lat['p95']} s / {lat['max']} s |")
    A("")
    A("### What the 122 INVALID hypotheses turned out to be")
    A("")
    A("![Manual verification of CmdProof INVALID hypotheses](charts/invalid-verdicts.svg)")
    A("")
    A("| Verdict | Occurrences | Share of INVALID | Meaning |")
    A("|---|---:|---:|---|")
    meanings = {
        "SPEC_GAP": "Valid command rejected because CmdProof's pinned spec omits a hidden/deprecated flag, alias, global/persistent flag, boolean `=value` form, or (for compose/uv) a valid subcommand option.",
        "OUT_OF_SCOPE": "Context-dependent command outside the built-in spec: third-party git subcommands, gh extensions, project pytest plugin options, PowerShell syntax.",
        "PARSER_LIMITATION": "Scanner or parser artifact: console output lines parsed as commands, SCP-like URL mis-parse, dash-prefixed option value.",
        "PLACEHOLDER": "Rejected token is a documentation template token (`{{...}}`).",
        "INTENTIONAL_EXAMPLE": "pytest docs define the option in an accompanying example `conftest.py`; valid in context.",
        "VERSION_DEPENDENT": "Option exists in a newer CLI than CmdProof's spec (pytest `--max-warnings`), or command was removed in the pinned CLI but the page flags it deprecated (npm `hook`).",
        "CONFIRMED_INVALID": "Genuine documentation error verified against upstream source.",
        "UNVERIFIED_NOT_DEFECT": "Ambiguous editorial usage (bare `docker inspect` as a 'display help' example); not counted as a defect.",
    }
    for k in ["SPEC_GAP", "OUT_OF_SCOPE", "PARSER_LIMITATION", "PLACEHOLDER", "INTENTIONAL_EXAMPLE", "VERSION_DEPENDENT", "CONFIRMED_INVALID", "UNVERIFIED_NOT_DEFECT"]:
        A(f"| {k} | {vc.get(k,0)} | {pct(vc.get(k,0), rev['raw_invalid_occurrences'])} | {meanings[k]} |")
    A("")
    A("A practical reading: the dominant failure mode is **specification incompleteness** (54 occurrences, 44.3% of INVALID), followed by **contexts CmdProof cannot know** (25, 20.5%) and **scanner/parser artifacts** (17, 13.9%). "
      "Only 4 occurrences (3.3%) were genuine errors in the pinned snapshots.")
    A("")
    A("### False positives and false negatives, stated honestly")
    A("")
    A(f"- **Precision of INVALID on this sample:** {rev['confirmed_invalid_occurrences']}/{rev['raw_invalid_occurrences']} occurrences = **{rev['confirmed_rate_pct_occurrences']}%** (occurrence-weighted, all INVALID inspected). The complement, {rev['false_positive_rate_pct_occurrences']}%, is the observed false-positive share of INVALID flags in this sample.")
    A("- **False negatives are not estimated.** CmdProof returned UNVERIFIED for most extracted commands (many are unsupported tools). An opportunistic review of docker/cli's UNVERIFIED output found the `image_rm.md` defect; UNVERIFIED output was not exhaustively reviewed, so recall is unknown and likely above zero.")
    A(f"- **Coverage limits:** {cls['UNVERIFIED']:,} occurrences were commands for CmdProof's supported CLIs that it could not resolve (for example `git abort` / third-party git subcommands, `docker buildx`, `pnpm --filter` before a script, `kubectl create secret docker-registry` with unusual flag values, `gh event listen`). "
      f"These are neither confirmed valid nor invalid and are the largest source of potential missed defects.")
    A("")
    A("## Tool-by-tool breakdown")
    A("")
    A("![Raw CmdProof status by supported CLI](charts/per-tool-status.svg)")
    A("")
    A("Supported-CLI commands only (first token is one of CmdProof's nine spec'd executables). Counts are occurrences; INVALID includes spec-gap false positives.")
    A("")
    A("| Tool | Occurrences | Unique | VALID | INVALID raw | UNVERIFIED | Skipped/unsupported | Verified genuine |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for tool in ["git", "docker", "kubectl", "gh", "npm", "pnpm", "uv", "pytest", "python"]:
        d = pt.get(tool)
        if not d:
            continue
        A(f"| `{tool}` | {d['occurrences']:,} | {d['unique_commands']:,} | {d['valid']:,} | {d['invalid_raw']:,} | {d['unverified_raw']:,} | {d['unsupported_raw']:,} | {d.get('verified_confirmed_invalid', 0)} |")
    A("")
    A("Observations:")
    A("")
    A("- `kubectl` and `docker` had the most supported-CLI commands; the only two repositories with confirmed errors were docker/cli and kubernetes/website. docker/cli's 18 INVALID occurrences break down as 3 confirmed defects, 9 spec gaps (hidden `--net` alias, `docker port` optional argument, `docker run --help`, boolean `--rm=false`) and 6 console-output artifacts (`Git commit:` lines).")
    A("- `kubectl` INVALID findings were dominated by boolean `=value` syntax (`--namespaced=true`, `--embed-certs=true`, `--watch=true`, `--show-events=true`) that CmdProof's spec rejects even though kubectl accepts it; one finding (`--cpu-percent=80%`) was genuine.")
    A("- `git` INVALID findings were spec gaps, parser limitations, placeholders, third-party subcommands, or one source-line artifact; none were genuine documentation errors.")
    A("- `gh` findings were dominated by the `gh aw` extension (8 occurrences) and `--repo`, a persistent flag that gh accepts after subcommands (4 occurrences).")
    A("- `pytest` findings were entirely docs-defined example plugin options, third-party plugin options, or one version-drift option; none were genuine errors.")
    A("- `uv`, `npm`, `pnpm` findings were templates, removed/deprecated commands, aliases/shorthands, hidden flags or console output; no genuine errors in those pinned documentation trees.")
    A("")
    A("## Verified examples (selected for clarity)")
    A("")
    A("All five verified erroneous command occurrences at the pinned commits are listed below. They are the complete set of genuine defects found, not a random sample.")
    A("")
    # docker plugin set
    A("### 1. `docker plugins set` → `docker plugin set` (docker/cli, 3 occurrences; CmdProof detected as INVALID)")
    A("")
    A("- **Pinned commit:** `0fd480722286da80ac4d4210f56102c5b9100efe` (2026-12-30)")
    A("- **File:** `docs/reference/commandline/plugin_set.md` lines 97, 117, 137 (plus two blockquote notes at lines 105 and 126 that the scanner does not extract)")
    A("- **What the docs said:** `$ docker plugins set myplugin mymount.source=/bar` (and two similar examples).")
    A("- **Problem:** Docker has `docker plugin set` (singular); `docker plugins` is not a command, so all five examples fail to parse.")
    A("- **CmdProof 0.2.0 output:** `INVALID · UNKNOWN_SUBCOMMAND · unknown subcommand 'plugins' for 'docker' · suggestion: plugin (high confidence)`")
    A("- **Correction:** `docker plugin set myplugin mymount.source=/bar` — validated `VALID` by `cmdproof check`.")
    A("- **Evidence:** [pinned file](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/docs/reference/commandline/plugin_set.md#L97) · [plugin set command definition](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/cli/command/plugin/set.go) · [public PR #7670](https://github.com/docker/cli/pull/7670) (open as of 2026-12-31)")
    A("")
    A("### 2. `docker image --platform ...` → `docker image rm --platform ...` (docker/cli, 1 occurrence; CmdProof status UNVERIFIED — partial detection)")
    A("")
    A("- **Pinned commit:** `0fd480722286da80ac4d4210f56102c5b9100efe`")
    A("- **File:** `docs/reference/commandline/image_rm.md` line 157")
    A("- **What the docs said:** `$ docker image --platform=linux/amd64,linux/ppc64le --force alpine`, followed by `Deleted: sha256:...` output.")
    A("- **Problem:** The `rm` subcommand is missing; the parent `image` command accepts no arguments and defines no `--platform`/`--force` flags. Every other `--platform` example in the same section uses `docker image rm`.")
    A("- **CmdProof 0.2.0 output:** `UNVERIFIED` (UNVERIFIED_COMMAND), not INVALID. The defect was confirmed by manual review of UNVERIFIED output, then checked against source.")
    A("- **Correction:** `docker image rm --platform=linux/amd64,linux/ppc64le --force alpine` — validated `VALID` by `cmdproof check`.")
    A("- **Evidence:** [pinned file](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/docs/reference/commandline/image_rm.md#L157) · [parent image command](https://github.com/docker/cli/blob/0fd480722286da80ac4d4210f56102c5b9100efe/cli/command/image/cmd.go) · [public PR #7671](https://github.com/docker/cli/pull/7671) (open as of 2026-12-31)")
    A("")
    A("### 3. `kubectl autoscale ... --cpu-percent=80%` → `--cpu=80%` (kubernetes/website, 1 occurrence; CmdProof detected as INVALID)")
    A("")
    A("- **Pinned commit:** `" + next((e["commit_sha"] for e in results["sample"]["repositories"] if e["repository"] == "kubernetes/website"), "") + "`")
    A("- **File:** `content/en/docs/concepts/workloads/controllers/deployment.md` line 652")
    A("- **What the docs said:** `kubectl autoscale deployment/nginx-deployment --min=10 --max=15 --cpu-percent=80%`")
    A("- **Problem:** `kubectl autoscale` has no `--cpu-percent` flag; the target utilization option is `--cpu`.")
    A("- **CmdProof 0.2.0 output:** `INVALID · UNKNOWN_OPTION · unknown option '--cpu-percent' for 'kubectl autoscale'` (no suggestion).")
    A("- **Correction:** `kubectl autoscale deployment/nginx-deployment --min=10 --max=15 --cpu=80%` — validated `VALID` by `cmdproof check`.")
    A("- **Evidence:** [pinned file](https://github.com/kubernetes/website/blob/" + next((e["commit_sha"] for e in results["sample"]["repositories"] if e["repository"] == "kubernetes/website"), "") + "/content/en/docs/concepts/workloads/controllers/deployment.md#L652) · [kubectl autoscale flags](https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/autoscale/autoscale.go) · prior public PR [#56780](https://github.com/kubernetes/website/pull/56780) was closed unmerged; no new PR was opened for this study.")
    A("")
    A("### Notable CmdProof gaps found along the way (internal follow-ups, not upstream bugs)")
    A("")
    A("- **Hidden/deprecated flags and aliases:** `uv` `--preview`, `--preview-features`, `--no-editable`, `--upgrade-package`, `--constraint`/`--build-constraint`/`--override` (aliases), `--require-build-hashes`; `docker compose build --force-rm` (hidden, deprecated); `docker run --net` (hidden alias); `git ls-remote --heads`, `git gc --no-prune`, `git notes append --message`, `git notes add -f -m`; `kubectl proxy --accept-hosts`.")
    A("- **Global/persistent flags after subcommands:** `gh pr list --repo`, `gh pr create --repo`; `uv run --preview`; these are valid in current gh/uv but absent from CmdProof's subcommand specs.")
    A("- **Boolean `=value` syntax:** `kubectl api-resources --namespaced=true|false`, `kubectl config set-credentials --embed-certs=true`, `kubectl rollout status --watch=true`, `kubectl describe pods --show-events=true`, `docker build --rm=false`; these are valid pflag/argparse forms that CmdProof rejects.")
    A("- **Repeatable options / composite values:** `uv version --bump patch --bump dev=66463664` is documented in uv and exercised by uv's own tests, but CmdProof reports `INVALID_OPTION_VALUE` + `DUPLICATE_CONFLICT`.")
    A("- **Buildx flags on `docker build`:** `--progress plain` and `--load` are accepted by modern Docker's buildx-backed `docker build`; CmdProof's docker build spec reflects the legacy builder.")
    A("- **Scanner extraction of console output:** `Git commit:`, `npm ERR!`, `npm notice`, `Deleted: sha256:...`, table rows and provenance lines are parsed as commands (mostly UNVERIFIED, sometimes INVALID). This inflates UNVERIFIED noise and caused 15 of the 17 parser-artifact false positives.")
    A("- **UNVERIFIED noise for supported tools:** commands such as `git abort`, `docker buildx bake`, `pnpm --filter ... run`, `gh environment` return UNVERIFIED_COMMAND even though their first token is a supported tool; the spec resolver apparently cannot map them to a subcommand spec.")
    A("")
    A("## Limitations")
    A("")
    for lim in results["limitations"]:
        A(f"- {lim}")
    A("")
    A("In particular: **do not read 3.3% as a precision estimate for CmdProof in general**. It is the observed result on a non-random, docs-heavy, 30-repository sample, using `--help`-derived 0.2.0 specifications and a single rater. It is, however, direct evidence that INVALID findings must be verified before being reported to maintainers.")
    A("")
    A("## Attribution and non-shaming note")
    A("")
    A("Documentation errors are normal wear in fast-moving open-source projects. Unverified and negative findings (the 118 false positives and the large UNVERIFIED bucket) are therefore reported only in aggregate, without naming the affected repositories; per-repository counts exist only in `results.json` and the internal findings ledger for auditability. "
      "The three verified examples are named because they were checked against source at the pinned commit and are presented constructively; CmdProof's own specification gaps are reported with equal prominence. No maintainer was contacted or publicly mentioned for the negative findings, and no PR or issue was opened for this study.")
    A("")
    A("## Reproducing this study")
    A("")
    A("```bash")
    A("# 1. Reuse existing cached clones (no network, never executes scanned commands)")
    A("python research/real-world/reproduce.py --from-cache")
    A("")
    A("# 2. Fresh reproduction: fetch pinned SHAs into a work directory, then scan and rebuild everything")
    A("python research/real-world/reproduce.py --workdir /tmp/m03-realworld --out-dir research/real-world")
    A("```")
    A("")
    A("- Pinned snapshots live in [`repos.json`](repos.json): 30 repositories, commit SHAs, commit dates, scanned documentation paths and adapter type. `tldr-pages/tldr` and `pytest-dev/pytest` are converted locally with line-mapped adapters because CmdProof 0.2.0 does not parse inline-code pages or `.rst`.")
    A("- The script uses Python's standard library plus `git` and a CmdProof 0.2.0 console executable (`--cmdproof PATH` or `CMDPROOF_BIN`); it regenerates `results.json`, `charts/*.svg`, `report.md`, `.handoff/growth/mission-03/REAL_WORLD_FINDINGS.csv` and the scan evidence under `.handoff/growth/mission-03/EVIDENCE/real-world/`.")
    A("- Fresh fetching requires GitHub network access; `--from-cache` uses pre-existing clones in `%TEMP%/opencode/m03-research/` and `%TEMP%/opencode/growth-contrib/` (or directories passed via `--cache-root`).")
    A("- **Safety:** reproduce.py never runs any command extracted from a scanned repository. It only invokes `git`, the CmdProof scanner/checker, and local file processing. The only commands CmdProof `check` validates are the corrected documentation commands for confirmed defects.")
    A("- Runtime with existing clones is under a minute on the study machine (30 repositories, mean scan time " + str(lat['mean']) + " s). Fresh cloning adds network time.")
    A("")
    A("## Files and data")
    A("")
    A("- [`results.json`](results.json) — machine-readable results: totals, classification counts, per-tool and per-repo summaries, latency, verification ledger summary, verified findings and limitations.")
    A("- [`methodology.md`](methodology.md) — selection criteria, classifier rules, verification protocol, biases and threats to validity.")
    A("- [`charts/command-classification.svg`](charts/command-classification.svg), [`charts/invalid-verdicts.svg`](charts/invalid-verdicts.svg), [`charts/per-tool-status.svg`](charts/per-tool-status.svg) — hand-generated SVG charts built from the measured data.")
    A("- `.handoff/growth/mission-03/REAL_WORLD_FINDINGS.csv` — one row per INVALID occurrence (all 122) plus the verified UNVERIFIED finding, with before/after validation, evidence URL, verdict and notes.")
    A("- `.handoff/growth/mission-03/EVIDENCE/real-world/` — raw per-repository scan JSON and scan metadata.")
    A("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Reproduce the CmdProof real-world documentation study.")
    ap.add_argument("--from-cache", action="store_true", help="Reuse existing clones from cache directories (no network).")
    ap.add_argument("--cache-root", action="append", default=[], help="Directory containing m03-research/ and growth-contrib/ clone trees (repeatable).")
    ap.add_argument("--workdir", default=str(Path(tempfile.gettempdir()) / "opencode" / "m03-realworld-repro"), help="Working directory for fresh clones and adapters.")
    ap.add_argument("--out-dir", default=str(HERE), help="Output directory for results.json, charts and report.md.")
    ap.add_argument("--evidence-dir", default=str(DEFAULT_EVIDENCE), help="Evidence directory for scan JSONs and scan metadata.")
    ap.add_argument("--csv", default=str(DEFAULT_CSV), help="Path of REAL_WORLD_FINDINGS.csv.")
    ap.add_argument("--cmdproof", default=None, help="Path to CmdProof 0.2.0 console executable.")
    ap.add_argument("--manifest", default=str(HERE / "repos.json"), help="Pinned repository manifest.")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    evidence_dir = Path(args.evidence_dir).resolve()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    workdir = Path(args.workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    cache_roots = args.cache_root or [str(Path(tempfile.gettempdir()) / "opencode")]
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    cmdproof = resolve_cmdproof(args.cmdproof)
    version = check_cmdproof_version(cmdproof)
    print(f"CmdProof {version} at {cmdproof}")

    repo_dirs = {}
    missing = []
    for entry in manifest:
        d = find_cached(entry, cache_roots, workdir) if args.from_cache else None
        if d is None:
            if args.from_cache:
                missing.append(entry["repository"])
                continue
            d = fetch_repo(entry, workdir / "repos" / slug(entry["repository"]))
        repo_dirs[entry["repository"]] = d
    if missing:
        raise SystemExit("Missing cached clones at the pinned SHA for: " + ", ".join(missing) +
                         "\nDrop --from-cache to fetch them, or add the right --cache-root.")

    scans, metas = {}, {}
    for entry in manifest:
        repo = entry["repository"]
        d = repo_dirs[repo]
        # enforce pinned SHA for from-cache too (no silent scanning of a moved HEAD)
        head = git(d, "rev-parse", "HEAD").stdout.strip()
        if head != entry["sha"]:
            raise SystemExit(f"{repo}: clone HEAD {head[:10]} != pinned {entry['sha'][:10]}")
        scan, meta = scan_one(entry, d, cmdproof, evidence_dir, workdir)
        scans[repo] = scan
        metas[slug(repo)] = meta
        c = scan["counts"]
        print(f"  {repo:38s} files={scan.get('files_scanned'):5} occ={c['occurrences']:6} valid={c['valid']:5} invalid={c['invalid']:4} unverified={c['unverified']:6} ({meta['seconds']:.2f}s)")
    (evidence_dir / "scan_meta.json").write_text(json.dumps(metas, indent=1), encoding="utf-8")

    results, ledger, scans = aggregate(manifest, scans, metas, cmdproof, version, Path(args.csv), evidence_dir, out_dir)
    (out_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    write_csv(Path(args.csv), ledger)
    write_charts(out_dir, results)
    write_report(out_dir / "report.md", results)
    # compact evidence summary
    (evidence_dir / "classification_summary.json").write_text(json.dumps({
        "raw_status": results["raw_cmdproof_status_counts"],
        "classification": results["classification_counts"],
        "classification_unique": results["classification_counts_unique_commands"],
        "verdicts": results["verification_ledger_counts"],
        "verified_findings": results["verified_findings_summary"],
        "ledger_rows": len(ledger),
    }, indent=2), encoding="utf-8")
    print("Wrote:")
    for p in [out_dir / "results.json", out_dir / "report.md", out_dir / "charts",
              Path(args.csv), evidence_dir]:
        print("  ", p)
    print(f"Totals: repos={results['totals']['repos_sampled']} occurrences={results['totals']['commands_extracted_occurrences']} "
          f"unique={results['totals']['unique_commands']} raw_invalid={results['raw_cmdproof_status_counts']['INVALID']} "
          f"verdicts={results['verification_ledger_counts']} verified_findings={len(results['verified_findings'])}")


if __name__ == "__main__":
    main()
