"""App display helpers: formatting, badge names and the plain-language bridge text (invented numbers)."""
import pytest

from display import (DRAFT_KEYS, MINUS, NO_DATA, NO_NAME, NO_ROLE, OUTCOME_KIND, badge_key, badge_tooltip,
                     bridge_sentence, bridge_view, collapse_points, condition_text, draft_rows, excluded_text,
                     fallback_sections, filter_note, format_change, format_interval, format_value, games_text,
                     has_draft_tables, has_fearless, hidden_note, is_thin, n_text, outcome_text,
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


def test_filter_note_names_team_window_and_the_missing_league_and_patch_filters():
    assert filter_note("Cloud9 Kia", "Last 20 games") == (
        "Filters: team Cloud9 Kia, last 20 games. "
        "All leagues and patches are included (there is no league or patch filter yet).")
    assert filter_note("T1", "All games").startswith("Filters: team T1, all games.")


@pytest.mark.parametrize("value, kind, text", [
    (0.6, "rate", "60%"), (0.0, "rate", "0%"), (450, "seconds", "7:30"), (65, "seconds", "1:05"),
    (2, "kills", "+2 kills"), (1.5, "towers", "+1.5 towers"), (-0.5, "kills", f"{MINUS}0.5 kills"),
    (0, "kills", "0 kills"), (1250, "gold", "+1,250 gold"), (-300, "gold", f"{MINUS}300 gold"),
    (None, "rate", NO_DATA), (None, "gold", NO_DATA)])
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
