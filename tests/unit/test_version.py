from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from cmdproof._version import __version__

REPO = Path(__file__).resolve().parents[2]


def test_version_single_source_consistency() -> None:
    pyproject = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == __version__
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{__version__}]" in changelog
    citation = (REPO / "CITATION.cff").read_text(encoding="utf-8")
    assert re.search(rf"^version:\s*{re.escape(__version__)}\s*$", citation, re.M)
    release_notes = REPO / ".github" / f"RELEASE_NOTES_v{__version__}.md"
    assert release_notes.is_file()
    assert release_notes.read_text(encoding="utf-8").startswith(f"# CmdProof v{__version__}")


def test_server_and_gemini_manifests_match_version() -> None:
    server = json.loads((REPO / "server.json").read_text(encoding="utf-8"))
    assert server["version"] == __version__
    assert [p["version"] for p in server["packages"]] == [__version__]
    gemini = json.loads((REPO / "gemini-extension.json").read_text(encoding="utf-8"))
    assert gemini["version"] == __version__
    args = gemini["mcpServers"]["cmdproof"]["args"]
    assert any(f"@{('v' + __version__)}" in a for a in args)


def test_action_metadata_contract() -> None:
    text = (REPO / "action.yml").read_text(encoding="utf-8")
    # GitHub Marketplace rejects descriptions longer than 125 characters.
    m = re.search(r"^description:\s*\"([^\"]+)\"\s*$", text, re.M)
    assert m is not None, "action.yml description must be a single-line quoted string"
    assert 0 < len(m.group(1)) < 125
    # Adoption-safe default: report-only onboarding in v0.3.0.
    policy_block = re.search(r"^  policy:\s*\n(?:    .*\n)*", text, re.M)
    assert policy_block is not None
    assert 'default: "warn"' in policy_block.group(0)
    assert "block-invalid" in policy_block.group(0)
    assert "using: composite" in text
    assert re.search(r"^name:\s*CmdProof\s*$", text, re.M)
    assert re.search(r"^\s{2}icon:\s*shield\s*$", text, re.M)
    assert re.search(r"^\s{2}color:\s*blue\s*$", text, re.M)


def test_action_entrypoint_fallback_policy_is_warn() -> None:
    script = (REPO / "scripts" / "action_scan.sh").read_text(encoding="utf-8")
    assert "CMDPROOF_INPUT_POLICY:-warn" in script


def test_release_consistency_check_script_passes() -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_release_consistency.py")],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "release consistency: OK" in proc.stdout
