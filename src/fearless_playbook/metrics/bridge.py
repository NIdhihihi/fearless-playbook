"""B6 bridge: when the draft situation changes, does the way the team plays change?

Every game of a team becomes one row of an outcome table (B3 definitions, reused from macro.py).
A condition (Fearless denial, Game 1 vs later games, blue vs red side, a champion) splits those rows
into group `a` and group `b`; each outcome is then compared as `a` minus `b`. Associations, not causes.
Pure functions; results are plain dicts with their sample sizes and nothing per game.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ..config import cache_path
from ..constants import MIN_N, OUTCOMES
from ..stats import Interval, bootstrap_median_diff, label, newcombe_diff
from ..windows import WINDOWS, last_n_games
from .draft import _team_name, find_team_id
from .macro import first_taker, gold_lead_at, lead_at, load_tables, team_games
from .pool import locked_before, usable_games, usual_picks

RATE_OUTCOMES = ("first_drake", "first_tower", "win_rate")
LEAD_OUTCOMES = ("kills_lead_15", "towers_lead_15", "gold_lead_15")
CHAMPION_OUTCOMES = ("first_drake", "win_rate", "game_length")  # what a champion card compares
CONDITIONS = ("denial", "game_number", "side")
LOW_DENIAL_MAX = 1  # low = 0 or 1 usual picks locked, high = 2 or more
CARDS_SHOWN = 2  # champion cards the CLI prints per outcome (the data keeps all of them)
_NO_TEAM_NW = pd.DataFrame(columns=["game_id", "team_id", "net_worth", "mark"])


def _first_columns(tg: pd.DataFrame, events: pd.DataFrame, kind: str) -> tuple[pd.Series, pd.Series]:
    """Per team-game row: 1.0 when the team took `kind` first else 0.0, and the clock_s of that first
    (NaN when it did not). Same rule as macro._first_metric: a tie or no event is "not first"."""
    taker = first_taker(events, kind).rename(columns={"team_id": "first_team"})
    merged = tg[["game_id", "team_id"]].merge(taker, on="game_id", how="left")
    took = (merged["first_team"] == merged["team_id"]).set_axis(tg.index)
    return took.astype(float), merged["clock_s"].set_axis(tg.index).where(took)


def outcome_table(games: pd.DataFrame, events: pd.DataFrame,
                  team_nw: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per (game, team) of `games`: an outcome column for every name in OUTCOMES (NaN when
    the game has no value) plus game_id, team_id, game_number and side ('blue', 'red' or NaN).

    Rates are 1.0 / 0.0 columns, so a group's rate is the mean of the non-null values.
    """
    events = events[events["game_id"].isin(set(games["game_id"]))]
    tg = team_games(games)
    table = tg[["game_id", "team_id"]].copy()
    for name, kind in (("first_drake", "dragon"), ("first_tower", "tower")):
        table[name], table[f"{name}_time"] = _first_columns(tg, events, kind)
    table["kills_lead_15"] = lead_at(events, tg, "kill").astype(float)
    table["towers_lead_15"] = lead_at(events, tg, "tower").astype(float)
    table["gold_lead_15"] = gold_lead_at(_NO_TEAM_NW if team_nw is None else team_nw, tg)
    table["game_length"] = tg["length_s"].astype(float)
    table["win_rate"] = tg["won"]
    info = games.reindex(columns=["game_id", "game_number", "team1_id", "team1_side", "team2_side"])
    table = table.merge(info, on="game_id", how="left")
    table["side"] = table["team1_side"].where(table["team_id"] == table["team1_id"], table["team2_side"])
    table["game_number"] = pd.to_numeric(table["game_number"], errors="coerce")
    return table[["game_id", "team_id", "game_number", "side", *OUTCOMES]]


def _interval(outcome: str, a: pd.Series, b: pd.Series) -> Interval | None:
    """Newcombe interval for a rate outcome, bootstrap interval for a median outcome."""
    if outcome in RATE_OUTCOMES:
        return newcombe_diff(int(a.sum()), len(a), int(b.sum()), len(b))
    return bootstrap_median_diff(a, b)


def _value(outcome: str, values: pd.Series) -> float:
    return float(values.mean() if outcome in RATE_OUTCOMES else values.median())


def _share_zero(values: pd.Series) -> float | None:
    return float((values == 0).mean()) if len(values) else None


