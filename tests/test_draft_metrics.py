import json

import duckdb
import pandas as pd

from fearless_playbook.metrics.draft import find_team_id, load_tables, print_report, team_draft_metrics

NO_ROLES = pd.DataFrame(columns=["game_id", "team_id", "player_id", "champion", "role", "role_usable"])


def _game(order: int, team1: str, team2: str, name1: str, name2: str) -> dict:
    """team1 is always blue, team2 always red."""
    return {"game_id": f"g{order}", "game_order": order, "team1_id": team1, "team2_id": team2,
            "team1_name": name1, "team2_name": name2, "team1_side": "blue", "team2_side": "red"}


def _games() -> pd.DataFrame:
    """T1: blue in g1 and g3, red in g2 and g4 (renamed in g4). g5 is between two other teams."""
    return pd.DataFrame([
        _game(1, "T1", "X", "T1 Old", "X"),
        _game(2, "X", "T1", "X", "T1 Old"),
        _game(3, "T1", "Y", "T1 Old", "Y"),
        _game(4, "Y", "T1", "Y", "T1 New"),
        _game(5, "X", "Y", "X", "Y"),
    ])


def _drafts() -> pd.DataFrame:
    """T1 drafts (hand-counted in the tests) plus opponent rows that must never count for T1."""
    rows = [
        # g1 (T1 blue): two phase-1 bans (one missed), one null ban, one phase-2 ban
        ("g1", 1, "ban", "T1", "Azir", 1), ("g1", 3, "ban", "T1", "Rell", 1),
        ("g1", 4, "ban", "T1", None, 1), ("g1", 13, "ban", "T1", "Orn", 2),
        ("g1", 7, "pick", "T1", "Ahri", 1), ("g1", 10, "pick", "T1", "Vi", 1),
        ("g1", 11, "pick", "T1", "Jinx", 1), ("g1", 18, "pick", "T1", "Lulu", 2),
        ("g1", 19, "pick", "T1", "Gnar", 2),
        ("g1", 2, "ban", "X", "Azir", 1), ("g1", 6, "pick", "X", "Zed", 1),  # lower seq than T1's
        # g2 (T1 red): no phase-2 ban at all
        ("g2", 1, "ban", "T1", "Azir", 1), ("g2", 3, "ban", "T1", "Rell", 1),
        ("g2", 5, "ban", "T1", "Ksante", 1),
        ("g2", 8, "pick", "T1", "Vi", 1), ("g2", 9, "pick", "T1", "Ahri", 1),
        ("g2", 14, "pick", "T1", "Jinx", 2), ("g2", 15, "pick", "T1", "Lulu", 2),
        ("g2", 20, "pick", "T1", "Gnar", 2),
        ("g2", 2, "ban", "X", "Orn", 1), ("g2", 7, "pick", "X", "Zed", 1),
        # g3 (T1 blue)
        ("g3", 1, "ban", "T1", "Azir", 1), ("g3", 3, "ban", "T1", "Orn", 1),
        ("g3", 5, "ban", "T1", "Rell", 1), ("g3", 14, "ban", "T1", "Ksante", 2),
        ("g3", 6, "pick", "T1", "Ahri", 1), ("g3", 11, "pick", "T1", "Vi", 1),
        ("g3", 12, "pick", "T1", "Jinx", 1), ("g3", 17, "pick", "T1", "Lulu", 2),
        ("g3", 20, "pick", "T1", "Syndra", 2),
        # g4 (T1 red)
        ("g4", 1, "ban", "T1", "Azir", 1), ("g4", 3, "ban", "T1", "Orn", 1),
        ("g4", 5, "ban", "T1", "Ksante", 1), ("g4", 15, "ban", "T1", "Rell", 2),
        ("g4", 16, "ban", "T1", "Leona", 2),
        ("g4", 7, "pick", "T1", "Gnar", 1), ("g4", 8, "pick", "T1", "Ahri", 1),
        ("g4", 13, "pick", "T1", "Vi", 1), ("g4", 14, "pick", "T1", "Jinx", 2),
        ("g4", 19, "pick", "T1", "Lulu", 2),
        # g5 (no T1)
        ("g5", 1, "ban", "X", "Azir", 1), ("g5", 7, "pick", "X", "Ahri", 1),
    ]
    return pd.DataFrame(rows, columns=["game_id", "seq", "kind", "team_id", "champion", "phase"])


