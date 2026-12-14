import json

import pandas as pd
import pytest

from fearless_playbook.metrics.fearless import print_report, team_fearless_metrics


def _build(series: list[tuple[str, dict[int, list[str]]]],
           ban: str = "B1") -> tuple[pd.DataFrame, pd.DataFrame]:
    """T1 (team1) plays every game. series = [(series_id, {game_number: T1 picks})].

    X picks one unique champion per game and bans `ban` in every game; games are ordered as given.
    """
    games, rows = [], []
    for series_id, numbers in series:
        for number, mine in numbers.items():
            game_id = f"{series_id}g{number}"
            games.append({"game_id": game_id, "series_id": series_id, "game_number": number,
                          "game_order": len(games) + 1, "team1_id": "T1", "team2_id": "X",
                          "team1_name": "T1 Name", "team2_name": "X Name"})
            rows += [(game_id, "pick", "T1", champ) for champ in mine]
            rows += [(game_id, "pick", "X", f"X-{game_id}"), (game_id, "ban", "X", ban)]
    drafts = pd.DataFrame([(g, i, *rest) for i, (g, *rest) in enumerate(rows)],
                          columns=["game_id", "seq", "kind", "team_id", "champion"])
    return pd.DataFrame(games), drafts


def _names(prefix: str, n: int = 5) -> list[str]:
    return [f"{prefix}{i}" for i in range(1, n + 1)]


def _bo2(k: int, first: list[str], second: list[str]) -> list[tuple[str, dict[int, list[str]]]]:
    return [(f"S{i}", {1: first, 2: second}) for i in range(1, k + 1)]


def _row(champion: str, count: int, n_games: int) -> dict:
    return {"champion": champion, "count": count, "n_games": n_games, "rate": count / n_games}


def _by_game(out: dict) -> dict[int, dict]:
    return {row["game_number"]: row for row in out["by_game"]}


def test_bo3_shares_and_fallbacks_are_hand_counted_and_bans_do_not_lock():
    # 5 Bo3 series: T1 picks A1-A5 in game 1, B1-B5 in game 2, C1-C5 in game 3 (X bans B1 every game).
    series = [(f"S{i}", {1: _names("A"), 2: _names("B"), 3: _names("C")}) for i in range(1, 6)]
    games, drafts = _build(series)
    out = team_fearless_metrics(games.sample(frac=1, random_state=1), drafts.sample(frac=1, random_state=2),
                                "T1", "all")
    assert (out["team_id"], out["team_name"], out["window"], out["n_games"]) == ("T1", "T1 Name", "all", 15)
    # all 15 champions are picked in 5 games, so the cut at 10 goes by name: A1-A5, B1-B5
    assert out["usual_picks"] == [_row(c, 5, 15) for c in _names("A") + _names("B")]
    assert out["usual_picks_n"] == 10
    assert (out["excluded_games"], out["excluded_series"]) == (0, 0)
    by_game = _by_game(out)
    assert [by_game[n]["series_n"] for n in range(1, 6)] == [5, 5, 5, 0, 0]
    assert by_game[1]["locked_share_of_usual"] == 0 and by_game[1]["top_fallbacks"] == []
    # game 2: A1-A5 locked = 5 of 10 usual (the B1 ban does not lock)
    assert by_game[2]["locked_share_of_usual"] == pytest.approx(0.5)
    assert by_game[2]["top_fallbacks"] == [_row(c, 5, 5) for c in _names("B")]
    # game 3: A and B locked = 10 of 10
    assert by_game[3]["locked_share_of_usual"] == pytest.approx(1.0)
    assert by_game[3]["top_fallbacks"] == [_row(c, 5, 5) for c in _names("C")]
    for n in (4, 5):
        assert by_game[n]["locked_share_of_usual"] is None and by_game[n]["top_fallbacks"] is None


def test_bo5_shares_rise_and_a_game_with_four_series_is_null_while_five_is_a_value():
    def games_of(count: int) -> dict[int, list[str]]:
        return {n: [f"G{n}a", f"G{n}b"] for n in range(1, count + 1)}

    series = [(f"S{i}", games_of(5)) for i in range(1, 5)] + [("S5", games_of(4))]
    games, drafts = _build(series)
    out = team_fearless_metrics(games, drafts, "T1", "all")
    by_game = _by_game(out)
    assert (out["n_games"], out["usual_picks_n"]) == (24, 10)
    assert [by_game[n]["series_n"] for n in range(1, 6)] == [5, 5, 5, 5, 4]
    # each earlier game locks 2 of the 10 usual picks
    for n, share in zip(range(1, 5), (0.0, 0.2, 0.4, 0.6)):
        assert by_game[n]["locked_share_of_usual"] == pytest.approx(share)
    assert by_game[4]["top_fallbacks"] == [_row("G4a", 5, 5), _row("G4b", 5, 5)]
    assert by_game[5]["locked_share_of_usual"] is None and by_game[5]["top_fallbacks"] is None