def compare(a: pd.DataFrame, b: pd.DataFrame, outcome: str, condition: str,
            exploratory: bool = False) -> dict:
    """One bridge result: `outcome` in group rows `a` minus group rows `b`.

    n_a and n_b count the games that have a value (a time median counts only the games where the
    team was first, as in B3). Below MIN_N on either side the label is `not_enough_data` and the
    values, difference and interval are None. Exploratory results never get `strong`.
    """
    va, vb = a[outcome].dropna(), b[outcome].dropna()
    enough = len(va) >= MIN_N and len(vb) >= MIN_N
    interval = _interval(outcome, va, vb) if enough else None
    ci_low, ci_high = (interval.ci_low, interval.ci_high) if interval else (None, None)
    result = {"condition": condition, "outcome": outcome,
              "value_a": _value(outcome, va) if enough else None,
              "value_b": _value(outcome, vb) if enough else None,
              "n_a": len(va), "n_b": len(vb), "diff": interval.diff if interval else None,
              "ci_low": ci_low, "ci_high": ci_high, "label": label(len(va), len(vb), ci_low, ci_high)}
    if outcome in LEAD_OUTCOMES:
        result.update(share_zero_a=_share_zero(va), share_zero_b=_share_zero(vb),
                      interval_degenerate=interval is not None and ci_low == ci_high)
    if exploratory:
        result["exploratory"] = True
        if result["label"] == "strong":
            result["label"] = "suggestive"
    return result


def _results(condition: str, a: pd.DataFrame, b: pd.DataFrame) -> list[dict]:
    """One result per outcome in OUTCOMES for the split a / b."""
    return [compare(a, b, outcome, condition) for outcome in OUTCOMES]


def denial_column(rows: pd.DataFrame, picks: set[str], usable_ids: set[str],
                  locked: dict[str, set[str]]) -> pd.Series:
    """Per row: how many of the team's usual `picks` are locked when the game starts.

    NaN for Game 1 (always 0, so it would confound denial with game number), for games that are not
    usable (gapped or unplaced series) and when the team has no usual picks.
    """
    values = [len(locked.get(str(game_id), set()) & picks)
              if picks and str(game_id) in usable_ids and number >= 2 else float("nan")
              for game_id, number in zip(rows["game_id"], rows["game_number"])]
    return pd.Series(values, index=rows.index, dtype=float)


