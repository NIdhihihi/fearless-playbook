import pandas as pd

from fearless_playbook.metrics.macro import (first_taker, lead_at, league_macro, print_report,
                                             team_games, team_macro)


def _games(rows: list[tuple]) -> pd.DataFrame:
    """Rows: (order, team1, team2, winner or None, length_s). Game ids are g<order>."""
    return pd.DataFrame([{"game_id": f"g{o}", "game_order": o, "team1_id": t1, "team2_id": t2,
                          "winner_team_id": w, "length_s": length} for o, t1, t2, w, length in rows])


def _events(rows: list[tuple]) -> pd.DataFrame:
    """Rows: (game_id, kind, clock_s, team_id)."""
    return pd.DataFrame(rows, columns=["game_id", "kind", "clock_s", "team_id"])


def _small_games() -> pd.DataFrame:
    """T1 plays g1 to g4; g5 is between two other teams. g4 has no recorded winner."""
    return _games([(1, "T1", "X", "T1", 1800), (2, "X", "T1", "X", 2000), (3, "T1", "Y", "T1", 1900),
                   (4, "Y", "T1", None, 2100), (5, "X", "Y", "X", 1700)])


def _small_events() -> pd.DataFrame:
    """Invented events, hand-counted in the tests below."""
    grubs = [("g1", "grub", c, "T1") for c in (300, 320, 340)] + \
            [("g2", "grub", 300, "T1"), ("g2", "grub", 320, "T1"), ("g2", "grub", 340, "X"),
             ("g4", "grub", 300, "T1")]
    return _events([
        # drakes: g1 T1 first; g2 T1 first; g3 T1 first; g4 tie; g5 X first. The elder in g1 is not a drake.
        ("g1", "dragon", 600, "T1"), ("g1", "dragon", 700, "X"), ("g1", "elder", 100, "X"),
        ("g2", "dragon", 650, "T1"), ("g2", "dragon", 700, "X"),
        ("g3", "dragon", 750, "T1"), ("g3", "dragon", 800, "Y"),
        ("g4", "dragon", 600, "T1"), ("g4", "dragon", 600, "Y"),
        ("g5", "dragon", 500, "X"), ("g5", "dragon", 800, "Y"),
        # heralds: T1 first in g1 and g4; g2 and g5 have none
        ("g1", "herald", 500, "T1"), ("g3", "herald", 480, "Y"), ("g4", "herald", 450, "T1"),
        # towers: the 900 s tower counts, the 901 s one does not
        ("g1", "tower", 800, "T1"), ("g1", "tower", 950, "X"),
        ("g2", "tower", 700, "X"), ("g2", "tower", 720, "T1"),
        ("g3", "tower", 850, "T1"), ("g3", "tower", 880, "Y"),
        ("g4", "tower", 900, "T1"), ("g4", "tower", 901, "Y"),
        # kills: the 901 s kill is outside 15:00; an event with no team is ignored
        ("g1", "kill", 200, "T1"), ("g1", "kill", 300, "X"), ("g1", "kill", 600, "T1"),
        ("g1", "kill", 901, "T1"), ("g1", "kill", 100, None),
        ("g2", "kill", 100, "X"), ("g2", "kill", 200, "X"), ("g2", "kill", 250, "T1"),
        ("g3", "kill", 100, "T1"),
        ("g4", "kill", 300, "T1"), ("g4", "kill", 300, "Y"), ("g4", "kill", 901, "T1"),
        # barons: T1 first only in g1; g3 has none
        ("g1", "baron", 1500, "T1"), ("g2", "baron", 1700, "X"),
        ("g4", "baron", 1900, "Y"), ("g4", "baron", 2000, "T1"),
    ] + grubs)


def _series(n: int, first_clock: int = 600) -> tuple[pd.DataFrame, pd.DataFrame]:
    """n games T1 vs X where T1 takes the first drake at first_clock + 10 * i; T1 wins game 1 only."""
    games = _games([(i, "T1", "X", "T1" if i == 1 else "X", 1800 + i) for i in range(1, n + 1)])
    events = _events([(f"g{i}", "dragon", first_clock + 10 * (i - 1), "T1") for i in range(1, n + 1)]
                     + [(f"g{i}", "dragon", 2000, "X") for i in range(1, n + 1)])
    return games, events


def test_first_taker_picks_the_earliest_team_and_clock():
    ev = _events([("a", "dragon", 700, "X"), ("a", "dragon", 600, "T1"), ("a", "dragon", 650, "T1")])
    assert first_taker(ev, "dragon").to_dict("records") == [{"game_id": "a", "team_id": "T1", "clock_s": 600}]


def test_first_taker_gives_no_row_for_a_tie_and_ignores_missing_objectives():
    ev = _events([("tie", "dragon", 600, "T1"), ("tie", "dragon", 600, "X"), ("none", "herald", 500, "T1")])
    assert first_taker(ev, "dragon").empty
    assert first_taker(ev, "baron").empty


def test_first_taker_same_team_twice_in_the_same_second_is_not_a_tie():
    ev = _events([("a", "kill", 300, "T1"), ("a", "kill", 300, "T1"), ("a", "kill", 400, "X")])
    assert first_taker(ev, "kill")["team_id"].tolist() == ["T1"]


def test_first_taker_skips_events_without_a_team_and_other_kinds():
    ev = _events([("a", "dragon", 100, None), ("a", "elder", 200, "X"), ("a", "dragon", 700, "T1")])
    assert first_taker(ev, "dragon").to_dict("records") == [{"game_id": "a", "team_id": "T1", "clock_s": 700}]


