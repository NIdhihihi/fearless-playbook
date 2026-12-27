"""App display helpers: formatting, badge names and the plain-language bridge text (invented numbers)."""
import pytest

from display import (DRAFT_KEYS, MACRO_KEYS, MINUS, NO_DATA, NO_NAME, NO_ROLE, OUTCOME_KIND, all_thin_note,
                     badge_key, badge_tooltip, baseline_note, bridge_sections, comparisons_note,
                     denial_count_rows, exploratory_cards, exploratory_note, has_bridge,
                     bridge_sentence, bridge_view, collapse_points, condition_text, draft_rows, excluded_text,
                     fallback_sections, filter_note, format_change, format_interval, format_value, games_text,
                     has_draft_tables, has_fearless, has_macro, hidden_note, is_thin, macro_cards, n_text, outcome_text,
                     overview_header, phase_help, player_rows, role_text, series_text, side_games, side_rows,
                     usual_pick_rows)
from fearless_playbook.constants import OUTCOMES


def result(**changes) -> dict:
    base = {"condition": "denial", "outcome": "first_drake", "value_a": 0.6, "value_b": 0.4,
            "n_a": 20, "n_b": 15, "diff": 0.2, "ci_low": 0.05, "ci_high": 0.35,
            "label": "strong", "league_diff": 0.1}
    return {**base, **changes}


@pytest.mark.parametrize("n, thin", [(None, True), (0, True), (7, True), (8, False), (15, False)])
def test_is_thin(n, thin):
    assert is_thin(n) is thin


def test_n_text_pluralises():
    assert n_text(18) == "in 18 games"
    assert n_text(1) == "in 1 game"


@pytest.mark.parametrize("n, text", [(0, "0 games"), (1, "1 game"), (20, "20 games")])
def test_games_text_pluralises(n, text):
    assert games_text(n) == text


@pytest.mark.parametrize("n, text", [(0, "0 series"), (1, "1 series"), (9, "9 series"),
                                     (None, "series: rebuild the snapshot")])
def test_series_text(n, text):
    assert series_text(n) == text


def test_overview_header_names_team_games_series_and_window():
    header = overview_header("Cloud9 Kia", "Last 20 games", 20, 9)
    assert header == {"title": "Cloud9 Kia", "facts": "20 games \u00b7 9 series \u00b7 Last 20 games",
                      "thin": False}


def test_overview_header_singular_thin_and_missing_series():
    one = overview_header("Team X", "All games", 1, 1)
    assert one["facts"] == "1 game \u00b7 1 series \u00b7 All games" and one["thin"] is True
    assert overview_header("Team X", "All games", 8, 3)["thin"] is False  # 8 is not thin
    old = overview_header("Team X", "All games", 12, None)
    assert old["facts"] == "12 games \u00b7 series: rebuild the snapshot \u00b7 All games"


def test_overview_header_without_a_team_name_does_not_crash():
    assert overview_header(None, "All games", 3, 1)["title"] == "Unknown team"
    assert "team Unknown team," in filter_note(None, "All games")


def test_filter_note_names_team_window_and_default_scope():
    assert filter_note("Cloud9 Kia", "Last 20 games") == (
        "Filters: team Cloud9 Kia, last 20 games. All leagues and patches.")
    assert filter_note("T1", "All games").startswith("Filters: team T1, all games.")


@pytest.mark.parametrize("value, kind, text", [
    (0.6, "rate", "60%"), (0.0, "rate", "0%"), (450, "seconds", "7:30"), (65, "seconds", "1:05"),
    (2, "kills", "+2 kills"), (1.5, "towers", "+1.5 towers"), (-0.5, "kills", f"{MINUS}0.5 kills"),
    (0, "kills", "0 kills"), (1250, "gold", "+1,250 gold"), (-300, "gold", f"{MINUS}300 gold"),
    (2.1333, "grubs", "2.1 grubs"), (0, "grubs", "0.0 grubs"),
    (None, "rate", NO_DATA), (None, "gold", NO_DATA), (None, "grubs", NO_DATA)])