def denial_split(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(low, high) rows by the `denial` column; rows with no denial value are in neither group."""
    denial = rows["denial"]
    return rows[denial <= LOW_DENIAL_MAX], rows[denial > LOW_DENIAL_MAX]


def denial_counts(denial: pd.Series) -> dict[str, int]:
    """Games at each denial count: '0', '1', '2', '3' and '4+' (so the low/high split can be checked)."""
    denial = denial.dropna()
    counts = {str(k): int((denial == k).sum()) for k in range(4)}
    return {**counts, "4+": int((denial >= 4).sum())}


def _team_rows(trows: pd.DataFrame, mine: pd.DataFrame, team_drafts: pd.DataFrame,
               usable_ids: set[str], locked: dict[str, set[str]]) -> tuple[pd.DataFrame, list[str]]:
    """The team's outcome rows for its window games `mine`, with a `denial` column, and its usual picks."""
    window_ids = set(mine["game_id"])
    rows = trows[trows["game_id"].isin(window_ids)].copy()
    picks = [row["champion"] for row in usual_picks(team_drafts, window_ids)]
    rows["denial"] = denial_column(rows, set(picks), usable_ids, locked)
    return rows, picks


def _series_context(games: pd.DataFrame, drafts: pd.DataFrame) -> tuple[set[str], dict[str, set[str]]]:
    """Usable game ids and the locked champions per game, over every game (not just the window)."""
    return set(usable_games(games)["game_id"].astype(str)), locked_before(drafts, games)


def _splits(rows: pd.DataFrame) -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    """Each condition as its (a, b) groups of rows: low / high denial, Game 1 / Game 2+, blue / red."""
    number = rows["game_number"]
    return {"denial": denial_split(rows),
            "game_number": (rows[number == 1], rows[number >= 2]),
            "side": (rows[rows["side"] == "blue"], rows[rows["side"] == "red"])}


def _condition_results(condition: str, a: pd.DataFrame, b: pd.DataFrame, league: dict) -> list[dict]:
    """The results of a condition, each with the league's difference for the same outcome."""
    league_diff = {r["outcome"]: r["diff"] for r in league[condition]}
    return [{**r, "league_diff": league_diff[r["outcome"]]} for r in _results(condition, a, b)]


def league_bridge(games: pd.DataFrame, drafts: pd.DataFrame, events: pd.DataFrame, window: str,
                  team_nw: pd.DataFrame | None = None) -> dict:
    """The same differences over every team's games: the baseline for `league_diff`.

    Each team contributes the games of its own window (its last 20 for 'last_20') and each game is
    classified by that team's own usual picks. Results per condition, in OUTCOMES order.
    """
    table = outcome_table(games, events, team_nw)
    usable_ids, locked = _series_context(games, drafts)
    drafts_by_team = dict(tuple(drafts.groupby("team_id")))
    pooled = [_team_rows(rows, last_n_games(games, team_id, WINDOWS[window]),
                         drafts_by_team.get(team_id, drafts.iloc[0:0]), usable_ids, locked)[0]
              for team_id, rows in table.groupby("team_id")]
    pooled = pd.concat(pooled, ignore_index=True) if pooled else table.assign(denial=float("nan"))
    return {"window": window, "n_team_games": len(pooled),
            **{condition: _results(condition, a, b) for condition, (a, b) in _splits(pooled).items()}}


def champion_cards(rows: pd.DataFrame, picks: list[str], team_drafts: pd.DataFrame,
                   n_comparisons: int) -> list[dict]:
    """Exploratory cards: for each usual pick, games with the champion minus games without it
    (all other window games, Game 1 included) for CHAMPION_OUTCOMES. Never `strong`.
    There is no league counterpart, so `league_diff` is None."""
    chosen = team_drafts[team_drafts["kind"] == "pick"].dropna(subset=["champion"])
    games_with = {champion: set(ids) for champion, ids in chosen.groupby("champion")["game_id"]}
    cards = []
    for champion in picks:
        has = rows["game_id"].isin(games_with.get(champion, set()))
        for outcome in CHAMPION_OUTCOMES:
            card = compare(rows[has], rows[~has], outcome, "champion", exploratory=True)
            cards.append({**card, "champion": champion, "n_comparisons": n_comparisons,
                          "league_diff": None})
    return cards


def team_bridge(games: pd.DataFrame, drafts: pd.DataFrame, events: pd.DataFrame, team_id: str,
                window: str, team_nw: pd.DataFrame | None = None, league: dict | None = None,
                include_champions: bool = True) -> dict:
    """Bridge results for one team over one window ('all', 'last_20', 'last_10').

    Fearless denial: low (0 or 1 usual picks locked) minus high (2 or more), games 2+ only.
    Game 1 minus Game 2+, and blue minus red side, use every window game. Each result carries the
    league's difference as `league_diff` (pass a ready `league_bridge` result to avoid recomputing).
    A group under MIN_N games gives `not_enough_data` results with counts and no difference.
    `n_comparisons` counts every comparison made: OUTCOMES x conditions, plus CHAMPION_OUTCOMES per
    usual pick (the exploratory cards in `champions`); with this many, some differences are chance.
    """
    mine = last_n_games(games, team_id, WINDOWS[window])
    table = outcome_table(mine, events, team_nw)
    usable_ids, locked = _series_context(games, drafts)
    team_drafts = drafts[drafts["team_id"] == team_id]
    rows, picks = _team_rows(table[table["team_id"] == team_id], mine, team_drafts, usable_ids, locked)
    league = league or league_bridge(games, drafts, events, window, team_nw)
    splits = _splits(rows)
    n_comparisons = len(OUTCOMES) * len(splits) + (len(CHAMPION_OUTCOMES) * len(picks) if include_champions else 0)
    sizes = {"denial": ("low_n", "high_n"), "game_number": ("game1_n", "later_n"),
             "side": ("blue_n", "red_n")}
    out = {"team_id": str(team_id), "team_name": _team_name(mine, team_id), "window": window,
           "n_games": len(mine), "usual_picks_n": len(picks), "n_comparisons": n_comparisons}
    for condition, (a, b) in splits.items():
        out[condition] = {sizes[condition][0]: len(a), sizes[condition][1]: len(b),
                          "results": _condition_results(condition, a, b, league)}
    out["denial"]["denial_counts"] = denial_counts(rows["denial"])
    out["champions"] = champion_cards(rows, picks, team_drafts, n_comparisons) if include_champions else []
    return out


def _share(count: int, total: int) -> float | None:
    return count / total if total else None


def lead_summary(bridges: list[dict]) -> dict[str, dict]:
    """Per lead outcome, over every condition result of the given team bridges:
    `n_results`, `n_interval` (results that have an interval), `degenerate_share` (of those, the
    interval is a single value) and `labelled_share` (of all results, labelled strong or suggestive)."""
    results = [r for bridge in bridges for condition in CONDITIONS for r in bridge[condition]["results"]]
    summary = {}
    for outcome in LEAD_OUTCOMES:
        mine = [r for r in results if r["outcome"] == outcome]
        with_interval = [r for r in mine if r["diff"] is not None]
        degenerate = sum(r["interval_degenerate"] for r in with_interval)
        labelled = sum(r["label"] in ("strong", "suggestive") for r in mine)
        summary[outcome] = {"n_results": len(mine), "n_interval": len(with_interval),
                            "degenerate_share": _share(degenerate, len(with_interval)),
                            "labelled_share": _share(labelled, len(mine))}
    return summary


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3g}"


