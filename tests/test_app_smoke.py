"""Smoke test: the app starts on an invented snapshot and shows the selectors on every page."""
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app"
PAGES = sorted(path.name for path in (APP / "pages").glob("*.py"))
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


@pytest.mark.parametrize("page", PAGES)
def test_every_placeholder_page_runs_with_the_sidebar(snapshot, page):
    at = run(f"pages/{page}")
    assert not at.exception
    assert at.sidebar.selectbox and at.sidebar.radio
    assert any("Coming in C" in block.value for block in at.markdown)


def test_selection_follows_the_user_across_pages(snapshot):
    at = run("Home.py")
    at.sidebar.selectbox[0].select("t1")
    at.sidebar.radio[0].set_value("last_10")
    at.run()
    at.switch_page(f"pages/{PAGES[0]}").run()
    assert not at.exception
    assert at.sidebar.selectbox[0].value == "t1" and at.sidebar.radio[0].value == "last_10"
