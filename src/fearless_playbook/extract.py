"""Stream GRID League of Legends feeds into a local DuckDB cache.

The cache holds derived data, so it is git-ignored and must never be committed
or published. Only aggregates (built later) may leave the machine.

Usage:
    python -m fearless_playbook.extract            # all valid LoL series
    python -m fearless_playbook.extract --limit 5  # quick smoke test
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Iterator

import duckdb
import pandas as pd
import zstandard

from .config import cache_path, data_dir
from .roles import ROLE_BY_SLOT, assign_roles, role_report

# GRID event type -> short kind stored in the cache.
EVENT_KINDS = {
    # Some feeds emit only the generic event, others only the typed drake events,
    # and some emit both for the same kill. They are merged into one 'dragon' kind.
    "player-completed-slayDragon": "dragon",
    "player-completed-slayOceanDrake": "dragon",
    "player-completed-slayHextechDrake": "dragon",
    "player-completed-slayMountainDrake": "dragon",
    "player-completed-slayCloudDrake": "dragon",
    "player-completed-slayInfernalDrake": "dragon",
    "player-completed-slayChemtechDrake": "dragon",
    "player-completed-slayElderDragon": "elder",
    "player-completed-slayBaron": "baron",
    "player-completed-slayRiftHerald": "herald",
    "player-completed-slayVoidGrub": "grub",
    "player-completed-slayThornboundAtakhan": "atakhan",
    "player-completed-slayRiftScuttlerTop": "scuttler",
    "player-completed-slayRiftScuttlerBot": "scuttler",
    "player-destroyed-tower": "tower",
    "player-killed-player": "kill",
}
DRAFT_TYPES = {"team-picked-character", "team-banned-character"}

# Only the jungle slot is verified (see verify_jungle); ROLE_BY_SLOT lives in roles.py.
JUNGLE_SLOT = 1
EARLY_SECONDS = 600
GAME_TEAM = ["game_id", "team_id"]

# Game-clock seconds (10:00, 15:00, 20:00) at which each team's net worth is sampled (B4 spike).
NW_MARKS = (600, 900, 1200)
TEAM_NW_COLUMNS = ["game_id", "team_id", "clock_s", "net_worth", "mark"]

# Where a game's date came from, best first; the last is a proxy, not a date.
ORDER_SOURCES = ["started_at", "scheduled_start", "series_id_fallback"]


def iter_envelopes(path: Path) -> Iterator[dict]:
    """Yield one envelope per line without loading the whole file."""
    with zstandard.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def current_game(series_state: dict | None) -> tuple[str | None, int | None]:
    """The game an event belongs to: the one with the highest sequence number."""
    games = (series_state or {}).get("games") or []
    if not games:
        return None, None
    g = max(games, key=lambda x: x.get("sequenceNumber") or 0)
    clock = (g.get("clock") or {}).get("currentSeconds")
    return g.get("id"), clock


def player_champions(series_state: dict | None) -> dict[str, dict[str, str]]:
    """{game_id: {player_id: champion}} from games[].teams[].players[].character.name."""
    out: dict[str, dict[str, str]] = {}
    for g in (series_state or {}).get("games") or []:
        for team in g.get("teams") or []:
            for p in team.get("players") or []:
                name = (p.get("character") or {}).get("name")
                if p.get("id") is not None and name:
                    out.setdefault(g["id"], {})[str(p["id"])] = name
    return out


def team_networths(series_state: dict | None) -> tuple[str | None, int | None, dict[str, float]]:
    """(game_id, clock_s, {team_id: netWorth}) of the current game from games[].teams[].netWorth.

    The current game is the one with the highest sequence number. Teams without a netWorth are
    left out. Player-level netWorth (teams[].players[]) is never read.
    """
    game_id, clock = current_game(series_state)
    if game_id is None or clock is None:
        return None, None, {}
    current = max(series_state["games"], key=lambda x: x.get("sequenceNumber") or 0)
    worth = {str(t["id"]): t["netWorth"] for t in current.get("teams") or []
             if t.get("id") is not None and t.get("netWorth") is not None}
    return game_id, int(clock), worth


def update_nw_samples(samples: dict[tuple[str, int], list[dict]], state: dict | None) -> None:
    """Add team net worth rows to samples, keyed by (game_id, mark).

    For each mark, the first state at or after it that carries a team netWorth wins; later states
    are ignored. The row keeps the real clock_s of that state, however late it is.
    """
    game_id, clock, worth = team_networths(state)
    if not worth:
        return
    for mark in NW_MARKS:
        if clock >= mark and (game_id, mark) not in samples:
            samples[(game_id, mark)] = [
                {"game_id": game_id, "team_id": team, "clock_s": clock, "net_worth": value,
                 "mark": mark} for team, value in worth.items()]


def parse_feed(path: Path, series_id: str
               ) -> tuple[list[dict], list[dict], dict[str, int], dict[str, dict[str, str]],
                          list[dict]]:
    """Return (draft rows, event rows, {game_id: length_seconds},
    {game_id: {player_id: champion}}, team net worth rows)."""
    drafts: dict[tuple, dict] = {}
    events: dict[tuple, dict] = {}
    lengths: dict[str, int] = {}
    champions: dict[str, dict[str, str]] = {}
    nw_samples: dict[tuple[str, int], list[dict]] = {}

    for env in iter_envelopes(path):
        env_seq = env.get("sequenceNumber")
        update_nw_samples(nw_samples, env.get("seriesState"))
        for e in env.get("events", []):
            update_nw_samples(nw_samples, e.get("seriesState"))
            t = e.get("type", "")

            if t in DRAFT_TYPES:
                for g in (e.get("seriesStateDelta") or {}).get("games", []):
                    for da in g.get("draftActions", []):
                        key = (g["id"], da["sequenceNumber"])
                        drafts[key] = {
                            "series_id": series_id,
                            "game_id": g["id"],
                            "seq": da["sequenceNumber"],
                            "kind": da["type"],  # 'ban' or 'pick'
                            "team_id": (da.get("drafter") or {}).get("id"),
                            "champion": (da.get("draftable") or {}).get("name"),
                        }

            elif t in EVENT_KINDS:
                game_id, clock = current_game(e.get("seriesState"))
                if game_id is None or clock is None:
                    continue
                actor = e.get("actor") or {}
                st = actor.get("state") or {}
                gm = st.get("game") or {}
                pos = gm.get("position") or {}
                target = e.get("target") or {}
                kind = EVENT_KINDS[t]
                subtype = t.replace("player-completed-slay", "") if kind in ("dragon", "elder") else None
                if subtype == "Dragon":
                    subtype = None  # generic event carries no drake type
                if kind == "dragon":
                    key = (game_id, "dragon", int(clock), actor.get("id"))
                    if key in events and events[key]["subtype"] and not subtype:
                        continue  # keep the typed record over the generic one
                else:
                    key = (game_id, env_seq, t, actor.get("id"), target.get("id"))
                events[key] = {
                    "series_id": series_id,
                    "game_id": game_id,
                    "clock_s": int(clock),
                    "kind": kind,
                    "subtype": subtype,
                    "team_id": st.get("teamId"),
                    "side": st.get("side"),
                    "player_id": actor.get("id"),
                    "target_id": target.get("id"),
                    "x": pos.get("x"),
                    "y": pos.get("y"),
                    "net_worth": gm.get("netWorth"),
                }

            elif t == "series-ended-game":
                for g in (e.get("seriesState") or {}).get("games", []):
                    clock = (g.get("clock") or {}).get("currentSeconds")
                    if g.get("finished") and clock is not None:
                        lengths[g["id"]] = max(int(clock), lengths.get(g["id"], 0))
                for gid, players in player_champions(e.get("seriesState")).items():
                    champions.setdefault(gid, {}).update(players)

    team_nw = [row for rows in nw_samples.values() for row in rows]
    return list(drafts.values()), list(events.values()), lengths, champions, team_nw


def load_meta(root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    games = pd.read_csv(root / "meta" / "games.csv", dtype={"series_id": str, "team1_id": str,
                        "team2_id": str, "winner_team_id": str})
    games = games[games["title"] == "lol"].copy()
    games["session_valid"] = games["session_valid"].astype(str).str.lower() == "true"
    rosters = pd.read_csv(root / "meta" / "rosters.csv", dtype={"series_id": str, "team_id": str,
                          "player_id": str})
    rosters = rosters[rosters["title"] == "lol"].copy()
    series = pd.read_csv(root / "lol" / "series.csv", dtype={"series_id": str})
    return games, rosters, series


def draft_counts(drafts: pd.DataFrame) -> pd.DataFrame:
    """Picks and bans per game: columns game_id, pick_count, ban_count."""
    if drafts.empty:
        return pd.DataFrame(columns=["game_id", "pick_count", "ban_count"])
    counts = drafts.groupby(["game_id", "kind"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=["pick", "ban"], fill_value=0)
    counts.columns = ["pick_count", "ban_count"]
    return counts.reset_index()


def add_phase(drafts: pd.DataFrame) -> pd.DataFrame:
    """Add phase 1 or 2 to each draft action; row order and index are kept.

    An action is phase 2 when at least 6 picks come before it in seq order within its game.
    Bans are never counted, so missed bans do not shift the phases.
    """
    out = drafts.copy()
    if out.empty:
        out["phase"] = pd.Series(dtype=int)
        return out
    work = drafts.reset_index(drop=True)
    work["is_pick"] = (work["kind"] == "pick").astype(int)
    work = work.sort_values(["game_id", "seq"], kind="stable")
    picks_before = work.groupby("game_id")["is_pick"].cumsum() - work["is_pick"]
    out["phase"] = (1 + (picks_before >= 6)).sort_index().astype(int).to_numpy()
    return out


def scuttler_counts(rosters: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Roster rows with `scuttlers`: scuttler kills before EARLY_SECONDS (0 when none).

    Events are counted per (game_id, player_id) first, then joined, so a repeated
    roster row cannot multiply the count. The roster's team_id is used, not the event's.
    """
    out = rosters.copy()
    if events.empty:
        out["scuttlers"] = 0
        return out
    early = events[(events["kind"] == "scuttler") & (events["clock_s"] < EARLY_SECONDS)]
    counts = early.groupby(["game_id", "player_id"]).size().rename("scuttlers").reset_index()
    out = out.merge(counts, on=["game_id", "player_id"], how="left")
    out["scuttlers"] = out["scuttlers"].fillna(0).astype(int)
    return out