def _result_line(result: dict) -> str:
    zero = (f"  zero={_fmt(result['share_zero_a'])}/{_fmt(result['share_zero_b'])}"
            if "share_zero_a" in result else "")
    return (f"{result['outcome']:<18}n={result['n_a']}/{result['n_b']}  diff={_fmt(result['diff'])}  "
            f"ci=[{_fmt(result['ci_low'])}, {_fmt(result['ci_high'])}]  league={_fmt(result['league_diff'])}"
            f"{zero}  {result['label']}")


def print_report(bridge: dict) -> None:
    """Print the aggregates (counts, differences, intervals, labels); nothing per game."""
    print(f"\n{bridge['team_name']} [{bridge['window']}]: {bridge['n_games']} games, "
          f"{bridge['usual_picks_n']} usual picks, {bridge['n_comparisons']} comparisons (a minus b)")
    for condition in CONDITIONS:
        block = bridge[condition]
        print(f"\n{condition}: " + "  ".join(f"{k}={v}" for k, v in block.items() if k.endswith("_n")))
        if condition == "denial":
            print("  games per denial count: " + "  ".join(f"{k}={v}" for k, v in block["denial_counts"].items()))
        for result in block["results"]:
            print("  " + _result_line(result))
    cards = [c for c in bridge["champions"] if c["label"] != "not_enough_data"]
    print(f"\nchampion cards (exploratory): {len(cards)} of {len(bridge['champions'])} have n >= {MIN_N}")
    for outcome in CHAMPION_OUTCOMES:  # rank within an outcome: seconds and rates are not comparable
        mine = sorted((c for c in cards if c["outcome"] == outcome), key=lambda c: -abs(c["diff"]))
        for card in mine[:CARDS_SHOWN]:
            print(f"  {card['champion']:<12}{_result_line(card)}")


def print_lead_summary(summary: dict[str, dict]) -> None:
    print("\nlead outcomes (all conditions of the teams run):")
    for outcome, row in summary.items():
        print(f"  {outcome:<16}results={row['n_results']}  with interval={row['n_interval']}  "
              f"degenerate={_fmt(row['degenerate_share'])}  strong or suggestive={_fmt(row['labelled_share'])}")


def main() -> None:
    import duckdb

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path)
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--team", help="part of the team name, e.g. 'Cloud9 Kia'")
    who.add_argument("--all-teams", action="store_true",
                     help="every team and window; prints only the lead-outcome summary")
    ap.add_argument("--window", choices=list(WINDOWS), default="all", help="used with --team")
    args = ap.parse_args()
    path = args.cache or cache_path()
    if not path.exists():
        raise SystemExit(f"No cache at {path}. Run: python -m fearless_playbook.extract")
    con = duckdb.connect(str(path), read_only=True)
    if not con.execute("select 1 from information_schema.tables where table_name = 'team_nw'").fetchall():
        raise SystemExit("The cache has no team_nw table. Rebuild: python -m fearless_playbook.extract")
    games, events, team_nw = load_tables(con)
    drafts = con.execute("select game_id, team_id, kind, champion from drafts").df()
    if args.all_teams:
        team_ids = sorted(set(games["team1_id"].dropna()) | set(games["team2_id"].dropna()))
        bridges = []
        for window in WINDOWS:
            league = league_bridge(games, drafts, events, window, team_nw)
            bridges += [team_bridge(games, drafts, events, team_id, window, team_nw, league)
                        for team_id in team_ids]
        print(f"{len(team_ids)} teams x {len(WINDOWS)} windows")
        print_lead_summary(lead_summary(bridges))
        return
    team_id = find_team_id(games, args.team)
    if team_id is None:
        raise SystemExit(f"No team with a name containing {args.team!r}")
    bridge = team_bridge(games, drafts, events, team_id, args.window, team_nw)
    print_report(bridge)
    print_lead_summary(lead_summary([bridge]))


if __name__ == "__main__":
    main()
