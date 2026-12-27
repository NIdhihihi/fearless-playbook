import json
import sys

import duckdb
import numpy as np
import pandas as pd
import pytest

from fearless_playbook import snapshot
from fearless_playbook.metrics.bridge import league_bridge, team_bridge
from fearless_playbook.metrics.draft import team_draft_metrics
from fearless_playbook.metrics.fearless import team_fearless_metrics
from fearless_playbook.metrics.macro import league_macro, team_macro
from fearless_playbook.snapshot import (_window_counts, build_snapshot, check_snapshot, clean, main, team_file,
                                        team_ids, write_snapshot)
from fearless_playbook.windows import WINDOWS

BUILT_ON = "2026-01-15"
NAMES = {"T1": "Team One", "X": "Team X", "Z": "Team Z"}
PLAYERS = {"T1": ["PLAYERSENTINEL-A", "PLAYERSENTINEL-B"], "X": ["PLAYERSENTINEL-C", "PLAYERSENTINEL-D"],
           "Z": ["PLAYERSENTINEL-E", "PLAYERSENTINEL-F"]}
HANDLES = {"PLAYERSENTINEL-A": "Alpha", "PLAYERSENTINEL-B": "Bravo", "PLAYERSENTINEL-C": "Charlie",
           "PLAYERSENTINEL-D": "Delta", "PLAYERSENTINEL-E": "Echo", "PLAYERSENTINEL-F": "Foxtrot"}
SENTINELS = ["GAMESENTINEL", "SERIESSENTINEL", "PLAYERSENTINEL"]


def _world() -> tuple[pd.DataFrame, ...]:
    """15 invented games: 12 of T1 (blue) vs X in four Bo3 series, then 3 of X vs Z. Ids are sentinels."""
    results = [(o, "T1", "X") for o in range(1, 13)] + [(o, "X", "Z") for o in range(13, 16)]
    games = pd.DataFrame([{
        "game_id": f"GAMESENTINEL{o}", "game_order": o, "team1_id": a, "team2_id": b,
        "team1_name": NAMES[a], "team2_name": NAMES[b], "team1_side": "blue", "team2_side": "red",
        "winner_team_id": a if o % 3 else b, "length_s": 1800 + 10 * o,
        "series_id": f"SERIESSENTINEL{(o - 1) // 3}", "game_number": (o - 1) % 3 + 1}
        for o, a, b in results])
    drafts, roles, events, nw = [], [], [], []
    for o, a, b in results:
        game = f"GAMESENTINEL{o}"
        for team in (a, b):
            picks = [f"{team}c{(o + k) % 7}" for k in range(5)]
            drafts += [(game, 100 * o + i, "ban", team, f"{team}b{(o + i) % 4}", 1) for i in range(2)]
            drafts += [(game, 100 * o + 10 + k, "pick", team, c, None) for k, c in enumerate(picks)]
            roles += [(game, team, PLAYERS[team][k % 2], HANDLES[PLAYERS[team][k % 2]],
                       ("top", "jungle")[k % 2], True, c) for k, c in enumerate(picks[:2])]
            nw.append((game, team, 900, 1000.0 + (100.0 * o if team == a else 0.0)))
        events += [(game, "dragon", 600 + o, a), (game, "dragon", 2000, b), (game, "tower", 700 + o, a),
                   (game, "kill", 300, a), (game, "kill", 400, b), (game, "kill", 500, b)]
    return (games,
            pd.DataFrame(drafts, columns=["game_id", "seq", "kind", "team_id", "champion", "phase"]),
            pd.DataFrame(roles, columns=["game_id", "team_id", "player_id", "player_name", "role",
                                         "role_usable", "champion"]),
            pd.DataFrame(events, columns=["game_id", "kind", "clock_s", "team_id"]),
            pd.DataFrame(nw, columns=["game_id", "team_id", "mark", "net_worth"]))


@pytest.fixture(scope="module")
def world():
    return _world()


@pytest.fixture(scope="module")
def files(world):
    return build_snapshot(*world, BUILT_ON)


def _write_cache(path, world, with_nw: bool = True) -> None:
    games, drafts, roles, events, nw = world
    con = duckdb.connect(str(path))
    tables = [("games", games), ("drafts", drafts), ("roles", roles), ("events", events)]
    for name, frame in tables + ([("team_nw", nw)] if with_nw else []):
        con.register("frame", frame)
        con.execute(f"create table {name} as select * from frame")
        con.unregister("frame")
    con.close()


