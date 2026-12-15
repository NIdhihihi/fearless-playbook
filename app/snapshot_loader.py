"""Reads the committed snapshot JSON (manifest, league, one file per team). No Streamlit import here."""
from __future__ import annotations

import json
from pathlib import Path

from fearless_playbook.config import snapshot_dir
from fearless_playbook.constants import MIN_N
from fearless_playbook.windows import WINDOWS

from display import games_text

BLOCKS = ("draft", "fearless", "macro", "bridge")


class SnapshotError(Exception):
    """The snapshot folder or one of its files is missing or unusable."""


def _root(root: Path | str | None) -> Path:
    return Path(root) if root is not None else snapshot_dir()


def _read(path: Path) -> dict:
    if not path.is_file():
        raise SnapshotError(f"Snapshot file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SnapshotError(f"Snapshot file is not valid JSON: {path} ({error})") from error


def load_manifest(root: Path | str | None = None) -> dict:
    return _read(_root(root) / "manifest.json")


def load_league(root: Path | str | None = None) -> dict:
    return _read(_root(root) / "league.json")


def load_team(root: Path | str | None, team_id: str) -> dict:
    """One team's file. The id must be a plain file name (no folders)."""
    if not team_id or Path(team_id).name != team_id:
        raise SnapshotError(f"Unknown team id: {team_id!r}")
    path = _root(root) / "teams" / f"{team_id}.json"
    if not path.is_file():
        raise SnapshotError(f"Unknown team id: {team_id!r} (no file {path.name})")
    return _read(path)


def team_options(manifest: dict) -> list[dict]:
    """[{team_id, label, n_games, thin}] sorted by name; a null name falls back to the team id."""
    options = []
    for team in manifest.get("teams", []):
        name = team.get("team_name") or team["team_id"]
        n_games = int(team.get("n_games") or 0)
        thin = n_games < MIN_N
        label = f"{name} ({games_text(n_games)})" + (f" (under {MIN_N} games)" if thin else "")
        options.append({"team_id": team["team_id"], "name": name, "label": label,
                        "n_games": n_games, "thin": thin})
    options.sort(key=lambda option: (option["name"].casefold(), option["team_id"]))
    return [{key: value for key, value in option.items() if key != "name"} for option in options]


def default_team_id(manifest: dict) -> str | None:
    """The team with the most games (ties: the first by id); None when the manifest has no teams."""
    teams = manifest.get("teams", [])
    if not teams:
        return None
    return max(sorted(teams, key=lambda team: team["team_id"]), key=lambda team: team.get("n_games") or 0)["team_id"]


def window_block(team: dict, window: str) -> dict:
    """The team's draft, fearless, macro and bridge blocks for one window ('all', 'last_20', 'last_10')."""
    if window not in WINDOWS:
        raise SnapshotError(f"Unknown window: {window!r}")
    block = team.get("windows", {}).get(window)
    if block is None:
        raise SnapshotError(f"Team {team.get('team_id')!r} has no {window!r} window")
    return {key: block.get(key) for key in BLOCKS}


def window_counts(team: dict, window: str) -> dict:
    """{'n_games', 'n_series'} for one window. A snapshot built before `counts` gives the draft game
    count and n_series None, so the page can still show games and ask for a rebuild."""
    window_block(team, window)  # same checks: unknown window or missing window raises SnapshotError
    block = team["windows"][window]
    counts = block.get("counts")
    if counts is None:
        return {"n_games": int((block.get("draft") or {}).get("n_games") or 0), "n_series": None}
    n_series = counts.get("n_series")
    return {"n_games": int(counts.get("n_games") or 0), "n_series": None if n_series is None else int(n_series)}
