"""B1 draft metrics: what a team bans and picks in a window. Pure functions on DataFrames.

Every table is a list of rows {champion, count, n_games, rate}; n_games is the denominator.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ..config import cache_path
from ..constants import MIN_N, TABLE_ROWS
from ..windows import WINDOWS, last_n_games

Row = dict


def _top_rows(counts: dict[str, int] | pd.Series, n_games: int) -> list[Row]:
    """Top TABLE_ROWS champions by count (then name), as native-typed rows with rate = count / n_games."""
    items = [(str(champion), int(count)) for champion, count in dict(counts).items() if count > 0]
    items.sort(key=lambda item: (-item[1], item[0]))
    return [{"champion": champion, "count": count, "n_games": int(n_games),
             "rate": count / n_games} for champion, count in items[:TABLE_ROWS]] if n_games else []


def _games_per_champion(rows: pd.DataFrame) -> pd.Series:
    """Number of distinct games each champion appears in; null champions are ignored."""
    rows = rows.dropna(subset=["champion"]).drop_duplicates(["game_id", "champion"])
    return rows.groupby("champion").size()


def _sides(window_games: pd.DataFrame, team_id: str) -> pd.Series:
    """The team's side ('blue' or 'red') per game_id, from team1_side or team2_side."""
    is_team1 = window_games["team1_id"] == team_id
    side = window_games["team1_side"].where(is_team1, window_games["team2_side"])
    return pd.Series(side.to_numpy(), index=window_games["game_id"].to_numpy())


def _team_name(window_games: pd.DataFrame, team_id: str) -> str | None:
    """The team's name in its most recent game of the window."""
    if window_games.empty:
        return None
    latest = window_games.iloc[-1]
    name = latest["team1_name"] if latest["team1_id"] == team_id else latest["team2_name"]
    return None if pd.isna(name) else str(name)


def _bans(team_drafts: pd.DataFrame, phase: int, n_games: int) -> list[Row]:
    bans = team_drafts[(team_drafts["kind"] == "ban") & (team_drafts["phase"] == phase)]
    return _top_rows(_games_per_champion(bans), n_games)


def _picks(team_drafts: pd.DataFrame, game_ids: set[str] | None, n_games: int) -> list[Row]:
    """Pick rows; game_ids restricts them to a side's games (None keeps every game)."""
    picks = team_drafts[team_drafts["kind"] == "pick"]
    if game_ids is not None:
        picks = picks[picks["game_id"].isin(game_ids)]
    return _top_rows(_games_per_champion(picks), n_games)


def _first_picks(team_drafts: pd.DataFrame, n_games: int) -> list[Row]:
    """Per game the team's earliest pick (lowest seq); null champions are ignored."""
    picks = team_drafts[team_drafts["kind"] == "pick"].sort_values("seq", kind="stable")
    first = picks.groupby("game_id")["champion"].first()
    return _top_rows(first.value_counts(), n_games)


def _usual_role(player_rows: pd.DataFrame) -> str | None:
    """The player's most common role among rows with role_usable (ties: name order), else None."""
    usable = player_rows[player_rows["role_usable"].fillna(False).astype(bool)].dropna(subset=["role"])
    if usable.empty:
        return None
    counts = usable["role"].value_counts()
    return str(sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0])


def _latest_name(rows: pd.DataFrame, order: dict[str, int]) -> str | None:
    """The player's name in the latest game of the window that has one (None when there is none)."""
    if "player_name" not in rows:
        return None
    named = rows.dropna(subset=["player_name"])
    if named.empty:
        return None
    latest = named.assign(_order=named["game_id"].map(order)).sort_values("_order", kind="stable")
    return str(latest["player_name"].iloc[-1])


def _label_duplicates(players: list[dict]) -> None:
    """Add ' (1)', ' (2)' to names that two or more players share, so rows stay distinct."""
    names = [p["player_name"] for p in players if p["player_name"]]
    seen: dict[str, int] = {}
    for player in players:
        name = player["player_name"]
        if name and names.count(name) > 1:
            seen[name] = seen.get(name, 0) + 1
            player["player_name"] = f"{name} ({seen[name]})"