def test_format_value(value, kind, text):
    assert format_value(value, kind) == text


@pytest.mark.parametrize("value, kind, text", [
    (0.12, "rate", "+12 pts"), (-0.05, "rate", f"{MINUS}5 pts"), (25, "seconds", "+0:25"),
    (-65, "seconds", f"{MINUS}1:05"), (3, "kills", "+3 kills"), (None, "seconds", NO_DATA)])
def test_format_change(value, kind, text):
    assert format_change(value, kind) == text


def test_format_interval():
    assert format_interval(0.05, 0.35, "rate") == "95% interval +5 pts to +35 pts"
    assert format_interval(None, None, "rate") == "no interval"


@pytest.mark.parametrize("args, key", [
    (("not_enough_data", 3, 20, None, None), "not_enough_data"),
    (("suggestive", 8, 14, 0.1, 0.4), "suggestive"),
    (("suggestive", 15, 14, -0.1, 0.4), "suggestive"),
    (("suggestive", 15, 15, -0.1, 0.4), "no_clear_difference"),
    (("suggestive", 40, 40, 0.0, 0.4), "no_clear_difference"),
    (("suggestive", 40, 40, None, None), "suggestive"),
    (("suggestive", None, None, None, None), "suggestive"),
    (("strong", 20, 20, 0.1, 0.4), "strong"),
    (("surprise", 20, 20, 0.1, 0.4), "not_enough_data")])
def test_badge_key(args, key):
    assert badge_key(*args) == key


def test_badge_tooltips_name_the_thresholds():
    assert "15" in badge_tooltip("strong") and "8" in badge_tooltip("not_enough_data")
    assert all(badge_tooltip(key) for key in ("strong", "suggestive", "no_clear_difference", "not_enough_data"))


def test_every_outcome_has_a_kind_and_text():
    assert set(OUTCOME_KIND) == set(OUTCOMES)
    assert all(outcome_text(outcome) for outcome in OUTCOMES)
    assert outcome_text("gold_lead_15") == "their median gold lead at the first recorded state at or after 15:00"


def test_denial_story_runs_low_to_high_with_signs_flipped():
    view = bridge_view(result())
    assert (view["from_value"], view["to_value"], view["n_from"], view["n_to"]) == (0.6, 0.4, 20, 15)
    assert view["change"] == pytest.approx(-0.2)
    assert (view["ci_low"], view["ci_high"]) == (pytest.approx(-0.35), pytest.approx(-0.05))
    assert view["league_change"] == pytest.approx(-0.1)
    assert bridge_sentence(result()) == ("When 2 or more of their usual picks are locked, how often they "
                                         "take the first drake moves from 60% to 40% (n = 20 vs 15).")


def test_game_number_and_side_sentences():
    game = bridge_sentence(result(condition="game_number", outcome="game_length", value_a=1800, value_b=1900))
    assert game == ("When the series reaches Game 2 or later, the median game length moves from "
                    "30:00 to 31:40 (n = 20 vs 15).")
    side = bridge_sentence(result(condition="side", outcome="win_rate", value_a=0.5, value_b=0.7))
    assert side == "When they play red side, their win rate moves from 50% to 70% (n = 20 vs 15)."


def test_lead_outcome_sentence_uses_signed_units():
    text = bridge_sentence(result(outcome="gold_lead_15", value_a=500, value_b=-250))
    assert "moves from +500 gold to " + MINUS + "250 gold" in text


def test_champion_card_runs_without_to_with():
    card = result(condition="champion", champion="Ahri", value_a=0.7, value_b=0.5, n_a=10, n_b=12,
                  diff=0.2, ci_low=0.0, ci_high=0.4, label="suggestive", league_diff=None, exploratory=True)
    view = bridge_view(card)
    assert (view["from_value"], view["to_value"], view["n_from"], view["n_to"]) == (0.5, 0.7, 12, 10)
    assert (view["change"], view["ci_low"], view["ci_high"]) == (0.2, 0.0, 0.4)
    assert view["league_change"] is None
    assert condition_text("champion", "Ahri") == "they pick Ahri"
    assert bridge_sentence(card) == ("When they pick Ahri, how often they take the first drake moves "
                                     "from 50% to 70% (n = 12 vs 10).")


