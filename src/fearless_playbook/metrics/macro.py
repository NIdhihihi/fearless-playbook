"""B3 macro metrics: how a team plays the map (objectives, early lead, game length, wins).

Pure functions on DataFrames. Every metric is a dict that carries its sample size `n`. A median is
None below MIN_N. Rates divide by every game of the window, so a game where nobody took an
objective (or two teams took it in the same second) counts as "not first" for both teams.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ..config import cache_path
from ..constants import MIN_N
from ..windows import WINDOWS, last_n_games
from .draft import find_team_id

LEAD_SECONDS = 900  # 15:00 of game time, inclusive
# metric name -> event kind in the cache ('elder' drakes are a separate kind and not counted)
FIRST_KINDS = {"drake": "dragon", "herald": "herald", "tower": "tower", "kill": "kill"}


def team_games(games: pd.DataFrame) -> pd.DataFrame:
    """One row per (game, team): game_id, team_id, opponent_id, won (1.0, 0.0 or NaN), length_s."""
    parts = []
    for me, other in (("1", "2"), ("2", "1")):
        part = games[["game_id", "length_s"]].copy()
        part["team_id"] = games[f"team{me}_id"]
        part["opponent_id"] = games[f"team{other}_id"]
        winner = games["winner_team_id"]
        part["won"] = (winner == part["team_id"]).astype(float).mask(winner.isna())
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def first_taker(events: pd.DataFrame, kind: str) -> pd.DataFrame:
    """One row (game_id, team_id, clock_s) per game where one team took `kind` first.

    Events without a team are ignored. If both teams have their earliest event in the same
    second, nobody is first and the game has no row.
    """
    mine = events[(events["kind"] == kind) & events["team_id"].notna()]
    earliest = mine[mine["clock_s"] == mine.groupby("game_id")["clock_s"].transform("min")]
    earliest = earliest.drop_duplicates(["game_id", "team_id"])
    unique = earliest.groupby("game_id")["team_id"].transform("size") == 1
    return earliest.loc[unique, ["game_id", "team_id", "clock_s"]].reset_index(drop=True)


def _counts(events: pd.DataFrame, kind: str, max_s: int | None = None) -> dict:
    """{(game_id, team_id): number of `kind` events}, optionally only up to `max_s` seconds."""
    picked = events[events["kind"] == kind]
    if max_s is not None:
        picked = picked[picked["clock_s"] <= max_s]
    return picked.groupby(["game_id", "team_id"]).size().to_dict()


def _per_row(counts: dict, tg: pd.DataFrame, team_col: str) -> pd.Series:
    """Look up each team-game row's count for the team in `team_col` (0 when absent)."""
    return pd.Series([counts.get(key, 0) for key in zip(tg["game_id"], tg[team_col])], index=tg.index)


def lead_at(events: pd.DataFrame, tg: pd.DataFrame, kind: str, seconds: int = LEAD_SECONDS) -> pd.Series:
    """Per team-game row: the team's `kind` events minus the opponent's, up to `seconds` inclusive."""
    counts = _counts(events, kind, seconds)
    return _per_row(counts, tg, "team_id") - _per_row(counts, tg, "opponent_id")


def _median(values: pd.Series) -> float | None:
    """Median of the non-null values, None below MIN_N."""
    values = values.dropna()
    return float(values.median()) if len(values) >= MIN_N else None


def _rate(count: float, n: int) -> dict:
    return {"value": int(count) / n if n else None, "count": int(count), "n": n}


def _first_metric(tg: pd.DataFrame, taker: pd.DataFrame) -> dict:
    """Rate the team was first (count / team-games) and the median clock_s of those firsts."""
    merged = tg[["game_id", "team_id"]].merge(taker.rename(columns={"team_id": "first_team"}),
                                              on="game_id", how="left")
    took = merged["first_team"] == merged["team_id"]
    return {**_rate(took.sum(), len(tg)), "median_s": _median(merged.loc[took, "clock_s"]),
            "n_median": int(took.sum())}


def _lead_metric(lead: pd.Series) -> dict:
    return {"mean": float(lead.mean()) if len(lead) else None, "median": _median(lead), "n": len(lead)}


def macro_metrics(tg: pd.DataFrame, events: pd.DataFrame) -> dict:
    """All B3 metrics for the given team-game rows (from `team_games`) and their events."""
    out = {f"first_{name}": _first_metric(tg, first_taker(events, kind))
           for name, kind in FIRST_KINDS.items()}
    baron = _first_metric(tg, first_taker(events, "baron"))
    out["baron_first"] = {key: baron[key] for key in ("value", "count", "n")}
    grubs = _per_row(_counts(events, "grub"), tg, "team_id")
    out["grubs"] = {"value": float(grubs.mean()) if len(grubs) else None, "n": len(grubs)}
    length = tg["length_s"].dropna()
    out["game_length"] = {"median_s": _median(length), "n": len(length)}
    won = tg["won"].dropna()
    out["win_rate"] = _rate(won.sum(), len(won))
    out["kills_lead_15"] = _lead_metric(lead_at(events, tg, "kill"))
    out["towers_lead_15"] = _lead_metric(lead_at(events, tg, "tower"))
    return out


def team_macro(games: pd.DataFrame, events: pd.DataFrame, team_id: str, window: str) -> dict:
    """Macro metrics for one team over one window ('all', 'last_20', 'last_10').

    An unknown team gives n_games = 0 and null values.
    """
    mine = last_n_games(games, team_id, WINDOWS[window])
    tg = team_games(mine)
    tg = tg[tg["team_id"] == team_id]
    return {"team_id": str(team_id), "window": window, "n_games": len(mine), **macro_metrics(tg, events)}


def league_macro(games: pd.DataFrame, events: pd.DataFrame) -> dict:
    """Baseline over every team and game. `n_games` counts games; each metric's `n` counts
    team-games (two per game), so a first-objective rate is about 50% by construction."""
    return {"team_id": None, "window": "league", "n_games": len(games),
            **macro_metrics(team_games(games), events)}


def load_tables(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The games table and the columns of the events table that B3 needs."""
    games = con.execute("select * from games").df()
    events = con.execute("select game_id, clock_s, kind, team_id from events").df()
    return games, events


def _line(name: str, metric: dict) -> str:
    fields = "  ".join(f"{key}={'n/a' if val is None else round(val, 3)}" for key, val in metric.items())
    thin = f"  (n < {MIN_N})" if metric["n"] < MIN_N else ""
    return f"  {name:<16}{fields}{thin}"


def print_report(metrics: dict) -> None:
    """Print the aggregates (rates, medians, sample sizes); nothing per game."""
    print(f"\n{metrics['window']} ({metrics['team_id'] or 'all teams'}): {metrics['n_games']} games")
    for name, metric in metrics.items():
        if isinstance(metric, dict):
            print(_line(name, metric))


def main() -> None:
    import duckdb

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--team", required=True, help="part of the team name, e.g. 'Cloud9 Kia'")
    ap.add_argument("--window", choices=list(WINDOWS), default="all")
    args = ap.parse_args()
    path = args.cache or cache_path()
    if not path.exists():
        raise SystemExit(f"No cache at {path}. Run: python -m fearless_playbook.extract")
    games, events = load_tables(duckdb.connect(str(path), read_only=True))
    team_id = find_team_id(games, args.team)
    if team_id is None:
        raise SystemExit(f"No team with a name containing {args.team!r}")
    print_report(team_macro(games, events, team_id, args.window))
    print_report(league_macro(games, events))


if __name__ == "__main__":
    main()
