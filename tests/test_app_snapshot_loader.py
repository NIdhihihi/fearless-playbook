"""App snapshot loader: reads small invented snapshot folders from tmp_path."""
import json

import pytest

from snapshot_loader import (SnapshotError, default_team_id, filter_options, league_slice, load_league,
                             load_manifest, load_team, make_slice_key, team_options, window_block, window_counts)

BLOCKS = {"draft": {"n_games": 3}, "fearless": {}, "macro": {}, "bridge": {}}
TEAMS = [{"team_id": "t2", "team_name": "bravo", "n_games": 30},
         {"team_id": "t1", "team_name": "Alpha", "n_games": 7},
         {"team_id": "t3", "team_name": None, "n_games": 1},
         {"team_id": "t4", "team_name": "Delta", "n_games": 8}]


@pytest.fixture
def root(tmp_path):
    (tmp_path / "teams").mkdir()
    manifest = {"built_on": "2026-01-01", "teams": TEAMS, "windows": ["all", "last_20", "last_10"]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "league.json").write_text(json.dumps({"macro": {}, "bridge": {}}), encoding="utf-8")
    team = {"team_id": "t1", "team_name": "Alpha", "windows": {"all": BLOCKS, "last_20": BLOCKS}}
    (tmp_path / "teams" / "t1.json").write_text(json.dumps(team), encoding="utf-8")
    return tmp_path


def test_files_load(root):
    assert load_manifest(root)["built_on"] == "2026-01-01"
    assert load_league(root) == {"macro": {}, "bridge": {}}
    assert load_team(root, "t1")["team_name"] == "Alpha"


def test_missing_folder_and_unknown_team_raise_clear_errors(root, tmp_path):
    with pytest.raises(SnapshotError, match="not found"):
        load_manifest(tmp_path / "nowhere")
    with pytest.raises(SnapshotError, match="Unknown team id"):
        load_team(root, "t99")
    with pytest.raises(SnapshotError, match="Unknown team id"):
        load_team(root, "..\\manifest")
    with pytest.raises(SnapshotError, match="Unknown team id"):
        load_team(root, "")


def test_invalid_json_raises(root):
    (root / "manifest.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(SnapshotError, match="not valid JSON"):
        load_manifest(root)


def test_team_options_sorted_by_name_with_games_and_thin_flag(root):
    options = team_options(load_manifest(root))
    assert [o["team_id"] for o in options] == ["t1", "t2", "t4", "t3"]  # Alpha, bravo, Delta, then 't3'
    by_id = {o["team_id"]: o for o in options}
    assert by_id["t2"]["label"] == "bravo (30 games)" and not by_id["t2"]["thin"]
    assert by_id["t1"]["label"] == "Alpha (7 games) (under 8 games)" and by_id["t1"]["thin"]
    assert not by_id["t4"]["thin"]
    assert by_id["t3"]["label"] == "t3 (1 game) (under 8 games)"  # null name falls back to the id
    assert set(by_id["t1"]) == {"team_id", "label", "n_games", "thin"}


def test_empty_manifest_has_no_options_and_no_default():
    assert team_options({"teams": []}) == []
    assert default_team_id({"teams": []}) is None


def test_default_team_has_the_most_games(root):
    assert default_team_id(load_manifest(root)) == "t2"


def test_window_block_returns_the_four_blocks(root):
    team = load_team(root, "t1")
    assert window_block(team, "all") == BLOCKS
    with pytest.raises(SnapshotError, match="no 'last_10' window"):
        window_block(team, "last_10")
    with pytest.raises(SnapshotError, match="Unknown window"):
        window_block(team, "last_5")


def test_window_counts_reads_both_numbers():
    team = {"team_id": "t1", "windows": {"all": {"counts": {"n_games": 20, "n_series": 9}},
                                         "last_10": {"counts": {"n_games": 10, "n_series": 5}}}}
    assert window_counts(team, "all") == {"n_games": 20, "n_series": 9}
    assert window_counts(team, "last_10") == {"n_games": 10, "n_series": 5}


def test_window_counts_of_an_old_snapshot_has_games_and_no_series():
    team = {"team_id": "t1", "windows": {"all": {"draft": {"n_games": 12}}, "last_10": {}}}
    assert window_counts(team, "all") == {"n_games": 12, "n_series": None}
    assert window_counts(team, "last_10") == {"n_games": 0, "n_series": None}


def test_window_counts_rejects_an_unknown_or_missing_window(root):
    team = load_team(root, "t1")
    with pytest.raises(SnapshotError, match="Unknown window"):
        window_counts(team, "last_5")
    with pytest.raises(SnapshotError, match="no 'last_10' window"):
        window_counts(team, "last_10")


def test_window_block_with_empty_window_gives_none_blocks():
    team = {"team_id": "t1", "windows": {"all": {}}}
    assert window_block(team, "all") == {"draft": None, "fearless": None, "macro": None, "bridge": None}


def test_filter_helpers_and_slice_lookup():
    assert make_slice_key() == "all"
    assert make_slice_key(league="LCK") == "league:LCK"
    assert make_slice_key(patch="15.1") == "patch:15.1"
    manifest = {"counts": {"games": 20},
                "leagues": [{"name": "LCK", "n_games": 12}],
                "patches": [{"name": "15.1", "n_games": 5}],
                "teams": TEAMS,
                "slice_teams": {"league:LCK": [{"team_id": "t1", "team_name": "Alpha", "n_games": 12}]}}
    assert [o["label"] for o in filter_options(manifest, "leagues")] == ["All leagues", "LCK (12 games)"]
    assert [o["label"] for o in filter_options(manifest, "patches")] == ["All patches", "15.1 (5 games)"]
    assert [o["team_id"] for o in team_options(manifest, "league:LCK")] == ["t1"]
    assert default_team_id(manifest, "league:LCK") == "t1"
    league_data = {"macro": {"a": 1}, "bridge": {}, "slices": {"league:LCK": {"macro": {"a": 2}, "bridge": {}}}}
    assert league_slice(league_data, "all")["macro"] == {"a": 1}
    assert league_slice(league_data, "league:LCK")["macro"] == {"a": 2}
    team = {"team_id": "t1", "windows": {"all": BLOCKS},
            "slices": {"league:LCK": {"all": {"counts": {"n_games": 12, "n_series": 5}, **BLOCKS}}}}
    assert window_counts(team, "all", "league:LCK") == {"n_games": 12, "n_series": 5}
    assert window_counts(team, "last_10", "league:LCK") == {"n_games": 12, "n_series": 5}
    assert window_block(team, "last_20", "league:LCK") == BLOCKS
    assert window_counts(team, "all", "patch:15.1") == {"n_games": 0, "n_series": 0}
    assert window_block(team, "all", "patch:15.1") == {"draft": None, "fearless": None, "macro": None, "bridge": None}
