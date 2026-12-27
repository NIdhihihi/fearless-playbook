"""B7 snapshot builder: runs the draft, Fearless, macro and bridge metrics for every team and window
and writes them as a small folder of JSON files that the app reads instead of the cache.

    snapshot/manifest.json         build date, windows, counts, software version, team list
    snapshot/league.json           league macro baseline and league bridge per window
    snapshot/teams/<team_id>.json  one block per window: counts, draft, fearless, macro, bridge

This module adds no metric logic. Only aggregates are written: no game or series ids, no
timestamps, no events or per-game rows, and no player ids (the draft `players` table has names only).
"""
from __future__ import annotations

import argparse
import json
import math
import re
from datetime import date
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

from .config import cache_path, snapshot_dir
from .metrics import draft as draft_tables
from .metrics import macro as macro_tables
from .metrics.bridge import league_bridge, team_bridge
from .metrics.draft import team_draft_metrics
from .metrics.fearless import team_fearless_metrics
from .metrics.macro import league_macro, team_macro
from .windows import WINDOWS, last_n_games

SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")  # a team id becomes a file name
FORBIDDEN_KEYS = frozenset({"game_id", "series_id", "seq", "player_id", "started_at", "game_order",
                            "clock_s", "timestamp", "events"})
DATE_LIKE = re.compile(r"\d{4}-\d{2}-\d{2}")  # any date or date-time; only manifest built_on may have one
MAX_SCALAR_LIST = 10  # a longer list of plain values looks like per-game rows (usual picks are at most 10)
MAX_BYTES = 15 * 1024 * 1024


def software_version() -> str:
    try:
        return metadata.version("fearless-playbook")
    except metadata.PackageNotFoundError:
        return "unknown"