def _roles() -> pd.DataFrame:
    """Invented roles rows: p1 and p2 play all 4 games for T1; p3 never has a usable role (and has a
    missing champion in g3); p4 plays g1 and g2 for T1, then g3 and g4 for X; g0 is outside the games."""
    rows = [
        ("g1", "T1", "p1", "Gnar", "top", True), ("g2", "T1", "p1", "Gnar", "top", True),
        ("g3", "T1", "p1", "Gnar", "top", True), ("g4", "T1", "p1", "Ksante", "top", True),
        ("g0", "T1", "p1", "Gnar", "top", True),
        ("g1", "T1", "p2", "Ahri", "mid", True), ("g2", "T1", "p2", "Ahri", "mid", True),
        ("g3", "T1", "p2", "Syndra", "jungle", True), ("g4", "T1", "p2", "Ahri", "mid", False),
        ("g1", "T1", "p3", "Vi", "jungle", False), ("g2", "T1", "p3", "Vi", "jungle", False),
        ("g3", "T1", "p3", None, None, False),
        ("g1", "T1", "p4", "Lulu", "bot", True), ("g2", "T1", "p4", "Lulu", "bot", True),
        ("g3", "X", "p4", "Jinx", "bot", True), ("g4", "X", "p4", "Jinx", "bot", True),
        ("g1", "X", "p9", "Zed", "mid", True),
    ]
    roles = pd.DataFrame(rows, columns=["game_id", "team_id", "player_id", "champion", "role", "role_usable"])
    names = {"p1": "Alpha", "p2": "Bravo", "p3": "Charlie", "p4": "Delta", "p9": "Zulu"}
    roles["player_name"] = roles["player_id"].map(names)
    # p1 changed handle in g4, the latest game of the window
    roles.loc[(roles["player_id"] == "p1") & (roles["game_id"] == "g4"), "player_name"] = "AlphaNew"
    return roles


def _row(champion: str, count: int, n_games: int) -> dict:
    return {"champion": champion, "count": count, "n_games": n_games, "rate": count / n_games}


def _metrics(window: str = "all", team_id: str = "T1") -> dict:
    return team_draft_metrics(_games().sample(frac=1, random_state=3),
                              _drafts().sample(frac=1, random_state=5),
                              _roles().sample(frac=1, random_state=7), team_id, window)


def test_header_has_games_per_side_and_the_most_recent_name():
    out = _metrics()
    assert (out["team_id"], out["team_name"], out["window"]) == ("T1", "T1 New", "all")
    assert (out["n_games"], out["n_games_blue"], out["n_games_red"]) == (4, 2, 2)


def test_bans_by_phase_count_games_and_ignore_opponent_and_null_bans():
    out = _metrics()
    # Azir g1-g4 = 4, Rell g1-g3 = 3, Ksante g2+g4 = 2, Orn g3+g4 = 2 (g1 had a missed ban)
    assert out["bans_phase1"] == [_row("Azir", 4, 4), _row("Rell", 3, 4),
                                  _row("Ksante", 2, 4), _row("Orn", 2, 4)]
    # one each (g2 has no phase-2 ban but still counts in the denominator of 4)
    assert out["bans_phase2"] == [_row("Ksante", 1, 4), _row("Leona", 1, 4),
                                  _row("Orn", 1, 4), _row("Rell", 1, 4)]


def test_picks_overall_and_by_side_use_the_side_game_count_as_denominator():
    out = _metrics()
    assert out["picks_all"] == [_row("Ahri", 4, 4), _row("Jinx", 4, 4), _row("Lulu", 4, 4),
                                _row("Vi", 4, 4), _row("Gnar", 3, 4), _row("Syndra", 1, 4)]
    assert out["picks_blue"] == [_row("Ahri", 2, 2), _row("Jinx", 2, 2), _row("Lulu", 2, 2),
                                 _row("Vi", 2, 2), _row("Gnar", 1, 2), _row("Syndra", 1, 2)]
    assert out["picks_red"] == [_row("Ahri", 2, 2), _row("Gnar", 2, 2), _row("Jinx", 2, 2),
                                _row("Lulu", 2, 2), _row("Vi", 2, 2)]


def test_first_pick_is_the_teams_lowest_seq_not_the_games():
    out = _metrics()
    # g1 Ahri (seq 7, though X picked at seq 6), g2 Vi (8), g3 Ahri (6), g4 Gnar (7)
    assert out["first_picks"] == [_row("Ahri", 2, 4), _row("Gnar", 1, 4), _row("Vi", 1, 4)]


def _names(out: dict) -> list[str | None]:
    return [p["player_name"] for p in out["players"]]


def test_player_pools_count_games_per_player_and_champion():
    players = {p["player_name"]: p for p in _metrics()["players"]}
    # n desc, then name; p1 is shown under the name of its latest game
    assert _names(_metrics()) == ["AlphaNew", "Bravo", "Charlie", "Delta"]
    # p1: the g0 row is outside the window; Gnar g1-g3, Ksante g4
    assert players["AlphaNew"] == {"player_name": "AlphaNew", "n_games": 4, "role": "top",
                                   "champions": [_row("Gnar", 3, 4), _row("Ksante", 1, 4)]}
    # p2: usable roles mid (g1, g2) and jungle (g3); the g4 mid row is not usable
    assert players["Bravo"] == {"player_name": "Bravo", "n_games": 4, "role": "mid",
                                "champions": [_row("Ahri", 3, 4), _row("Syndra", 1, 4)]}


def test_player_pools_never_carry_a_player_id():
    assert all("player_id" not in p and "_id" not in p for p in _metrics()["players"])
    assert "p1" not in json.dumps(_metrics()["players"])


def test_player_without_usable_role_has_none_and_null_champion_only_counts_as_a_game():
    p3 = next(p for p in _metrics()["players"] if p["player_name"] == "Charlie")
    assert p3 == {"player_name": "Charlie", "n_games": 3, "role": None, "champions": [_row("Vi", 2, 3)]}


