"""Version parsing and matching helpers."""

from __future__ import annotations

import re

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

_VERSION_RE = re.compile(r"(\d+(?:\.\d+){1,3})")


def extract_version(text: str | None) -> str | None:
    """Extract the first dotted numeric version from a version string."""
    if not text:
        return None
    m = _VERSION_RE.search(text)
    return m.group(1) if m else None


def version_in_range(version: str | None, version_range: str | None) -> bool:
    """Return True when ``version`` satisfies ``version_range``.

    An unknown version never matches a restricted range. ``*`` matches all.
    """
    rng = (version_range or "*").strip()
    if rng in ("", "*"):
        return True
    v = extract_version(version)
    if not v:
        return False
    try:
        spec = SpecifierSet(rng, prereleases=True)
    except InvalidSpecifier:
        return False
    try:
        return spec.contains(Version(v), prereleases=True)
    except InvalidVersion:
        return False


def compare_versions(a: str, b: str) -> int:
    """Return -1, 0 or 1 comparing two version strings (best effort)."""
    va, vb = extract_version(a), extract_version(b)
    if not va or not vb:
        return 0
    try:
        pa, pb = Version(va), Version(vb)
    except InvalidVersion:
        return 0
    return (pa > pb) - (pa < pb)
