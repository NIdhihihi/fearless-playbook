"""Week-1 data checks. Run after building the cache:

    python -m fearless_playbook.checks                       # all checks
    python -m fearless_playbook.checks --teams Cloud9 T1 G2  # choose bridge teams

Each check prints plain numbers you can paste into the Technical Design doc.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .config import cache_path
from .roles import (GAME_TEAM, HIGH_MARGIN, MEDIUM_MARGIN, MIN_GAMES, MIN_PICKS,  # noqa: F401
                    ORDERED_MAX_OFF, ORDERED_MIN_REF, REF_MAX_SHARE, REF_MIN_PICKS, ROLE_BY_SLOT,
                    ROLE_INDEX, ROW_KEY, SEED, SELF_TRAIN_ROUNDS, SLOT_COLUMNS, _rows_in_events,
                    _with_event,
                    champion_slots, infer_roles, off_slot_by_event, off_slot_per_team, order_status,
                    player_priors, reference_slots, select_events)

# Check 9 parameter (not a metric definition): a champion with role_share below FLEX_SHARE is
# listed as a flex pick. The other Check 9 and 10 parameters live in roles.py.
FLEX_SHARE = 0.8

# Check 10 parameters (not metric definitions) used only by the report.
STABLE_MIN_GAMES = 5  # team-events with fewer unordered games are not judged in 10d
STABLE_SHARE = 0.8  # a slot's most frequent role must cover at least this share of its games
NAME_COLUMNS = ("player_name", "name", "nickname", "ign")  # tried in this order in rosters

# Check 11 parameters (not metric definitions).
FOLDS = 5
TARGET_HIGH = 0.95  # suggested thresholds: team-level accuracy to reach, my proposal
TARGET_MEDIUM = 0.80
THRESHOLD_MIN_TEAMS = 20  # a suggested threshold must rest on at least this many game-teams

pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 20)


def _connect(path: Path | None) -> duckdb.DuckDBPyConnection:
    p = path or cache_path()
    if not p.exists():
        raise SystemExit(f"No cache at {p}. Run: python -m fearless_playbook.extract")
    return duckdb.connect(str(p), read_only=True)


def _title(n: int, text: str) -> None:
    print(f"\n=== Check {n}: {text} ===")


def check_draft_order(con) -> None:
    _title(1, "pick/ban order (expect 6 bans, 6 picks, 4 bans, 4 picks)")
    df = con.execute("select game_id, seq, kind from drafts order by game_id, seq").df()
    patterns = df.groupby("game_id")["kind"].apply(
        lambda s: "".join("b" if k == "ban" else "p" for k in s))
    top = patterns.value_counts().head(5)
    expected = "b" * 6 + "p" * 6 + "b" * 4 + "p" * 4
    print(top.to_string())
    share = (patterns == expected).mean() if len(patterns) else 0
    print(f"games matching the expected pattern: {share:.1%} of {len(patterns)}")


def check_fearless(con) -> None:
    _title(2, "Fearless variant per event (do champions repeat across games of a series?)")
    q = """
    with picks as (
      select g.series_id, g.game_number, d.team_id, d.champion
      from drafts d join games g using (game_id) where d.kind = 'pick'
    ),
    rep as (
      select p.series_id, p.game_number, p.team_id, p.champion,
        exists (select 1 from picks q where q.series_id=p.series_id and q.game_number<p.game_number
                and q.team_id=p.team_id and q.champion=p.champion) as same_team_repeat,
        exists (select 1 from picks q where q.series_id=p.series_id and q.game_number<p.game_number
                and q.team_id<>p.team_id and q.champion=p.champion) as other_team_repeat
      from picks p where p.game_number > 1
    )
    select s.event,
           count(*) as later_game_picks,
           round(avg(same_team_repeat::int)*100, 1)  as pct_repeat_own_earlier_pick,
           round(avg(other_team_repeat::int)*100, 1) as pct_repeat_opponent_earlier_pick
    from rep join series s using (series_id)
    group by 1 order by 1
    """
    print(con.execute(q).df().to_string(index=False))
    print("Reading: both columns ~0 means hard Fearless (locked for both teams); own ~0 but "
          "opponent > 0 means per-team Fearless; both clearly > 0 means a normal draft.")


def check_roles(con) -> None:
    _title(3, "roster slot vs jungle activity (is roster order a role order?)")
    q = """
    select r.slot, count(*) as jungle_events
    from events e
    join rosters r on r.game_id = e.game_id and r.player_id = e.player_id
    where e.kind in ('scuttler','grub','herald')
    group by 1 order by 1
    """
    df = con.execute(q).df()
    if df.empty:
        print("no jungle events matched roster players")
        return
    df["share"] = (df["jungle_events"] / df["jungle_events"].sum()).round(3)
    print(df.to_string(index=False))
    top = df.sort_values("share", ascending=False).iloc[0]
    print(f"Slot {int(top.slot)} takes {top.share:.0%} of jungle objectives; if that is far above "
          "the others, roster order follows role order.")


def check_game_end(con) -> None:
    _title(4, "game length from the final game clock")
    q = """select count(*) games, count(length_s) with_length,
                  min(length_s) min_s, median(length_s) median_s, max(length_s) max_s
           from games where session_valid"""
    print(con.execute(q).df().to_string(index=False))


def check_net_worth(con) -> None:
    _title(5, "net worth samples near fixed minutes (per team per game)")
    out = []
    for minute in (10, 15):
        lo, hi = minute * 60 - 60, minute * 60 + 60
        q = f"""
        with have as (
          select game_id, team_id from events
          where net_worth is not null and clock_s between {lo} and {hi} group by 1,2
        ),
        need as (select game_id, team1_id as team_id from games where session_valid and length_s > {hi}
                 union all select game_id, team2_id from games where session_valid and length_s > {hi})
        select {minute} as minute, count(*) as team_games,
               round(avg((h.game_id is not null)::int)*100, 1) as pct_with_sample
        from need n left join have h using (game_id, team_id)
        """
        out.append(con.execute(q).df())
    print(pd.concat(out).to_string(index=False))
    print("A sample comes from a kill, tower or objective event near that minute, so coverage is "
          "partial. If it is low, use team-level snapshots or a different gold measure.")


def check_series_counts(con) -> None:
    _title(6, "games and series per team")
    q = """
    with t as (
      select team1_id as team_id, team1_name as team, series_id, game_id from games where session_valid
      union all select team2_id, team2_name, series_id, game_id from games where session_valid)
    select team, count(distinct series_id) series, count(*) games
    from t group by 1 order by games desc
    """
    df = con.execute(q).df()
    print(df.head(12).to_string(index=False))
    print(f"teams: {len(df)}; teams with >= 30 games: {(df.games >= 30).sum()}; "
          f"teams with < 15 games: {(df.games < 15).sum()}")


def check_bridge_samples(con, teams: list[str]) -> None:
    _title(7, "bridge sample sizes (can single-champion splits reach n >= 8 / n >= 15?)")
    for name in teams:
        q = f"""
        with tg as (
          select game_id, team1_id as team_id, team1_name as team, team1_side as side, game_number
          from games where session_valid and team1_name ilike '%{name}%'
          union all
          select game_id, team2_id, team2_name, team2_side, game_number
          from games where session_valid and team2_name ilike '%{name}%'
        )
        select * from tg
        """
        tg = con.execute(q).df()
        if tg.empty:
            print(f"\n{name}: no games found")
            continue
        team = tg["team"].iloc[0]
        total = len(tg)
        con.register("tg_view", tg)
        picks = con.execute("""
            select d.game_id, d.champion from drafts d
            join tg_view t on t.game_id=d.game_id and t.team_id=d.team_id where d.kind='pick'
        """).df()
        per_champ = picks.groupby("champion")["game_id"].nunique()
        both8 = int(((per_champ >= 8) & ((total - per_champ) >= 8)).sum())
        both15 = int(((per_champ >= 15) & ((total - per_champ) >= 15)).sum())
        g1 = int((tg.game_number == 1).sum())
        blue = int((tg.side == "blue").sum())
        print(f"\n{team}: {total} games, {len(per_champ)} distinct champions picked")
        print(f"  champions with n>=8 on both sides of the split:  {both8}")
        print(f"  champions with n>=15 on both sides of the split: {both15}")
        print(f"  Game 1 vs Game 2+: {g1} vs {total - g1}")
        print(f"  Blue vs Red side:  {blue} vs {total - blue}")
    print("\nDecision rule: if few champions reach n>=8 per side, make the bridge conditions "
          "Game 1 vs Game 2+ (Fearless) or Blue vs Red side, and pool champions by role or archetype.")


def jungle_shares(roles: pd.DataFrame) -> pd.DataFrame:
    """True, False and null game-teams (not rows): columns jungle_verified, game_teams, pct."""
    teams = roles.drop_duplicates(["game_id", "team_id"])
    label = teams["jungle_verified"].astype(object).map(
        lambda v: "null" if pd.isna(v) else str(bool(v)))
    counts = label.value_counts().reindex(["True", "False", "null"], fill_value=0)
    pct = (counts / max(len(teams), 1) * 100).round(1)
    return pd.DataFrame({"jungle_verified": counts.index, "game_teams": counts.to_numpy(),
                         "pct": pct.to_numpy()})


def top_champions_by_slot(roles: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """The n most picked champions per slot: columns slot, champion, picks (count, then name)."""
    picks = (roles.dropna(subset=["champion"]).groupby(["slot", "champion"]).size()
             .rename("picks").reset_index())
    picks = picks.sort_values(["slot", "picks", "champion"], ascending=[True, False, True])
    return picks.groupby("slot").head(n).reset_index(drop=True)


def check_roles_verified(con) -> None:
    _title(8, "jungle_verified per game-team and champions per roster slot")
    has_roles = con.execute("select count(*) from information_schema.tables "
                            "where table_name = 'roles'").fetchone()[0]
    if not has_roles:
        print("no roles table in the cache; rebuild it with: python -m fearless_playbook.extract")
        return
    roles = con.execute("select * from roles").df()
    shares = jungle_shares(roles)
    print(shares.to_string(index=False))
    print(f"game-teams: {shares['game_teams'].sum()}. True means roster slot 1 had the unique most "
          "scuttler kills before 10:00; null means no kills or a tie.")
    with_champion = roles["champion"].notna().sum()
    print(f"\nroles rows with a champion: {with_champion} of {len(roles)} "
          f"({with_champion / max(len(roles), 1):.1%}); a low share means the feed field is wrong")
    top = top_champions_by_slot(roles)
    for slot, group in top.groupby("slot"):
        print(f"\nslot {slot} ({ROLE_BY_SLOT.get(slot, '?')}): top {len(group)} champions by picks")
        print(group[["champion", "picks"]].to_string(index=False))


def in_slot_share(roles: pd.DataFrame, slots: pd.DataFrame) -> dict:
    """9a: picks of qualifying champions, how many are in the champion's modal slot, and the share."""
    if roles.empty or slots.empty:
        return {"picks": 0, "champions": len(slots), "in_modal_slot": 0, "share": 0.0}
    merged = roles.dropna(subset=["champion"]).merge(slots[["champion", "modal_slot"]], on="champion")
    n = len(merged)
    in_modal = int((merged["slot"] == merged["modal_slot"]).sum())
    return {"picks": n, "champions": len(slots), "in_modal_slot": in_modal,
            "share": in_modal / n if n else 0.0}


