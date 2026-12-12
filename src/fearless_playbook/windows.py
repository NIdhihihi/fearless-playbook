"""Time windows over a team's games (all, last 20, last 10)."""
from __future__ import annotations

import pandas as pd

WINDOWS: dict[str, int | None] = {"all": None, "last_20": 20, "last_10": 10}


def last_n_games(games: pd.DataFrame, team_id: str, n: int | None) -> pd.DataFrame:
    """Games the team played (either side), oldest first; only the n most recent by game_order.

    n=None keeps every game. A team with fewer than n games gets all of them.
    """
    mine = games[(games["team1_id"] == team_id) | (games["team2_id"] == team_id)]
    mine = mine.sort_values("game_order")
    return mine if n is None else mine.tail(n)