def clean(obj):
    """JSON-safe copy: numpy numbers become native, NaN and infinity become None, keys become str."""
    if isinstance(obj, dict):
        return {str(key): clean(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(value) for value in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def team_ids(games: pd.DataFrame) -> list[str]:
    """Sorted ids of every team in either slot of a game."""
    ids = set(games["team1_id"].dropna()) | set(games["team2_id"].dropna())
    return sorted(str(team_id) for team_id in ids)


def _team_name(games: pd.DataFrame, team_id: str) -> str | None:
    """The team's name in its most recent game (games are ordered by game_order)."""
    mine = games[(games["team1_id"] == team_id) | (games["team2_id"] == team_id)]
    if mine.empty:
        return None
    last = mine.sort_values("game_order", kind="stable").iloc[-1]
    name = last["team1_name"] if last["team1_id"] == team_id else last["team2_name"]
    return None if pd.isna(name) else str(name)


def _n_games(games: pd.DataFrame, team_id: str) -> int:
    return int(((games["team1_id"] == team_id) | (games["team2_id"] == team_id)).sum())


def _window_counts(games: pd.DataFrame, team_id: str, window: str) -> dict:
    """Games in the window and the series that have at least one of them. Only the two counts are kept."""
    mine = last_n_games(games, team_id, WINDOWS[window])
    return {"n_games": len(mine), "n_series": int(mine["series_id"].nunique())}


def _patch_sort_key(patch: str) -> tuple:
    """Sort key so newer patches come first (e.g. 15.2 before 15.1 before 14.24)."""
    parts = []
    for part in str(patch).split("."):
        parts.append((0, -int(part), "") if part.isdigit() else (1, 0, part.casefold()))
    return tuple(parts)


def _filter_entries(games: pd.DataFrame, col: str) -> list[dict]:
    """[{name, n_games}] for non-empty values of `col` in `games`."""
    if col not in games.columns:
        return []
    series = games[col].dropna().astype(str).str.strip()
    series = series[series != ""]
    if series.empty:
        return []
    counts = series.value_counts().to_dict()
    names = sorted(counts, key=_patch_sort_key if col == "patch" else str.casefold)
    return [{"name": name, "n_games": int(counts[name])} for name in names]


def _game_slices(games: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """('all', games) plus one slice per league and one per patch."""
    slices: list[tuple[str, pd.DataFrame]] = [("all", games)]
    for entry in _filter_entries(games, "league"):
        name = entry["name"]
        slices.append((f"league:{name}", games[games["league"].astype(str).str.strip() == name]))
    for entry in _filter_entries(games, "patch"):
        name = entry["name"]
        slices.append((f"patch:{name}", games[games["patch"].astype(str).str.strip() == name]))
    return slices


def _windows_block(games: pd.DataFrame, drafts: pd.DataFrame, roles: pd.DataFrame, events: pd.DataFrame,
                   team_nw: pd.DataFrame, team_id: str, leagues: dict[str, dict],
                   window_names: tuple[str, ...] | None = None,
                   include_champions: bool = True) -> dict:
    windows = {}
    for window in (window_names or tuple(WINDOWS)):
        windows[window] = {
            "counts": _window_counts(games, team_id, window),
            "draft": team_draft_metrics(games, drafts, roles, team_id, window),
            "fearless": team_fearless_metrics(games, drafts, team_id, window),
            "macro": team_macro(games, events, team_id, window, team_nw),
            "bridge": team_bridge(games, drafts, events, team_id, window, team_nw, leagues[window],
                                  include_champions=include_champions),
        }
    return windows


def team_file(games: pd.DataFrame, drafts: pd.DataFrame, roles: pd.DataFrame, events: pd.DataFrame,
              team_nw: pd.DataFrame, team_id: str, leagues: dict[str, dict],
              slice_frames: list[tuple[str, pd.DataFrame, dict[str, dict]]] | None = None) -> dict:
    """One team's file: the window counts and the four metric blocks per window, plus filter slices.

    `leagues` is the league bridge per window for all games. League and patch slices store only
    the 'all' window without exploratory champion cards to keep the snapshot under MAX_BYTES.
    """
    windows = _windows_block(games, drafts, roles, events, team_nw, team_id, leagues)
    slices = {}
    for slice_key, sub_games, sub_leagues in (slice_frames or []):
        if _n_games(sub_games, team_id) > 0:
            slices[slice_key] = _windows_block(sub_games, drafts, roles, events, team_nw, team_id,
                                               sub_leagues, window_names=("all",), include_champions=False)
    out = {"team_id": team_id, "team_name": _team_name(games, team_id), "windows": windows}
    if slices:
        out["slices"] = slices
    return out


def league_file(macro: dict, leagues: dict[str, dict],
                slice_baselines: dict[str, dict] | None = None) -> dict:
    out = {"macro": macro, "bridge": leagues}
    if slice_baselines:
        out["slices"] = slice_baselines
    return out


def manifest(games: pd.DataFrame, ids: list[str], built_on: str,
             slice_frames: list[tuple[str, pd.DataFrame]] | None = None) -> dict:
    teams = [{"team_id": team_id, "team_name": _team_name(games, team_id),
              "n_games": _n_games(games, team_id)} for team_id in ids]
    slice_teams = {}
    for slice_key, sub_games in (slice_frames or []):
        entries = [{"team_id": tid, "team_name": _team_name(sub_games, tid),
                    "n_games": _n_games(sub_games, tid)}
                   for tid in team_ids(sub_games)]
        slice_teams[slice_key] = [e for e in entries if e["n_games"] > 0]
    out = {"built_on": built_on, "software_version": software_version(), "windows": list(WINDOWS),
           "counts": {"teams": len(ids), "games": len(games)}, "teams": teams,
           "leagues": _filter_entries(games, "league"), "patches": _filter_entries(games, "patch")}
    if slice_teams:
        out["slice_teams"] = slice_teams
    return out


def build_snapshot(games: pd.DataFrame, drafts: pd.DataFrame, roles: pd.DataFrame,
                   events: pd.DataFrame, team_nw: pd.DataFrame, built_on: str) -> dict[str, dict]:
    """The whole snapshot as {relative path: JSON-safe dict}. `built_on` is a date, 'YYYY-MM-DD'.

    The league baselines are computed once (macro) or once per window (bridge) and shared.
    """
    ids = team_ids(games)
    for team_id in ids:
        if not SAFE_ID.fullmatch(team_id):
            raise ValueError(f"team id {team_id!r} is not usable as a file name")
    leagues = {window: league_bridge(games, drafts, events, window, team_nw) for window in WINDOWS}
    extra_slices = [(key, sub) for key, sub in _game_slices(games) if key != "all"]
    slice_baselines: dict[str, dict] = {}
    slice_frames: list[tuple[str, pd.DataFrame, dict[str, dict]]] = []
    for slice_key, sub_games in extra_slices:
        sub_leagues = {"all": league_bridge(sub_games, drafts, events, "all", team_nw)}
        slice_baselines[slice_key] = {"macro": league_macro(sub_games, events, team_nw), "bridge": sub_leagues}
        slice_frames.append((slice_key, sub_games, sub_leagues))
    files = {"manifest.json": manifest(games, ids, built_on, extra_slices),
             "league.json": league_file(league_macro(games, events, team_nw), leagues, slice_baselines)}
    for team_id in ids:
        files[f"teams/{team_id}.json"] = team_file(games, drafts, roles, events, team_nw,
                                                   team_id, leagues, slice_frames)
    return {path: clean(content) for path, content in files.items()}


def write_snapshot(files: dict[str, dict], out_dir: Path) -> list[Path]:
    """Write every file as strict, sorted-key JSON, after removing the old team files.

    Fails (and leaves nothing half-written for that file) if a value is not valid JSON, e.g. NaN.
    """
    out_dir = Path(out_dir)
    texts = {path: json.dumps(content, allow_nan=False, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":")) + "\n" for path, content in files.items()}
    (out_dir / "teams").mkdir(parents=True, exist_ok=True)
    for old in (out_dir / "teams").glob("*.json"):
        old.unlink()
    written = []
    for path in sorted(texts):
        target = out_dir / path
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(texts[path])
        written.append(target)
    return written


def _no_nan(constant: str):
    raise ValueError(f"not strict JSON: {constant}")


def _problems(node, where: str, top_level_built_on: bool) -> list[str]:
    """Privacy problems of one parsed JSON value: forbidden keys, date-like strings, long scalar lists."""
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FORBIDDEN_KEYS:
                found.append(f"{where}: forbidden key {key!r}")
            found += _problems(value, f"{where}/{key}", top_level_built_on and key == "built_on")
    elif isinstance(node, list):
        scalars = [item for item in node if not isinstance(item, (dict, list))]
        if len(scalars) > MAX_SCALAR_LIST:
            found.append(f"{where}: list of {len(scalars)} plain values (per-game rows?)")
        for item in node:
            found += _problems(item, where, False)
    elif isinstance(node, str) and DATE_LIKE.search(node):
        if not (top_level_built_on and DATE_LIKE.fullmatch(node)):
            found.append(f"{where}: date-like value")
    return found


def check_snapshot(out_dir: Path) -> tuple[int, int]:
    """Check every file of the snapshot folder; return (number of files, total bytes).

    Raises ValueError listing the problems: a file that is not strict JSON or not a .json file,
    a forbidden key (game, series or player ids, seq, timestamps, events), a date-like value other
    than the manifest's `built_on`, a long list of plain values, or a total size over MAX_BYTES.
    """
    out_dir = Path(out_dir)
    files = sorted(path for path in out_dir.rglob("*") if path.is_file())
    problems, total = [], 0
    for path in files:
        name = path.relative_to(out_dir).as_posix()
        total += path.stat().st_size
        if path.suffix != ".json":
            problems.append(f"{name}: not a .json file")
            continue
        try:
            content = json.loads(path.read_text(encoding="utf-8"), parse_constant=_no_nan)
        except ValueError as error:
            problems.append(f"{name}: {error}")
            continue
        problems += _problems(content, name, name == "manifest.json")
    if total > MAX_BYTES:
        problems.append(f"total size {total} bytes is over {MAX_BYTES}")
    if problems:
        raise ValueError("snapshot check failed:\n  " + "\n  ".join(problems[:20]))
    return len(files), total


def main() -> None:
    import duckdb

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    path = args.cache or cache_path()
    out_dir = args.out or snapshot_dir()
    if not path.exists():
        raise SystemExit(f"No cache at {path}. Run: python -m fearless_playbook.extract")
    con = duckdb.connect(str(path), read_only=True)
    if not con.execute("select 1 from information_schema.tables where table_name = 'team_nw'").fetchall():
        raise SystemExit("The cache has no team_nw table. Rebuild: python -m fearless_playbook.extract")
    games, drafts, roles = draft_tables.load_tables(con)
    _, events, team_nw = macro_tables.load_tables(con)
    files = build_snapshot(games, drafts, roles, events, team_nw, date.today().isoformat())
    written = write_snapshot(files, out_dir)
    try:
        n_files, size = check_snapshot(out_dir)
    except ValueError as error:
        for target in written:
            target.unlink()
        raise SystemExit(f"{error}\nThe files just written were removed.")
    print(f"snapshot: {len(files['manifest.json']['teams'])} teams, {n_files} files, "
          f"{size / 1024 / 1024:.2f} MB in {out_dir}")


if __name__ == "__main__":
    main()
