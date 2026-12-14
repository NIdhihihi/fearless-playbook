"""Paths come from environment variables so data never lives inside the repo."""
from __future__ import annotations
import os
from pathlib import Path

DEFAULT_DATA = Path(__file__).resolve().parents[3].parent / "stl-hackathon-2026-grid-starter"


def data_dir() -> Path:
    """Local clone of the GRID starter repo. Set STL_DATA_DIR to point at it."""
    return Path(os.environ.get("STL_DATA_DIR", DEFAULT_DATA)).expanduser()


def cache_path() -> Path:
    """Local DuckDB cache (git-ignored). Set FP_CACHE to relocate it."""
    default = Path(__file__).resolve().parents[2] / "cache" / "fp.duckdb"
    return Path(os.environ.get("FP_CACHE", default)).expanduser()


def snapshot_dir() -> Path:
    """Folder of committed aggregate JSON files read by the app. Set FP_SNAPSHOT to relocate it."""
    default = Path(__file__).resolve().parents[2] / "snapshot"
    return Path(os.environ.get("FP_SNAPSHOT", default)).expanduser()