def _results(condition: str, label: str = "suggestive") -> list[dict]:
    return [result(condition=condition, outcome=outcome, label=label) for outcome in OUTCOMES]


def _bridge(denial_label: str = "suggestive") -> dict:
    return {"n_games": 20, "usual_picks_n": 10, "n_comparisons": 57,
            "denial": {"low_n": 15, "high_n": 4, "results": _results("denial", denial_label),
                       "denial_counts": {"0": 5, "1": 10, "2": 3, "3": 1, "4+": 0}},
            "game_number": {"game1_n": 8, "later_n": 12, "results": _results("game_number")},
            "side": {"blue_n": 10, "red_n": 10, "results": _results("side")},
            "champions": []}


def test_bridge_sections_come_in_order_with_nine_results_each():
    sections = bridge_sections(_bridge())
    assert [s["key"] for s in sections] == ["denial", "game_number", "side"]
    assert all([r["outcome"] for r in s["results"]] == list(OUTCOMES) for s in sections)
    assert all(s["title"] and s["intro"] for s in sections)
    assert [s["group_text"] for s in sections] == [
        "Low denial: 15 games; High denial: 4 games.", "Game 1: 8 games; Game 2 or later: 12 games.",
        "Blue side: 10 games; Red side: 10 games."]
    assert "reference group" in sections[0]["intro"] and "2 or more" in sections[0]["intro"]


def test_all_thin_section_is_flagged_and_keeps_both_counts():
    sections = bridge_sections(_bridge("not_enough_data"))
    assert [s["all_thin"] for s in sections] == [True, False, False]
    note = all_thin_note(sections[0])
    assert "15 games" in note and "4 games" in note and "8 games" in note


def test_a_mixed_section_is_not_all_thin():
    bridge = _bridge()
    bridge["denial"]["results"][0] = result(label="not_enough_data")
    assert bridge_sections(bridge)[0]["all_thin"] is False


def test_thin_bridge_card_text_has_counts_and_no_values():
    text = bridge_sentence(result(label="not_enough_data", value_a=None, value_b=None, diff=None,
                                  ci_low=None, ci_high=None, n_a=4, n_b=20, league_diff=None))
    assert "n = 4 vs 20" in text and "Not enough data".lower() in text and "%" not in text


def test_sections_read_reference_to_other_group():
    sections = bridge_sections(_bridge())
    texts = [bridge_sentence(s["results"][-1]) for s in sections]  # win rate, a=0.6 and b=0.4
    assert "2 or more of their usual picks are locked" in texts[0] and "from 60% to 40%" in texts[0]
    assert "Game 2 or later" in texts[1] and "from 60% to 40%" in texts[1]
    assert "red side" in texts[2] and "from 60% to 40%" in texts[2]


def test_denial_count_rows_grey_rows_under_eight_games():
    rows = denial_count_rows({"0": 5, "1": 10, "2": 8, "3": 1, "4+": 0})
    assert [r["count"] for r in rows] == ["0", "1", "2", "3", "4+"]
    assert [r["thin"] for r in rows] == [True, False, False, True, True]
    assert rows[1]["n_text"] == "10 games" and rows[3]["n_text"] == "1 game"


def test_denial_count_rows_handle_missing_keys_and_none():
    rows = denial_count_rows({"0": 9})
    assert [r["n_games"] for r in rows] == [9, 0, 0, 0, 0] and rows[0]["thin"] is False
    assert len(denial_count_rows(None)) == 5 and all(r["thin"] for r in denial_count_rows(None))


def _champion(champion: str, outcome: str, label: str) -> dict:
    return result(condition="champion", champion=champion, outcome=outcome, label=label, league_diff=None,
                  exploratory=True, n_comparisons=57)