def verify_jungle(counts: pd.DataFrame) -> pd.Series:
    """jungle_verified per (game_id, team_id) from the output of scuttler_counts.

    True when slot 1 has the unique highest count, False when another slot does.
    <NA> when all counts are 0, the top count is tied, or the team has fewer than 5 players.
    """
    team = counts.groupby(GAME_TEAM)
    top = team["scuttlers"].transform("max")
    leaders = counts[(counts["scuttlers"] == top) & (top > 0)]
    leaders = leaders[leaders.groupby(GAME_TEAM)["slot"].transform("size") == 1]
    size = team.size()
    verdict = (leaders.set_index(GAME_TEAM)["slot"] == JUNGLE_SLOT).reindex(size.index)
    return verdict.astype("boolean").mask(size != 5, pd.NA)


def champions_frame(champions: dict[str, dict[str, str]]) -> pd.DataFrame:
    """Flatten {game_id: {player_id: champion}} to columns game_id, player_id, champion."""
    rows = [(g, p, c) for g, players in champions.items() for p, c in players.items()]
    return pd.DataFrame(rows, columns=["game_id", "player_id", "champion"])


def build_roles(rosters: pd.DataFrame, events: pd.DataFrame,
                champions: dict[str, dict[str, str]] | None = None) -> pd.DataFrame:
    """The roles table: one row per roster player with role_by_slot, jungle_verified, champion.

    jungle_verified is a game-team value repeated on the team's rows. champion is the
    player's champion in that game (null when the feed does not carry it). player_name is
    carried when the roster file has it.
    """
    counts = scuttler_counts(rosters, events)
    verified = verify_jungle(counts).rename("jungle_verified").reset_index()
    named = ["player_name"] if "player_name" in counts.columns else []
    roles = counts[GAME_TEAM + ["player_id", "slot"] + named].copy()
    roles["role_by_slot"] = roles["slot"].map(ROLE_BY_SLOT)
    roles = roles.merge(verified, on=GAME_TEAM, how="left")
    picked = champions_frame(champions or {}).drop_duplicates(["game_id", "player_id"])
    return roles.merge(picked, on=["game_id", "player_id"], how="left")


