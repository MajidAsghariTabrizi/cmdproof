"""Parse unified diffs so scans can be limited to changed lines.

Only added lines are tracked. Deleted files map to nothing (``+++ /dev/null``),
renamed files map to their new path. Line numbers refer to the new file.
"""

from __future__ import annotations

import re
from typing import Mapping

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def _unquote_git_path(text: str) -> str:
    """Decode a git C-style quoted path (basic escapes)."""
    if len(text) < 2 or not (text.startswith('"') and text.endswith('"')):
        return text
    inner = text[1:-1]
    out = bytearray()
    i = 0
    simple = {"n": 10, "t": 9, "r": 13, '"': 34, "\\": 92, "a": 7, "b": 8, "f": 12, "v": 11}
    while i < len(inner):
        ch = inner[i]
        if ch != "\\" or i + 1 >= len(inner):
            out.extend(ch.encode("utf-8"))
            i += 1
            continue
        nxt = inner[i + 1]
        if nxt in simple:
            out.append(simple[nxt])
            i += 2
        elif nxt in "01234567" and i + 3 < len(inner):
            try:
                out.append(int(inner[i + 1 : i + 4], 8))
                i += 4
            except ValueError:
                out.extend(nxt.encode("utf-8"))
                i += 2
        else:
            out.extend(nxt.encode("utf-8"))
            i += 2
    return out.decode("utf-8", errors="replace")


def parse_added_lines(diff_text: str) -> dict[str, set[int]]:
    """Return ``{new_path: {added_line_numbers}}`` for a unified diff.

    Understands ``git diff --unified=0`` (and any unified diff with ``+++``
    headers). Never raises on malformed input; unknown sections are ignored.
    """
    files: dict[str, set[int]] = {}
    current: str | None = None
    new_line = 0
    in_hunk = False
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            current = None
            in_hunk = False
            continue
        if raw.startswith("+++ "):
            target = raw[4:].split("\t", 1)[0].strip()
            target = _unquote_git_path(target)
            if target == "/dev/null" or not target:
                current = None
            else:
                if target.startswith("b/"):
                    target = target[2:]
                current = target
                files.setdefault(current, set())
            in_hunk = False
            continue
        m = _HUNK_RE.match(raw)
        if m and current is not None:
            new_line = int(m.group(1))
            in_hunk = True
            continue
        if not in_hunk or current is None:
            continue
        if raw.startswith("+"):
            files[current].add(new_line)
            new_line += 1
        elif raw.startswith("-"):
            continue
        elif raw.startswith(" "):
            new_line += 1
        elif raw.startswith("\\"):
            continue
        else:
            in_hunk = False
    return files


def added_line_count(diff_lines: Mapping[str, set[int]]) -> int:
    return sum(len(v) for v in diff_lines.values())
