from __future__ import annotations

import re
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