def flex_champions(slots: pd.DataFrame, n: int = 10, max_share: float = FLEX_SHARE) -> pd.DataFrame:
    """9d: up to n champions with role_share below max_share, lowest share first, then picks, then name."""
    flex = slots[slots["role_share"] < max_share]
    flex = flex.sort_values(["role_share", "picks", "champion"], ascending=[True, False, True])
    return flex[["champion", "picks", "role_share"] + SLOT_COLUMNS].head(n).reset_index(drop=True)


def off_slot_distribution(teams: pd.DataFrame) -> pd.DataFrame:
    """9b: game-teams with 0, 1, 2 and 3+ off-slot players (all four rows always present)."""
    counts = teams["off_slot"].clip(upper=3).value_counts().reindex(range(4), fill_value=0)
    pct = (counts / max(len(teams), 1) * 100).round(1)
    return pd.DataFrame({"off_slot": ["0", "1", "2", "3+"], "game_teams": counts.to_numpy(),
                         "pct": pct.to_numpy()})


def ordered_by_event(status: pd.DataFrame, game_events: pd.DataFrame,
                     reference_events: list[str]) -> pd.DataFrame:
    """10b: per event the game-teams, pct_ordered, pct_too_few, is_reference and low_n,
    sorted by pct_ordered ascending."""
    columns = ["event", "game_teams", "pct_ordered", "pct_too_few", "is_reference", "low_n"]
    if status.empty:
        return pd.DataFrame(columns=columns)
    out = _with_event(status, game_events).groupby("event").agg(
        game_teams=("ordered", "size"), pct_ordered=("ordered", "mean"),
        pct_too_few=("too_few", "mean")).reset_index()
    out[["pct_ordered", "pct_too_few"]] = (out[["pct_ordered", "pct_too_few"]] * 100).round(1)
    out["is_reference"] = out["event"].isin(reference_events)
    out["low_n"] = out["game_teams"] < MIN_GAMES
    out = out.sort_values(["pct_ordered", "game_teams", "event"], ascending=[True, False, True])
    return out[columns].reset_index(drop=True)


