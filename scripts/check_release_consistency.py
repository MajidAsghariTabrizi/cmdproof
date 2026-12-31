#!/usr/bin/env python3
"""Release, Marketplace and version-metadata consistency checks.

Run locally and in CI before cutting a release. Uses only the standard library
so it can run in a bare Python 3.11+ environment.

Checks:
  * the version is identical in pyproject.toml, _version.py, server.json,
    gemini-extension.json, CITATION.cff, CHANGELOG.md and release notes;
  * gemini-extension.json pins the matching release tag;
  * GitHub Marketplace / action metadata is valid (description < 125 chars,
    branding present, adoption-safe default policy documented);
  * the action entrypoint fallback default matches action.yml;
  * README / QUICKSTART / GitHub Actions docs reference the current version;
  * CI runs this consistency check.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION_DESCRIPTION_LIMIT = 125
BRANDING_COLORS = {"white", "yellow", "blue", "green", "orange", "red", "purple", "gray-dark"}


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def action_description(text: str) -> str:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("description:"):
            val = line.split(":", 1)[1].strip()
            if val in (">", ">-", "|", "|-", ">+", "|+"):
                parts: list[str] = []
                for nxt in lines[i + 1 :]:
                    if nxt and not nxt.startswith((" ", "\t")):
                        break
                    if nxt.strip():
                        parts.append(nxt.strip())
                return " ".join(parts)
            if len(val) >= 2 and val[0] in ("'", '"') and val[-1] == val[0]:
                return val[1:-1]
            return val
    raise ValueError("action.yml: missing top-level description")


def action_input_default(text: str, name: str) -> str | None:
    in_inputs = False
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("inputs:"):
            in_inputs = True
            continue
        if in_inputs and line and not line.startswith(" "):
            in_inputs = False
        if not in_inputs:
            continue
        m = re.match(r"^  ([a-z0-9-]+):\s*$", line)
        if m:
            current = m.group(1)
            continue
        if current == name:
            dm = re.match(r"^    default:\s*(.+?)\s*$", line)
            if dm:
                return dm.group(1).strip().strip("'\"")
    return None


def workflow_uses_tag(text: str) -> set[str]:
    return set(re.findall(r"MajidAsghariTabrizi/cmdproof@(v[0-9A-Za-z._-]+)", text))


def check() -> list[str]:
    errors: list[str] = []

    def require(cond: bool, message: str) -> None:
        if not cond:
            errors.append(message)

    version = tomllib.loads(read("pyproject.toml"))["project"]["version"]
    require(bool(re.fullmatch(r"\d+\.\d+\.\d+", version)), f"pyproject version is not semver: {version!r}")

    m = re.search(r'^__version__\s*=\s*"([^"]+)"', read("src/cmdproof/_version.py"), re.M)
    require(bool(m) and m.group(1) == version, "src/cmdproof/_version.py does not match pyproject version")

    server = json.loads(read("server.json"))
    require(server.get("version") == version, f"server.json version {server.get('version')!r} != {version!r}")
    pkgs = server.get("packages") or []
    require(bool(pkgs), "server.json has no packages")
    for pkg in pkgs:
        require(pkg.get("version") == version, f"server.json package version {pkg.get('version')!r} != {version!r}")
        require(pkg.get("registryType") == "pypi", "server.json package registryType must be pypi")
        require((pkg.get("transport") or {}).get("type") == "stdio", "server.json package transport must be stdio")

    gemini = json.loads(read("gemini-extension.json"))
    require(gemini.get("version") == version, f"gemini-extension.json version {gemini.get('version')!r} != {version!r}")
    args = ((gemini.get("mcpServers") or {}).get("cmdproof") or {}).get("args") or []
    require(
        any(f"@v{version}" in a for a in args),
        f"gemini-extension.json does not pin git+...@v{version}",
    )
    require(bool(gemini.get("description")), "gemini-extension.json is missing a description")

    citation = read("CITATION.cff")
    require(
        bool(re.search(rf"^version:\s*{re.escape(version)}\s*$", citation, re.M)),
        f"CITATION.cff version is not {version}",
    )
    require("date-released:" in citation, "CITATION.cff is missing date-released")

    require(f"## [{version}]" in read("CHANGELOG.md"), f"CHANGELOG.md has no ## [{version}] section")
    notes = ROOT / ".github" / f"RELEASE_NOTES_v{version}.md"
    require(notes.is_file(), f"missing release notes file {notes.relative_to(ROOT).as_posix()}")
    if notes.is_file():
        require(
            notes.read_text(encoding="utf-8").startswith(f"# CmdProof v{version}"),
            f"{notes.name} must start with '# CmdProof v{version}'",
        )

    action_text = read("action.yml")
    try:
        desc = action_description(action_text)
    except ValueError as exc:
        errors.append(str(exc))
        desc = ""
    require(0 < len(desc) <= ACTION_DESCRIPTION_LIMIT, f"action.yml description length {len(desc)} exceeds {ACTION_DESCRIPTION_LIMIT} chars")
    require("\n" not in desc, "action.yml description must be a single logical line")
    require("name: CmdProof" in action_text, "action.yml name must be CmdProof")
    require("using: composite" in action_text, "action.yml must be a composite action")
    branding_icon = re.search(r"^\s{2}icon:\s*([a-z0-9-]+)\s*$", action_text, re.M)
    branding_color = re.search(r"^\s{2}color:\s*([a-z0-9-]+)\s*$", action_text, re.M)
    require(bool(branding_icon), "action.yml branding.icon is missing")
    require(bool(branding_color) and branding_color.group(1) in BRANDING_COLORS, "action.yml branding.color is missing/invalid")
    policy_default = action_input_default(action_text, "policy")
    require(policy_default == "warn", f"action.yml policy default should be adoption-safe 'warn' (got {policy_default!r})")
    require("warn" in action_text.lower() and "block-invalid" in action_text, "action.yml policy input must document warn and block-invalid")
    require(action_input_default(action_text, "paths") == ".", "action.yml paths default must be '.'")

    action_script = read("scripts/action_scan.sh")
    require('CMDPROOF_INPUT_POLICY:-warn' in action_script, "action_scan.sh fallback policy default must be warn")

    pr_wf = read(".github/workflows/cmdproof-pr.yml")
    require(f"v{version}" in workflow_uses_tag(pr_wf), f"cmdproof-pr.yml does not use @v{version}")

    readme = read("README.md")
    require(f"@v{version}" in readme, f"README.md does not reference @v{version}")
    require(f"cmdproof-{version}-py3-none-any.whl" in readme, f"README.md does not reference the v{version} wheel")
    quickstart = read("QUICKSTART.md")
    require(f"CmdProof {version}" in quickstart, f"QUICKSTART.md does not show CmdProof {version}")

    gh_docs = read("docs/GITHUB_ACTIONS.md")
    require(f"@v{version}" in gh_docs, f"docs/GITHUB_ACTIONS.md does not reference @v{version}")
    require("| `policy` | `warn`" in gh_docs, "docs/GITHUB_ACTIONS.md must document the default policy as warn")
    require("Migrating from v0.2.0" in gh_docs or "migration" in gh_docs.lower(), "docs/GITHUB_ACTIONS.md must document the default-policy migration")

    require((ROOT / "docs" / "ADOPTION.md").is_file(), "docs/ADOPTION.md is missing")
    require(
        "check_release_consistency.py" in read(".github/workflows/ci.yml"),
        ".github/workflows/ci.yml does not run scripts/check_release_consistency.py",
    )
    require((ROOT / "examples" / "adoption-report-only.yml").is_file(), "examples/adoption-report-only.yml is missing")

    return errors


def main() -> int:
    errors = check()
    if errors:
        print("release consistency: FAILED", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("release consistency: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
