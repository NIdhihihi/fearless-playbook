"""Game plan text: top bans, game flow, strongest bridge results and the footer (invented numbers)."""
import json
from pathlib import Path

from display import MINUS, NO_DATA, no_baseline_note, thin_note
from plan_text import NO_INSIGHT, NO_SECOND, build_plan, footer_text, game_flow, strongest_bridge, top_bans


STYLE = Path(__file__).resolve().parents[1] / "app" / "style.css"


def _ban(champion: str, count: int, n_games: int = 20) -> dict:
    return {"champion": champion, "count": count, "n_games": n_games, "rate": count / n_games}


def _first(value, n, median_s, n_median) -> dict:
    return {"value": value, "count": round(value * n), "n": n, "median_s": median_s, "n_median": n_median}


def _macro(**changes) -> dict:
    base = {"first_drake": _first(0.6, 20, 450, 12), "first_herald": _first(0.5, 20, None, 5),
            "first_tower": _first(0.55, 20, 780, 11), "first_kill": _first(0.5, 20, 200, 10),
            "grubs": {"value": 2.1333, "n": 20}, "baron_first": {"value": 0.35, "count": 7, "n": 20},
            "objective_priority": {"value": 0.5, "n": 20},
            "game_length": {"median_s": 1900, "n": 20},
            "gold_lead_15": {"mean": 900.0, "median": 1250.0, "n": 18},
            "kills_lead_15": {"mean": -0.5, "median": -1.0, "n": 20}}
    return {**base, **changes}


def _league() -> dict:
    return _macro(first_drake=_first(0.5, 400, 480, 190), first_herald=_first(0.5, 400, 600, 150))


def _res(condition="side", outcome="first_drake", label="strong", n_a=20, n_b=20, diff=0.2,
         ci_low=0.05, ci_high=0.35, league_diff=0.1) -> dict:
    return {"condition": condition, "outcome": outcome, "label": label, "value_a": 0.6, "value_b": 0.4,
            "n_a": n_a, "n_b": n_b, "diff": diff, "ci_low": ci_low, "ci_high": ci_high,
            "league_diff": league_diff}


def _thin_res(condition: str) -> dict:
    return _res(condition, label="not_enough_data", n_a=3, n_b=20, diff=None, ci_low=None, ci_high=None)


def _bridge(denial=(), game_number=(), side=(), champions=()) -> dict:
    return {"denial": {"results": list(denial) or [_thin_res("denial")], "low_n": 10, "high_n": 9},
            "game_number": {"results": list(game_number) or [_thin_res("game_number")],
                            "game1_n": 12, "later_n": 18},
            "side": {"results": list(side) or [_thin_res("side")], "blue_n": 15, "red_n": 15},
            "champions": list(champions)}


def _block(bridge=None, bans=None) -> dict:
    bans = [_ban("Lux", 12), _ban("Ahri", 9)] if bans is None else bans
    return {"draft": {"bans_phase1": bans}, "macro": _macro(), "bridge": bridge or _bridge()}


def test_top_bans_are_the_three_most_banned_with_rate_and_n():
    bans = [_ban("Zed", 9), _ban("Yone", 3), _ban("Lux", 12), _ban("Ahri", 9)]
    rows = top_bans({"bans_phase1": bans})
    assert [row["champion"] for row in rows] == ["Lux", "Ahri", "Zed"]  # ties by champion name
    assert (rows[0]["rate_text"], rows[0]["n_text"], rows[0]["count_text"]) == ("60%", "20 games", "12 of 20")
    assert all(row["thin"] is False for row in rows)


def test_a_ban_row_under_8_games_is_flagged_thin_and_missing_bans_give_nothing():
    rows = top_bans({"bans_phase1": [_ban("Lux", 12), _ban("Rare", 3, 6)]})
    assert [row["thin"] for row in rows] == [False, True]
    assert top_bans({"bans_phase1": []}) == [] and top_bans({}) == []


