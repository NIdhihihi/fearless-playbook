"""Smoke test: the app starts on an invented snapshot and shows the selectors on every page."""
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app"
PAGES = sorted(path.name for path in (APP / "pages").glob("*.py"))
OVERVIEW = "1_Opponent_overview.py"
COUNTS = {"t1": {"all": (7, 3), "last_20": (7, 3), "last_10": (7, 3)},
          "t2": {"all": (30, 12), "last_20": (20, 8), "last_10": (10, 1)},
          "t3": {"all": (12, 5), "last_20": (12, 5), "last_10": (0, 0)}}
TEAMS = [{"team_id": "t1", "team_name": "Alpha", "n_games": 7},
         {"team_id": "t2", "team_name": "Bravo", "n_games": 30},
         {"team_id": "t3", "team_name": None, "n_games": 12}]


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    (tmp_path / "teams").mkdir()
    manifest = {"built_on": "2026-01-01", "software_version": "test", "windows": ["all", "last_20", "last_10"],
                "counts": {"teams": 3, "games": 49}, "teams": TEAMS}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "league.json").write_text(json.dumps({"macro": {}, "bridge": {}}), encoding="utf-8")
    for team in TEAMS:
        windows = {window: {"counts": {"n_games": games, "n_series": series}}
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


@pytest.mark.parametrize("page", [page for page in PAGES if page != OVERVIEW])
def test_every_placeholder_page_runs_with_the_sidebar(snapshot, page):
    at = run(f"pages/{page}")
    assert not at.exception
    assert at.sidebar.selectbox and at.sidebar.radio
    assert any("Coming in C" in block.value for block in at.markdown)


def overview_text(at: AppTest) -> str:
    blocks = [block.value for block in at.markdown if not block.value.startswith("<style>")]
    return " ".join(blocks + [block.value for block in at.caption])


def test_overview_header_shows_team_games_series_window_and_the_filter_note(snapshot):
    at = run(f"pages/{OVERVIEW}")
    assert not at.exception
    text = overview_text(at)
    assert "Bravo" in text and "30 games" in text and "12 series" in text and "All games" in text
    assert "fp-thin" not in text and "no league or patch filter yet" in text  # 30 games is not thin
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


def test_selection_follows_the_user_across_pages(snapshot):
    at = run("Home.py")
    at.sidebar.selectbox[0].select("t1")
    at.sidebar.radio[0].set_value("last_10")
    at.run()
    at.switch_page(f"pages/{PAGES[0]}").run()
    assert not at.exception
    assert at.sidebar.selectbox[0].value == "t1" and at.sidebar.radio[0].value == "last_10"