def game_teams_per_event(roles: pd.DataFrame, game_events: pd.DataFrame) -> dict[str, int]:
    """Number of game-teams per event (games without an event are 'unknown')."""
    if roles.empty:
        return {}
    teams = roles.drop_duplicates(["game_id", "team_id"])[["game_id", "team_id"]]
    return _with_event(teams, game_events).groupby("event").size().to_dict()


def _is_ascending(keys: list) -> bool:
    return all(a <= b for a, b in zip(keys, keys[1:]))


def _id_keys(ids: tuple) -> list:
    """Numeric keys when every id parses as an integer, otherwise string keys."""
    try:
        return [int(i) for i in ids]
    except (TypeError, ValueError):
        return [str(i) for i in ids]


def _sorted_ids(ids: tuple) -> bool | None:
    return _is_ascending(_id_keys(ids)) if len(ids) == 5 else None


def _sorted_names(names: object) -> bool | None:
    if not isinstance(names, tuple) or len(names) != 5 or any(pd.isna(n) for n in names):
        return None
    return _is_ascending([str(n).casefold() for n in names])


def _tuples_by_slot(frame: pd.DataFrame, column: str) -> pd.Series:
    ordered = frame.sort_values(["game_id", "team_id", "slot"])
    return ordered.groupby(["game_id", "team_id"])[column].apply(tuple)


