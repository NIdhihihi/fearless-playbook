"""D1 Fearless series board: locked picks, remaining usual picks, and suggested bans.

Pure functions over snapshot aggregates (no DuckDB, no Streamlit). Under hard Fearless Draft,
any champion picked by either team in an earlier game is locked for the rest of the series.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .draft import Row

MAX_PICKS_PER_GAME = 10  # 5 champions per team
PRIOR_GAMES = (1, 2, 3, 4)  # a best-of-5 has up to 4 completed games before Game 5


def _clean_name(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _sort_key(row: Mapping[str, Any]) -> tuple[float, int, str]:
    """Highest pick rate first, then higher count, then champion name."""
    rate = row.get("rate")
    rate_val = float(rate) if rate is not None else -1.0
    count_val = int(row.get("count") or 0)
    return (-rate_val, -count_val, _clean_name(row.get("champion")))


def champion_options(draft_block: Mapping[str, Any] | None,
                     fearless_block: Mapping[str, Any] | None) -> list[str]:
    """Sorted unique champion names available in a team's snapshot blocks."""
    names: set[str] = set()
    if fearless_block:
        for row in fearless_block.get("usual_picks") or ():
            name = _clean_name(row.get("champion"))
            if name:
                names.add(name)
    if draft_block:
        for key in ("picks_all", "picks_blue", "picks_red", "bans_phase1", "bans_phase2", "first_picks"):
            for row in draft_block.get(key) or ():
                name = _clean_name(row.get("champion"))
                if name:
                    names.add(name)
        for player in draft_block.get("players") or ():
            for row in player.get("champions") or ():
                name = _clean_name(row.get("champion"))
                if name:
                    names.add(name)
    return sorted(names)


def series_board(usual_picks: Sequence[Row], picks_by_game: Iterable[Iterable[str]]) -> dict[str, Any]:
    """Compute the Fearless series board from an opponent's usual picks and earlier game picks.

    Args:
        usual_picks: Opponent's usual-pick rows ({champion, count, n_games, rate}).
        picks_by_game: Iterable of per-game champion lists picked by either team in prior games.

    Returns:
        Dict with sorted `locked` champion names, `locked_usual`, `remaining_usual`,
        ranked `suggested_bans` (remaining usual picks sorted by rate, count, name),
        and summary counts.
    """
    locked_set: set[str] = set()
    for game_picks in picks_by_game:
        for raw in game_picks:
            name = _clean_name(raw)
            if name:
                locked_set.add(name)

    locked_usual: list[dict[str, Any]] = []
    remaining_usual: list[dict[str, Any]] = []
    for row in usual_picks:
        name = _clean_name(row.get("champion"))
        if not name:
            continue
        item = {
            "champion": name,
            "count": int(row.get("count") or 0),
            "n_games": int(row.get("n_games") or 0),
            "rate": float(row["rate"]) if row.get("rate") is not None else None,
        }
        if name in locked_set:
            locked_usual.append(item)
        else:
            remaining_usual.append(item)

    suggested_bans = sorted(remaining_usual, key=_sort_key)
    usual_count = len(locked_usual) + len(remaining_usual)
    n_games = max((int(row["n_games"]) for row in locked_usual + remaining_usual), default=0)

    return {
        "locked": sorted(locked_set),
        "locked_count": len(locked_set),
        "usual_count": usual_count,
        "locked_usual": locked_usual,
        "locked_usual_count": len(locked_usual),
        "remaining_usual": remaining_usual,
        "remaining_count": len(remaining_usual),
        "suggested_bans": suggested_bans,
        "n_games": n_games,
    }
