"""Command specification registry."""

from cmdproof.registry.store import (
    ADAPTER_ENTRY_POINT_GROUP,
    ResolvedSpec,
    SpecStore,
    cache_info,
    clear_cache,
    default_builtin_spec_dirs,
    default_cache_dir,
    get_default_store,
    normalize_executable,
    probe_specs_dir,
    reset_default_store,
    write_cached_spec,
    write_cached_version,
)
from cmdproof.registry.versions import compare_versions, extract_version, version_in_range

__all__ = [
    "ADAPTER_ENTRY_POINT_GROUP",
    "ResolvedSpec",
    "SpecStore",
    "cache_info",
    "clear_cache",
    "compare_versions",
    "default_builtin_spec_dirs",
    "default_cache_dir",
    "extract_version",
    "get_default_store",
    "normalize_executable",
    "probe_specs_dir",
    "reset_default_store",
    "version_in_range",
    "write_cached_spec",
    "write_cached_version",
]