def clean_games(games: pd.DataFrame, drafts: pd.DataFrame,
                skipped_series: set[str] = frozenset()) -> tuple[pd.DataFrame, dict[str, int]]:
    """Keep valid sessions with exactly 10 picks; add ban_count. Each dropped game is counted once.

    Reasons are checked in order: invalid session, unparsed feed, fewer than 10 picks,
    more than 10 picks. The number of bans is not restricted (missed bans are legitimate).
    """
    dropped = {"invalid_session": int((~games["session_valid"]).sum())}
    games = games[games["session_valid"]]
    skipped = games["series_id"].isin(skipped_series)
    dropped["feed_skipped"] = int(skipped.sum())
    games = games[~skipped].merge(draft_counts(drafts), on="game_id", how="left")
    games[["pick_count", "ban_count"]] = games[["pick_count", "ban_count"]].fillna(0).astype(int)
    dropped["fewer_than_10_picks"] = int((games["pick_count"] < 10).sum())
    dropped["more_than_10_picks"] = int((games["pick_count"] > 10).sum())
    kept = games[games["pick_count"] == 10].drop(columns="pick_count")
    return kept.reset_index(drop=True), dropped


def add_game_order(games: pd.DataFrame, series: pd.DataFrame
                   ) -> tuple[pd.DataFrame, dict[str, int]]:
    """Add game_order (1 = oldest), event, league and stage; return (games, games per date source).

    Date: games.started_at, else the series' scheduled_start. Games with neither come first (so
    they never take a place in a recent window) in numeric series_id order, a proxy. Ties are
    broken by game_number, then game_id, so the order is stable. league is the event text before
    ' - '; a game without an event gets 'unknown' (as in checks.py).
    """
    out = games.merge(series[["series_id", "event", "stage", "scheduled_start"]],
                      on="series_id", how="left", validate="m:1")
    # ISO8601 reads each value on its own; the default guesses one format from the first value
    # and would turn differently written dates into missing ones.
    started = pd.to_datetime(out["started_at"], errors="coerce", utc=True, format="ISO8601")
    scheduled = pd.to_datetime(out["scheduled_start"], errors="coerce", utc=True, format="ISO8601")
    source = pd.Series(ORDER_SOURCES[2], index=out.index)
    source[scheduled.notna()] = ORDER_SOURCES[1]
    source[started.notna()] = ORDER_SOURCES[0]
    out["_when"] = started.fillna(scheduled)
    out["_series_num"] = pd.to_numeric(out["series_id"], errors="coerce")
    out["event"] = out["event"].fillna("unknown")
    out["league"] = out["event"].str.split(" - ", n=1).str[0].str.strip()
    keys = ["_when", "_series_num", "game_number", "game_id"]
    out = out.sort_values(keys, na_position="first").reset_index(drop=True)
    out["game_order"] = range(1, len(out) + 1)
    out = out.drop(columns=["_when", "_series_num", "scheduled_start"])
    return out, source.value_counts().reindex(ORDER_SOURCES, fill_value=0).to_dict()