def test_lead_at_counts_up_to_900_inclusive_and_subtracts_the_opponent():
    tg = team_games(_games([(1, "T1", "X", None, 1800)]))
    ev = _events([("g1", "tower", 900, "T1"), ("g1", "tower", 901, "T1"), ("g1", "tower", 100, "X"),
                  ("g1", "tower", 899, "X"), ("g1", "tower", 800, None)])
    assert lead_at(ev, tg, "tower").tolist() == [-1, 1]  # T1 row: 1 - 2; X row: 2 - 1


def test_lead_is_zero_with_no_events():
    tg = team_games(_games([(1, "T1", "X", None, 1800)]))
    assert lead_at(_events([]), tg, "kill").tolist() == [0, 0]


def test_team_games_has_a_row_per_team_with_winner_flags():
    tg = team_games(_small_games()).set_index(["game_id", "team_id"])
    assert tg.loc[("g1", "T1"), "won"] == 1.0 and tg.loc[("g1", "X"), "won"] == 0.0
    assert pd.isna(tg.loc[("g4", "T1"), "won"])
    assert tg.loc[("g2", "T1"), "opponent_id"] == "X"


def test_first_objective_rates_use_all_games_and_the_median_only_the_games_taken():
    out = team_macro(_small_games(), _small_events(), "T1", "all")
    assert out["n_games"] == 4
    drake = out["first_drake"]
    assert (drake["value"], drake["count"], drake["n"], drake["n_median"]) == (0.75, 3, 4, 3)
    assert drake["median_s"] is None  # 3 games is below MIN_N
    assert (out["first_herald"]["value"], out["first_herald"]["count"]) == (0.5, 2)
    assert (out["first_tower"]["value"], out["first_tower"]["count"]) == (0.75, 3)
    assert (out["first_kill"]["value"], out["first_kill"]["count"]) == (0.5, 2)  # g3 and g1; g4 is a tie
    assert (out["baron_first"]["value"], out["baron_first"]["n"]) == (0.25, 4)
    assert "median_s" not in out["baron_first"]


def test_leads_at_15_minutes_ignore_later_events_and_hide_the_median_when_thin():
    out = team_macro(_small_games(), _small_events(), "T1", "all")
    # towers: +1, 0, 0, +1; kills: +1, -1, +1, 0
    assert out["towers_lead_15"] == {"mean": 0.5, "median": None, "n": 4}
    assert out["kills_lead_15"] == {"mean": 0.25, "median": None, "n": 4}


def test_grubs_per_game_win_rate_and_game_length():
    out = team_macro(_small_games(), _small_events(), "T1", "all")
    assert out["grubs"] == {"value": 1.5, "n": 4}  # 3, 2, 0, 1
    assert out["win_rate"] == {"value": 2 / 3, "count": 2, "n": 3}  # g4 has no winner
    assert out["game_length"] == {"median_s": None, "n": 4}


def test_median_is_shown_from_min_n_and_uses_only_games_the_team_took():
    games, events = _series(8)
    events = pd.concat([events, _events([("g1", "dragon", 5, "X")])], ignore_index=True)
    # X takes game 1's drake at 5 s: T1 has 7 firsts, below MIN_N
    assert team_macro(games, events, "T1", "all")["first_drake"]["median_s"] is None
    games, events = _series(9)
    drake = team_macro(games, events, "T1", "all")["first_drake"]
    assert (drake["count"], drake["n"], drake["n_median"]) == (9, 9, 9)
    assert drake["median_s"] == 640.0  # 600, 610, ..., 680
    assert team_macro(games, events, "T1", "all")["game_length"]["median_s"] == 1805.0


def test_windows_keep_the_most_recent_games():
    games, events = _series(12)
    all_games = team_macro(games, events, "T1", "all")
    last_10 = team_macro(games, events, "T1", "last_10")
    assert (all_games["n_games"], last_10["n_games"]) == (12, 10)
    assert team_macro(games, events, "T1", "last_20")["n_games"] == 12
    assert all_games["win_rate"]["count"] == 1 and last_10["win_rate"]["count"] == 0
    assert last_10["first_drake"]["median_s"] == 665.0  # games 3 to 12: 620, ..., 710


def test_unknown_team_gives_zero_games_and_null_values():
    out = team_macro(_small_games(), _small_events(), "nobody", "all")
    assert out["n_games"] == 0
    assert out["first_drake"] == {"value": None, "count": 0, "n": 0, "median_s": None, "n_median": 0}
    assert out["grubs"] == {"value": None, "n": 0}
    assert out["kills_lead_15"] == {"mean": None, "median": None, "n": 0}


def test_league_baseline_pools_every_team_game():
    out = league_macro(_small_games(), _small_events())
    assert out["n_games"] == 5 and out["team_id"] is None
    # first drake: T1 in g1 to g3, X in g5, g4 is a tie: 4 of 10 team-games
    drake = out["first_drake"]
    assert (drake["value"], drake["count"], drake["n"], drake["median_s"]) == (0.4, 4, 10, None)
    assert out["win_rate"] == {"value": 0.5, "count": 4, "n": 8}
    assert out["game_length"] == {"median_s": 1900.0, "n": 10}  # each game counted for both teams
    assert out["towers_lead_15"]["mean"] == 0.0  # every lead has an equal and opposite twin


def test_print_report_shows_aggregates_but_no_game_ids(capsys):
    print_report(team_macro(_small_games(), _small_events(), "T1", "all"))
    text = capsys.readouterr().out
    assert "first_drake" in text and "n=4" in text and "(n < 8)" in text
    assert "g1" not in text