def test_game_flow_has_five_lines_with_team_value_baseline_and_n():
    lines = game_flow(_macro(), _league())
    assert [line["key"] for line in lines] == ["first_drake", "first_herald", "first_tower", "game_length",
                                               "gold_lead_15"]
    assert lines[0]["text"] == ("Takes the first drake in 60% of games (league 50%, in 20 games); "
                                "median time 7:30 (league 8:00, in 12 games).")
    assert lines[3]["text"] == "Games last a median of 31:40 (league 31:40, in 20 games)."
    assert lines[4]["text"] == ("Median gold lead at the first recorded state at or after 15:00 is "
                                "+1,250 gold (league +1,250 gold, in 18 games).")
    assert (lines[0]["n_text"], lines[0]["baseline_text"], lines[0]["thin"]) == ("in 20 games", "50%", False)


def test_a_median_under_8_games_reads_not_enough_data_while_the_rate_stays_readable():
    herald = game_flow(_macro(), _league())[1]
    assert herald["text"] == ("Takes the first herald in 50% of games (league 50%, in 20 games); "
                              f"median time {NO_DATA.lower()} (in 5 games).")
    assert herald["thin"] is False


def test_a_thin_value_shows_no_baseline_and_is_flagged():
    macro = _macro(first_drake=_first(0.5, 6, None, 0), gold_lead_15={"mean": 0.0, "median": 300.0, "n": 7})
    lines = game_flow(macro, _league())
    assert lines[0]["thin"] is True and lines[0]["baseline_text"] is None and "league" not in lines[0]["text"]
    assert lines[4]["thin"] is True and "league" not in lines[4]["text"]


def test_a_missing_league_gives_no_baselines():
    for league in (None, {}):
        assert all("league" not in line["text"] for line in game_flow(_macro(), league))


def test_strong_comes_before_suggestive_and_unreadable_results_are_skipped():
    bridge = _bridge(
        denial=[_res("denial", label="suggestive", n_a=10, n_b=9, ci_low=0.01, ci_high=0.4),
                _thin_res("denial")],
        game_number=[_res("game_number", label="suggestive", n_a=20, n_b=20, ci_low=-0.1, ci_high=0.3)],
        side=[_res("side")],
        champions=[{**_res("champion"), "champion": "Ahri"}])
    items = strongest_bridge(bridge)
    assert [(item["condition"], item["badge"]) for item in items] == [("side", "strong"),
                                                                      ("denial", "suggestive")]
    assert [item["badge_text"] for item in items] == ["Strong", "Suggestive"]


def test_no_clear_difference_and_champion_cards_never_become_insights():
    bridge = _bridge(game_number=[_res("game_number", label="suggestive", n_a=20, n_b=20, ci_low=-0.1,
                                       ci_high=0.3)],
                     champions=[{**_res("champion", label="strong"), "champion": "Ahri"}])
    assert strongest_bridge(bridge) == []


def test_ties_go_to_denial_then_game_number_then_side_then_the_larger_sample():
    bridge = _bridge(denial=[_res("denial", n_a=16, n_b=16)],
                     game_number=[_res("game_number", n_a=30, n_b=30)], side=[_res("side", n_a=40, n_b=40)])
    assert [item["condition"] for item in strongest_bridge(bridge)] == ["denial", "game_number"]
    bigger = _bridge(denial=[_res("denial", outcome="first_tower", n_a=16, n_b=16),
                             _res("denial", outcome="first_drake", n_a=25, n_b=30)])
    assert [item["outcome"] for item in strongest_bridge(bigger)] == ["first_drake", "first_tower"]


def test_a_bridge_item_tells_the_story_with_n_change_interval_and_league_change():
    item = strongest_bridge(_bridge(side=[_res("side")]))[0]
    assert item["sentence"] == ("When they play red side, how often they take the first drake moves from 60% "
                                "to 40% (n = 20 vs 20).")
    assert item["change_text"] == (f"Change {MINUS}20 pts (95% interval {MINUS}35 pts to {MINUS}5 pts); "
                                   f"the same split across the league: {MINUS}10 pts.")
    assert (item["n_a"], item["n_b"]) == (20, 20)
    no_league = strongest_bridge(_bridge(side=[_res("side", league_diff=None)]))[0]
    assert no_league["change_text"].endswith("no league comparison.")


