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


def parse_feed(path: Path, series_id: str) -> tuple[list[dict], list[dict], dict[str, int]]:
    """Return (draft rows, event rows, {game_id: length_seconds}) for one series file."""
    drafts: dict[tuple, dict] = {}
    events: dict[tuple, dict] = {}
    lengths: dict[str, int] = {}

    for env in iter_envelopes(path):
        env_seq = env.get("sequenceNumber")
        for e in env.get("events", []):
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

    return list(drafts.values()), list(events.values()), lengths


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


def build_cache(limit: int | None = None, out: Path | None = None) -> Path:
    root = data_dir()
    if not (root / "lol" / "series.csv").exists():
        raise SystemExit(f"GRID data not found at {root}. Set STL_DATA_DIR to your local clone.")
    games, rosters, series = load_meta(root)
    valid_series = set(games.loc[games["session_valid"], "series_id"])
    todo = series[series["series_id"].isin(valid_series)]
    if limit:
        todo = todo.head(limit)

    all_drafts, all_events, all_lengths = [], [], {}
    for i, row in enumerate(todo.itertuples(index=False), 1):
        path = root / row.file
        try:
            d, ev, ln = parse_feed(path, str(row.series_id))
        except Exception as exc:  # keep going; report at the end
            print(f"  ! skipped {row.series_id}: {exc}")
            continue
        all_drafts += d
        all_events += ev
        all_lengths.update(ln)
        if i % 25 == 0 or i == len(todo):
            print(f"  {i}/{len(todo)} series parsed")

    games = games[games["series_id"].isin(set(todo["series_id"]))].copy()
    games["length_s"] = games["game_id"].map(all_lengths)
    rosters = rosters[rosters["series_id"].isin(set(todo["series_id"]))].copy()
    rosters["slot"] = rosters.groupby(["game_id", "team_id"]).cumcount()

    out = out or cache_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    con = duckdb.connect(str(out))
    for name, df in {
        "games": games,
        "rosters": rosters,
        "series": series[series["series_id"].isin(set(todo["series_id"]))],
        "drafts": pd.DataFrame(all_drafts),
        "events": pd.DataFrame(all_events),
    }.items():
        con.register("df_" + name, df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM df_{name}")
    con.close()
    print(f"cache written: {out}  ({len(games)} games, {len(all_drafts)} draft actions, "
          f"{len(all_events)} events)")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, help="only parse the first N valid series")
    ap.add_argument("--out", type=Path, help="override cache path")
    args = ap.parse_args()
    build_cache(args.limit, args.out)


if __name__ == "__main__":
    main()
