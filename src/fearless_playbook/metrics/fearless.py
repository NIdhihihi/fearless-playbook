"""B2 Fearless pool collapse: how much of a team's usual picks is locked at game n of a series.

Pure functions on DataFrames. Usual picks, the gap rule and the locked sets live in pool.py.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ..config import cache_path
from ..constants import MIN_SERIES
from ..windows import WINDOWS, last_n_games
from .draft import Row, _games_per_champion, _team_name, _top_rows, find_team_id, load_tables
from .pool import locked_before, usable_games, usual_picks

GAME_NUMBERS = range(1, 6)  # a best-of-5 has at most 5 games
FALLBACK_ROWS = 5
MIN_LOCKED_FOR_FALLBACKS = 2  # usual picks that must be locked before game n counts for fallbacks


def _fallbacks(team_picks: pd.DataFrame, game_ids: set[str]) -> list[Row]:
    """The team's most picked champions over the given games (top FALLBACK_ROWS)."""
    picks = team_picks[team_picks["game_id"].isin(game_ids)]
    return _top_rows(_games_per_champion(picks), len(game_ids))[:FALLBACK_ROWS]


def _game_number_row(game_number: int, game_ids: list[str], usual: set[str],
                     locked: dict[str, set[str]], team_picks: pd.DataFrame) -> dict:
    """Series count, mean locked share and fallbacks for one game number; null under MIN_SERIES."""
    series_n = len(game_ids)
    row = {"game_number": game_number, "series_n": series_n,
           "locked_share_of_usual": None, "top_fallbacks": None}
    if series_n < MIN_SERIES or not usual:
        return row
    locked_usual = {gid: len(locked.get(gid, set()) & usual) for gid in game_ids}
    row["locked_share_of_usual"] = sum(n / len(usual) for n in locked_usual.values()) / series_n
    qualifying = {gid for gid, n in locked_usual.items() if n >= MIN_LOCKED_FOR_FALLBACKS}
    row["top_fallbacks"] = _fallbacks(team_picks, qualifying) if qualifying else []
    return row


def team_fearless_metrics(games: pd.DataFrame, drafts: pd.DataFrame, team_id: str, window: str) -> dict:
    """Locked share of the team's usual picks, and its fallbacks, for game numbers 1 to 5.

    The window picks which of the team's games are measured and where its usual picks come
    from; locks come from the whole series. Games after a missing game number are excluded
    (excluded_games, and excluded_series = series with at least one such game).
    An unknown team gives n_games = 0, no usual picks and series_n = 0.
    """
    mine = last_n_games(games, team_id, WINDOWS[window])
    window_ids = set(mine["game_id"])
    team_drafts = drafts[(drafts["team_id"] == team_id) & drafts["game_id"].isin(window_ids)]
    usual = usual_picks(team_drafts, window_ids)
    usable = usable_games(games)
    usable = usable[usable["game_id"].isin(window_ids)]
    dropped = mine[~mine["game_id"].isin(set(usable["game_id"]))]
    locked = locked_before(drafts, games)
    team_picks = team_drafts[team_drafts["kind"] == "pick"]
    by_number = {n: [str(g) for g in usable.loc[usable["game_number"] == n, "game_id"]]
                 for n in GAME_NUMBERS}
    usual_names = {row["champion"] for row in usual}
    return {
        "team_id": str(team_id),
        "team_name": _team_name(mine, team_id),
        "window": window,
        "n_games": len(mine),
        "usual_picks": usual,
        "usual_picks_n": len(usual),
        "excluded_games": len(dropped),
        "excluded_series": int(dropped["series_id"].nunique()),
        "by_game": [_game_number_row(n, by_number[n], usual_names, locked, team_picks)
                    for n in GAME_NUMBERS],
    }


def _print_game_number(row: dict) -> None:
    head = f"game {row['game_number']}: {row['series_n']} series"
    if row["locked_share_of_usual"] is None:
        print(f"{head}  not enough data (n < {MIN_SERIES})")
        return
    print(f"{head}  locked share of usual picks {row['locked_share_of_usual']:.1%}")
    fallbacks = row["top_fallbacks"]
    if fallbacks:
        picks = ", ".join(f"{r['champion']} {r['count']}" for r in fallbacks)
        print(f"    fallbacks (over {fallbacks[0]['n_games']} games with 2+ usual picks locked): {picks}")


def print_report(metrics: dict) -> None:
    """Print the aggregates (counts, shares, sample sizes); nothing per game or series."""
    print(f"{metrics['team_name']} [{metrics['window']}]: {metrics['n_games']} games, "
          f"{metrics['usual_picks_n']} usual picks")
    print(f"excluded after a missing game number: {metrics['excluded_games']} games "
          f"in {metrics['excluded_series']} series")
    print("\nusual picks (games picked / window games)")
    for row in metrics["usual_picks"]:
        print(f"  {row['champion']:<16}{row['count']:>4} / {row['n_games']:<4}{row['rate']:>7.1%}")
    print()
    for row in metrics["by_game"]:
        _print_game_number(row)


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
    games, drafts, _ = load_tables(duckdb.connect(str(path), read_only=True))
    team_id = find_team_id(games, args.team)
    if team_id is None:
        raise SystemExit(f"No team with a name containing {args.team!r}")
    print_report(team_fearless_metrics(games, drafts, team_id, args.window))


if __name__ == "__main__":
    main()