def test_exploratory_cards_drop_thin_cards_count_them_and_sort():
    cards = [_champion("Vi", "win_rate", "suggestive"), _champion("Ahri", "win_rate", "suggestive"),
             _champion("Ahri", "first_drake", "no_clear_difference"),
             _champion("Ahri", "game_length", "not_enough_data"), _champion("Vi", "first_drake", "not_enough_data")]
    out = exploratory_cards(cards)
    assert out["hidden_count"] == 2
    assert [(c["champion"], c["outcome"]) for c in out["shown"]] == [
        ("Ahri", "first_drake"), ("Ahri", "win_rate"), ("Vi", "win_rate")]


def test_exploratory_cards_handle_an_empty_or_missing_list():
    assert exploratory_cards([]) == {"shown": [], "hidden_count": 0}
    assert exploratory_cards(None) == {"shown": [], "hidden_count": 0}


def test_comparisons_note_gives_the_count_and_survives_a_missing_one():
    assert "57 comparisons" in comparisons_note(57) and "by chance" in comparisons_note(57)
    assert "many comparisons" in comparisons_note(None)


def test_exploratory_note_reports_hidden_cards_and_the_missing_league_baseline():
    assert "Hidden for thin data" in exploratory_note(12) and ": 12." in exploratory_note(12)
    assert "Hidden" not in exploratory_note(0)
    assert "no league comparison" in exploratory_note(0).lower()


def test_has_bridge_is_false_for_old_or_missing_blocks():
    assert has_bridge(_bridge()) is True
    assert has_bridge(None) is False and has_bridge({}) is False
    assert has_bridge({"n_games": 3}) is False
    assert has_bridge({key: value for key, value in _bridge().items() if key != "side"}) is False


def _row(champion: str, count: int, n_games: int) -> dict:
    return {"champion": champion, "count": count, "n_games": n_games, "rate": count / n_games}


def test_draft_rows_add_text_and_a_thin_flag_at_the_8_game_line():
    rows = draft_rows([_row("Ahri", 3, 7), _row("Vi", 4, 8)])
    assert rows[0] == {"champion": "Ahri", "count": 3, "n_games": 7, "rate": 3 / 7, "rate_text": "43%",
                       "count_text": "3 of 7", "n_text": "7 games", "thin": True}
    assert rows[1]["thin"] is False and rows[1]["rate_text"] == "50%" and rows[1]["n_text"] == "8 games"
    assert draft_rows([_row("Zed", 1, 1)])[0]["n_text"] == "1 game"
    assert draft_rows([]) == [] and draft_rows(None) == []


def _draft() -> dict:
    return {"n_games": 12, "n_games_blue": 7, "n_games_red": 5, "bans_phase1": [], "bans_phase2": [],
            "picks_all": [_row("Ahri", 6, 12)], "picks_blue": [_row("Vi", 5, 7)],
            "picks_red": [_row("Jinx", 2, 5)], "first_picks": []}


def test_side_toggle_picks_the_table_and_the_game_count_of_that_side():
    draft = _draft()
    assert [side_rows(draft, s)[0]["champion"] for s in ("All", "Blue", "Red")] == ["Ahri", "Vi", "Jinx"]
    assert [side_games(draft, s) for s in ("All", "Blue", "Red")] == [12, 7, 5]
    assert side_rows(draft, "Red")[0]["thin"] is True  # 5 games on red
    assert side_rows({}, "Blue") == [] and side_games({}, "Blue") == 0


def test_has_draft_tables_is_false_for_an_old_or_missing_block():
    assert has_draft_tables(_draft()) is True
    assert has_draft_tables({}) is False and has_draft_tables(None) is False
    old = {key: value for key, value in _draft().items() if key != DRAFT_KEYS[0]}
    assert has_draft_tables(old) is False


def test_phase_help_names_the_ban_round():
    assert phase_help(1).startswith("Ban round 1") and phase_help(2).startswith("Ban round 2")