def _previous_game_flags(out: pd.DataFrame) -> pd.Series:
    """True when the roster order equals the closest earlier kept game of the same team in the
    same series; NA for the first game, or when series or game number is unknown."""
    flags = pd.Series([None] * len(out), index=out.index, dtype="boolean")
    known = out[out["series_id"].notna() & out["game_number"].notna()]
    known = known.sort_values(["series_id", "team_id", "game_number"])
    previous = known.groupby(["series_id", "team_id"])["ids"].shift(1)
    same = [(a == b) if isinstance(b, tuple) else None for a, b in zip(known["ids"], previous)]
    flags.loc[known.index] = pd.Series(same, index=known.index, dtype="boolean")
    return flags


def roster_flags(roles: pd.DataFrame, games: pd.DataFrame,
                 names: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per game-team: sorted_by_id, sorted_by_name and same_as_previous (nullable booleans).

    The roster is the five player_ids in slot order; it is sorted when the key is in
    non-decreasing order. Teams without exactly 5 players get NA, as do names that are missing
    or not given (`names` has game_id, team_id, player_id, name). `games` has game_id,
    series_id and game_number."""
    columns = ["game_id", "team_id", "sorted_by_id", "sorted_by_name", "same_as_previous"]
    if roles.empty:
        return pd.DataFrame(columns=columns)
    out = _tuples_by_slot(roles, "player_id").rename("ids").reset_index()
    out["sorted_by_id"] = pd.Series([_sorted_ids(t) for t in out["ids"]], index=out.index,
                                    dtype="boolean")
    keys = ["game_id", "team_id", "player_id"]
    if names is None:
        out["sorted_by_name"] = pd.Series([None] * len(out), index=out.index, dtype="boolean")
    else:
        joined = roles.merge(names.drop_duplicates(keys)[keys + ["name"]], on=keys, how="left")
        by_team = _tuples_by_slot(joined, "name").rename("names").reset_index()
        out = out.merge(by_team, on=["game_id", "team_id"], how="left")
        out["sorted_by_name"] = pd.Series([_sorted_names(t) for t in out["names"]],
                                          index=out.index, dtype="boolean")
    game_info = games.drop_duplicates("game_id")[["game_id", "series_id", "game_number"]]
    out = out.merge(game_info, on="game_id", how="left")
    out["game_number"] = pd.to_numeric(out["game_number"], errors="coerce")
    out["same_as_previous"] = _previous_game_flags(out)
    return out[columns]


def _share(flags: pd.Series) -> float:
    """Percent of True among the non-NA values; NaN when there are none."""
    valid = flags.dropna()
    return round(float(valid.astype(bool).mean()) * 100, 1) if len(valid) else float("nan")


def _cause_row(event: str, group: str, rows: pd.DataFrame) -> dict:
    return {"event": event, "group": group, "n": len(rows),
            "pct_sorted_id": _share(rows["sorted_by_id"]),
            "pct_sorted_name": _share(rows["sorted_by_name"]),
            "pct_same_as_previous": _share(rows["same_as_previous"]),
            "n_with_previous": int(rows["same_as_previous"].notna().sum())}


def cause_shares(status: pd.DataFrame, flags: pd.DataFrame, game_events: pd.DataFrame) -> pd.DataFrame:
    """10c: per event, for unordered game-teams: n, pct_sorted_id, pct_sorted_name,
    pct_same_as_previous and n_with_previous (game-teams with an earlier game; the denominator
    of pct_same_as_previous). Then the same rows for ordered game-teams as a baseline. Each group
    starts with an 'all events' row. NA flags are left out of each share."""
    columns = ["event", "group", "n", "pct_sorted_id", "pct_sorted_name",
               "pct_same_as_previous", "n_with_previous"]
    merged = _with_event(status, game_events).merge(flags, on=["game_id", "team_id"], how="left")
    rows = []
    for label, flag in (("unordered", "unordered"), ("baseline (ordered)", "ordered")):
        subset = merged[merged[flag]] if not merged.empty else merged
        if subset.empty:
            continue
        rows.append(_cause_row("all events", label, subset))
        for event, group in sorted(subset.groupby("event"), key=lambda kv: (-len(kv[1]), kv[0])):
            rows.append(_cause_row(event, label, group))
    return pd.DataFrame(rows, columns=columns)


def team_event_stability(roles: pd.DataFrame, ref_slots: pd.DataFrame, status: pd.DataFrame,
                         game_events: pd.DataFrame, min_games: int = STABLE_MIN_GAMES,
                         min_share: float = STABLE_SHARE) -> dict:
    """10d: over team-events (team_id x event, never 'unknown') with at least min_games unordered
    game-teams, how many are stable: each slot's most frequent reference role (the reference slot
    of its champion) covers at least min_share of that slot's games with a reference champion,
    and the five roles are distinct. Returns {'team_events', 'stable', 'share'}."""
    none = {"team_events": 0, "stable": 0, "share": 0.0}
    unordered = status.loc[status["unordered"], ["game_id", "team_id"]]
    if unordered.empty or ref_slots.empty:
        return none
    games = _with_event(unordered, game_events)
    sizes = games[games["event"] != "unknown"].groupby(["team_id", "event"]).size()
    eligible = sizes[sizes >= min_games].index
    if len(eligible) == 0:
        return none
    rows = roles.merge(unordered, on=["game_id", "team_id"]).merge(
        ref_slots[["champion", "modal_slot"]], on="champion")
    rows = _with_event(rows, game_events)
    counts = rows.groupby(["team_id", "event", "slot", "modal_slot"]).size().reset_index(name="n")
    keys = ["team_id", "event", "slot"]
    totals = counts.groupby(keys)["n"].sum().rename("total")
    top = counts.sort_values(["n", "modal_slot"], ascending=[False, True]).drop_duplicates(keys)
    top = top.join(totals, on=keys)
    top["covers"] = top["n"] / top["total"] >= min_share
    per_team = top.groupby(["team_id", "event"]).agg(
        slots=("slot", "nunique"), roles=("modal_slot", "nunique"), covers=("covers", "all"))
    stable = ((per_team["slots"] == 5) & (per_team["roles"] == 5) & per_team["covers"])
    stable = stable.reindex(eligible, fill_value=False)
    return {"team_events": len(eligible), "stable": int(stable.sum()),
            "share": float(stable.mean())}


def find_name_column(columns: list[str], requested: str | None = None) -> str | None:
    """The requested column if it exists in `columns`, else the first of NAME_COLUMNS that does.
    Only names found in the table's own column list are ever used, so nothing else reaches SQL."""
    if requested:
        return requested if requested in columns else None
    lowered = {c.lower(): c for c in columns}
    return next((lowered[n] for n in NAME_COLUMNS if n in lowered), None)