def test_player_who_changed_teams_only_counts_games_for_this_team():
    out = _metrics()
    p4 = next(p for p in out["players"] if p["player_name"] == "Delta")
    assert p4 == {"player_name": "Delta", "n_games": 2, "role": "bot", "champions": [_row("Lulu", 2, 2)]}
    assert "Zulu" not in _names(out)  # another team's player
    # X played g1, g2 and g5: p4's X rows are in g3 and g4, outside X's games
    assert _names(_metrics(team_id="X")) == ["Zulu"]


def test_players_sharing_a_name_get_a_number_and_stay_separate():
    roles = _roles()
    roles.loc[roles["player_id"] == "p2", "player_name"] = "Delta"  # p4 is also Delta
    out = team_draft_metrics(_games(), _drafts(), roles, "T1", "all")
    assert _names(out) == ["AlphaNew", "Delta (1)", "Charlie", "Delta (2)"]


def test_missing_name_column_or_value_gives_none():
    no_names = _roles().drop(columns="player_name")
    assert set(_names(team_draft_metrics(_games(), _drafts(), no_names, "T1", "all"))) == {None}
    roles = _roles()
    roles.loc[roles["player_id"] == "p3", "player_name"] = None
    assert None in _names(team_draft_metrics(_games(), _drafts(), roles, "T1", "all"))


def _long_history() -> tuple[pd.DataFrame, pd.DataFrame]:
    """12 T1 games; T1 bans Old in the first 2 and New in the other 10."""
    games = pd.DataFrame([_game(i, "T1", "X", "T1", "X") for i in range(1, 13)])
    drafts = pd.DataFrame([(f"g{i}", 1, "ban", "T1", "Old" if i <= 2 else "New", 1)
                           for i in range(1, 13)],
                          columns=["game_id", "seq", "kind", "team_id", "champion", "phase"])
    return games, drafts


def test_windows_keep_only_the_most_recent_games():
    games, drafts = _long_history()
    all_ = team_draft_metrics(games, drafts, NO_ROLES, "T1", "all")
    last_10 = team_draft_metrics(games.sample(frac=1, random_state=2), drafts, NO_ROLES, "T1", "last_10")
    assert all_["bans_phase1"] == [_row("New", 10, 12), _row("Old", 2, 12)]
    assert last_10["n_games"] == 10
    assert last_10["bans_phase1"] == [_row("New", 10, 10)]


def test_tables_are_limited_to_15_rows_sorted_by_name_on_ties():
    games = pd.DataFrame([_game(1, "T1", "X", "T1", "X")])
    picks = [("g1", s, "pick", "T1", f"c{s:02d}", 1) for s in range(20, 0, -1)]
    drafts = pd.DataFrame(picks, columns=["game_id", "seq", "kind", "team_id", "champion", "phase"])
    out = team_draft_metrics(games, drafts, NO_ROLES, "T1", "all")
    assert [r["champion"] for r in out["picks_all"]] == [f"c{s:02d}" for s in range(1, 16)]


def test_unknown_team_gives_zero_games_and_empty_tables():
    out = _metrics(team_id="nobody")
    assert (out["n_games"], out["n_games_blue"], out["n_games_red"], out["team_name"]) == (0, 0, 0, None)
    for table in ("bans_phase1", "bans_phase2", "picks_all", "picks_blue", "picks_red", "first_picks",
                  "players"):
        assert out[table] == []


def test_find_team_id_matches_part_of_the_name_and_unknown_is_none():
    games = _games()
    assert find_team_id(games, "t1 new") == "T1"
    assert find_team_id(games, "T1") == "T1"
    assert find_team_id(games, "nobody") is None


def test_load_tables_reads_the_three_cache_tables():
    con = duckdb.connect(":memory:")
    for name, df in ("games", _games()), ("drafts", _drafts()), ("roles", _roles()):
        con.register("df_" + name, df)
        con.execute(f"create table {name} as select * from df_{name}")
    games, drafts, roles = load_tables(con)
    assert (len(games), len(drafts), len(roles)) == (5, len(_drafts()), len(_roles()))
    assert team_draft_metrics(games, drafts, roles, "T1", "all")["n_games"] == 4


def test_report_prints_aggregates_with_sample_sizes_and_no_ids(capsys):
    print_report(_metrics())
    out = capsys.readouterr().out
    assert "T1 New [all]: 4 games (2 blue, 2 red)" in out
    assert "Azir" in out and "(n < 8)" in out and "100.0%" in out
    assert "g1" not in out.replace("games", "")  # no game ids


def test_output_is_json_safe_with_native_types_and_no_ids():
    out = _metrics()
    text = json.dumps(out)
    assert "game_id" not in text and "series_id" not in text
    row = out["picks_all"][0]
    assert type(row["count"]) is int and type(row["n_games"]) is int and type(row["rate"]) is float
    player = out["players"][0]
    assert type(player["n_games"]) is int and type(player["player_name"]) is str
    assert json.loads(text) == out