def _players(roles: pd.DataFrame, team_id: str, window_games: pd.DataFrame) -> list[dict]:
    """Per player of the team in the window: name, games, usual usable role and champion rows.

    Players are grouped by id but only the name is output (no player_id). Only roles rows of this
    team and these games count, so games for another team are left out.
    """
    order = {game_id: i for i, game_id in enumerate(window_games["game_id"])}
    mine = roles[(roles["team_id"] == team_id) & roles["game_id"].isin(order)]
    players = []
    for player_id, rows in mine.groupby("player_id"):
        n_games = int(rows["game_id"].nunique())
        players.append({"_id": str(player_id), "player_name": _latest_name(rows, order),
                        "n_games": n_games, "role": _usual_role(rows),
                        "champions": _top_rows(_games_per_champion(rows), n_games)})
    players.sort(key=lambda p: (-p["n_games"], p["player_name"] or "", p["_id"]))
    _label_duplicates(players)
    for player in players:
        del player["_id"]
    return players


def team_draft_metrics(games: pd.DataFrame, drafts: pd.DataFrame, roles: pd.DataFrame,
                       team_id: str, window: str) -> dict:
    """Ban, pick, first-pick and player-pool tables for one team over one window
    ('all', 'last_20', 'last_10').

    An empty or unknown team gives n_games = 0 and empty tables.
    """
    mine = last_n_games(games, team_id, WINDOWS[window])
    game_ids = set(mine["game_id"])
    sides = _sides(mine, team_id)
    blue_ids = set(sides.index[sides == "blue"])
    red_ids = set(sides.index[sides == "red"])
    team_drafts = drafts[(drafts["team_id"] == team_id) & drafts["game_id"].isin(game_ids)]
    n_games = len(mine)
    return {
        "team_id": str(team_id),
        "team_name": _team_name(mine, team_id),
        "window": window,
        "n_games": n_games,
        "n_games_blue": len(blue_ids),
        "n_games_red": len(red_ids),
        "bans_phase1": _bans(team_drafts, 1, n_games),
        "bans_phase2": _bans(team_drafts, 2, n_games),
        "picks_all": _picks(team_drafts, None, n_games),
        "picks_blue": _picks(team_drafts, blue_ids, len(blue_ids)),
        "picks_red": _picks(team_drafts, red_ids, len(red_ids)),
        "first_picks": _first_picks(team_drafts, n_games),
        "players": _players(roles, team_id, mine),
    }


def load_tables(con) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The games, drafts and roles tables of the DuckDB cache."""
    return tuple(con.execute(f"select * from {name}").df() for name in ("games", "drafts", "roles"))


def find_team_id(games: pd.DataFrame, name: str) -> str | None:
    """team_id of the team whose name contains `name` (case-insensitive); most games wins."""
    slots = [games[[f"team{i}_id", f"team{i}_name"]].set_axis(["team_id", "team_name"], axis=1)
             for i in (1, 2)]
    teams = pd.concat(slots)
    hit = teams[teams["team_name"].str.contains(name, case=False, regex=False, na=False)]
    return None if hit.empty else str(hit["team_id"].value_counts().idxmax())


def _print_table(title: str, rows: list[Row], limit: int = 10) -> None:
    print(f"\n{title}")
    for row in rows[:limit]:
        thin = f"  (n < {MIN_N})" if row["n_games"] < MIN_N else ""
        print(f"  {row['champion']:<16}{row['count']:>4} / {row['n_games']:<4}{row['rate']:>7.1%}{thin}")


def print_report(metrics: dict) -> None:
    """Print the aggregates (counts, rates, sample sizes); nothing per game."""
    print(f"{metrics['team_name']} [{metrics['window']}]: {metrics['n_games']} games "
          f"({metrics['n_games_blue']} blue, {metrics['n_games_red']} red)")
    for key in ("bans_phase1", "bans_phase2", "picks_all", "picks_blue", "picks_red", "first_picks"):
        _print_table(key, metrics[key])
    for player in metrics["players"]:
        champions = ", ".join(f"{r['champion']} {r['count']}" for r in player["champions"][:5])
        print(f"\nplayer {player['player_name']}: {player['n_games']} games, role {player['role']}: "
              f"{champions}")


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
    games, drafts, roles = load_tables(duckdb.connect(str(path), read_only=True))
    team_id = find_team_id(games, args.team)
    if team_id is None:
        raise SystemExit(f"No team with a name containing {args.team!r}")
    print_report(team_draft_metrics(games, drafts, roles, team_id, args.window))


if __name__ == "__main__":
    main()
