"""Read-only, allowlisted project context inspection for execution preflight.

Only a small fixed set of project files is read from the explicit context
directory. Files are treated strictly as data: nothing is imported, executed or
evaluated. Symlinks that resolve outside the context root, oversized files and
malformed files are skipped with a deterministic note.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import tomllib

MAX_CONTEXT_FILE_BYTES = 200_000
MAX_RECIPE_LINES = 40

PACKAGE_JSON = "package.json"
PYPROJECT = "pyproject.toml"
COMPOSE_CANDIDATES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")
MAKEFILE_CANDIDATES = ("Makefile", "makefile", "GNUmakefile")
ALLOWED_CONTEXT_FILES = (PACKAGE_JSON, PYPROJECT, *COMPOSE_CANDIDATES, *MAKEFILE_CANDIDATES)


@dataclass
class ContextData:
    """Parsed read-only context. All values are static data, never executed."""

    root: Path
    inspected_files: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    package_scripts: dict[str, str] = field(default_factory=dict)
    package_file: str | None = None
    pyproject_scripts: dict[str, str] = field(default_factory=dict)
    pyproject_file: str | None = None
    compose_services: list[str] = field(default_factory=list)
    compose_has_healthcheck: bool = False
    compose_file: str | None = None
    makefile_targets: dict[str, list[str]] = field(default_factory=dict)
    makefile_file: str | None = None

    def summary_dict(self) -> dict[str, object]:
        return {
            "inspected_files": list(self.inspected_files),
            "package_scripts": sorted(self.package_scripts),
            "compose_file": self.compose_file,
            "compose_services": list(self.compose_services),
            "compose_has_healthcheck": self.compose_has_healthcheck,
            "makefile_file": self.makefile_file,
            "makefile_targets": sorted(self.makefile_targets),
        }


def _read_file(root: Path, filename: str, notes: list[str]) -> str | None:
    candidate = root / filename
    is_link = candidate.is_symlink() or (hasattr(candidate, "is_junction") and candidate.is_junction())
    if is_link:
        notes.append(f"{filename}: skipped (symlinked context files are not read)")
        return None
    if not candidate.exists():
        return None
    try:
        resolved = candidate.resolve()
        resolved.relative_to(root)
    except Exception:
        notes.append(f"{filename}: skipped (outside context root or unreadable)")
        return None
    if not resolved.is_file():
        return None
    try:
        size = resolved.stat().st_size
    except OSError:
        notes.append(f"{filename}: skipped (unreadable)")
        return None
    if size > MAX_CONTEXT_FILE_BYTES:
        notes.append(f"{filename}: skipped (larger than {MAX_CONTEXT_FILE_BYTES} bytes)")
        return None
    try:
        return resolved.read_text(encoding="utf-8", errors="replace")
    except OSError:
        notes.append(f"{filename}: skipped (unreadable)")
        return None


def _parse_package_json(data: ContextData, text: str) -> None:
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        data.notes.append("package.json: invalid JSON (scripts ignored)")
        return
    if not isinstance(parsed, dict):
        data.notes.append("package.json: top-level value is not an object (scripts ignored)")
        return
    scripts = parsed.get("scripts")
    if isinstance(scripts, dict):
        for key in sorted(scripts):
            value = scripts[key]
            if isinstance(key, str) and isinstance(value, str) and key and len(value) <= 4000:
                data.package_scripts[key] = value
    data.package_file = PACKAGE_JSON


def _parse_pyproject(data: ContextData, text: str) -> None:
    try:
        parsed = tomllib.loads(text)
    except (ValueError, TypeError):
        data.notes.append("pyproject.toml: invalid TOML (scripts ignored)")
        return
    project = parsed.get("project") if isinstance(parsed, dict) else None
    scripts = project.get("scripts") if isinstance(project, dict) else None
    if isinstance(scripts, dict):
        for key in sorted(scripts):
            value = scripts[key]
            if isinstance(key, str) and isinstance(value, str) and key:
                data.pyproject_scripts[key] = value
    data.pyproject_file = PYPROJECT


def _parse_compose(data: ContextData, filename: str, text: str) -> None:
    """Conservatively parse top-level compose service names and healthcheck presence."""
    in_services = False
    services_indent: int | None = None
    current_service: str | None = None
    service_indent: int | None = None
    found: list[str] = []
    healthcheck = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if not in_services:
            if indent == 0 and re.match(r"^services\s*:\s*(#.*)?$", stripped):
                in_services = True
                services_indent = indent
            continue
        if indent == 0 and not stripped.startswith("#"):
            break
        if services_indent is not None and indent <= services_indent:
            continue
        if service_indent is None:
            match = re.match(r"^([A-Za-z0-9_.-]+)\s*:\s*(#.*)?$", stripped)
            if match:
                current_service = match.group(1)
                service_indent = indent
                if current_service not in found:
                    found.append(current_service)
        elif indent == service_indent:
            match = re.match(r"^([A-Za-z0-9_.-]+)\s*:\s*(#.*)?$", stripped)
            if match:
                current_service = match.group(1)
                if current_service not in found:
                    found.append(current_service)
            else:
                current_service = None
        elif current_service is not None and indent > service_indent:
            if re.match(r"^healthcheck\s*:", stripped):
                healthcheck = True
    if not found:
        data.notes.append(f"{filename}: no services block parsed (context evidence only)")
    data.compose_services = sorted(found)
    data.compose_has_healthcheck = healthcheck
    data.compose_file = filename


def _parse_makefile(data: ContextData, filename: str, text: str) -> None:
    targets: dict[str, list[str]] = {}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip("\r\n")
        if line.startswith("\t"):
            if current is not None:
                recipe = line.strip()
                recipe = recipe.lstrip("@-+")
                if recipe and not recipe.startswith("#") and len(targets[current]) < MAX_RECIPE_LINES:
                    targets[current].append(recipe)
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)\s*::?(?!=)", line)
        if match and not match.group(1).startswith("."):
            current = match.group(1)
            targets.setdefault(current, [])
        else:
            current = None
    data.makefile_targets = targets
    data.makefile_file = filename


def load_context(context: str | Path | None) -> ContextData | None:
    """Inspect allowlisted files in *context* read-only; raise ValueError if invalid."""
    if context is None:
        return None
    root = Path(context).expanduser()
    try:
        exists = root.exists()
    except OSError as exc:  # pragma: no cover - unusual filesystem errors
        raise ValueError(f"context path is not readable: {exc}") from exc
    if not exists or not root.is_dir():
        raise ValueError("context must be an existing directory")
    try:
        root = root.resolve()
    except OSError as exc:  # pragma: no cover
        raise ValueError(f"context path cannot be resolved: {exc}") from exc

    data = ContextData(root=root)
    notes: list[str] = []

    def record(filename: str) -> str | None:
        text = _read_file(root, filename, notes)
        if text is not None and filename not in data.inspected_files:
            data.inspected_files.append(filename)
        return text

    # Fixed order keeps output deterministic.
    text = record(PACKAGE_JSON)
    if text is not None:
        _parse_package_json(data, text)

    text = record(PYPROJECT)
    if text is not None:
        _parse_pyproject(data, text)

    for filename in COMPOSE_CANDIDATES:
        text = record(filename)
        if text is not None:
            _parse_compose(data, filename, text)
            break

    for filename in MAKEFILE_CANDIDATES:
        text = record(filename)
        if text is not None:
            _parse_makefile(data, filename, text)
            break

    data.notes.extend(notes)
    if not data.inspected_files:
        data.notes.append("no supported context files found (looked for package.json, pyproject.toml, compose files, Makefile)")
    return data