def test_game_one_with_four_series_is_null_like_any_other_game():
    four = _by_game(team_fearless_metrics(*_build(_bo2(4, ["N1", "N2"], ["N3", "N4"])), "T1", "all"))
    assert four[1]["series_n"] == 4
    assert four[1]["locked_share_of_usual"] is None and four[1]["top_fallbacks"] is None
    five = _by_game(team_fearless_metrics(*_build(_bo2(5, ["N1", "N2"], ["N3", "N4"])), "T1", "all"))
    assert five[1]["series_n"] == 5
    assert five[1]["locked_share_of_usual"] == 0 and five[1]["top_fallbacks"] == []


def test_locks_come_from_both_teams_and_a_short_pool_divides_by_its_real_size():
    # series 1-4: T1 picks A, B and X picks C, Q in game 1; series 5: T1 picks C, D and X picks A, Q
    games_picks = [(f"S{i}", {1: ["A", "B"], 2: ["E", "F"]}) for i in range(1, 5)]
    games_picks.append(("S5", {1: ["C", "D"], 2: ["E", "F"]}))
    games, drafts = _build(games_picks)
    extra = [(f"S{i}g1", "pick", "X", champ) for i in range(1, 6)
             for champ in (("C", "Q") if i < 5 else ("A", "Q"))]
    extra = pd.DataFrame([(g, 1000 + i, k, t, c) for i, (g, k, t, c) in enumerate(extra)],
                         columns=drafts.columns)
    out = team_fearless_metrics(games, pd.concat([drafts, extra]), "T1", "all")
    # T1's picks: E 5, F 5, A 4, B 4, C 1, D 1 -> 6 usual picks
    assert out["usual_picks"] == [_row("E", 5, 10), _row("F", 5, 10), _row("A", 4, 10),
                                  _row("B", 4, 10), _row("C", 1, 10), _row("D", 1, 10)]
    assert out["usual_picks_n"] == 6
    game2 = _by_game(out)[2]
    # series 1-4: A, B, C locked (C only through X); series 5: C, D, A locked (A only through X): 3 of 6
    assert game2["locked_share_of_usual"] == pytest.approx(0.5)
    assert game2["top_fallbacks"] == [_row("E", 5, 5), _row("F", 5, 5)]


def test_fewer_than_two_locked_usual_picks_give_an_empty_fallback_list_not_null():
    games, drafts = _build(_bo2(5, ["N1"], ["N2", "N3"]))
    game2 = _by_game(team_fearless_metrics(games, drafts, "T1", "all"))[2]
    assert game2["series_n"] == 5
    assert game2["locked_share_of_usual"] == pytest.approx(1 / 3)  # 1 locked of 3 usual picks
    assert game2["top_fallbacks"] == []


def test_a_series_with_game_1_and_game_3_but_no_game_2_loses_game_3():
    series = _bo2(5, ["N1", "N2"], ["N3", "N4"]) + [("S6", {1: ["R1", "R2"], 3: ["R3", "R4"]})]
    games, drafts = _build(series)
    out = team_fearless_metrics(games, drafts, "T1", "all")
    by_game = _by_game(out)
    assert out["n_games"] == 12
    assert (out["excluded_games"], out["excluded_series"]) == (1, 1)
    assert [by_game[n]["series_n"] for n in (1, 2, 3)] == [6, 5, 0]
    # usual picks: N1-N4 (5 games each), then R1-R4 (1 game each): 8 in total
    assert out["usual_picks_n"] == 8
    assert by_game[2]["locked_share_of_usual"] == pytest.approx(2 / 8)


