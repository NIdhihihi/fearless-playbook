"""B4 report on hand-built tables (invented values)."""
from __future__ import annotations

import pandas as pd

from fearless_playbook.team_nw_report import print_report, team_nw_report


def _games(*lengths: int) -> pd.DataFrame:
    return pd.DataFrame({"game_id": [f"g{i}" for i in range(len(lengths))], "team1_id": "A",
                         "team2_id": "B", "length_s": list(lengths)})


def _rows(game: str, mark: int, a, b, clock: int | None = None) -> list[dict]:
    clock = mark + 5 if clock is None else clock
    return [{"game_id": game, "team_id": t, "clock_s": clock, "net_worth": v, "mark": mark}
            for t, v in (("A", a), ("B", b)) if v is not None]


def _frame(*parts: list[dict]) -> pd.DataFrame:
    rows = [r for part in parts for r in part]
    return pd.DataFrame(rows, columns=["game_id", "team_id", "clock_s", "net_worth", "mark"])


def test_coverage_nonzero_changed_and_lead():
    games = _games(1800, 1800, 1800, 1800, 500)  # g4 ends before 600 s: not in any denominator
    nw = _frame(
        _rows("g0", 600, 1000, 900) + _rows("g0", 900, 3000, 2000),   # fine, lead 1000
        _rows("g1", 600, 1000, 900) + _rows("g1", 900, 2000, 3500),   # fine, lead -1500
        _rows("g2", 600, 1000, 900) + _rows("g2", 900, 1000, 900),    # frozen
        _rows("g3", 600, 1000, 900) + _rows("g3", 900, 0, 5000),      # a zero
        _rows("g4", 600, 1, 1))
    r = team_nw_report(nw, games)
    m900 = r["marks"][900]
    assert m900["games"] == 4 and m900["both"] == 4 and m900["both_share"] == 1.0
    assert m900["nonzero"] == 3 and m900["nonzero_share"] == 0.75
    assert r["marks"][600]["games"] == 4 and r["marks"][1200]["both"] == 0
    assert r["changed_600_900"] == {"n": 4, "changed": 3, "share": 0.75}  # g2 is frozen
    lead = r["lead_900"]
    assert lead["n"] == 4 and lead["median"] == 0.0  # both sides counted
    assert lead["median_abs"] == 1250.0  # |1000|, |-1500|, |100|, |-5000| -> middle two 1000, 1500
    assert lead["p95"] > 1500 and lead["p5"] < -1500
    assert r["gate"]["passed"] is False


def test_one_team_only_is_not_both():
    nw = _frame(_rows("g0", 900, 3000, None), _rows("g0", 600, 1, 2))
    r = team_nw_report(nw, _games(1800))
    assert r["marks"][900]["both"] == 0 and r["marks"][600]["both"] == 1
    assert r["changed_600_900"]["n"] == 0 and r["changed_600_900"]["share"] is None


def test_late_readings_counted_per_game_over_30_seconds():
    nw = _frame(_rows("g0", 900, 1, 2, clock=930),   # exactly 30 s: not late
                _rows("g1", 900, 1, 2, clock=931))   # 31 s: late
    r = team_nw_report(nw, _games(1800, 1800))
    assert r["marks"][900]["late"] == 1


def test_gate_passes_when_everything_is_covered_and_varies():
    games = _games(*[1800] * 20)
    nw = _frame(*[_rows(f"g{i}", 600, 100, 200) + _rows(f"g{i}", 900, 300 + i, 400) for i in range(20)])
    r = team_nw_report(nw, games)
    assert r["gate"]["passed"] is True and r["lead_900"]["n"] == 20


def test_empty_table_is_zero_coverage_and_fails(capsys):
    r = team_nw_report(_frame(), _games(1800, 1800))
    assert r["marks"][900]["both"] == 0 and r["marks"][900]["both_share"] == 0.0
    assert r["lead_900"]["median"] is None and r["gate"]["passed"] is False
    print_report(r)
    printed = capsys.readouterr().out
    assert "0% coverage" in printed and "FAIL" in printed


def test_no_games_has_no_shares(capsys):
    r = team_nw_report(_frame(), _games())
    assert r["marks"][900]["both_share"] is None
    print_report(r)
    assert "n/a" in capsys.readouterr().out


def test_report_prints_aggregates_only(capsys):
    nw = _frame(_rows("g0", 600, 1, 2) + _rows("g0", 900, 5, 3))
    print_report(team_nw_report(nw, _games(1800)))
    printed = capsys.readouterr().out
    assert "g0" not in printed and ("PASS" in printed or "FAIL" in printed)
