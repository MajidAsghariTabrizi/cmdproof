from __future__ import annotations

import os
from pathlib import Path

import pytest

from cmdproof.registry import SpecStore, reset_default_store

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _isolated_cache(tmp_path_factory):
    """Keep every test away from the real user cache directory."""
    cache = tmp_path_factory.mktemp("cmdproof-cache")
    old = os.environ.get("CMDPROOF_CACHE_DIR")
    os.environ["CMDPROOF_CACHE_DIR"] = str(cache)
    reset_default_store()
    try:
        yield cache
    finally:
        if old is None:
            os.environ.pop("CMDPROOF_CACHE_DIR", None)
        else:
            os.environ["CMDPROOF_CACHE_DIR"] = old
        reset_default_store()


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SpecStore:
    cache = tmp_path / "cache"
    monkeypatch.setenv("CMDPROOF_CACHE_DIR", str(cache))
    reset_default_store()
    return SpecStore(cache_root=cache, load_plugins=False)