def test_the_snapshot_has_a_manifest_a_league_file_and_one_file_per_team(files, world):
    assert sorted(files) == ["league.json", "manifest.json", "teams/T1.json", "teams/X.json", "teams/Z.json"]
    assert team_ids(world[0]) == ["T1", "X", "Z"]
    manifest = files["manifest.json"]
    assert manifest["built_on"] == BUILT_ON and manifest["windows"] == list(WINDOWS)
    assert manifest["counts"] == {"teams": 3, "games": 15}
    assert manifest["software_version"]
    assert manifest["teams"] == [{"team_id": "T1", "team_name": "Team One", "n_games": 12},
                                 {"team_id": "X", "team_name": "Team X", "n_games": 15},
                                 {"team_id": "Z", "team_name": "Team Z", "n_games": 3}]


def test_each_team_file_has_counts_and_the_four_blocks_for_every_window(files):
    for team_id in ("T1", "X", "Z"):
        content = files[f"teams/{team_id}.json"]
        assert (content["team_id"], content["team_name"]) == (team_id, NAMES[team_id])
        assert list(content["windows"]) == list(WINDOWS)
        for block in content["windows"].values():
            assert sorted(block) == ["bridge", "counts", "draft", "fearless", "macro"]


@pytest.mark.parametrize("team_id, window, n_games, n_series", [
    ("T1", "all", 12, 4), ("T1", "last_20", 12, 4), ("T1", "last_10", 10, 4),  # last_10 starts inside a series
    ("X", "all", 15, 5), ("X", "last_10", 10, 4), ("Z", "last_10", 3, 1), ("nobody", "all", 0, 0)])
def test_window_counts_are_exact_games_and_series_with_a_game_in_the_window(world, team_id, window, n_games,
                                                                          n_series):
    assert _window_counts(world[0], team_id, window) == {"n_games": n_games, "n_series": n_series}


def test_snapshot_counts_match_the_window_and_leak_no_id(files):
    for window in WINDOWS:
        counts = files["teams/T1.json"]["windows"][window]["counts"]
        assert sorted(counts) == ["n_games", "n_series"]
        assert counts["n_games"] == files["teams/T1.json"]["windows"][window]["draft"]["n_games"]
        assert all(type(value) is int for value in counts.values())
    assert files["teams/Z.json"]["windows"]["all"]["counts"] == {"n_games": 3, "n_series": 1}


def test_team_blocks_equal_the_direct_metric_outputs(files, world):
    games, drafts, roles, events, nw = world
    for window in WINDOWS:
        got = files["teams/T1.json"]["windows"][window]
        assert got["draft"] == clean(team_draft_metrics(games, drafts, roles, "T1", window))
        assert got["fearless"] == clean(team_fearless_metrics(games, drafts, "T1", window))
        assert got["macro"] == clean(team_macro(games, events, "T1", window, nw))
        league = league_bridge(games, drafts, events, window, nw)
        assert got["bridge"] == clean(team_bridge(games, drafts, events, "T1", window, nw, league))
    assert files["teams/T1.json"]["windows"]["all"]["macro"]["objective_priority"] == {
        "value": 1.0, "n": 12}
    assert files["league.json"]["macro"]["objective_priority"] == {"value": 0.5, "n": 30}


def test_the_league_file_has_the_macro_baseline_and_a_bridge_per_window(files, world):
    games, drafts, roles, events, nw = world
    league = files["league.json"]
    assert sorted(league) == ["bridge", "macro"]
    assert league["macro"] == clean(league_macro(games, events, nw))
    for window in WINDOWS:
        assert league["bridge"][window] == clean(league_bridge(games, drafts, events, window, nw))


def test_player_pools_have_names_and_no_ids_and_every_number_keeps_its_n(files):
    draft = files["teams/T1.json"]["windows"]["all"]["draft"]
    assert draft["n_games"] == 12
    assert [p["player_name"] for p in draft["players"]] == ["Alpha", "Bravo"]
    assert all(sorted(p) == ["champions", "n_games", "player_name", "role"] for p in draft["players"])
    assert all(row["n_games"] == p["n_games"] for p in draft["players"] for row in p["champions"])
    assert files["teams/Z.json"]["windows"]["all"]["macro"]["win_rate"]["n"] == 3  # thin values stay in


