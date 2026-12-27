"""Smoke test: the app starts on an invented snapshot and shows the selectors on every page."""
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from fearless_playbook.constants import OUTCOMES  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app"
PAGES = sorted(path.name for path in (APP / "pages").glob("*.py"))
OVERVIEW = "1_Opponent_overview.py"
COUNTS = {"t1": {"all": (7, 3), "last_20": (7, 3), "last_10": (7, 3)},
          "t2": {"all": (30, 12), "last_20": (20, 8), "last_10": (10, 1)},
          "t3": {"all": (12, 5), "last_20": (12, 5), "last_10": (0, 0)}}
TEAMS = [{"team_id": "t1", "team_name": "Alpha", "n_games": 7},
         {"team_id": "t2", "team_name": "Bravo", "n_games": 30},
         {"team_id": "t3", "team_name": None, "n_games": 12}]


def _rows(n_games: int, names: tuple[str, ...]) -> list[dict]:
    return [{"champion": name, "count": n_games // (i + 2), "n_games": n_games,
             "rate": (n_games // (i + 2)) / n_games} for i, name in enumerate(names) if n_games]


def _draft(n_games: int) -> dict:
    """An invented draft block for a window; 0 games gives empty tables."""
    blue, red = n_games - n_games // 2, n_games // 2
    pool = [{"champion": "Azir", "count": n_games, "n_games": n_games, "rate": 1.0}] if n_games else []
    players = [{"player_name": "Handle-One", "n_games": n_games, "role": "mid", "champions": pool},
               {"player_name": "Handle-Two", "n_games": min(n_games, 3), "role": None, "champions": []}]
    return {"n_games": n_games, "n_games_blue": blue, "n_games_red": red,
            "bans_phase1": _rows(n_games, ("Ban1a", "Ban1b")), "bans_phase2": _rows(n_games, ("Ban2a",)),
            "picks_all": _rows(n_games, ("PickAll",)), "picks_blue": _rows(blue, ("PickBlue",)),
            "picks_red": _rows(red, ("PickRed",)), "first_picks": _rows(n_games, ("FirstPick",)),
            "players": players if n_games else []}


def _fearless(n_games: int) -> dict:
    """An invented fearless block: Game 3 shown with a thin fallback row, Games 4 and 5 hidden."""
    empty = [{"game_number": n, "series_n": 0, "locked_share_of_usual": None, "top_fallbacks": None}
             for n in range(1, 6)]
    if not n_games:
        return {"n_games": 0, "usual_picks": [], "usual_picks_n": 0, "excluded_games": 0,
                "excluded_series": 0, "by_game": empty}
    usual = [{"champion": f"Usual{i:02d}", "count": max(n_games - i, 1), "n_games": n_games,
              "rate": max(n_games - i, 1) / n_games} for i in range(10)]
    fallbacks = [{"champion": "FallbackA", "count": 5, "n_games": 7, "rate": 5 / 7},
                 {"champion": "FallbackB", "count": 4, "n_games": 9, "rate": 4 / 9}]
    by_game = [{"game_number": 1, "series_n": 12, "locked_share_of_usual": 0.0, "top_fallbacks": []},
               {"game_number": 2, "series_n": 10, "locked_share_of_usual": 0.25, "top_fallbacks": []},
               {"game_number": 3, "series_n": 6, "locked_share_of_usual": 0.4, "top_fallbacks": fallbacks},
               {"game_number": 4, "series_n": 4, "locked_share_of_usual": None, "top_fallbacks": None},
               empty[4]]
    return {"n_games": n_games, "usual_picks": usual, "usual_picks_n": 10, "excluded_games": 2,
            "excluded_series": 1, "by_game": by_game}


def _macro(n: int, rate: float = 0.6, time_s: float = 450, priority: float = 0.55) -> dict:
    """An invented macro block over n games. A median needs 8 games behind it (as in the snapshot)."""
    def first():
        return {"value": rate, "count": round(rate * n), "n": n,
                "median_s": time_s if n // 2 >= 8 else None, "n_median": n // 2}

    def median(value):
        return value if n >= 8 else None

    return {"first_drake": first(), "first_herald": first(), "first_tower": first(), "first_kill": first(),
            "grubs": {"value": 2.1333, "n": n}, "baron_first": {"value": 0.35, "count": round(0.35 * n), "n": n},
            "objective_priority": {"value": priority if n else None, "n": n},
            "game_length": {"median_s": median(1900), "n": n},
            "gold_lead_15": {"mean": 900.0, "median": median(1250.0), "n": n},
            "kills_lead_15": {"mean": -0.5, "median": median(-1.0), "n": n}}


def _bridge_result(condition: str, outcome: str, n_a: int, n_b: int, **extra) -> dict:
    """An invented bridge result; under 8 games on a side it is not_enough_data with no values."""
    thin = min(n_a, n_b) < 8
    base = {"condition": condition, "outcome": outcome, "n_a": n_a, "n_b": n_b, "label": "not_enough_data",
            "value_a": None, "value_b": None, "diff": None, "ci_low": None, "ci_high": None,
            "league_diff": None}
    if not thin:
        base.update(label="strong", value_a=0.6, value_b=0.4, diff=0.2, ci_low=0.05, ci_high=0.35,
                    league_diff=0.1)
    return {**base, **extra}


def _bridge(n: int) -> dict:
    """An invented bridge block: denial is thin under 30 games; the other splits are thin under 16 games."""
    low, high = (n // 2, n - n // 2) if n >= 30 else (n // 2, 3)
    sizes = {"denial": (low, high), "game_number": (n // 2, n - n // 2), "side": (n // 2, n - n // 2)}
    block = {"n_games": n, "usual_picks_n": 10, "n_comparisons": 57}
    for condition, (a, b) in sizes.items():
        names = {"denial": ("low_n", "high_n"), "game_number": ("game1_n", "later_n"),
                 "side": ("blue_n", "red_n")}[condition]
        block[condition] = {names[0]: a, names[1]: b,
                            "results": [_bridge_result(condition, o, a, b) for o in OUTCOMES]}
    block["denial"]["denial_counts"] = {"0": n // 3, "1": n // 3, "2": n // 6, "3": 1, "4+": 0}
    enough = n >= 8
    block["champions"] = [
        _bridge_result("champion", "win_rate", 12 if enough else 2, 18 if enough else 5,
                       champion="ChampOne", exploratory=True, n_comparisons=57, league_diff=None),
        _bridge_result("champion", "win_rate", 3, 20, champion="ChampThin", exploratory=True,
                       n_comparisons=57, league_diff=None)]
    return block


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    (tmp_path / "teams").mkdir()
    manifest = {"built_on": "2026-01-01", "software_version": "test", "windows": ["all", "last_20", "last_10"],
                "counts": {"teams": 3, "games": 49}, "teams": TEAMS}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    league = {"macro": _macro(400, rate=0.5, time_s=480, priority=0.5), "bridge": {}}
    (tmp_path / "league.json").write_text(json.dumps(league), encoding="utf-8")
    for team in TEAMS:
        windows = {window: {"counts": {"n_games": games, "n_series": series}, "draft": _draft(games),
                            "fearless": _fearless(games), "macro": _macro(games), "bridge": _bridge(games)}
                   for window, (games, series) in COUNTS[team["team_id"]].items()}
        content = {"team_id": team["team_id"], "team_name": team["team_name"], "windows": windows}
        (tmp_path / "teams" / f"{team['team_id']}.json").write_text(json.dumps(content), encoding="utf-8")
    monkeypatch.setenv("FP_SNAPSHOT", str(tmp_path))
    return tmp_path


def run(script: str) -> AppTest:
    return AppTest.from_file(str(APP / script), default_timeout=30).run()


def test_home_shows_team_and_window_selectors(snapshot):
    at = run("Home.py")
    assert not at.exception
    team, window = at.sidebar.selectbox[0], at.sidebar.radio[0]
    assert team.value == "t2"  # the team with the most games
    assert team.options == ["Alpha (7 games) (under 8 games)", "Bravo (30 games)", "t3 (12 games)"]
    assert window.value == "all" and window.options == ["All games", "Last 20 games", "Last 10 games"]


def test_missing_snapshot_shows_the_empty_state(tmp_path, monkeypatch):
    monkeypatch.setenv("FP_SNAPSHOT", str(tmp_path / "nowhere"))
    at = run("Home.py")
    assert not at.exception
    assert any("Nothing to show" in block.value for block in at.markdown)
    assert not at.sidebar.selectbox


DRAFT = "2_Draft_tendencies.py"
FEARLESS = "3_Fearless_pool_collapse.py"
MACRO = "4_Macro_fingerprint.py"
BRIDGE = "5_The_bridge.py"
GAME_PLAN = "6_Game_plan.py"
SERIES_BOARD = "7_Fearless_series_board.py"
WIN_ESTIMATE = "8_Win_estimate_and_anti_strat.py"


def page_text(at: AppTest) -> str:
    blocks = [block.value for block in at.markdown if not block.value.startswith("<style>")]
    return " ".join(blocks + [block.value for block in at.caption] + [block.value for block in at.subheader])




def overview_text(at: AppTest) -> str:
    blocks = [block.value for block in at.markdown if not block.value.startswith("<style>")]
    return " ".join(blocks + [block.value for block in at.caption])


def test_overview_header_shows_team_games_series_window_and_the_filter_note(snapshot):
    at = run(f"pages/{OVERVIEW}")
    assert not at.exception
    text = overview_text(at)
    assert "Bravo" in text and "30 games" in text and "12 series" in text and "All games" in text
    assert "fp-thin" not in text and "All leagues and patches" in text  # 30 games is not thin
    assert [title.value for title in at.title] == ["Who are we preparing for?"]


def test_switching_team_and_window_updates_the_header(snapshot):
    at = run(f"pages/{OVERVIEW}")
    at.sidebar.radio[0].set_value("last_20").run()
    assert "20 games" in overview_text(at) and "8 series" in overview_text(at)  # the window, not the total
    at.sidebar.radio[0].set_value("last_10").run()
    assert "10 games \u00b7 1 series \u00b7 Last 10 games" in overview_text(at)
    at.sidebar.selectbox[0].select("t3").run()
    assert not at.exception and "Nothing to show" in overview_text(at)  # 0 games in the last 10
    assert "t3" in overview_text(at) and "Last 10 games" in overview_text(at)


def test_a_thin_team_is_grey_with_the_standard_note(snapshot):
    at = run(f"pages/{OVERVIEW}")
    at.sidebar.selectbox[0].select("t1").run()
    text = overview_text(at)
    assert "fp-thin" in text and "7 games" in text and "Under 8 games" in text and "Alpha" in text


def test_an_old_snapshot_without_counts_still_shows_games_and_asks_for_a_rebuild(snapshot):
    old = {"team_id": "t2", "team_name": "Bravo", "windows": {"all": {"draft": {"n_games": 30}}}}
    (snapshot / "teams" / "t2.json").write_text(json.dumps(old), encoding="utf-8")
    at = run(f"pages/{OVERVIEW}")
    assert not at.exception
    assert "30 games" in overview_text(at) and "series: rebuild the snapshot" in overview_text(at)
    at.sidebar.radio[0].set_value("last_20").run()  # this window is missing from the old file
    assert not at.exception and "Nothing to show" in overview_text(at)


def _draft_page(selection: dict | None = None) -> AppTest:
    at = run(f"pages/{DRAFT}")
    if selection:
        if "team" in selection:
            at.sidebar.selectbox[0].select(selection["team"])
        if "window" in selection:
            at.sidebar.radio[0].set_value(selection["window"])
        at.run()
    return at


def test_draft_page_shows_bans_picks_first_picks_and_player_pools(snapshot):
    at = _draft_page()
    assert not at.exception
    assert [title.value for title in at.title] == ["What do they repeat?"]
    assert [sub.value for sub in at.subheader] == ["Bans, round 1", "Bans, round 2", "Picks, all games",
                                                   "First picks", "Player pools"]
    text = page_text(at)
    assert "Bravo" in text and "30 games" in text and "15 on blue side, 15 on red side" in text
    assert "Ban1a" in text and "Ban2a" in text and "PickAll" in text and "FirstPick" in text
    assert "Handle-One" in text and "Mid" in text and "Role unclear" in text and "All leagues and patches" in text
    assert len(at.get("plotly_chart")) == 4  # bans 1 and 2, picks, first picks
    assert "fp-row-thin" in text  # Handle-Two has 3 games, grey; the other rows have 30 or fewer thin ones


def test_the_side_toggle_switches_the_pick_table(snapshot):
    at = _draft_page()
    at.radio(key="draft_side").set_value("Blue").run()
    assert not at.exception
    assert "Picks, blue side" in [sub.value for sub in at.subheader]
    assert "PickBlue" in page_text(at) and "15 games the team played on blue side" in page_text(at)
    at.radio(key="draft_side").set_value("Red").run()
    assert "PickRed" in page_text(at) and "PickBlue" not in page_text(at)


def test_a_thin_team_is_grey_with_the_standard_note_on_the_draft_page(snapshot):
    at = _draft_page({"team": "t1"})
    text = page_text(at)
    assert not at.exception and "Alpha" in text and "7 games" in text
    assert "fp-row-thin" in text and "Under 8 games" in text


def test_a_window_with_no_games_shows_the_empty_state_naming_the_filter(snapshot):
    at = _draft_page({"team": "t3", "window": "last_10"})
    text = page_text(at)
    assert not at.exception and "Nothing to show" in text and "Last 10 games" in text
    assert not list(at.subheader) and not at.get("plotly_chart")


def test_an_old_snapshot_without_draft_tables_asks_for_a_rebuild(snapshot):
    old = {"team_id": "t2", "team_name": "Bravo", "windows": {"all": {"draft": {"n_games": 30}}}}
    (snapshot / "teams" / "t2.json").write_text(json.dumps(old), encoding="utf-8")
    at = _draft_page()
    assert not at.exception and "no draft tables" in page_text(at) and not list(at.subheader)
    at.sidebar.radio[0].set_value("last_20").run()  # this window is missing from the old file
    assert not at.exception and "Nothing to show" in page_text(at)


def test_a_snapshot_without_player_pools_still_shows_the_champion_tables(snapshot):
    team = json.loads((snapshot / "teams" / "t2.json").read_text(encoding="utf-8"))
    for block in team["windows"].values():
        block["draft"].pop("players")
    (snapshot / "teams" / "t2.json").write_text(json.dumps(team), encoding="utf-8")
    at = _draft_page()
    text = page_text(at)
    assert not at.exception and "Ban1a" in text and "no player pools" in text and "Handle-One" not in text


def _fearless_page(selection: dict | None = None) -> AppTest:
    at = run(f"pages/{FEARLESS}")
    if selection:
        if "team" in selection:
            at.sidebar.selectbox[0].select(selection["team"])
        if "window" in selection:
            at.sidebar.radio[0].set_value(selection["window"])
        at.run()
    return at


def _rewrite_fearless(snapshot: Path, change) -> None:
    team = json.loads((snapshot / "teams" / "t2.json").read_text(encoding="utf-8"))
    for block in team["windows"].values():
        change(block)
    (snapshot / "teams" / "t2.json").write_text(json.dumps(team), encoding="utf-8")


def test_fearless_page_shows_chart_usual_picks_fallbacks_and_hidden_games(snapshot):
    at = _fearless_page()
    assert not at.exception
    assert [title.value for title in at.title] == ["What happens by Game 3?"]
    assert [sub.value for sub in at.subheader] == ["Usual picks locked, by game", "Usual picks",
                                                   "Fallbacks from Game 3"]
    text = page_text(at)
    assert "Bravo" in text and "30 games" in text and "10 usual picks" in text
    assert "2 games in 1 series left out" in text and "All leagues and patches" in text
    assert "Usual00" in text and "FallbackA" in text and "FallbackB" in text
    assert "Game 4, Game 5: Fewer than 5 series reached this game" in text
    assert "Game 4: Fewer than 5 series" in text and "Game 5: Fewer than 5 series" in text
    assert "fp-row-thin" in text and "Under 8 games" in text  # FallbackA rests on 7 games
    assert "Association, not cause" in text
    assert len(at.get("plotly_chart")) == 1


def test_fearless_page_marks_only_the_thin_fallback_row_grey(snapshot):
    text = page_text(_fearless_page())
    rows = [row for row in text.split("<tr") if "Fallback" in row]
    assert len(rows) == 2
    assert "fp-row-thin" in rows[0].split(">")[0] and "FallbackA" in rows[0]
    assert "fp-row-thin" not in rows[1].split(">")[0] and "FallbackB" in rows[1]


def test_fearless_page_explains_a_shown_game_with_no_fallbacks(snapshot):
    def no_fallbacks(block):
        block["fearless"]["by_game"][2]["top_fallbacks"] = []
    _rewrite_fearless(snapshot, no_fallbacks)
    text = page_text(_fearless_page())
    assert "Game 3: no game had 2 or more usual picks locked" in text and "FallbackA" not in text


def test_a_thin_team_is_grey_with_the_standard_note_on_the_fearless_page(snapshot):
    at = _fearless_page({"team": "t1"})
    text = page_text(at)
    assert not at.exception and "Alpha" in text and "7 games" in text
    assert "fp-row-thin" in text and "Under 8 games" in text


def test_fearless_page_window_with_no_games_shows_the_empty_state_naming_the_filter(snapshot):
    at = _fearless_page({"team": "t3", "window": "last_10"})
    text = page_text(at)
    assert not at.exception and "Nothing to show" in text and "Last 10 games" in text
    assert not list(at.subheader) and not at.get("plotly_chart")


def test_an_old_snapshot_without_fearless_asks_for_a_rebuild(snapshot):
    _rewrite_fearless(snapshot, lambda block: block.pop("fearless"))
    at = _fearless_page()
    assert not at.exception and "no Fearless data" in page_text(at) and not list(at.subheader)


def test_a_team_with_no_usual_picks_says_so(snapshot):
    def no_usual(block):
        block["fearless"]["usual_picks"], block["fearless"]["usual_picks_n"] = [], 0
    _rewrite_fearless(snapshot, no_usual)
    at = _fearless_page()
    assert not at.exception and "too few games" in page_text(at) and not list(at.subheader)


def test_a_team_with_every_game_number_hidden_gets_the_empty_state(snapshot):
    def all_hidden(block):
        for row in block["fearless"]["by_game"]:
            row["locked_share_of_usual"], row["top_fallbacks"], row["series_n"] = None, None, 2
    _rewrite_fearless(snapshot, all_hidden)
    at = _fearless_page()
    text = page_text(at)
    assert not at.exception and "Nothing to show" in text and "Fewer than 5 series" in text
    assert not at.get("plotly_chart")


def test_switching_team_and_window_updates_the_fearless_page(snapshot):
    at = _fearless_page()
    at.sidebar.radio[0].set_value("last_20").run()
    assert not at.exception and "20 games in this window" in page_text(at)
    at.sidebar.selectbox[0].select("t1").run()
    assert "7 games in this window" in page_text(at) and "Alpha" in page_text(at)


def _macro_page(selection: dict | None = None) -> AppTest:
    at = run(f"pages/{MACRO}")
    if selection:
        if "team" in selection:
            at.sidebar.selectbox[0].select(selection["team"])
        if "window" in selection:
            at.sidebar.radio[0].set_value(selection["window"])
        at.run()
    return at


TITLES = ["First drake", "First herald", "First tower", "First kill", "Void grubs", "Baron first",
          "Objective priority", "Game length", "Gold lead at 15:00", "Kills lead at 15:00"]


def test_macro_page_shows_ten_cards_with_values_n_and_league_baselines(snapshot):
    at = _macro_page()
    assert not at.exception
    assert [title.value for title in at.title] == ["How do their games start?"]
    text = page_text(at)
    assert all(title in text for title in TITLES) and text.count('<div class="fp-card"') == 10
    assert "Bravo" in text and "30 games in this window" in text and "All leagues and patches" in text
    assert "in 30 games" in text and "in 15 games" in text  # rates, and the games behind each median time
    assert "60%" in text and "7:30" in text and "2.1 grubs" in text and "55%" in text and "31:40" in text
    assert "+1,250 gold" in text and "\u22121 kills" in text
    assert "League: 50%" in text and "League: 8:00" in text and "League: 2.1 grubs" in text
    assert "all teams and all games" in text and "Association, not cause" in text
    assert 'class="fp-line fp-line-thin"' not in text  # nothing is thin for 30 games


def test_a_thin_team_is_grey_with_the_standard_note_and_no_baseline_on_the_macro_page(snapshot):
    text = page_text(_macro_page({"team": "t1"}))
    assert "Alpha" in text and "in 7 games" in text and "Under 8 games" in text
    assert "fp-line-thin" in text and 'class="fp-baseline"' not in text


def test_a_short_window_greys_the_median_times_but_not_the_rates(snapshot):
    at = _macro_page({"window": "last_10"})
    text = page_text(at)
    assert not at.exception and "in 10 games" in text and "in 5 games" in text  # rate n, then median n
    assert "Not enough data" in text and "fp-line-thin" in text and "League: 50%" in text
    assert "League: 8:00" not in text  # the thin time has no baseline


def test_switching_the_window_changes_the_games_shown_on_the_macro_page(snapshot):
    at = _macro_page()
    assert "in 30 games" in page_text(at)
    at.sidebar.radio[0].set_value("last_20").run()
    assert not at.exception and "in 20 games" in page_text(at) and "in 30 games" not in page_text(at)
    at.sidebar.selectbox[0].select("t1").run()
    assert "in 7 games" in page_text(at) and "Alpha" in page_text(at)


def test_macro_page_window_with_no_games_shows_the_empty_state_naming_the_filter(snapshot):
    text = page_text(_macro_page({"team": "t3", "window": "last_10"}))
    assert "Nothing to show" in text and "Last 10 games" in text and "First drake" not in text


def test_an_old_snapshot_without_macro_asks_for_a_rebuild(snapshot):
    _rewrite_fearless(snapshot, lambda block: block.pop("macro"))
    at = _macro_page()
    text = page_text(at)
    assert not at.exception and "no macro data" in text and "python -m fearless_playbook.snapshot" in text
    assert "First drake" not in text


def test_a_macro_snapshot_without_objective_priority_asks_for_a_rebuild(snapshot):
    path = snapshot / "teams" / "t2.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    content["windows"]["all"]["macro"].pop("objective_priority")
    path.write_text(json.dumps(content), encoding="utf-8")

    at = _macro_page()
    text = page_text(at)
    assert not at.exception and "no macro data" in text
    assert "python -m fearless_playbook.snapshot" in text and "First drake" not in text


def test_a_missing_league_baseline_still_shows_the_team_numbers_with_a_note(snapshot):
    (snapshot / "league.json").write_text(json.dumps({"macro": {}, "bridge": {}}), encoding="utf-8")
    at = _macro_page()
    text = page_text(at)
    assert not at.exception and "60%" in text and "no league baseline" in text
    assert 'class="fp-baseline"' not in text and "all teams and all games" not in text


def _bridge_page(selection: dict | None = None) -> AppTest:
    at = run(f"pages/{BRIDGE}")
    if selection:
        if "team" in selection:
            at.sidebar.selectbox[0].select(selection["team"])
        if "window" in selection:
            at.sidebar.radio[0].set_value(selection["window"])
        at.run()
    return at


SECTIONS = ["Denial: usual picks already locked", "Game 1 vs later games", "Blue side vs red side"]


def test_bridge_page_shows_three_sections_with_nine_cards_each_and_the_notes(snapshot):
    at = _bridge_page()
    assert not at.exception
    assert [title.value for title in at.title] == ["What changes when we deny X?"]
    assert [sub.value for sub in at.subheader] == SECTIONS
    text = page_text(at)
    assert text.count('<div class="fp-card"') == 27 + 1  # nine cards per section, one readable champion card
    assert "Bravo" in text and "30 games in this window" in text and "All leagues and patches" in text
    assert "57 comparisons" in text and "by chance" in text
    assert "When 2 or more of their usual picks are locked" in text and "from 60% to 40%" in text
    assert "Low denial: 15 games; High denial: 15 games" in text
    assert "League change for the same split: " in text and "Association, not cause. Compared in 15 and 15 games" in text


def test_bridge_page_shows_the_denial_count_table_with_grey_thin_rows(snapshot):
    text = page_text(_bridge_page())
    assert "Games per denial count" in text and "Usual picks locked" in text
    assert "fp-row-thin" in text and "Grey rows have fewer than 8 games" in text  # 3 and 0 games
    assert text.index("Games per denial count") < text.index(SECTIONS[1])  # the table closes the denial section


def test_bridge_page_exploratory_section_is_collapsed_and_keeps_only_readable_cards(snapshot):
    at = _bridge_page()
    assert [(e.label, e.proto.expanded) for e in at.expander] == [("Exploratory champion splits", False)]
    text = page_text(at)
    assert "When they pick ChampOne" in text and "Exploratory</span>" in text
    assert "ChampThin" not in text and "Hidden for thin data" in text and ": 1." in text
    assert "no league comparison for single-champion splits" in text.lower()


def test_bridge_page_replaces_identical_thin_cards_with_one_notice(snapshot):
    at = _bridge_page({"window": "last_20"})  # 20 games: denial has 3 high-denial games
    text = page_text(at)
    assert not at.exception and [sub.value for sub in at.subheader] == SECTIONS
    assert text.count('<div class="fp-card"') == 18 + 1  # denial gives one notice, not nine cards
    assert text.count("fp-card fp-thin") == 1 and "Not enough data to compare" in text
    assert "Low denial: 10 games; High denial: 3 games" in text


def test_a_thin_team_gets_notices_and_no_claims_on_the_bridge_page(snapshot):
    at = _bridge_page({"team": "t1"})  # 7 games: every group is under 8 games
    text = page_text(at)
    assert not at.exception and text.count("fp-card fp-thin") == 3 and 'class="fp-card"' not in text
    assert "Alpha" in text and "7 games in this window" in text
    assert "moves from" not in text and "League change" not in text
    assert "No champion split has enough games" in text and "fp-row-thin" in text


def test_bridge_page_window_with_no_games_shows_the_empty_state_naming_the_filter(snapshot):
    at = _bridge_page({"team": "t3", "window": "last_10"})
    text = page_text(at)
    assert not at.exception and "Nothing to show" in text and "Last 10 games" in text
    assert not list(at.subheader) and not at.expander


def test_an_old_snapshot_without_bridge_asks_for_a_rebuild(snapshot):
    _rewrite_fearless(snapshot, lambda block: block.pop("bridge"))
    at = _bridge_page()
    text = page_text(at)
    assert not at.exception and "no bridge data" in text and "python -m fearless_playbook.snapshot" in text
    assert not list(at.subheader)


def test_a_bridge_block_without_denial_counts_still_renders(snapshot):
    _rewrite_fearless(snapshot, lambda block: block["bridge"]["denial"].pop("denial_counts"))
    at = _bridge_page()
    assert not at.exception and "Games per denial count" in page_text(at)


def _plan_page(selection: dict | None = None) -> AppTest:
    at = run(f"pages/{GAME_PLAN}")
    if selection:
        if "team" in selection:
            at.sidebar.selectbox[0].select(selection["team"])
        if "window" in selection:
            at.sidebar.radio[0].set_value(selection["window"])
        at.run()
    return at


def test_game_plan_page_shows_bans_flow_two_insights_and_the_footer(snapshot):
    at = _plan_page()
    text = page_text(at)
    assert not at.exception and [title.value for title in at.title] == ["What do I bring to the meeting?"]
    assert at.sidebar.selectbox and at.sidebar.radio
    assert "Game plan: Bravo" in text and "30 games \u00b7 12 series \u00b7 All games" in text
    assert "All leagues and patches" in text
    assert text.index("Ban1a") < text.index("Ban1b") and "15 of 30" in text and "50%" in text
    assert ("Takes the first drake in 60% of games (league 50%, in 30 games); "
            "median time 7:30 (league 8:00, in 15 games).") in text
    assert text.count("fp-badge-strong") == 2 and "When 2 or more of their usual picks are locked" in text
    assert "do not support" not in text and "fp-thin" not in text
    assert "Snapshot built 2026-01-01. Association, not cause." in text


def test_game_plan_page_says_when_denial_has_too_little_data(snapshot):
    text = page_text(_plan_page({"window": "last_20"}))  # 3 high-denial games: denial cannot be compared
    assert "Not enough data to compare" in text and text.count("fp-badge-strong") == 2
    assert "When they play red side" in text or "When the series reaches Game 2 or later" in text


def test_a_thin_team_gets_a_greyed_plan_with_no_claims(snapshot):
    at = _plan_page({"team": "t1"})
    text = page_text(at)
    assert not at.exception and "Game plan: Alpha" in text and "Under 8 games" in text
    assert "fp-row-thin" in text and "fp-badge-" not in text and "moves from" not in text
    assert "The data do not support an insight for this window." in text


def test_game_plan_window_with_no_games_shows_the_empty_state_naming_the_filter(snapshot):
    at = _plan_page({"team": "t3", "window": "last_10"})
    text = page_text(at)
    assert not at.exception and "Nothing to show" in text and "Last 10 games" in text
    assert "Top bans" not in text and "Expected game flow" not in text


def test_an_old_snapshot_without_a_block_asks_for_a_rebuild_on_the_game_plan_page(snapshot):
    _rewrite_fearless(snapshot, lambda block: block.pop("macro"))
    at = _plan_page()
    text = page_text(at)
    assert not at.exception and "python -m fearless_playbook.snapshot" in text and "Top bans" not in text


def test_game_plan_without_a_league_baseline_shows_team_numbers_and_a_note(snapshot):
    (snapshot / "league.json").write_text(json.dumps({"macro": {}, "bridge": {}}), encoding="utf-8")
    text = page_text(_plan_page())
    assert "60% of games" in text and "no league baseline" in text and "(league " not in text


def test_game_plan_follows_the_team_and_window_selection(snapshot):
    at = _plan_page()
    assert "30 games \u00b7 12 series" in page_text(at)
    at.sidebar.radio[0].set_value("last_20").run()
    text = page_text(at)
    assert not at.exception and "20 games \u00b7 8 series \u00b7 Last 20 games" in text and "30 games \u00b7" not in text
    at.sidebar.selectbox[0].select("t1").run()
    assert "Game plan: Alpha" in page_text(at)


WALK = {"normal": ("t2", "all"), "thin": ("t1", "all"), "short window": ("t2", "last_10"),
        "empty": ("t3", "last_10")}


def _walk(page: str, team: str, window: str) -> AppTest:
    at = run(page)
    at.sidebar.selectbox[0].select(team)
    at.sidebar.radio[0].set_value(window)
    return at.run()


@pytest.mark.parametrize("case", WALK)
@pytest.mark.parametrize("page", ["Home.py"] + [f"pages/{name}" for name in PAGES])
def test_walk_through_every_page_has_no_value_without_its_n_and_no_unlabelled_empty_state(snapshot, page, case):
    team, window = WALK[case]
    at = _walk(page, team, window)
    assert not at.exception
    text = page_text(at)
    assert text.count('class="fp-value"') == text.count('class="fp-n"')  # every big number has its n line
    for n_line in text.split('class="fp-n">')[1:]:
        assert any(char.isdigit() for char in n_line.split("</div>")[0])
    if case == "empty" and page != "Home.py":
        assert "Nothing to show" in text and "Last 10 games" in text and "fp-value" not in text
    if case == "thin" and page != "Home.py":
        assert "Under 8 games" in text or "under 8 games" in text.lower()


def test_every_bridge_card_footer_says_association_not_cause_and_gives_its_n(snapshot):
    text = page_text(_bridge_page())
    footers = text.split('class="fp-footer">')[1:]
    assert len(footers) >= 27 + 1
    assert all("Association, not cause" in f.split("</div>")[0] for f in footers)
    assert all("games" in f.split("</div>")[0] for f in footers)


def test_selection_follows_the_user_across_pages(snapshot):
    at = run("Home.py")
    at.sidebar.selectbox[0].select("t1")
    at.sidebar.radio[0].set_value("last_10")
    at.run()
    at.switch_page(f"pages/{PAGES[0]}").run()
    assert not at.exception
    assert at.sidebar.selectbox[0].value == "t1" and at.sidebar.radio[0].value == "last_10"


def test_league_and_patch_filters_update_sidebar_and_mutual_reset(tmp_path, monkeypatch):
    (tmp_path / "teams").mkdir()
    manifest = {"built_on": "2026-01-01", "windows": ["all", "last_20", "last_10"],
                "counts": {"teams": 2, "games": 10}, "teams": TEAMS[:2],
                "leagues": [{"name": "LCK", "n_games": 10}],
                "patches": [{"name": "15.1", "n_games": 4}],
                "slice_teams": {"league:LCK": [TEAMS[0]], "patch:15.1": [TEAMS[1]]}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "league.json").write_text(json.dumps({
        "macro": _macro(30), "bridge": {},
        "slices": {"league:LCK": {"macro": _macro(10), "bridge": {}},
                   "patch:15.1": {"macro": _macro(4), "bridge": {}}}}), encoding="utf-8")
    for tid, name in (("t1", "Alpha"), ("t2", "Bravo")):
        win = {"counts": {"n_games": 10, "n_series": 4}, "draft": _draft(10), "fearless": _fearless(10),
               "macro": _macro(10), "bridge": {}}
        sl = "league:LCK" if tid == "t1" else "patch:15.1"
        (tmp_path / "teams" / f"{tid}.json").write_text(json.dumps({
            "team_id": tid, "team_name": name, "windows": {"all": win, "last_20": win, "last_10": win},
            "slices": {sl: {"all": win, "last_20": win, "last_10": win}}}), encoding="utf-8")
    monkeypatch.setenv("FP_SNAPSHOT", str(tmp_path))
    at = run(f"pages/{OVERVIEW}")
    at.sidebar.selectbox[1].select("LCK").run()
    assert not at.exception
    assert at.sidebar.selectbox[0].value == "t1"
    assert "League: LCK" in page_text(at)
    at.sidebar.selectbox[2].select("15.1").run()
    assert not at.exception
    assert at.sidebar.selectbox[1].value == "all"
    assert at.sidebar.selectbox[0].value == "t2"
    assert "Patch: 15.1" in page_text(at)


def test_series_board_locks_picks_and_ranks_remaining_usual_picks(snapshot):
    at = run(f"pages/{SERIES_BOARD}")
    assert not at.exception
    assert [title.value for title in at.title] == ["What's left in this series?"]
    text = page_text(at)
    assert "No champions locked yet" in text and "Usual00" in text and "Suggested bans" in text
    at.multiselect(key="series_board_g1").select("Usual00").select("Usual01").run()
    assert not at.exception
    text = page_text(at)
    assert "Locked set:</strong> Usual00, Usual01" in text or "Usual00, Usual01" in text
    assert "2 / 10" in text and "8 / 10" in text
    assert "Usual picks already locked: Usual00, Usual01" in text


def test_series_board_thin_team_is_grey(snapshot):
    at = run(f"pages/{SERIES_BOARD}")
    at.sidebar.selectbox[0].select("t1").run()
    text = page_text(at)
    assert not at.exception and "Alpha" in text
    assert "fp-row-thin" in text and "Under 8 games" in text


def test_self_scout_toggle_locks_cloud9_and_labels_our_team(tmp_path, monkeypatch):
    (tmp_path / "teams").mkdir()
    teams = [
        {"team_id": "t1", "team_name": "Alpha", "n_games": 20},
        {"team_id": "c9", "team_name": "Cloud9 Kia", "n_games": 10},
    ]
    manifest = {"built_on": "2026-01-01", "windows": ["all", "last_20", "last_10"],
                "counts": {"teams": 2, "games": 30}, "teams": teams}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "league.json").write_text(json.dumps({"macro": _macro(30), "bridge": {}}), encoding="utf-8")
    for tid, name, n in (("t1", "Alpha", 20), ("c9", "Cloud9 Kia", 10)):
        win = {"counts": {"n_games": n, "n_series": 4}, "draft": _draft(n), "fearless": _fearless(n),
               "macro": _macro(n), "bridge": {}}
        (tmp_path / "teams" / f"{tid}.json").write_text(json.dumps({
            "team_id": tid, "team_name": name, "windows": {"all": win, "last_20": win, "last_10": win}}),
            encoding="utf-8")
    monkeypatch.setenv("FP_SNAPSHOT", str(tmp_path))
    at = run(f"pages/{OVERVIEW}")
    assert not at.exception
    assert at.sidebar.selectbox[0].value == "t1"
    at.sidebar.toggle(key="self_scout").set_value(True).run()
    assert not at.exception
    assert at.sidebar.selectbox[0].value == "c9"
    assert "Our team" in page_text(at)


def test_win_estimate_page_shows_estimate_contributions_and_anti_strat(snapshot):
    at = run(f"pages/{WIN_ESTIMATE}")
    assert not at.exception
    assert [title.value for title in at.title] == ["What drives wins and bans?"]
    text = page_text(at)
    assert "Estimated win rate" in text and "Log-odds shift" in text
    assert "Anti-strat ban ranking" in text and "Usual00" in text
    assert "Approximate jungle route heatmap" in text
    assert "Association, not cause" in text