def keep_games(df: pd.DataFrame, game_ids: set[str]) -> pd.DataFrame:
    """Keep only rows whose game_id is in game_ids (an empty frame is returned as is)."""
    if df.empty:
        return df
    return df[df["game_id"].isin(game_ids)].reset_index(drop=True)


def clean_rosters(rosters: pd.DataFrame, game_ids: set[str]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Keep roster rows of kept games, with slot 0 to 4 per team (file order).

    The roster file has no known substitute marker, so slots 5 and higher are dropped.
    """
    in_kept = rosters["game_id"].isin(game_ids)
    rosters = rosters[in_kept].copy()
    rosters["slot"] = rosters.groupby(["game_id", "team_id"]).cumcount()
    starters = rosters["slot"] < 5
    dropped = {"game_not_kept": int((~in_kept).sum()), "slot_5_or_higher": int((~starters).sum())}
    return rosters[starters].reset_index(drop=True), dropped


def parse_series(root: Path, todo: pd.DataFrame
                 ) -> tuple[list[dict], list[dict], dict[str, int], dict[str, dict[str, str]],
                            list[dict], set[str]]:
    """Parse every series file in todo; return drafts, events, lengths, champions, team net worth,
    skipped ids."""
    drafts, events, lengths, champions, team_nw, skipped = [], [], {}, {}, [], set()
    for i, row in enumerate(todo.itertuples(index=False), 1):
        try:
            d, ev, ln, ch, nw = parse_feed(root / row.file, str(row.series_id))
        except Exception as exc:  # keep going; reported at the end
            print(f"  ! skipped {row.series_id}: {exc}")
            skipped.add(str(row.series_id))
            continue
        drafts += d
        events += ev
        lengths.update(ln)
        champions.update(ch)
        team_nw += nw
        if i % 25 == 0 or i == len(todo):
            print(f"  {i}/{len(todo)} series parsed")
    return drafts, events, lengths, champions, team_nw, skipped


def write_cache(out: Path, tables: dict[str, pd.DataFrame]) -> None:
    """Write each DataFrame as a table in a fresh DuckDB file."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    con = duckdb.connect(str(out))
    for name, df in tables.items():
        con.register("df_" + name, df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM df_{name}")
    con.close()


def format_report(tables: dict[str, pd.DataFrame], games_dropped: dict[str, int],
                  rosters_dropped: dict[str, int], order_sources: dict[str, int] | None = None
                  ) -> str:
    """Short cleaning report: kept and dropped counts, and the games per game-order source."""
    lines = [f"games kept: {len(tables['games'])}", "games dropped:"]
    lines += [f"  {reason}: {n}" for reason, n in games_dropped.items()]
    if order_sources is not None:
        lines.append("game order source (series_id_fallback is a proxy, not a date):")
        lines += [f"  {source}: {n}" for source, n in order_sources.items()]
    lines += [f"draft rows kept: {len(tables['drafts'])}",
              f"event rows kept: {len(tables['events'])}",
              f"team_nw rows kept: {len(tables.get('team_nw', []))}",
              f"roster rows kept: {len(tables['rosters'])}", "roster rows dropped:"]
    lines += [f"  {reason}: {n}" for reason, n in rosters_dropped.items()]
    return "\n".join(lines)


def build_cache(limit: int | None = None, out: Path | None = None) -> Path:
    root = data_dir()
    if not (root / "lol" / "series.csv").exists():
        raise SystemExit(f"GRID data not found at {root}. Set STL_DATA_DIR to your local clone.")
    games, rosters, series = load_meta(root)
    valid_series = set(games.loc[games["session_valid"], "series_id"])
    todo = series[series["series_id"].isin(valid_series)]
    if limit:
        todo = todo.head(limit)
    todo_ids = set(todo["series_id"])

    drafts, events, lengths, champions, team_nw, skipped = parse_series(root, todo)
    drafts, events = pd.DataFrame(drafts), pd.DataFrame(events)
    team_nw = pd.DataFrame(team_nw, columns=TEAM_NW_COLUMNS)
    games, games_dropped = clean_games(games[games["series_id"].isin(todo_ids)], drafts, skipped)
    games, order_sources = add_game_order(games, series)
    games["length_s"] = games["game_id"].map(lengths)
    kept_ids = set(games["game_id"])
    rosters, rosters_dropped = clean_rosters(rosters[rosters["series_id"].isin(todo_ids)], kept_ids)
    events = keep_games(events, kept_ids)
    team_nw = keep_games(team_nw, kept_ids)
    series = series[series["series_id"].isin(todo_ids)]
    roles, margins = assign_roles(build_roles(rosters, events, champions), games, series)
    tables = {"games": games, "rosters": rosters, "series": series,
              "drafts": add_phase(keep_games(drafts, kept_ids)), "events": events, "roles": roles,
              "team_nw": team_nw}

    out = out or cache_path()
    write_cache(out, tables)
    print(f"cache written: {out}")
    print(format_report(tables, games_dropped, rosters_dropped, order_sources))
    print(role_report(roles, margins))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, help="only parse the first N valid series")
    ap.add_argument("--out", type=Path, help="override cache path")
    args = ap.parse_args()
    build_cache(args.limit, args.out)


if __name__ == "__main__":
    main()