def test_a_team_without_games_gets_empty_blocks(world):
    games, drafts, roles, events, nw = world
    leagues = {w: league_bridge(games, drafts, events, w, nw) for w in WINDOWS}
    content = team_file(games, drafts, roles, events, nw, "nobody", leagues)
    assert content["team_name"] is None
    for block in content["windows"].values():
        assert block["draft"]["n_games"] == 0 and block["macro"]["n_games"] == 0
        assert block["bridge"]["n_games"] == 0


def test_a_team_id_that_is_not_a_safe_file_name_is_refused(world):
    games = world[0].copy()
    games.loc[0, "team1_id"] = "../evil"
    with pytest.raises(ValueError, match="file name"):
        build_snapshot(games, *world[1:], BUILT_ON)


def test_clean_converts_numpy_values_and_nan_and_stringifies_keys():
    out = clean({"a": np.int64(3), "b": np.float64(0.5), "c": float("nan"), "d": [np.bool_(True), float("inf")],
                 1: (np.float64("nan"),)})
    assert out == {"a": 3, "b": 0.5, "c": None, "d": [True, None], "1": [None]}
    assert type(out["a"]) is int and type(out["b"]) is float
    json.dumps(out, allow_nan=False)


def test_written_files_are_strict_sorted_json_with_every_sentinel_id_absent(files, tmp_path):
    written = write_snapshot(files, tmp_path)
    assert len(written) == 5
    for path in written:
        text = path.read_text(encoding="utf-8")
        json.loads(text, parse_constant=lambda c: pytest.fail(f"non-strict constant {c}"))
        assert not any(sentinel in text for sentinel in SENTINELS), path.name
    manifest_text = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    assert manifest_text.index('"built_on"') < manifest_text.index('"counts"') < manifest_text.index('"teams"')
    n_files, size = check_snapshot(tmp_path)
    assert n_files == 5 and 0 < size < snapshot.MAX_BYTES  # the 15 MB limit


def test_writing_a_value_that_is_not_valid_json_fails_loudly(tmp_path):
    with pytest.raises(ValueError):
        write_snapshot({"league.json": {"x": float("nan")}}, tmp_path)


