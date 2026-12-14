"""B4 spike report: is team net worth (gold) at 10:00, 15:00 and 20:00 reliable enough for a lead metric?

Aggregates only: counts, shares and percentiles, nothing per game. Pure function `team_nw_report`
on the `team_nw` and `games` tables; run it on the cache with:

    python -m fearless_playbook.team_nw_report
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .config import cache_path
from .extract import NW_MARKS

LEAD_MARK = 900  # the mark a gold_lead_15 would use
LATE_SECONDS = 30  # a reading more than this far past its mark is counted as late
# Gate (BACKLOG B4: coverage at least 95% and values vary). The 95% for "values vary" (non-zero
# and changed between 600 and 900) is a proposal; BACKLOG gives no number for it.
COVERAGE_MIN = 0.95
VARY_MIN = 0.95


def _share(count: int, n: int) -> float | None:
    return count / n if n else None


def _both_values(team_nw: pd.DataFrame, games: pd.DataFrame, mark: int) -> pd.DataFrame:
    """Per game longer than `mark`: columns game_id, v1, v2 (NaN when that team has no reading)."""
    eligible = games[games["length_s"] > mark]
    rows = team_nw[(team_nw["mark"] == mark) & team_nw["net_worth"].notna()]
    lookup = dict(zip(zip(rows["game_id"], rows["team_id"]), rows["net_worth"]))
    out = pd.DataFrame({"game_id": eligible["game_id"]})
    for col, team in (("v1", "team1_id"), ("v2", "team2_id")):
        out[col] = pd.Series([lookup.get(key) for key in zip(eligible["game_id"], eligible[team])],
                             index=eligible.index, dtype=float)
    return out


def _mark_stats(team_nw: pd.DataFrame, games: pd.DataFrame, mark: int) -> tuple[dict, pd.DataFrame]:
    """Coverage numbers for one mark, and the per-game values they came from."""
    values = _both_values(team_nw, games, mark)
    both = values.dropna(subset=["v1", "v2"])
    nonzero = both[(both["v1"] != 0) & (both["v2"] != 0)]
    late = team_nw[(team_nw["mark"] == mark) & (team_nw["clock_s"] - mark > LATE_SECONDS)
                   & team_nw["game_id"].isin(values["game_id"])]
    n = len(values)
    stats = {"games": n, "both": len(both), "both_share": _share(len(both), n),
             "nonzero": len(nonzero), "nonzero_share": _share(len(nonzero), n),
             "late": int(late["game_id"].nunique())}
    return stats, both


def _changed(early: pd.DataFrame, late: pd.DataFrame) -> dict:
    """Games with both teams read at both marks: how many have both teams' values different."""
    pair = early.merge(late, on="game_id", suffixes=("_a", "_b"))
    moved = pair[(pair["v1_a"] != pair["v1_b"]) & (pair["v2_a"] != pair["v2_b"])]
    return {"n": len(pair), "changed": len(moved), "share": _share(len(moved), len(pair))}


def _lead(both: pd.DataFrame) -> dict:
    """Team minus opponent at the lead mark, seen from both teams (so the median is 0 by
    construction); `median_abs` is the typical size of a lead."""
    diff = both["v1"] - both["v2"]
    signed = pd.concat([diff, -diff])
    stats = {"n": len(diff), "median": None, "p5": None, "p95": None, "median_abs": None}
    if len(diff):
        stats.update(median=float(signed.median()), p5=float(signed.quantile(0.05)),
                     p95=float(signed.quantile(0.95)), median_abs=float(diff.abs().median()))
    return stats


def team_nw_report(team_nw: pd.DataFrame, games: pd.DataFrame) -> dict:
    """Aggregates for the B4 decision. `games` needs game_id, team1_id, team2_id, length_s.

    The denominator of each mark is the kept games longer than the mark. Marks with no
    reading at all report 0 games covered.
    """
    marks, both_by_mark = {}, {}
    for mark in NW_MARKS:
        marks[mark], both_by_mark[mark] = _mark_stats(team_nw, games, mark)
    changed = _changed(both_by_mark[NW_MARKS[0]], both_by_mark[LEAD_MARK])
    lead = marks[LEAD_MARK]
    ok = (lead["both_share"] is not None and lead["both_share"] >= COVERAGE_MIN
          and lead["nonzero_share"] >= VARY_MIN
          and changed["share"] is not None and changed["share"] >= VARY_MIN)
    return {"marks": marks, "changed_600_900": changed, "lead_900": _lead(both_by_mark[LEAD_MARK]),
            "gate": {"coverage_min": COVERAGE_MIN, "vary_min": VARY_MIN, "passed": bool(ok)}}


def _pct(share: float | None) -> str:
    return "n/a" if share is None else f"{share:.1%}"


def print_report(report: dict) -> None:
    """Print the aggregates and the gate result."""
    print("Team net worth (gold) report. Denominator: kept games longer than the mark.")
    for mark, s in report["marks"].items():
        print(f"\nmark {mark} s ({mark // 60}:00): {s['games']} games")
        if s["both"] == 0:
            print("  0% coverage: no game has a team net worth reading for both teams")
        print(f"  both teams read: {s['both']} ({_pct(s['both_share'])})")
        print(f"  both teams read and non-zero: {s['nonzero']} ({_pct(s['nonzero_share'])})")
        print(f"  readings more than {LATE_SECONDS} s late: {s['late']} games")
    ch = report["changed_600_900"]
    print(f"\n900 s value differs from 600 s (both teams, not frozen): "
          f"{ch['changed']} of {ch['n']} games ({_pct(ch['share'])})")
    ld = report["lead_900"]
    print(f"gold lead at 900 s, team minus opponent (n = {ld['n']} games, both sides counted): "
          f"median {ld['median']}, 5th pct {ld['p5']}, 95th pct {ld['p95']}, "
          f"median absolute lead {ld['median_abs']}")
    gate = report["gate"]
    print(f"\ngate: 900 s coverage >= {gate['coverage_min']:.0%}, non-zero >= {gate['vary_min']:.0%}, "
          f"changed >= {gate['vary_min']:.0%} (the variation numbers are a proposal)")
    print("decision:", "PASS: add gold_lead_15 to the macro metrics" if gate["passed"]
          else "FAIL: keep the kills and towers lead as the early-game measure")


def main() -> None:
    import duckdb

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path)
    args = ap.parse_args()
    path = args.cache or cache_path()
    if not path.exists():
        raise SystemExit(f"No cache at {path}. Run: python -m fearless_playbook.extract")
    con = duckdb.connect(str(path), read_only=True)
    if not con.execute("select 1 from information_schema.tables where table_name = 'team_nw'").fetchall():
        raise SystemExit("The cache has no team_nw table. Rebuild: python -m fearless_playbook.extract")
    games = con.execute("select game_id, team1_id, team2_id, length_s from games").df()
    print_report(team_nw_report(con.execute("select * from team_nw").df(), games))


if __name__ == "__main__":
    main()