def test_last_10_measures_window_games_but_locks_come_from_the_whole_series():
    old = [("S1", {1: ["O1", "O2"], 2: ["O3", "O4"]})]
    new = [(f"S{i}", {1: ["N1", "N2"], 2: ["N3", "N4"]}) for i in range(2, 7)]
    games, drafts = _build(old + new + [("S7", {1: ["N1", "N2"]})])
    # 13 T1 games: last_10 starts at game 2 of S2, whose game 1 (N1, N2) is outside the window
    out = team_fearless_metrics(games, drafts, "T1", "last_10")
    by_game = _by_game(out)
    assert out["n_games"] == 10
    assert [r["champion"] for r in out["usual_picks"]] == ["N1", "N2", "N3", "N4"]  # no O picks
    assert [by_game[n]["series_n"] for n in (1, 2)] == [5, 5]
    assert by_game[1]["locked_share_of_usual"] == 0
    assert by_game[2]["locked_share_of_usual"] == pytest.approx(0.5)  # window-only locks would give 0.4
    assert by_game[2]["top_fallbacks"] == [_row("N3", 5, 5), _row("N4", 5, 5)]
    everything = team_fearless_metrics(games, drafts, "T1", "all")
    assert (everything["n_games"], everything["usual_picks_n"]) == (13, 8)
    assert [_by_game(everything)[n]["series_n"] for n in (1, 2)] == [7, 6]
    assert _by_game(everything)[2]["top_fallbacks"] == [_row("N3", 5, 6), _row("N4", 5, 6),
                                                        _row("O3", 1, 6), _row("O4", 1, 6)]


def test_window_under_five_games_has_no_usual_picks_and_only_null_values():
    out = team_fearless_metrics(*_build(_bo2(2, ["N1", "N2"], ["N3", "N4"])), "T1", "all")
    assert (out["n_games"], out["usual_picks"], out["usual_picks_n"]) == (4, [], 0)
    for row in out["by_game"]:
        assert row["locked_share_of_usual"] is None and row["top_fallbacks"] is None
    assert [row["series_n"] for row in out["by_game"]] == [2, 2, 0, 0, 0]


def test_games_without_series_or_number_and_null_champions_are_handled():
    games, drafts = _build(_bo2(5, ["N1", "N2"], ["N3", "N4"]))
    unplaced = {"game_id": "lost", "series_id": None, "game_number": None, "game_order": 99,
                "team1_id": "T1", "team2_id": "X", "team1_name": "T1 Name", "team2_name": "X Name"}
    games = pd.concat([games, pd.DataFrame([unplaced])], ignore_index=True)
    nulls = pd.DataFrame([("S1g1", 900, "pick", "T1", None), ("S1g1", 901, "pick", "X", None)],
                         columns=drafts.columns)
    out = team_fearless_metrics(games, pd.concat([drafts, nulls]), "T1", "all")
    assert (out["n_games"], out["excluded_games"], out["excluded_series"]) == (11, 1, 0)
    by_game = _by_game(out)
    assert by_game[1]["series_n"] == 5 and by_game[2]["locked_share_of_usual"] == pytest.approx(0.5)


def test_unknown_team_gives_zero_games_and_null_values():
    out = team_fearless_metrics(*_build(_bo2(5, ["N1", "N2"], ["N3", "N4"])), "nobody", "last_20")
    assert (out["n_games"], out["team_name"], out["usual_picks"], out["usual_picks_n"]) == (0, None, [], 0)
    assert (out["excluded_games"], out["excluded_series"]) == (0, 0)
    for row in out["by_game"]:
        assert row["series_n"] == 0
        assert row["locked_share_of_usual"] is None and row["top_fallbacks"] is None


def test_report_prints_aggregates_with_sample_sizes_marks_thin_games_and_no_ids(capsys):
    series = [(f"S{i}", {1: ["N1", "N2"], 2: ["N3", "N4"]}) for i in range(1, 6)]
    series += [("S6", {1: ["N1", "N2"], 3: ["N5"]})]
    print_report(team_fearless_metrics(*_build(series), "T1", "all"))
    out = capsys.readouterr().out
    assert "T1 Name [all]: 12 games, 5 usual picks" in out
    assert "excluded after a missing game number: 1 games in 1 series" in out
    assert "game 1: 6 series  locked share of usual picks 0.0%" in out
    assert "game 2: 5 series  locked share of usual picks 40.0%" in out  # 2 locked of 5 usual picks
    assert "fallbacks (over 5 games with 2+ usual picks locked): N3 5, N4 5" in out
    assert "game 3: 0 series  not enough data (n < 5)" in out
    assert "S1" not in out and "g1" not in out.replace("games", "")  # no series or game ids


def test_output_is_json_safe_with_native_types_and_no_ids():
    out = team_fearless_metrics(*_build(_bo2(5, ["N1", "N2"], ["N3", "N4"])), "T1", "all")
    text = json.dumps(out)
    assert json.loads(text) == out
    assert "game_id" not in text and "series_id" not in text and "S1g1" not in text
    game2 = _by_game(out)[2]
    assert type(game2["series_n"]) is int and type(game2["locked_share_of_usual"]) is float
    assert type(game2["top_fallbacks"][0]["count"]) is int and type(out["n_games"]) is int
    assert type(out["excluded_series"]) is int and type(out["usual_picks_n"]) is int