def test_the_output_is_deterministic_except_for_the_build_date(world, files, tmp_path):
    again = build_snapshot(*world, "2030-02-02")
    write_snapshot(files, tmp_path / "a")
    write_snapshot(again, tmp_path / "b")
    for name in ("league.json", "teams/T1.json", "teams/X.json", "teams/Z.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert (tmp_path / "a" / "manifest.json").read_bytes() != (tmp_path / "b" / "manifest.json").read_bytes()


def test_rewriting_replaces_the_old_team_files(files, tmp_path):
    write_snapshot(files, tmp_path)
    smaller = {path: content for path, content in files.items() if path != "teams/Z.json"}
    write_snapshot(smaller, tmp_path)
    assert sorted(p.name for p in (tmp_path / "teams").glob("*.json")) == ["T1.json", "X.json"]


def _bad(tmp_path, name: str, content) -> None:
    (tmp_path / "manifest.json").write_text('{"built_on": "2026-01-15"}', encoding="utf-8")
    target = tmp_path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")


@pytest.mark.parametrize("name, content, message", [
    ("teams/T1.json", {"windows": {"all": {"game_id": "g1"}}}, "forbidden key 'game_id'"),
    ("teams/T1.json", {"a": [{"player_id": "p"}]}, "forbidden key 'player_id'"),
    ("teams/T1.json", {"seq": 3}, "forbidden key 'seq'"),
    ("teams/T1.json", {"started_at": "x"}, "forbidden key 'started_at'"),
    ("teams/T1.json", {"when": "2026-01-15T10:00:00Z"}, "date-like"),
    ("teams/T1.json", {"built_on": "2026-01-15"}, "date-like"),  # only the manifest may have one
    ("teams/T1.json", {"values": list(range(11))}, "plain values"),
    ("teams/T1.json", '{"x": NaN}', "not strict JSON"),
    ("teams/T1.json", "not json", "teams/T1.json"),
    ("notes.txt", "hello", "not a .json file"),
])
def test_check_snapshot_rejects_a_bad_file(tmp_path, name, content, message):
    _bad(tmp_path, name, content)
    with pytest.raises(ValueError, match=message):
        check_snapshot(tmp_path)


def test_check_snapshot_rejects_a_bad_manifest_date_and_an_oversized_folder(tmp_path, monkeypatch):
    (tmp_path / "manifest.json").write_text('{"built_on": "2026-01-15 10:00"}', encoding="utf-8")
    with pytest.raises(ValueError, match="date-like"):
        check_snapshot(tmp_path)
    (tmp_path / "manifest.json").write_text('{"built_on": "2026-01-15"}', encoding="utf-8")
    assert check_snapshot(tmp_path)[0] == 1
    monkeypatch.setattr(snapshot, "MAX_BYTES", 5)
    with pytest.raises(ValueError, match="total size"):
        check_snapshot(tmp_path)


def test_the_cli_writes_the_folder_prints_only_totals_and_replaces_stale_files(world, tmp_path, monkeypatch,
                                                                                capsys):
    cache, out = tmp_path / "cache.duckdb", tmp_path / "snapshot"
    _write_cache(cache, world)
    (out / "teams").mkdir(parents=True)
    (out / "teams" / "GHOST.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["snapshot", "--cache", str(cache), "--out", str(out)])
    main()
    text = capsys.readouterr().out
    assert text.startswith("snapshot: 3 teams, 5 files, ") and "MB" in text
    assert not any(sentinel in text for sentinel in SENTINELS)
    assert sorted(p.name for p in (out / "teams").glob("*.json")) == ["T1.json", "X.json", "Z.json"]
    expected = build_snapshot(*world, json.loads((out / "manifest.json").read_text())["built_on"])
    assert json.loads((out / "teams" / "T1.json").read_text(encoding="utf-8")) == expected["teams/T1.json"]
    assert check_snapshot(out)[0] == 5


def test_the_cli_exits_clearly_without_a_cache_or_without_team_nw(world, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["snapshot", "--cache", str(tmp_path / "none.duckdb"),
                                      "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit, match="No cache"):
        main()
    _write_cache(tmp_path / "old.duckdb", world, with_nw=False)
    monkeypatch.setattr(sys, "argv", ["snapshot", "--cache", str(tmp_path / "old.duckdb"),
                                      "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit, match="team_nw"):
        main()
    assert not (tmp_path / "out").exists()


def test_the_cli_removes_its_files_and_exits_when_the_privacy_check_fails(world, tmp_path, monkeypatch):
    cache, out = tmp_path / "cache.duckdb", tmp_path / "snapshot"
    _write_cache(cache, world)
    monkeypatch.setattr(snapshot, "FORBIDDEN_KEYS", snapshot.FORBIDDEN_KEYS | {"team_name"})
    monkeypatch.setattr(sys, "argv", ["snapshot", "--cache", str(cache), "--out", str(out)])
    with pytest.raises(SystemExit, match="forbidden key 'team_name'"):
        main()
    assert not list(out.rglob("*.json"))


def test_league_and_patch_slices_are_built_and_pass_privacy_check(world, tmp_path):
    games, drafts, roles, events, nw = world
    games = games.copy()
    games["league"] = ["LCK" if o <= 12 else "LEC" for o in games["game_order"]]
    games["patch"] = [f"15.{o}" for o in games["game_order"]]  # 15 patches (> MAX_SCALAR_LIST)
    files = build_snapshot(games, drafts, roles, events, nw, BUILT_ON)
    manifest = files["manifest.json"]
    assert manifest["leagues"] == [{"name": "LCK", "n_games": 12}, {"name": "LEC", "n_games": 3}]
    assert manifest["patches"][0] == {"name": "15.15", "n_games": 1}  # newest patch first
    assert len(manifest["patches"]) == 15
    assert [t["team_id"] for t in manifest["slice_teams"]["league:LCK"]] == ["T1", "X"]
    assert [t["team_id"] for t in manifest["slice_teams"]["league:LEC"]] == ["X", "Z"]
    assert "league:LCK" in files["league.json"]["slices"]
    assert list(files["league.json"]["slices"]["league:LCK"]["bridge"]) == ["all"]
    assert "league:LCK" in files["teams/T1.json"]["slices"]
    assert list(files["teams/T1.json"]["slices"]["league:LCK"]) == ["all"]
    assert files["teams/T1.json"]["slices"]["league:LCK"]["all"]["bridge"]["champions"] == []
    assert "league:LEC" not in files["teams/T1.json"]["slices"]
    assert files["teams/T1.json"]["slices"]["league:LCK"]["all"]["counts"] == {"n_games": 12, "n_series": 4}
    out = tmp_path / "snap"
    write_snapshot(files, out)
    assert check_snapshot(out)[0] == 5
