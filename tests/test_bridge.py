import sys

import duckdb
import pandas as pd
import pytest

from fearless_playbook.constants import OUTCOMES
from fearless_playbook.metrics.bridge import (compare, lead_summary, league_bridge, main, outcome_table,
                                              print_report, team_bridge)
from fearless_playbook.metrics.macro import team_macro
from fearless_playbook.stats import bootstrap_median_diff, newcombe_diff


def _games(rows: list[tuple]) -> pd.DataFrame:
    """Rows: (order, team1, team2, winner or None, length_s). Game ids are g<order>; team1 is blue.
    Games are chained into Bo3 series S0, S1, ... with game numbers 1 to 3."""
    return pd.DataFrame([{"game_id": f"g{o}", "game_order": o, "team1_id": t1, "team2_id": t2,
                          "team1_name": t1, "team2_name": t2, "team1_side": "blue", "team2_side": "red",
                          "winner_team_id": w, "length_s": length, "series_id": f"S{(o - 1) // 3}",
                          "game_number": (o - 1) % 3 + 1} for o, t1, t2, w, length in rows])


def _events(rows: list[tuple]) -> pd.DataFrame:
    """Rows: (game_id, kind, clock_s, team_id)."""
    return pd.DataFrame(rows, columns=["game_id", "kind", "clock_s", "team_id"])


def _team_nw(rows: list[tuple]) -> pd.DataFrame:
    """Rows: (game_id, team_id, mark, net_worth)."""
    return pd.DataFrame(rows, columns=["game_id", "team_id", "mark", "net_worth"])


def _world(n: int = 12) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """n games T1 (blue) vs X with varied invented outcomes; X has no gold reading in g5."""
    games = _games([(i, "T1", "X", "T1" if i % 3 else "X", 1800 + 10 * i) for i in range(1, n + 1)])
    rows = []
    for i in range(1, n + 1):
        g = f"g{i}"
        if i % 4 == 0:  # drake tie: nobody is first
            rows += [(g, "dragon", 600, "T1"), (g, "dragon", 600, "X")]
        elif i == 2:
            rows += [(g, "dragon", 500, "X"), (g, "dragon", 700, "T1")]
        else:
            rows += [(g, "dragon", 600 + i, "T1"), (g, "dragon", 2000, "X")]
        first, second = ("T1", "X") if i <= 8 else ("X", "T1")
        rows += [(g, "tower", 700 + i, first), (g, "tower", 900, second)]
        rows += [(g, "kill", 300, "T1")] * (i % 4) + [(g, "kill", 400, "X")] * (i % 3)
        rows += [(g, "kill", 901, "T1"), (g, "tower", 800, "T1")] * (i % 2)
    nw = [(f"g{i}", team, 900, 1000.0 + (100.0 * i if team == "T1" else 0.0))
          for i in range(1, n + 1) for team in ("T1", "X") if not (i == 5 and team == "X")]
    return games, _events(rows), _team_nw(nw)


def _group(**columns) -> pd.DataFrame:
    return pd.DataFrame(columns)