def _load_names(con, requested: str | None) -> tuple[pd.DataFrame | None, str]:
    """Player names from rosters (game_id, team_id, player_id, name) and a one-line note."""
    columns = [r[0] for r in con.execute(
        "select column_name from information_schema.columns where table_name = 'rosters'").fetchall()]
    column = find_name_column(columns, requested)
    if column is None or not {"game_id", "team_id", "player_id"} <= set(columns):
        wanted = f"--name-column {requested!r} not found in rosters" if requested else (
            f"no column named {', '.join(NAME_COLUMNS)} in rosters; pass --name-column")
        return None, f"name hypothesis not available: {wanted}"
    quoted = column.replace('"', '""')
    names = con.execute(f'select game_id, team_id, player_id, "{quoted}" as name from rosters').df()
    return names, f"name column: {column}"


def _load_game_events(con) -> pd.DataFrame:
    return con.execute("select g.game_id, coalesce(s.event, 'unknown') as event "
                       "from games g left join series s using (series_id)").df()


def _has_table(con, name: str) -> bool:
    return bool(con.execute("select count(*) from information_schema.tables "
                            "where table_name = ?", [name]).fetchone()[0])


def _events_with_counts(events: list[str], counts: dict[str, int]) -> str:
    return ", ".join(f"{e} ({counts.get(e, 0)} game-teams)" for e in events) or "none"


def check_roster_order_causes(con, name_column: str | None = None) -> None:
    _title(10, "why is roster order scrambled in some events?")
    if not _has_table(con, "roles"):
        print("no roles table in the cache; rebuild it with: python -m fearless_playbook.extract")
        return
    roles = con.execute("select * from roles").df()
    game_events = _load_game_events(con)
    events0, events1, ref_slots = reference_slots(roles, game_events)
    counts = game_teams_per_event(roles, game_events)
    print(f"10a. reference events (< {REF_MAX_SHARE:.0f}% of game-teams with 2+ off-slot players)")
    print(f"round 0 (Check 9 slots): {_events_with_counts(events0, counts)}")
    print(f"round 1 (final): {_events_with_counts(events1, counts)}")
    print(f"reference champions (>= {REF_MIN_PICKS} picks in the reference events): {len(ref_slots)}")
    if ref_slots.empty:
        print("no reference champions: every game-team counts as too few, nothing to compare")
    status = order_status(roles, ref_slots)
    print(f"\n10b. per event: ordered = >= {ORDERED_MIN_REF} reference players and at most "
          f"{ORDERED_MAX_OFF} off slot (low_n = fewer than {MIN_GAMES} game-teams)")
    print(ordered_by_event(status, game_events, events1).to_string(index=False))
    print("Reading: reference events are ordered by construction, so only the other events say "
          "something. A low pct_ordered with a low pct_too_few means a scrambled roster, a high "
          "pct_too_few means we cannot tell.")
    names, name_note = _load_names(con, name_column)
    games = con.execute("select game_id, series_id, game_number from games").df()
    flags = roster_flags(roles, games, names)
    print(f"\n10c. causes, per event, for unordered game-teams and (baseline) ordered ones; {name_note}")
    print(cause_shares(status, flags, game_events).round(1).to_string(index=False))
    print("Reading: shares overlap and do not add up to 100%. A cause is only interesting when the "
          "unordered rows are clearly above the baseline rows: a random order is sorted by chance "
          "about 1 time in 120, and a stable roster file repeats the previous game in any event. "
          "pct_same_as_previous uses n_with_previous (game-teams with an earlier game) as base.")
    stability = team_event_stability(roles, ref_slots, status, game_events)
    print(f"\n10d. team-events (team x event, not 'unknown') with >= {STABLE_MIN_GAMES} unordered "
          f"game-teams: {stability['team_events']}")
    if stability["team_events"]:
        print(f"stable (five distinct slot roles, each the most frequent role of its slot in >= "
              f"{STABLE_SHARE:.0%} of that slot's games): {stability['stable']} of "
              f"{stability['team_events']} ({stability['share']:.1%})")
    print("Reading: a high share means unordered teams still keep a fixed slot-to-role mapping, so "
          "the order may be a different but stable convention; a low share means the order is "
          "really arbitrary. Few team-events means a coarse share.")


