"""Command specification registry and lookup.

Lookup priority for an executable:

1. Structured argv input (handled by the validator, not here).
2. Verified built-in adapter (bundled JSON specifications).
3. Plugin adapters registered through the ``cmdproof.adapters`` entry point group.
4. Cached, previously verified local specification (e.g. produced by an
   explicit ``specs refresh --allow-help-probe`` run).
5. ``None`` -> the validator reports UNVERIFIED.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Iterable

from cmdproof.models import CommandSpec, SupportedCommand

ADAPTER_ENTRY_POINT_GROUP = "cmdproof.adapters"
SPECS_ENV = "CMDPROOF_SPECS_DIR"
CACHE_ENV = "CMDPROOF_CACHE_DIR"


def package_data_specs_dir() -> Path | None:
    candidate = Path(__file__).resolve().parent.parent / "_builtin_specs"
    return candidate if candidate.is_dir() else None


def repo_specs_dir() -> Path | None:
    candidate = Path(__file__).resolve().parents[3] / "specs"
    return candidate if candidate.is_dir() else None


def default_builtin_spec_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get(SPECS_ENV)
    if env:
        for part in env.split(os.pathsep):
            if part:
                p = Path(part)
                if p.is_dir():
                    dirs.append(p)
    for p in (package_data_specs_dir(), repo_specs_dir()):
        if p is not None and p not in dirs:
            dirs.append(p)
    return dirs


def default_cache_dir() -> Path:
    env = os.environ.get(CACHE_ENV)
    if env:
        return Path(env)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "cmdproof" / "cache"
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "cmdproof"


def probe_specs_dir(cache_root: Path | None = None) -> Path:
    return (cache_root or default_cache_dir()) / "probed"


def versions_file(cache_root: Path | None = None) -> Path:
    return (cache_root or default_cache_dir()) / "versions.json"


@dataclass(frozen=True)
class ResolvedSpec:
    spec: CommandSpec
    path: Path | None
    kind: str  # "builtin" | "plugin" | "cached-local"


def _norm(name: str) -> str:
    return name.strip().lower()


def normalize_executable(token: str) -> str:
    """Return the bare executable name for a token such as ``/usr/bin/git``."""
    t = token.strip()
    if not t:
        return t
    for sep in ("/", "\\"):
        if sep in t:
            t = t.rsplit(sep, 1)[-1]
    low = t.lower()
    for suffix in (".exe", ".cmd", ".bat", ".ps1"):
        if low.endswith(suffix):
            t = t[: -len(suffix)]
            break
    return t


def _load_spec_file(path: Path) -> CommandSpec:
    data = json.loads(path.read_text(encoding="utf-8"))
    return CommandSpec.model_validate(data)


def _spec_keys(spec: CommandSpec) -> set[str]:
    return {_norm(spec.executable), _norm(spec.name), *(_norm(a) for a in spec.aliases)}


def _fetch_plugin_specs() -> list[tuple[Path | None, CommandSpec]]:
    results: list[tuple[Path | None, CommandSpec]] = []
    try:
        eps = importlib_metadata.entry_points(group=ADAPTER_ENTRY_POINT_GROUP)
    except Exception:  # pragma: no cover - defensive
        return results
    for ep in eps:
        try:
            obj = ep.load()
            loader = getattr(obj, "load_specs", None)
            if loader is None:
                continue
            raw_specs = loader()
            for raw in raw_specs:
                if isinstance(raw, CommandSpec):
                    results.append((None, raw))
                elif isinstance(raw, dict):
                    results.append((None, CommandSpec.model_validate(raw)))
        except Exception:  # pragma: no cover - a broken plugin must not break the registry
            continue
    return results


class SpecStore:
    """Loads, caches and resolves command specifications.

    Built-in specifications are loaded lazily and cached for the lifetime of
    the store so validating a command only parses the specification it needs.
    """

    def __init__(
        self,
        builtin_dirs: Iterable[Path] | None = None,
        cache_root: Path | None = None,
        *,
        load_plugins: bool = True,
    ) -> None:
        self.builtin_dirs = list(builtin_dirs) if builtin_dirs is not None else default_builtin_spec_dirs()
        self.cache_root = Path(cache_root) if cache_root is not None else default_cache_dir()
        self._load_plugins = load_plugins
        self._builtin_paths: dict[str, Path] | None = None
        self._builtin_loaded: dict[str, tuple[Path, CommandSpec]] = {}
        self._builtin_by_path: dict[Path, CommandSpec] = {}
        self._plugin_index: dict[str, tuple[Path | None, CommandSpec]] | None = None
        self._cached_index: dict[str, tuple[Path | None, CommandSpec]] | None = None
        self._versions: dict[str, str] | None = None

    # -- builtin lazy index --------------------------------------------------
    def _index_builtin_paths(self) -> dict[str, Path]:
        if self._builtin_paths is None:
            mapping: dict[str, Path] = {}
            for d in self.builtin_dirs:
                index_file = d / "index.json"
                if index_file.is_file():
                    try:
                        raw = json.loads(index_file.read_text(encoding="utf-8"))
                        if isinstance(raw, dict):
                            for k, rel in raw.items():
                                if isinstance(k, str) and isinstance(rel, str):
                                    p = d / rel
                                    if p.is_file():
                                        mapping.setdefault(_norm(k), p)
                    except Exception:
                        pass
                else:
                    for p in sorted(d.glob("*/spec.json")):
                        mapping.setdefault(_norm(p.parent.name), p)
            self._builtin_paths = mapping
        return self._builtin_paths

    def _load_builtin(self, path: Path) -> CommandSpec | None:
        if path in self._builtin_by_path:
            return self._builtin_by_path[path]
        try:
            spec = _load_spec_file(path)
        except Exception:
            return None
        self._builtin_by_path[path] = spec
        for key in _spec_keys(spec):
            self._builtin_loaded.setdefault(key, (path, spec))
        return spec

    def _builtin_get(self, key: str) -> tuple[Path, CommandSpec] | None:
        hit = self._builtin_loaded.get(key)
        if hit is not None:
            return hit
        path = self._index_builtin_paths().get(key)
        if path is None:
            return None
        self._load_builtin(path)
        return self._builtin_loaded.get(key)

    def _builtin_all(self) -> list[tuple[Path, CommandSpec]]:
        seen: dict[Path, CommandSpec] = {}
        for path in self._index_builtin_paths().values():
            spec = self._load_builtin(path)
            if spec is not None:
                seen[path] = spec
        return list(seen.items())

    # -- plugins and cached specs -------------------------------------------
    def _plugins(self) -> dict[str, tuple[Path | None, CommandSpec]]:
        if self._plugin_index is None:
            index: dict[str, tuple[Path | None, CommandSpec]] = {}
            if self._load_plugins:
                for path, spec in _fetch_plugin_specs():
                    for key in _spec_keys(spec):
                        index.setdefault(key, (path, spec))
            self._plugin_index = index
        return self._plugin_index

    def _cached(self) -> dict[str, tuple[Path | None, CommandSpec]]:
        if self._cached_index is None:
            index: dict[str, tuple[Path | None, CommandSpec]] = {}
            d = probe_specs_dir(self.cache_root)
            if d.is_dir():
                for path in sorted(d.glob("*.json")):
                    try:
                        spec = _load_spec_file(path)
                    except Exception:
                        continue
                    for key in _spec_keys(spec):
                        index.setdefault(key, (path, spec))
            self._cached_index = index
        return self._cached_index

    def invalidate(self) -> None:
        self._builtin_paths = None
        self._builtin_loaded = {}
        self._builtin_by_path = {}
        self._plugin_index = None
        self._cached_index = None
        self._versions = None

    # -- versions -----------------------------------------------------------
    def versions(self) -> dict[str, str]:
        if self._versions is None:
            data: dict[str, str] = {}
            vf = versions_file(self.cache_root)
            if vf.is_file():
                try:
                    raw = json.loads(vf.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        for k, v in raw.items():
                            if isinstance(k, str) and isinstance(v, str):
                                data[_norm(k)] = v
                except Exception:
                    data = {}
            self._versions = data
        return self._versions

    def get_cached_version(self, exe_name: str) -> str | None:
        return self.versions().get(_norm(normalize_executable(exe_name)))

    # -- resolution ---------------------------------------------------------
    def resolve(self, exe_name: str) -> ResolvedSpec | None:
        key = _norm(normalize_executable(exe_name))
        if not key:
            return None
        builtin = self._builtin_get(key)
        if builtin is not None:
            return ResolvedSpec(builtin[1], builtin[0], "builtin")
        plugin = self._plugins().get(key)
        if plugin is not None:
            return ResolvedSpec(plugin[1], plugin[0], "plugin")
        cached = self._cached().get(key)
        if cached is not None:
            return ResolvedSpec(cached[1], cached[0], "cached-local")
        return None

    def resolve_cached(self, exe_name: str) -> ResolvedSpec | None:
        """Resolve only from cached, locally verified specifications."""
        key = _norm(normalize_executable(exe_name))
        cached = self._cached().get(key) if key else None
        if cached is not None:
            return ResolvedSpec(cached[1], cached[0], "cached-local")
        return None

    def list_supported(self) -> list[SupportedCommand]:
        out: list[SupportedCommand] = []
        seen_names: set[str] = set()

        def add(kind: str, path: Path | None, spec: CommandSpec) -> None:
            if spec.name in seen_names:
                return
            seen_names.add(spec.name)
            total_options = len(spec.global_options) + sum(_count_node(sub) for sub in spec.subcommands.values())
            nested: dict[str, list[str]] = {}
            for name, sub in spec.subcommands.items():
                if sub.subcommands:
                    nested[name] = sorted(sub.subcommands.keys())
            out.append(
                SupportedCommand(
                    name=spec.name,
                    executable=spec.executable,
                    aliases=list(spec.aliases),
                    description=spec.description,
                    version_tested=spec.version_tested,
                    version_range=spec.version_range,
                    subcommands=sorted(spec.subcommands.keys()),
                    nested_subcommands=nested,
                    option_count=total_options,
                    source=spec.source,
                    confidence=spec.confidence,
                    adapter_version=spec.adapter_version,
                    spec_path=_display_path(path),
                    kind="cached-local" if kind == "cached-local" else "builtin",
                )
            )

        for path, spec in self._builtin_all():
            add("builtin", path, spec)
        for path, spec in self._plugins().values():
            add("plugin", path, spec)
        for path, spec in self._cached().values():
            add("cached-local", path, spec)
        out.sort(key=lambda s: s.name)
        return out


def _count_node(node) -> int:
    total = len(node.options)
    for child in node.subcommands.values():
        total += _count_node(child)
    return total


def _display_path(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except Exception:
        return path.as_posix()


@lru_cache(maxsize=8)
def _cached_default_store(specs_env: str | None, cache_env: str | None) -> SpecStore:
    return SpecStore()


def get_default_store() -> SpecStore:
    return _cached_default_store(os.environ.get(SPECS_ENV), os.environ.get(CACHE_ENV))


def reset_default_store() -> None:
    _cached_default_store.cache_clear()


def cache_info(cache_root: Path | None = None) -> dict[str, object]:
    root = cache_root or default_cache_dir()
    info: dict[str, object] = {
        "cache_dir": str(root),
        "exists": root.is_dir(),
        "probed_specs": 0,
        "cached_versions": 0,
        "size_bytes": 0,
    }
    if root.is_dir():
        probed = probe_specs_dir(root)
        if probed.is_dir():
            info["probed_specs"] = len(list(probed.glob("*.json")))
        vf = versions_file(root)
        if vf.is_file():
            try:
                raw = json.loads(vf.read_text(encoding="utf-8"))
                info["cached_versions"] = len(raw) if isinstance(raw, dict) else 0
            except Exception:
                pass
        total = 0
        for p in root.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
        info["size_bytes"] = total
    return info


def clear_cache(cache_root: Path | None = None) -> int:
    """Remove CmdProof cache files. Returns the number of removed files."""
    root = cache_root or default_cache_dir()
    removed = 0
    if root.is_dir():
        for p in sorted(root.rglob("*"), reverse=True):
            if p.is_file():
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
            elif p.is_dir():
                try:
                    p.rmdir()
                except OSError:
                    pass
    reset_default_store()
    return removed


def write_cached_spec(spec: CommandSpec, cache_root: Path | None = None) -> Path:
    d = probe_specs_dir(cache_root)
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{_norm(spec.name)}.json"
    path.write_text(spec.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")
    reset_default_store()
    return path


def write_cached_version(name: str, version: str, cache_root: Path | None = None) -> Path:
    root = cache_root or default_cache_dir()
    root.mkdir(parents=True, exist_ok=True)
    vf = versions_file(root)
    data: dict[str, str] = {}
    if vf.is_file():
        try:
            raw = json.loads(vf.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = {str(k): str(v) for k, v in raw.items()}
        except Exception:
            data = {}
    data[_norm(name)] = version
    vf.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    reset_default_store()
    return vf