@pytest.mark.parametrize("role, text", [("top", "Top"), ("jungle", "Jungle"), (None, NO_ROLE), ("", NO_ROLE)])
def test_role_text(role, text):
    assert role_text(role) == text


def test_filter_and_baseline_notes_reflect_league_and_patch():
    assert "All leagues and patches" in filter_note("C9", "All games")
    assert "League: LCK (all patches)" in filter_note("C9", "All games", league="LCK")
    assert "Patch: 15.1 (all leagues)" in filter_note("C9", "All games", patch="15.1")
    assert "all teams in LCK" in baseline_note(league="LCK")
    assert "all teams on patch 15.1" in baseline_note(patch="15.1")


def test_player_rows_show_name_role_games_and_top_champions():
    players = [{"player_name": "Alpha", "n_games": 9, "role": "mid",
                "champions": [_row(f"c{i}", 9 - i, 9) for i in range(7)]},
               {"player_name": None, "n_games": 3, "role": None, "champions": []}]
    first, second = player_rows(players)
    assert (first["name"], first["role"], first["n_text"], first["thin"]) == ("Alpha", "Mid", "9 games", False)
    assert first["champions"] == "c0 (9), c1 (8), c2 (7), c3 (6), c4 (5)"  # five champions
    assert (second["name"], second["role"], second["thin"]) == (NO_NAME, NO_ROLE, True)
    assert second["champions"] == "no champion data"
    assert player_rows(None) == []


def _by_game() -> list[dict]:
    """Invented by_game rows: Game 4 has 4 series (hidden), Game 5 has none."""
    fallbacks = [_row("Ahri", 5, 7), _row("Vi", 4, 9)]
    return [{"game_number": 1, "series_n": 12, "locked_share_of_usual": 0.0, "top_fallbacks": []},
            {"game_number": 2, "series_n": 10, "locked_share_of_usual": 0.25, "top_fallbacks": []},
            {"game_number": 3, "series_n": 5, "locked_share_of_usual": 0.4, "top_fallbacks": fallbacks},
            {"game_number": 4, "series_n": 4, "locked_share_of_usual": None, "top_fallbacks": None},
            {"game_number": 5, "series_n": 0, "locked_share_of_usual": None, "top_fallbacks": None}]


def test_collapse_points_hide_a_game_number_with_no_stored_share():
    points = collapse_points(_by_game())
    assert [p["hidden"] for p in points] == [False, False, False, True, True]
    assert points[0]["share"] == 0.0 and points[0]["share_text"] == "0%"  # Game 1 is 0%
    assert points[2]["share_text"] == "40%" and points[2]["series_n"] == 5  # 5 series is shown
    assert points[3]["share"] is None and points[3]["share_text"] == "" and points[3]["series_n"] == 4
    assert points[3]["note"] == hidden_note() and points[0]["note"] == ""
    assert (points[1]["label"], points[1]["n_label"]) == ("Game 2", "n = 10 series")
    assert collapse_points(None) == []


def test_hidden_note_names_the_5_series_minimum():
    assert hidden_note() == "Fewer than 5 series reached this game, so no value is shown."


def test_fallback_sections_cover_games_3_to_5_with_thin_rows_and_hidden_games():
    sections = fallback_sections(_by_game())
    assert [s["game_number"] for s in sections] == [3, 4, 5]
    assert [s["hidden"] for s in sections] == [False, True, True]
    assert sections[1]["rows"] == [] and sections[1]["series_n"] == 4
    assert [(r["champion"], r["thin"]) for r in sections[0]["rows"]] == [("Ahri", True), ("Vi", False)]
    assert [s["game_number"] for s in fallback_sections(_by_game(), first_game=2)] == [2, 3, 4, 5]


def test_an_empty_fallback_list_on_a_shown_game_is_kept():
    shown = [s for s in fallback_sections(_by_game(), first_game=1) if s["game_number"] == 2][0]
    assert shown["hidden"] is False and shown["rows"] == []
    assert fallback_sections(None) == []


