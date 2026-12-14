"""Shared Fearless pool helpers (B2, B6): usual picks, usable games and locked champions."""
from __future__ import annotations

import pandas as pd

from ..constants import MIN_SERIES, TOP_K
from .draft import Row, _games_per_champion, _top_rows


def usual_picks(team_drafts: pd.DataFrame, window_game_ids: set[str]) -> list[Row]:
    """The team's TOP_K most picked champions in the window (count, then name).

    team_drafts holds the team's own draft rows. Rows are {champion, count, n_games, rate} with
    n_games = window games. A window with fewer than MIN_SERIES games has no usual picks.
    """
    n_games = len(window_game_ids)
    if n_games < MIN_SERIES:
        return []
    picks = team_drafts[(team_drafts["kind"] == "pick") & team_drafts["game_id"].isin(window_game_ids)]
    return _top_rows(_games_per_champion(picks), n_games)[:TOP_K]


def usable_games(games: pd.DataFrame) -> pd.DataFrame:
    """Games whose earlier game numbers 1 to n-1 are all present in their series (columns
    game_id, series_id, game_number).

    Game 1 is always usable. A game without series_id or game_number cannot be placed, so it is
    not usable. In a series the numbers must run 1, 2, 3, ...: a number is usable when it equals
    its rank among the series' numbers.
    """
    placed = games.dropna(subset=["series_id", "game_number"])[["game_id", "series_id", "game_number"]]
    rank = placed.groupby("series_id")["game_number"].rank(method="dense")
    return placed[placed["game_number"] == rank].reset_index(drop=True)


def locked_before(drafts: pd.DataFrame, games: pd.DataFrame) -> dict[str, set[str]]:
    """Per game_id, the champions picked by either team in earlier games of the same series.

    Only picks lock (bans do not); null champions are ignored. Games without series_id or
    game_number are left out.
    """
    picks = drafts[drafts["kind"] == "pick"].dropna(subset=["champion"])
    picked = {str(game_id): set(rows) for game_id, rows in picks.groupby("game_id")["champion"]}
    placed = games.dropna(subset=["series_id", "game_number"]).sort_values(["series_id", "game_number"])
    locked_by_game: dict[str, set[str]] = {}
    for _, series in placed.groupby("series_id"):
        locked: set[str] = set()
        for game_id in series["game_id"]:
            locked_by_game[str(game_id)] = set(locked)
            locked |= picked.get(str(game_id), set())
    return locked_by_game