def make_folds(series_ids, k: int = FOLDS, seed: int = SEED) -> dict[str, int]:
    """Fold of each series: the sorted unique ids are shuffled with a seeded generator and the
    fold is the position modulo k, so a series is never in two folds."""
    shuffled = sorted(set(series_ids))
    np.random.default_rng(seed).shuffle(shuffled)
    return {series_id: i % k for i, series_id in enumerate(shuffled)}


def scramble_slots(held_out: pd.DataFrame, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply one random slot permutation per (series_id, team_id), the same for all its games.

    Returns the frame with shuffled slots and the truth (series_id, game_id, team_id, player_id,
    true_role), found by mapping the shuffled slot back through the permutation."""
    rng = np.random.default_rng(seed)
    keys = sorted(set(zip(held_out["series_id"], held_out["team_id"])))
    perms = {key: rng.permutation(5) for key in keys}
    inverse = {key: np.argsort(perm) for key, perm in perms.items()}
    scrambled = held_out.copy()
    rows = list(zip(held_out["series_id"], held_out["team_id"], held_out["slot"]))
    scrambled["slot"] = [int(perms[(s, t)][slot]) for s, t, slot in rows]
    shuffled = zip(scrambled["series_id"], scrambled["team_id"], scrambled["slot"])
    truth = scrambled[["series_id"] + ROW_KEY].copy()
    truth["true_role"] = [int(inverse[(s, t)][slot]) for s, t, slot in shuffled]
    return scrambled, truth


def validate_fold(ordered_train: pd.DataFrame, held_out: pd.DataFrame, rounds: int,
                  seed: int = SEED) -> pd.DataFrame:
    """Infer the roles of the scrambled held-out game-teams from the training folds only.

    One row per inferred player: series_id, game_id, team_id, player_id, true_role, role_idx,
    margin, role_confidence, role_method, correct, games (held-out game-teams of its team in the
    series) and has_prior (the player has an own prior in the training folds)."""
    scrambled, truth = scramble_slots(held_out, seed)
    inferred = infer_roles(ordered_train, scrambled, rounds)
    out = truth.merge(inferred, on=ROW_KEY)
    out["correct"] = out["role_idx"] == out["true_role"]
    games = held_out.groupby(["series_id", "team_id"])["game_id"].nunique().rename("games")
    out = out.merge(games.reset_index(), on=["series_id", "team_id"])
    out["has_prior"] = out["player_id"].isin(player_priors(ordered_train).index)
    return out


GROUPS = {"games": ["1", "2", "3+"], "role_confidence": ["high", "medium", "low"],
          "has_prior": [True, False]}


def _group_values(results: pd.DataFrame, by: str | None) -> pd.Series:
    if by is None:
        return pd.Series("all", index=results.index)
    if by == "games":
        return results["games"].clip(upper=3).map({1: "1", 2: "2", 3: "3+"})
    return results[by]


def accuracy_table(results: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Player-level and team-level (all five correct) accuracy in percent with the counts.

    `by` is None (overall), 'games' (1, 2, 3+), 'role_confidence' or 'has_prior'. A game-team
    counts in the group of its games or confidence. has_prior is per player, so it has no
    team-level figures. low_n flags fewer than MIN_GAMES game-teams (players for has_prior)."""
    columns = ["group", "player_acc", "n_players", "team_acc", "n_teams", "low_n"]
    if results.empty:
        return pd.DataFrame(columns=columns)
    table = results.assign(group=_group_values(results, by))
    table["team_correct"] = table.groupby(GAME_TEAM)["correct"].transform("all")
    rows = []
    for group in GROUPS.get(by, ["all"]):
        sub = table[table["group"] == group]
        if sub.empty:
            continue
        teams = sub.drop_duplicates(GAME_TEAM)
        per_player = by == "has_prior"
        n_teams = float("nan") if per_player else len(teams)
        rows.append({"group": group, "player_acc": round(sub["correct"].mean() * 100, 1),
                     "n_players": len(sub),
                     "team_acc": float("nan") if per_player else round(
                         teams["team_correct"].mean() * 100, 1),
                     "n_teams": n_teams,
                     "low_n": (len(sub) if per_player else len(teams)) < MIN_GAMES})
    return pd.DataFrame(rows, columns=columns)


def suggest_thresholds(results: pd.DataFrame, min_teams: int = THRESHOLD_MIN_TEAMS) -> dict:
    """The smallest margin m such that game-teams with margin >= m reach the team-level accuracy
    target (TARGET_HIGH for 'high', TARGET_MEDIUM for 'medium'), resting on at least min_teams
    game-teams. None when no margin qualifies. Printed only; the constants are not changed."""
    teams = results.assign(team_correct=results.groupby(GAME_TEAM)["correct"].transform("all"))
    teams = teams.drop_duplicates(GAME_TEAM)
    margins, correct = teams["margin"].to_numpy(float), teams["team_correct"].to_numpy(bool)
    out = {}
    for name, target in (("high", TARGET_HIGH), ("medium", TARGET_MEDIUM)):
        out[name] = None
        for m in np.unique(margins):
            chosen = margins >= m
            if chosen.sum() < min_teams:
                break
            if correct[chosen].mean() >= target:
                out[name] = float(m)
                break
    return out


def unit_margins(results: pd.DataFrame) -> pd.Series:
    """Margins per inference unit: a series-team counts once, an inferred game-team once."""
    by_series = results["role_method"] == "inferred_series"
    keys = np.where(by_series, results["series_id"].astype(str), results["game_id"].astype(str))
    units = results.assign(unit=pd.Series(keys, index=results.index) + "/" + results["team_id"].astype(str))
    return units.drop_duplicates("unit")["margin"]


def run_validation(ordered: pd.DataFrame, rounds: int, k: int = FOLDS) -> pd.DataFrame:
    """Held-out results over all folds; each fold is inferred from the other folds only."""
    folds = ordered["series_id"].map(make_folds(ordered["series_id"].unique(), k))
    parts = [validate_fold(ordered[folds != f], ordered[folds == f], rounds) for f in range(k)
             if (folds == f).any()]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def _load_ordered(con) -> pd.DataFrame | None:
    """Ordered game-teams (role_method slot_order) with their series_id, or None when the cache
    has no roles table or an old roles table without role_method."""
    if not _has_table(con, "roles"):
        return None
    columns = {r[0] for r in con.execute(
        "select column_name from information_schema.columns where table_name = 'roles'").fetchall()}
    if "role_method" not in columns:
        return None
    ordered = con.execute(
        "select r.game_id, r.team_id, r.player_id, r.slot, r.champion, g.series_id from roles r "
        "left join games g using (game_id) where r.role_method = 'slot_order'").df()
    return ordered.dropna(subset=["series_id"]).reset_index(drop=True)


def _print_accuracy(title: str, results: pd.DataFrame, by: str | None) -> None:
    print(f"\n{title}")
    print(accuracy_table(results, by).to_string(index=False))


def check_role_inference(con) -> None:
    _title(11, "role inference validated on ordered game-teams (5-fold by series)")
    ordered = _load_ordered(con)
    if ordered is None:
        print("no roles table with role_method in the cache; rebuild it with: "
              "python -m fearless_playbook.extract")
        return
    if ordered.empty:
        print("no ordered game-teams with a series: nothing to validate")
        return
    full = run_validation(ordered, SELF_TRAIN_ROUNDS)
    pass1 = run_validation(ordered, 0)
    if full.empty:
        print("no held-out game-team could be inferred (rosters are incomplete)")
        return
    print(f"{ordered['series_id'].nunique()} series, {len(ordered.drop_duplicates(GAME_TEAM))} "
          f"ordered game-teams, {FOLDS} folds (seed {SEED}); each fold uses reference counts and "
          f"player priors from the other folds only; low_n = fewer than {MIN_GAMES} game-teams")
    _print_accuracy("11a. overall, full pipeline (pass 1 plus self-training)", full, None)
    _print_accuracy("11a'. overall, pass 1 only (my addition, shows what self-training adds)",
                    pass1, None)
    _print_accuracy("11b. by number of games of the team in the series (full pipeline)", full, "games")
    _print_accuracy("11c. by confidence level (full pipeline)", full, "role_confidence")
    jungle = full[full["true_role"] == 1]
    print("\n11d. jungle alone (full pipeline); team_acc is not meaningful here")
    print(accuracy_table(jungle, None)[["player_acc", "n_players", "low_n"]].to_string(index=False))
    _print_accuracy("11e. by player prior (my addition): has_prior = own prior from >= 3 ordered "
                    "game-teams in the training folds", full, "has_prior")
    margins = unit_margins(full)
    quantiles = margins.quantile([0, 0.1, 0.25, 0.5, 0.75, 0.9, 1]).round(2)
    print(f"\n11f. margin distribution over {len(margins)} units (natural-log units): "
          + "  ".join(f"{n} {v}" for n, v in zip(
              ["min", "p10", "p25", "median", "p75", "p90", "max"], quantiles)))
    suggested = suggest_thresholds(full)
    print(f"current thresholds: high >= {HIGH_MARGIN}, medium >= {MEDIUM_MARGIN}. Suggested from "
          f"these results (smallest margin with team accuracy >= {TARGET_HIGH:.0%} / "
          f"{TARGET_MEDIUM:.0%}, at least {THRESHOLD_MIN_TEAMS} game-teams): "
          f"high {suggested['high']}, medium {suggested['medium']}. The accuracy targets are my "
          "proposal; the thresholds are not changed until you confirm.")
    print("Note: accuracy is optimistic. The held-out games are ordered, so they have at least 4 "
          "known champions, and the ordered classification used all series. Held-out players are "
          "more likely to have 3+ prior games than players in scrambled events. The slot "
          "permutation cannot change the result (inference works by player_id) and is a leak guard.")


def by_role(roles: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Roles rows for Check 9: `slot` holds the role index 0 to 4 (from roles.role). Game-teams
    with a null role are left out; returns the rows and the number of game-teams skipped."""
    unassigned = roles["role"].isna().groupby([roles["game_id"], roles["team_id"]]).transform("any")
    skipped = len(roles[unassigned].drop_duplicates(GAME_TEAM))
    out = roles[~unassigned].copy()
    out["slot"] = out["role"].map(ROLE_INDEX).astype(int)
    return out, skipped


def usable_share(roles: pd.DataFrame) -> tuple[int, int, pd.DataFrame]:
    """Roles rows with role_usable: (usable rows, all rows, a table of rows and usable rows per
    role_method and role_confidence). Rows without a role are counted, as not usable."""
    keys = pd.DataFrame({"role_method": roles["role_method"].astype(object).fillna("none"),
                         "role_confidence": roles["role_confidence"].astype(object).fillna("-"),
                         "usable": roles["role_usable"].astype(bool)})
    split = keys.groupby(["role_method", "role_confidence"]).agg(
        rows=("usable", "size"), usable=("usable", "sum")).reset_index()
    return int(keys["usable"].sum()), len(keys), split


def print_usable_share(roles: pd.DataFrame) -> None:
    if not {"role_usable", "role_method", "role_confidence"} <= set(roles.columns):
        print("no role_usable column in the cache; rebuild it with: "
              "python -m fearless_playbook.extract")
        return
    usable, total, split = usable_share(roles)
    share = f"{usable / total:.1%}" if total else "n/a"
    print(f"usable role rows: {usable} of {total} ({share})")
    print(split.to_string(index=False))


def check_role_consistency(con) -> None:
    _title(9, "role consistency: does each champion keep to one role?")
    columns = ({r[0] for r in con.execute("select column_name from information_schema.columns "
                                          "where table_name = 'roles'").fetchall()}
               if _has_table(con, "roles") else set())
    if "role" not in columns:
        print("no roles table with a role column in the cache; rebuild it with: "
              "python -m fearless_playbook.extract")
        return
    all_roles = con.execute("select * from roles").df()
    roles, skipped = by_role(all_roles)
    game_events = con.execute("select g.game_id, coalesce(s.event, 'unknown') as event "
                              "from games g left join series s using (series_id)").df()
    print_usable_share(all_roles)
    print(f"roles come from roles.role; game-teams skipped for a null role: {skipped}")
    slots = champion_slots(roles)
    share = in_slot_share(roles, slots)
    print(f"9a. picks in the champion's modal role: {share['share']:.1%} "
          f"({share['in_modal_slot']} of {share['picks']} picks, {share['champions']} champions "
          f"with >= {MIN_PICKS} picks)")
    teams = off_slot_per_team(roles, slots)
    print("\n9b. off-role players per game-team")
    print(off_slot_distribution(teams).rename(columns={"off_slot": "off_role"}).to_string(index=False))
    print(f"game-teams: {len(teams)}; with a qualifying champion for all 5 players: "
          f"{int(teams['full_coverage'].sum())}")
    print(f"\n9c. per event: share of game-teams with 2 or more off-role players "
          f"(low_n = fewer than {MIN_GAMES} game-teams)")
    print(off_slot_by_event(teams, game_events).to_string(index=False))
    flex = flex_champions(slots)
    print(f"\n9d. champions with role_share < {FLEX_SHARE} (up to 10), picks per role 0 to 4")
    print(flex.round({"role_share": 3}).to_string(index=False) if len(flex) else "none")
    print("Reading: inferred roles are built from the same champion statistics, so this check is "
          "partly circular and will look consistent by construction; Check 11 is the real test. "
          "9a is optimistic by design. A high 9c share in an event means roles there are doubtful "
          "(ordered game-teams keep slot order, so only inferred roles can disagree). Players "
          "without a qualifying champion are not counted, so check the coverage line.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--teams", nargs="*", default=["Cloud9"],
                    help="team name fragments for the bridge check (use Cloud9 plus two others)")
    ap.add_argument("--name-column", help="column of the rosters table with the player name")
    args = ap.parse_args()
    con = _connect(args.cache)
    check_draft_order(con)
    check_fearless(con)
    check_roles(con)
    check_game_end(con)
    check_net_worth(con)
    check_series_counts(con)
    check_bridge_samples(con, args.teams)
    check_roles_verified(con)
    check_role_consistency(con)
    check_roster_order_causes(con, args.name_column)
    check_role_inference(con)


if __name__ == "__main__":
    main()