def test_has_fearless_is_false_for_an_old_or_missing_block():
    block = {"usual_picks": [], "by_game": _by_game()}
    assert has_fearless(block) is True
    assert has_fearless({}) is False and has_fearless(None) is False
    assert has_fearless({"usual_picks": []}) is False


def test_usual_pick_rows_and_excluded_text():
    block = {"usual_picks": [_row("Ahri", 6, 12)], "excluded_games": 0, "excluded_series": 0}
    assert usual_pick_rows(block)[0]["count_text"] == "6 of 12"
    assert usual_pick_rows({}) == [] and excluded_text(block) == ""
    text = excluded_text({"excluded_games": 3, "excluded_series": 2})
    assert text == "3 games in 2 series left out: games after a missing game number are excluded."
    assert excluded_text({"excluded_games": 1, "excluded_series": 1}).startswith("1 game in 1 series")


def test_not_enough_data_gives_counts_and_no_claim():
    thin = result(value_a=None, value_b=None, diff=None, ci_low=None, ci_high=None, n_a=3, n_b=20,
                  label="not_enough_data")
    text = bridge_sentence(thin)
    assert "n = 3 vs 20" in text and "moves from" not in text and "%" not in text
    view = bridge_view(thin)
    assert view["change"] is None and view["ci_low"] is None and view["ci_high"] is None
    assert view["league_change"] == pytest.approx(-0.1)  # the league baseline is still known


def _first(value, n, median_s, n_median) -> dict:
    return {"value": value, "count": round(value * n), "n": n, "median_s": median_s, "n_median": n_median}


def _macro(**changes) -> dict:
    """An invented macro block (the snapshot shape)."""
    base = {"first_drake": _first(0.6, 20, 450, 12), "first_herald": _first(0.5, 20, None, 5),
            "first_tower": _first(0.55, 20, 780, 11), "first_kill": _first(0.5, 20, 200, 10),
            "grubs": {"value": 2.1333, "n": 20}, "baron_first": {"value": 0.35, "count": 7, "n": 20},
            "objective_priority": {"value": 0.375, "n": 20},
            "game_length": {"median_s": 1900, "n": 20},
            "gold_lead_15": {"mean": 900.0, "median": 1250.0, "n": 18},
            "kills_lead_15": {"mean": -0.5, "median": -1.0, "n": 20}}
    return {**base, **changes}


def _league() -> dict:
    return _macro(first_drake=_first(0.5, 400, 480, 190), grubs={"value": 2.0, "n": 400},
                   objective_priority={"value": 0.5, "n": 400})


def test_has_macro_needs_every_key():
    assert has_macro(_macro()) is True
    assert has_macro({}) is False and has_macro(None) is False
    assert has_macro({k: v for k, v in _macro().items() if k != "objective_priority"}) is False


def test_macro_cards_are_three_rows_of_4_4_and_2_in_the_agreed_order():
    rows = macro_cards(_macro(), _league())
    assert [len(row) for row in rows] == [4, 4, 2]
    assert [c["title"] for row in rows for c in row] == [
        "First drake", "First herald", "First tower", "First kill", "Void grubs", "Baron first",
        "Objective priority", "Game length", "Gold lead at 15:00", "Kills lead at 15:00"]
    assert all(card["help"] for row in rows for card in row)
    assert rows[2][0]["help"] == (
        "Team net worth minus the opponent's at the first recorded game state at or after 15:00; "
        "positive means the team has more gold.")
    assert "n counts games with at least one decided race" in rows[1][2]["help"]


def test_a_first_objective_card_has_a_rate_line_and_a_median_time_line_with_baselines():
    rate, median = macro_cards(_macro(), _league())[0][0]["lines"]
    assert (rate["value_text"], rate["n_text"], rate["baseline_text"], rate["thin"]) == (
        "60%", "in 20 games", "50%", False)
    assert (median["value_text"], median["n_text"], median["baseline_text"], median["thin"]) == (
        "7:30", "in 12 games", "8:00", False)