def test_fewer_than_two_readable_results_gets_the_honest_line():
    one = build_plan("Bravo", "All games", {"n_games": 30, "n_series": 12}, _block(_bridge(side=[_res("side")])),
                     _league(), "2026-12-01")
    assert len(one["bridge"]) == 1 and one["bridge_notes"][-1] == NO_SECOND
    assert one["bridge_notes"][0].startswith(NO_DATA)  # denial has no readable result: said out loud
    none = build_plan("Bravo", "All games", {"n_games": 30, "n_series": 12}, _block(_bridge(side=[_thin_res("side")])),
                      _league(), "2026-12-01")
    assert none["bridge"] == [] and none["bridge_notes"][-1] == NO_INSIGHT


def test_two_readable_results_need_no_closing_line():
    bridge = _bridge(denial=[_res("denial")], side=[_res("side")])
    plan = build_plan("Bravo", "All games", {"n_games": 30, "n_series": 12}, _block(bridge), _league(), None)
    assert len(plan["bridge"]) == 2 and plan["bridge_notes"] == []


def test_the_footer_names_the_source_the_build_date_and_association_not_cause():
    assert footer_text("2026-12-01") == ("Source: GRID League of Legends match data, aggregated. "
                                         "Snapshot built 2026-12-01. Association, not cause.")
    assert "Snapshot built unknown." in footer_text(None)


def test_a_full_plan_holds_header_bans_flow_bridge_and_footer():
    bridge = _bridge(denial=[_res("denial")], side=[_res("side")])
    plan = build_plan("Bravo", "Last 20 games", {"n_games": 20, "n_series": 8}, _block(bridge), _league(),
                      "2026-12-01")
    assert (plan["title"], plan["thin"], plan["thin_note"]) == ("Bravo", False, "")
    assert plan["facts"] == "20 games \u00b7 8 series \u00b7 Last 20 games"
    assert plan["filters"].startswith("Filters: team Bravo, last 20 games.")
    assert [ban["champion"] for ban in plan["bans"]] == ["Lux", "Ahri"]
    assert len(plan["flow"]) == 5 and plan["flow_note"] == ""
    assert plan["footer"].endswith("Association, not cause.") and "2026-12-01" in plan["footer"]
    assert "game_id" not in json.dumps(plan)


def test_a_thin_team_is_greyed_with_no_bridge_claims():
    bridge = _bridge(denial=[_res("denial")], side=[_res("side")])  # even if a result were stored
    plan = build_plan(None, "All games", {"n_games": 7, "n_series": 3}, _block(bridge, [_ban("Lux", 5, 7)]),
                      _league(), "2026-12-01")
    assert plan["title"] == "Unknown team" and plan["thin"] is True and plan["thin_note"] == thin_note()
    assert plan["bridge"] == [] and plan["bridge_notes"] == [NO_INSIGHT]
    assert plan["bans"][0]["thin"] is True


def test_the_stylesheet_has_a_print_rule_that_hides_the_app_chrome_and_unlocks_scrolling():
    css = STYLE.read_text(encoding="utf-8")
    assert "@media print" in css
    print_css = css[css.index("@media print"):]
    assert '[data-testid="stSidebar"]' in print_css and '[data-testid="stHeader"]' in print_css
    assert "display: none" in print_css and "overflow: visible" in print_css and "#fff" in print_css
    assert ".fp-plan" in css and "break-inside: avoid" in css


def test_a_missing_league_is_said_once_and_a_missing_build_date_reads_unknown():
    plan = build_plan("Bravo", "All games", {"n_games": 20, "n_series": 8}, _block(), None, None)
    assert plan["flow_note"] == no_baseline_note() and "unknown" in plan["footer"]