def _denial_world(patterns: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """One Bo3 series T1 vs X per letter; T1's usual picks are P01 to P10 (rare picks R* are not).

    L: denial 0 (game 2), 1 (game 3), T1 wins all. H: denial 2, 4, T1 wins game 2 of the first two
    H series only. M: denial 3, 3 (game 2 counts P09, picked by X), T1 loses all.
    """
    plan = {"L": [["R{s}a", "R{s}b"], ["R{s}c", "P01"], ["P07", "P08", "P09", "P10", "R{s}d"]],
            "H": [["P01", "P02"], ["P03", "P04"], ["P05", "P06"]],
            "M": [["P07", "P08"], ["R{s}a", "R{s}b"], ["P10"]]}
    results, picks, h_seen = [], [], 0
    for s, kind in enumerate(patterns):
        h_seen += kind == "H"
        for g, champions in enumerate(plan[kind], 1):
            order = 3 * s + g
            t1_wins = kind == "L" or (kind == "H" and g == 2 and h_seen <= 2)
            results.append((order, "T1", "X", "T1" if t1_wins else "X", 1800 + order))
            picks += [(f"g{order}", "T1", c.format(s=s)) for c in champions]
            picks += [(f"g{order}", "X", "P09" if kind == "M" and g == 1 else f"X{order}")]
    drafts = pd.DataFrame([(g, i, "pick", team, champ) for i, (g, team, champ) in enumerate(picks)],
                          columns=["game_id", "seq", "kind", "team_id", "champion"])
    return _games(results), drafts, _events([])


def _denial(patterns: str, window: str = "all", team_id: str = "T1") -> dict:
    games, drafts, events = _denial_world(patterns)
    return team_bridge(games, drafts, events, team_id, window)


def test_outcome_table_has_a_row_per_game_and_team_with_every_outcome_column():
    games, events, nw = _world(3)
    table = outcome_table(games, events, nw)
    assert len(table) == 6
    assert set(OUTCOMES) <= set(table.columns)
    t1 = table[table["team_id"] == "T1"].set_index("game_id")
    assert t1.loc["g1", "first_drake"] == 1.0 and t1.loc["g1", "first_drake_time"] == 601.0
    assert t1.loc["g1", "first_tower"] == 1.0 and t1.loc["g1", "first_tower_time"] == 701.0
    assert (t1.loc["g1", "side"], t1.loc["g1", "game_number"]) == ("blue", 1)
    assert table[table["team_id"] == "X"].set_index("game_id").loc["g1", "side"] == "red"


def test_ties_missing_winner_and_missing_gold_are_not_first_or_empty():
    games = _games([(1, "T1", "X", None, 1800), (2, "T1", "X", "T1", 1900)])
    events = _events([("g1", "dragon", 600, "T1"), ("g1", "dragon", 600, "X")])
    t1 = outcome_table(games, events).query("team_id == 'T1'").set_index("game_id")
    assert t1.loc["g1", "first_drake"] == 0.0 and pd.isna(t1.loc["g1", "first_drake_time"])
    assert t1.loc["g2", "first_drake"] == 0.0  # no drake at all
    assert pd.isna(t1.loc["g1", "win_rate"]) and t1.loc["g2", "win_rate"] == 1.0
    assert t1["gold_lead_15"].isna().all()  # no team_nw given


def test_outcome_table_of_no_games_is_empty():
    no_games = _games([(1, "T1", "X", "T1", 1800)]).iloc[0:0]  # keeps the columns
    empty = outcome_table(no_games, _events([]))
    assert empty.empty and set(OUTCOMES) <= set(empty.columns)


def test_rate_comparison_is_a_minus_b_with_a_newcombe_interval():
    a = _group(win_rate=[1.0] * 8 + [0.0] * 2)
    b = _group(win_rate=[1.0] * 3 + [0.0] * 7)
    out = compare(a, b, "win_rate", "side")
    expected = newcombe_diff(8, 10, 3, 10)
    assert (out["value_a"], out["value_b"], out["n_a"], out["n_b"]) == (0.8, 0.3, 10, 10)
    assert (out["diff"], out["ci_low"], out["ci_high"]) == pytest.approx(tuple(expected))
    assert out["label"] == "suggestive" and out["condition"] == "side" and out["outcome"] == "win_rate"
    assert "exploratory" not in out and "share_zero_a" not in out


def test_rate_comparison_is_strong_with_15_games_per_side_and_an_interval_off_zero():
    a, b = _group(win_rate=[1.0] * 14 + [0.0]), _group(win_rate=[1.0] * 3 + [0.0] * 12)
    out = compare(a, b, "win_rate", "side")
    assert out["label"] == "strong" and out["ci_low"] > 0


def test_median_comparison_uses_the_bootstrap_difference():
    a = _group(game_length=[float(x) for x in range(1900, 2000, 10)])
    b = _group(game_length=[float(x) for x in range(1800, 1900, 10)])
    out = compare(a, b, "game_length", "game_number")
    expected = bootstrap_median_diff(a["game_length"], b["game_length"])
    assert (out["value_a"], out["value_b"], out["diff"]) == (1945.0, 1845.0, 100.0)
    assert (out["ci_low"], out["ci_high"]) == (expected.ci_low, expected.ci_high)


def test_time_median_counts_only_games_where_the_team_was_first():
    a = _group(first_drake_time=[600.0] * 8 + [float("nan")] * 4)
    b = _group(first_drake_time=[700.0] * 7 + [float("nan")] * 5)
    out = compare(a, b, "first_drake_time", "side")
    assert (out["n_a"], out["n_b"]) == (8, 7)
    assert out["label"] == "not_enough_data" and out["value_a"] is None and out["diff"] is None


def test_a_thin_side_gives_not_enough_data_with_counts_only():
    out = compare(_group(win_rate=[1.0] * 7), _group(win_rate=[0.0] * 20), "win_rate", "denial")
    assert out["label"] == "not_enough_data"
    assert (out["n_a"], out["n_b"]) == (7, 20)
    assert all(out[key] is None for key in ("value_a", "value_b", "diff", "ci_low", "ci_high"))


def test_lead_results_carry_share_zero_and_a_degenerate_interval_flag():
    a, b = _group(kills_lead_15=[1.0] * 10), _group(kills_lead_15=[0.0] * 10)
    out = compare(a, b, "kills_lead_15", "side")
    assert (out["share_zero_a"], out["share_zero_b"]) == (0.0, 1.0)
    assert out["interval_degenerate"] is True and out["ci_low"] == out["ci_high"] == 1.0
    mixed = compare(_group(towers_lead_15=[0.0, 1.0, 2.0, 0.0, 1.0, 3.0, -1.0, 0.0]),
                    _group(towers_lead_15=[0.0, 1.0, -2.0, 0.0, -1.0, 3.0, 1.0, 0.0]),
                    "towers_lead_15", "side")
    assert mixed["share_zero_a"] == 0.375 and mixed["interval_degenerate"] is False


def test_thin_lead_result_is_not_degenerate_and_still_reports_share_zero():
    out = compare(_group(gold_lead_15=[0.0, 5.0]), _group(gold_lead_15=[]), "gold_lead_15", "side")
    assert out["interval_degenerate"] is False
    assert (out["share_zero_a"], out["share_zero_b"]) == (0.5, None)


def test_exploratory_results_are_flagged_and_never_strong():
    a, b = _group(win_rate=[1.0] * 14 + [0.0]), _group(win_rate=[1.0] * 3 + [0.0] * 12)
    out = compare(a, b, "win_rate", "champion", exploratory=True)
    assert out["exploratory"] is True and out["label"] == "suggestive"
    thin = compare(a.head(3), b, "win_rate", "champion", exploratory=True)
    assert thin["label"] == "not_enough_data"


def test_denial_groups_and_counts_follow_the_hand_counted_series():
    out = _denial("LLLLLHHHHHM")  # 11 series, 33 games; the 11 Game 1s are in neither group
    assert (out["team_id"], out["team_name"], out["window"]) == ("T1", "T1", "all")
    assert (out["n_games"], out["usual_picks_n"]) == (33, 10)
    denial = out["denial"]
    assert (denial["low_n"], denial["high_n"]) == (10, 12)
    assert denial["denial_counts"] == {"0": 5, "1": 5, "2": 5, "3": 2, "4+": 5}


def test_denial_results_compare_low_minus_high_for_every_outcome():
    results = _denial("LLLLLHHHHHM")["denial"]["results"]
    assert [r["outcome"] for r in results] == list(OUTCOMES)
    assert {r["condition"] for r in results} == {"denial"}
    win = results[-1]
    expected = newcombe_diff(10, 10, 2, 12)  # T1 wins all 10 low games and 2 of the 12 high games
    assert (win["value_a"], win["value_b"], win["n_a"], win["n_b"]) == (1.0, 2 / 12, 10, 12)
    assert win["diff"] == pytest.approx(expected.diff) and win["label"] == "suggestive"
    # no drake events in this world: the rate divides by all games (0 of 10 vs 0 of 12), the time median has none
    assert (results[0]["value_a"], results[0]["n_a"]) == (0.0, 10)
    assert (results[1]["outcome"], results[1]["n_a"], results[1]["label"]) == (
        "first_drake_time", 0, "not_enough_data")


def test_a_game_after_a_missing_game_is_in_neither_denial_group():
    games, drafts, events = _denial_world("LLLLLHHHHHM")
    games = games[games["game_id"] != "g2"]  # series 0 loses game 2, so its game 3 is not usable
    out = team_bridge(games, drafts, events, "T1", "all")["denial"]
    assert (out["low_n"], out["high_n"]) == (8, 12)
    assert out["denial_counts"] == {"0": 4, "1": 4, "2": 5, "3": 2, "4+": 5}


def test_a_thin_denial_group_gives_not_enough_data_with_both_counts_and_no_difference():
    denial = _denial("LLLLLHM")["denial"]  # high: 2 + 2 = 4 games
    assert (denial["low_n"], denial["high_n"]) == (10, 4)
    assert all(r["label"] == "not_enough_data" for r in denial["results"])
    win = denial["results"][-1]
    assert (win["n_a"], win["n_b"]) == (10, 4)
    assert all(win[key] is None for key in ("value_a", "value_b", "diff", "ci_low", "ci_high"))


def test_a_window_under_five_games_has_no_usual_picks_and_no_denial_games():
    out = _denial("L")
    assert out["usual_picks_n"] == 0
    assert (out["denial"]["low_n"], out["denial"]["high_n"]) == (0, 0)
    assert out["denial"]["denial_counts"] == {"0": 0, "1": 0, "2": 0, "3": 0, "4+": 0}
    assert all(r["label"] == "not_enough_data" for r in out["denial"]["results"])


def test_denial_uses_the_teams_window_and_an_unknown_team_is_empty():
    assert _denial("LLLLLHHHHHM", "last_10")["n_games"] == 10
    out = _denial("LLLLLHHHHHM", team_id="nobody")
    assert (out["n_games"], out["team_name"], out["usual_picks_n"]) == (0, None, 0)
    assert out["denial"]["low_n"] == 0 and out["denial"]["high_n"] == 0


def _win(block: dict) -> dict:
    return next(r for r in block["results"] if r["outcome"] == "win_rate")


def test_game_1_versus_later_games_uses_every_window_game():
    out = _denial("LLLLLHHHHHM")["game_number"]
    assert (out["game1_n"], out["later_n"]) == (11, 22)
    win = _win(out)  # T1 wins 5 of the 11 Game 1s (the L series) and 12 of the 22 later games
    assert (win["condition"], win["n_a"], win["n_b"]) == ("game_number", 11, 22)
    assert (win["value_a"], win["value_b"]) == (5 / 11, 12 / 22)
    assert win["diff"] == pytest.approx(5 / 11 - 12 / 22)
    assert win["league_diff"] == pytest.approx(0.0)  # every game has one winner: 50% in both groups


def _side_world() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """20 games T1 vs X: T1 is blue in odd games and red in even ones; the blue team wins every game."""
    rows = []
    for o in range(1, 21):
        blue, red = ("T1", "X") if o % 2 else ("X", "T1")
        rows.append((o, blue, red, blue, 1800 + o))
    drafts = pd.DataFrame(columns=["game_id", "seq", "kind", "team_id", "champion"])
    return _games(rows), drafts, _events([])


def test_blue_versus_red_uses_the_teams_own_side_and_the_league_baseline():
    games, drafts, events = _side_world()
    out = team_bridge(games, drafts, events, "T1", "all")["side"]
    assert (out["blue_n"], out["red_n"]) == (10, 10)
    win = _win(out)
    assert (win["value_a"], win["value_b"], win["diff"]) == (1.0, 0.0, 1.0)
    assert win["league_diff"] == 1.0  # league: 20 blue team-games all won, 20 red all lost
    assert win["label"] == "suggestive"


def test_every_result_carries_a_league_diff_and_a_ready_league_can_be_passed():
    games, drafts, events = _denial_world("LLLLLHHHHHM")
    out = team_bridge(games, drafts, events, "T1", "all")
    for condition in ("denial", "game_number", "side"):
        assert len(out[condition]["results"]) == len(OUTCOMES)
        assert all("league_diff" in r for r in out[condition]["results"])
    league = league_bridge(games, drafts, events, "all")
    assert team_bridge(games, drafts, events, "T1", "all", league=league) == out


def test_the_league_pools_every_team_each_classified_by_its_own_usual_picks():
    games, drafts, events = _denial_world("LLLLLHHHHHM")
    league = league_bridge(games, drafts, events, "all")
    assert (league["window"], league["n_team_games"]) == ("all", 66)
    teams = [team_bridge(games, drafts, events, team, "all", league=league) for team in ("T1", "X")]
    for condition in ("denial", "game_number", "side"):
        pooled = _win({"results": league[condition]})
        assert pooled["n_a"] + pooled["n_b"] == sum(
            _win(t[condition])["n_a"] + _win(t[condition])["n_b"] for t in teams)
    # T1 and X have different usual picks, so X's denial groups differ from T1's (10 low, 12 high)
    assert (teams[1]["denial"]["low_n"], teams[1]["denial"]["high_n"]) != (10, 12)


def test_the_league_of_no_games_is_empty_and_has_no_differences():
    games, drafts, events = _denial_world("L")
    league = league_bridge(games.iloc[0:0], drafts, events, "all")
    assert league["n_team_games"] == 0
    assert all(r["diff"] is None for r in league["side"])


def _champion_world() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """40 games T1 vs X: T1 picks A in games 1 to 20 (all won) and B in games 21 to 40 (all lost);
    it also picks C in games 1 to 3."""
    results = [(o, "T1", "X", "T1" if o <= 20 else "X", 1800 + o) for o in range(1, 41)]
    picks = [(f"g{o}", "T1", "A" if o <= 20 else "B") for o in range(1, 41)]
    picks += [(f"g{o}", "T1", "C") for o in (1, 2, 3)]
    drafts = pd.DataFrame([(g, i, "pick", team, champ) for i, (g, team, champ) in enumerate(picks)],
                          columns=["game_id", "seq", "kind", "team_id", "champion"])
    return _games(results), drafts, _events([])


def _card(out: dict, champion: str, outcome: str) -> dict:
    return next(c for c in out["champions"] if (c["champion"], c["outcome"]) == (champion, outcome))


def test_each_usual_pick_gets_three_exploratory_cards_and_n_comparisons_counts_them_all():
    out = _denial("LLLLLHHHHHM")
    assert out["usual_picks_n"] == 10 and out["n_comparisons"] == 9 * 3 + 3 * 10
    assert len(out["champions"]) == 30
    assert {c["outcome"] for c in out["champions"]} == {"first_drake", "win_rate", "game_length"}
    assert all(c["exploratory"] and c["condition"] == "champion" and c["n_comparisons"] == 57
               and c["league_diff"] is None for c in out["champions"])
    # P01 is picked in game 2 of the 5 L series (won) and game 1 of the 5 H series (lost): 5 of 10
    # games; the other 23 games hold the remaining 12 of T1's 17 wins
    card = _card(out, "P01", "win_rate")
    assert (card["n_a"], card["n_b"], card["value_a"], card["value_b"]) == (10, 23, 0.5, 12 / 23)
    assert card["diff"] == pytest.approx(newcombe_diff(5, 10, 12, 23).diff)


def test_a_champion_card_is_never_strong_even_with_15_games_each_side():
    games, drafts, events = _champion_world()
    out = team_bridge(games, drafts, events, "T1", "all")
    card = _card(out, "A", "win_rate")  # 20 of 20 won with A, 0 of 20 without
    assert (card["n_a"], card["n_b"], card["diff"]) == (20, 20, 1.0)
    assert card["ci_low"] > 0 and card["label"] == "suggestive" and card["exploratory"] is True
    assert _card(out, "B", "win_rate")["diff"] == -1.0
    assert _card(out, "A", "game_length")["value_a"] == 1810.5  # median of 1801 to 1820


def test_a_champion_with_fewer_than_8_games_gives_not_enough_data():
    games, drafts, events = _champion_world()
    card = _card(team_bridge(games, drafts, events, "T1", "all"), "C", "win_rate")
    assert (card["n_a"], card["n_b"], card["label"]) == (3, 37, "not_enough_data")
    assert all(card[key] is None for key in ("value_a", "value_b", "diff", "ci_low", "ci_high"))


def test_no_usual_picks_means_no_cards_and_only_the_condition_comparisons():
    short = _denial("L")
    assert (short["champions"], short["n_comparisons"]) == ([], 27)
    assert _denial("LLLLLHHHHHM", team_id="nobody")["n_comparisons"] == 27


def test_lead_summary_gives_degenerate_and_labelled_shares_per_lead_outcome():
    games, drafts, events = _side_world()  # no events: every lead is 0, so the side interval is [0, 0]
    summary = lead_summary([team_bridge(games, drafts, events, "T1", "all")])
    assert list(summary) == ["kills_lead_15", "towers_lead_15", "gold_lead_15"]
    # denial and Game 1 (7 games) are thin; only the side result has an interval
    assert summary["kills_lead_15"] == {"n_results": 3, "n_interval": 1, "degenerate_share": 1.0,
                                        "labelled_share": 1 / 3}
    assert summary["gold_lead_15"] == {"n_results": 3, "n_interval": 0, "degenerate_share": None,
                                       "labelled_share": 0.0}  # no team_nw given


def test_print_report_shows_aggregates_but_no_game_ids(capsys):
    print_report(_denial("LLLLLHHHHHM"))
    text = capsys.readouterr().out
    assert "T1 [all]: 33 games, 10 usual picks, 57 comparisons" in text
    assert "low_n=10  high_n=12" in text and "0=5  1=5  2=5  3=2  4+=5" in text
    assert "champion cards (exploratory)" in text and "zero=" in text
    assert "g1" not in text and "S0" not in text


def test_print_report_ranks_champion_cards_within_each_outcome(capsys):
    bridge = _denial("LLLLLHHHHHM")
    cards = [{"champion": "A", "outcome": o, "label": "suggestive", "diff": d, "n_a": 9, "n_b": 9,
              "ci_low": 0.0, "ci_high": 1.0, "league_diff": None}
             for o, d in (("game_length", -300.0), ("game_length", 200.0), ("game_length", 100.0),
                          ("first_drake", 0.1), ("win_rate", -0.2))]
    print_report({**bridge, "champions": cards})
    text = capsys.readouterr().out
    assert "first_drake" in text.split("champion cards")[1] and "win_rate" in text.split("champion cards")[1]
    assert text.split("champion cards")[1].count("game_length") == 2  # CARDS_SHOWN per outcome


def _write_cache(path) -> None:
    games, events, nw = _world(12)
    drafts = pd.DataFrame([("g1", "T1", "pick", "A")], columns=["game_id", "team_id", "kind", "champion"])
    con = duckdb.connect(str(path))
    for name, frame in ("games", games), ("events", events), ("team_nw", nw), ("drafts", drafts):
        con.register("frame", frame)
        con.execute(f"create table {name} as select * from frame")
        con.unregister("frame")
    con.close()


def test_the_cli_prints_one_team_and_the_lead_summary(tmp_path, monkeypatch, capsys):
    _write_cache(tmp_path / "cache.duckdb")
    monkeypatch.setattr(sys, "argv", ["bridge", "--cache", str(tmp_path / "cache.duckdb"), "--team", "t1"])
    main()
    text = capsys.readouterr().out
    assert "T1 [all]: 12 games" in text and "lead outcomes" in text and "kills_lead_15" in text
    assert "g1" not in text


def test_the_cli_all_teams_prints_only_the_lead_summary(tmp_path, monkeypatch, capsys):
    _write_cache(tmp_path / "cache.duckdb")
    monkeypatch.setattr(sys, "argv", ["bridge", "--cache", str(tmp_path / "cache.duckdb"), "--all-teams"])
    main()
    text = capsys.readouterr().out
    assert "2 teams x 3 windows" in text and "gold_lead_15" in text and "denial:" not in text


def test_a_whole_window_group_reproduces_the_macro_metrics(n=12):
    games, events, nw = _world(n)
    macro = team_macro(games, events, "T1", "all", nw)
    rows = outcome_table(games, events, nw).query("team_id == 'T1'")
    got = {o: compare(rows, rows, o, "all") for o in OUTCOMES}
    for outcome, key in (("first_drake", "first_drake"), ("first_tower", "first_tower")):
        assert got[outcome]["value_a"] == macro[key]["value"] and got[outcome]["n_a"] == macro[key]["n"]
        time = got[f"{outcome}_time"]
        assert time["value_a"] == macro[key]["median_s"] and time["n_a"] == macro[key]["n_median"]
    assert (got["first_drake"]["value_a"], got["first_drake_time"]["n_a"]) == (8 / 12, 8)
    assert got["game_length"]["value_a"] == macro["game_length"]["median_s"]
    assert (got["win_rate"]["value_a"], got["win_rate"]["n_a"]) == (macro["win_rate"]["value"],
                                                                     macro["win_rate"]["n"])
    for lead in ("kills_lead_15", "towers_lead_15", "gold_lead_15"):
        assert got[lead]["value_a"] == macro[lead]["median"] and got[lead]["n_a"] == macro[lead]["n"]
    assert got["gold_lead_15"]["n_a"] == 11  # g5 has no reading for X