def test_a_null_median_is_thin_while_the_rate_stays_normal():
    card = macro_cards(_macro(), _league())[0][1]  # herald: median null below 8 games in the snapshot
    rate, median = card["lines"]
    assert rate["thin"] is False and rate["value_text"] == "50%"
    assert median["thin"] is True and median["value_text"] == NO_DATA and median["n_text"] == "in 5 games"
    assert median["baseline_text"] is None  # no baseline next to a thin value


def test_the_median_is_shown_at_exactly_8_games_and_thin_at_7_with_a_stored_value():
    shown = macro_cards(_macro(first_kill=_first(0.5, 20, 200, 8)), None)[0][3]["lines"][1]
    assert shown["thin"] is False and shown["value_text"] == "3:20"
    thin = macro_cards(_macro(first_kill=_first(0.5, 20, 200, 7)), None)[0][3]["lines"][1]
    assert thin["thin"] is True  # judged by its own n, even if a value were stored


def test_a_rate_or_grubs_mean_under_8_games_is_thin_and_has_no_baseline():
    block = _macro(first_drake=_first(0.5, 6, None, 0), grubs={"value": 1.5, "n": 7})
    rows = macro_cards(block, _league())
    drake, grubs = rows[0][0]["lines"][0], rows[1][0]["lines"][0]
    assert drake["thin"] is True and drake["n_text"] == "in 6 games" and drake["baseline_text"] is None
    assert grubs["thin"] is True and grubs["value_text"] == "1.5 grubs"
    assert macro_cards(block, _league())[1][1]["lines"][0]["thin"] is False  # baron, n = 20


def test_objective_priority_uses_games_as_n_and_hides_a_thin_baseline():
    thin = macro_cards(_macro(objective_priority={"value": 0.375, "n": 2}), _league())[1][2]["lines"][0]
    assert (thin["value_text"], thin["n_text"], thin["baseline_text"], thin["thin"]) == (
        "38%", "in 2 games", None, True)
    shown = macro_cards(_macro(objective_priority={"value": 0.5, "n": 8}), _league())[1][2]["lines"][0]
    assert (shown["value_text"], shown["n_text"], shown["baseline_text"], shown["thin"]) == (
        "50%", "in 8 games", "50%", False)


def test_single_line_cards_use_the_right_field_and_kind():
    rows = macro_cards(_macro(), _league())
    grubs, baron, priority, length = (c["lines"][0] for c in rows[1])
    assert (grubs["value_text"], grubs["baseline_text"], grubs["kind"]) == ("2.1 grubs", "2.0 grubs", "grubs")
    assert (baron["value_text"], baron["baseline_text"]) == ("35%", "35%")
    assert (priority["value_text"], priority["baseline_text"]) == ("38%", "50%")
    assert (length["value_text"], length["baseline_text"]) == ("31:40", "31:40")


def test_leads_show_signed_text_and_their_own_n():
    gold, kills = (c["lines"][0] for c in macro_cards(_macro(), _league())[2])
    assert (gold["value_text"], gold["n_text"], gold["baseline_text"]) == ("+1,250 gold", "in 18 games", "+1,250 gold")
    assert kills["value_text"] == f"{MINUS}1 kills" and kills["n_text"] == "in 20 games"


def test_a_missing_or_empty_league_gives_no_baseline_and_no_error():
    for league in (None, {}, {"first_drake": None}):
        lines = [line for row in macro_cards(_macro(), league) for card in row for line in card["lines"]]
        assert len(lines) == 14 and all(line["baseline_text"] is None for line in lines)
    one_null = _league()
    one_null["grubs"] = {"value": None, "n": 400}
    rows = macro_cards(_macro(), one_null)
    assert rows[1][0]["lines"][0]["baseline_text"] is None and rows[0][0]["lines"][0]["baseline_text"] == "50%"


def test_baseline_note_says_it_is_all_teams_and_all_games():
    assert "all teams and all games" in baseline_note() and "window" in baseline_note()
