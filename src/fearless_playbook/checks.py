"""Week-1 data checks. Run after building the cache:

    python -m fearless_playbook.checks                       # all checks
    python -m fearless_playbook.checks --teams Cloud9 T1 G2  # choose bridge teams

Each check prints plain numbers you can paste into the Technical Design doc.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

from .config import cache_path
from .extract import ROLE_BY_SLOT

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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--teams", nargs="*", default=["Cloud9"],
                    help="team name fragments for the bridge check (use Cloud9 plus two others)")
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


if __name__ == "__main__":
    main()
