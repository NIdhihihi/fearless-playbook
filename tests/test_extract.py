import duckdb
import pandas as pd

from fearless_playbook import extract
from fearless_playbook.extract import (add_game_order, add_phase, build_roles, clean_games,
                                       clean_rosters, current_game, draft_counts, format_report,
                                       keep_games, parse_feed)
from synth import GAME, write_feed


def test_current_game_picks_highest_sequence():
    state = {"games": [
        {"id": "a", "sequenceNumber": 1, "clock": {"currentSeconds": 1800}},
        {"id": "b", "sequenceNumber": 2, "clock": {"currentSeconds": 95}}]}
    assert current_game(state) == ("b", 95)
    assert current_game(None) == (None, None)


def test_parse_feed(tmp_path):
    f = tmp_path / "feed.jsonl.zst"
    write_feed(f)
    drafts, events, lengths, champions, team_nw = parse_feed(f, "S1")

    assert len(drafts) == 2  # duplicate ban collapsed
    assert {d["champion"] for d in drafts} == {"Tristana", "Yone"}

    dragons = [e for e in events if e["kind"] == "dragon"]
    assert len(dragons) == 1  # generic + typed event merged
    assert dragons[0]["subtype"] == "OceanDrake"
    assert dragons[0]["clock_s"] == 713 and dragons[0]["team_id"] == "T1"

    kinds = sorted(e["kind"] for e in events)
    assert kinds == ["dragon", "kill", "tower"]
    assert lengths == {GAME: 1886}
    # p9 has no character, so it is left out
    assert champions == {GAME: {"p1": "Vi", "p3": "Azir", "p2": "Ornn"}}
    assert len(team_nw) == 6  # 3 marks x 2 teams


def _draft_rows(game_id: str, picks: int, bans: int) -> list[dict]:
    rows = [{"game_id": game_id, "kind": "ban"} for _ in range(bans)]
    return rows + [{"game_id": game_id, "kind": "pick"} for _ in range(picks)]


def _games() -> pd.DataFrame:
    return pd.DataFrame({
        "game_id": ["ok", "badsession", "six", "missedban", "eleven"],
        "series_id": ["S1"] * 5,
        "session_valid": [True, False, True, True, True]})


def _drafts() -> pd.DataFrame:
    rows = (_draft_rows("ok", 10, 10) + _draft_rows("badsession", 10, 10)
            + _draft_rows("six", 6, 6) + _draft_rows("missedban", 10, 9)
            + _draft_rows("eleven", 11, 10) + _draft_rows("orphan", 10, 10))
    return pd.DataFrame(rows)


def test_draft_counts():
    counts = draft_counts(_drafts()).set_index("game_id")
    assert counts.loc["six"].tolist() == [6, 6]
    assert counts.loc["missedban"].tolist() == [10, 9]
    assert draft_counts(pd.DataFrame()).empty


def test_clean_games_keeps_only_valid_sessions_with_ten_picks():
    kept, dropped = clean_games(_games(), _drafts())
    assert sorted(kept["game_id"]) == ["missedban", "ok"]
    bans = kept.set_index("game_id")["ban_count"]
    assert bans["missedban"] == 9 and bans["ok"] == 10  # 9 bans is a legitimate draft
    assert dropped == {"invalid_session": 1, "feed_skipped": 0,
                       "fewer_than_10_picks": 1, "more_than_10_picks": 1}


def test_clean_games_counts_game_without_drafts_and_skipped_feed():
    games = pd.DataFrame({"game_id": ["nodraft", "skipped"], "series_id": ["S1", "S2"],
                          "session_valid": [True, True]})
    kept, dropped = clean_games(games, _drafts(), skipped_series={"S2"})
    assert kept.empty
    assert dropped["fewer_than_10_picks"] == 1 and dropped["feed_skipped"] == 1


def test_orphan_drafts_and_events_are_removed():
    kept, _ = clean_games(_games(), _drafts())
    ids = set(kept["game_id"])
    drafts = keep_games(_drafts(), ids)
    events = keep_games(pd.DataFrame({"game_id": ["ok", "orphan", "badsession"],
                                      "kind": ["kill"] * 3}), ids)
    assert set(drafts["game_id"]) == ids and len(drafts) == 39  # 20 + 19
    assert events["game_id"].tolist() == ["ok"]
    assert keep_games(pd.DataFrame(), ids).empty


def test_clean_rosters_keeps_slots_0_to_4_of_kept_games():
    rosters = pd.DataFrame({"game_id": ["ok"] * 6 + ["gone"] * 2, "team_id": ["T1"] * 8,
                            "player_id": [f"p{i}" for i in range(8)]})
    kept, dropped = clean_rosters(rosters, {"ok"})
    assert kept["slot"].tolist() == [0, 1, 2, 3, 4]
    assert dropped == {"game_not_kept": 2, "slot_5_or_higher": 1}


def test_format_report_lists_reasons():
    kept, dropped = clean_games(_games(), _drafts())
    tables = {"games": kept, "drafts": keep_games(_drafts(), set(kept["game_id"])),
              "events": pd.DataFrame(), "rosters": pd.DataFrame()}
    text = format_report(tables, dropped, {"game_not_kept": 0})
    assert "games kept: 2" in text and "invalid_session: 1" in text
    assert "fewer_than_10_picks: 1" in text and "draft rows kept: 39" in text


def _order_games(*rows: tuple) -> pd.DataFrame:
    """Invented games from (game_id, series_id, game_number, started_at) tuples."""
    return pd.DataFrame(rows, columns=["game_id", "series_id", "game_number", "started_at"])


def _order_series(*rows: tuple) -> pd.DataFrame:
    """Invented series from (series_id, event, scheduled_start) tuples."""
    out = pd.DataFrame(rows, columns=["series_id", "event", "scheduled_start"])
    return out.assign(stage="Playoffs")


def _order(games: pd.DataFrame) -> dict[str, int]:
    return dict(zip(games["game_id"], games["game_order"]))


def test_add_game_order_uses_started_at_then_scheduled_start_then_series_id():
    games = _order_games(("a", "10", 1, "2025-03-01T10:00:00Z"),
                         ("b", "9", 1, "2025-02-01T10:00:00Z"),
                         ("c", "5", 1, None),  # no start: its series was scheduled in January
                         ("d", "11", 1, None),  # no date at all: proxy, numeric series id
                         ("e", "2", 1, None))
    series = _order_series(("10", "LCK - Spring", "2025-03-01"), ("9", "LCK - Spring", None),
                           ("5", "LEC - Winter", "2025-01-15T10:00:00Z"),
                           ("11", "LEC - Winter", None), ("2", "LEC - Winter", None))
    out, sources = add_game_order(games, series)
    assert _order(out) == {"e": 1, "d": 2, "c": 3, "b": 4, "a": 5}  # "2" before "11"
    assert sources == {"started_at": 2, "scheduled_start": 1, "series_id_fallback": 2}


def test_add_game_order_is_stable_and_ties_use_game_number_then_game_id():
    games = _order_games(("z", "1", 2, "2025-01-01"), ("y", "1", 1, "2025-01-01"),
                         ("b", "2", 1, "2025-01-01"), ("a", "2", 1, "2025-01-01"))
    series = _order_series(("1", "LCK - A", None), ("2", "LCK - A", None))
    first, _ = add_game_order(games, series)
    shuffled, _ = add_game_order(games.sample(frac=1, random_state=3), series)
    assert _order(first) == {"y": 1, "z": 2, "a": 3, "b": 4}
    assert _order(shuffled) == _order(first)
    assert sorted(first["game_order"]) == [1, 2, 3, 4]


def test_add_game_order_adds_event_league_stage_and_keeps_rows():
    games = _order_games(("a", "1", 1, "2025-01-01"), ("b", "2", 1, "2025-01-02"),
                         ("c", "3", 1, "2025-01-03"))
    series = _order_series(("1", "LTA North - Split 1", None), ("2", "LCK", None))  # 3 is missing
    out, _ = add_game_order(games, series)
    row = out.set_index("game_id")
    assert len(out) == 3
    assert row.loc["a", "event"] == "LTA North - Split 1" and row.loc["a", "league"] == "LTA North"
    assert row.loc["b", "league"] == "LCK"  # no ' - ' in the event: the whole text
    assert row.loc["c", "event"] == "unknown" and row.loc["c", "league"] == "unknown"
    assert row.loc["a", "stage"] == "Playoffs"
    assert "scheduled_start" not in out.columns


def test_add_game_order_empty_frame():
    out, sources = add_game_order(_order_games(), _order_series(("1", "LCK - A", None)))
    assert out.empty and {"game_order", "event", "league", "stage"} <= set(out.columns)
    assert sources == {"started_at": 0, "scheduled_start": 0, "series_id_fallback": 0}


def test_format_report_lists_order_sources():
    kept, dropped = clean_games(_games(), _drafts())
    tables = {"games": kept, "drafts": keep_games(_drafts(), set(kept["game_id"])),
              "events": pd.DataFrame(), "rosters": pd.DataFrame()}
    text = format_report(tables, dropped, {}, {"started_at": 3, "scheduled_start": 1,
                                               "series_id_fallback": 0})
    assert "started_at: 3" in text and "series_id_fallback: 0" in text


def _phases(pattern: str, game_id: str = "g") -> list[tuple[str, int]]:
    """Invented draft from a string of B (ban) and P (pick); returns (kind, phase) per action."""
    kinds = {"B": "ban", "P": "pick"}
    drafts = pd.DataFrame({"game_id": game_id, "seq": range(1, len(pattern) + 1),
                           "kind": [kinds[c] for c in pattern]})
    return list(zip(drafts["kind"], add_phase(drafts)["phase"]))


def _expected(pattern: str, phase_1_len: int) -> list[tuple[str, int]]:
    kinds = {"B": "ban", "P": "pick"}
    return [(kinds[c], 1 if i < phase_1_len else 2) for i, c in enumerate(pattern)]


def test_add_phase_normal_draft():
    pattern = "BBBBBBPPPPPPBBBBPPPP"
    assert _phases(pattern) == _expected(pattern, 12)  # 6 bans + 6 picks, then 4 bans + 4 picks


def test_add_phase_missed_phase_2_ban():
    pattern = "BBBBBBPPPPPPBBBPPPP"  # 6 bans, 6 picks, 3 bans, 4 picks
    assert _phases(pattern) == _expected(pattern, 12)


def test_add_phase_two_missed_phase_1_bans():
    pattern = "BBBBPPPPPPBBBBPPPP"  # 4 bans, 6 picks, 4 bans, 4 picks
    result = _phases(pattern)
    assert result == _expected(pattern, 10)
    assert [p for k, p in result if k == "ban"] == [1] * 4 + [2] * 4  # a ban count would say 6 + 2


def test_add_phase_games_are_independent_and_order_and_index_are_kept():
    a = pd.DataFrame({"game_id": "a", "seq": [3, 1, 2], "kind": ["pick", "ban", "pick"]})
    b = pd.DataFrame({"game_id": "b", "seq": range(1, 11), "kind": ["pick"] * 10})
    drafts = pd.concat([a, b])  # unsorted seq and a repeated index
    out = add_phase(drafts)
    assert out["game_id"].tolist() == drafts["game_id"].tolist()
    assert out.index.tolist() == drafts.index.tolist()
    assert out[out["game_id"] == "a"]["phase"].tolist() == [1, 1, 1]
    assert out[out["game_id"] == "b"]["phase"].tolist() == [1] * 6 + [2] * 4
    assert "phase" not in drafts.columns  # input is not mutated


def test_add_phase_empty_frame():
    out = add_phase(pd.DataFrame(columns=["game_id", "seq", "kind"]))
    assert out.empty and "phase" in out.columns


def _team(game_id: str, team_id: str = "T1", players: int = 5) -> pd.DataFrame:
    """Invented roster of one game-team; player ids are <game>-<slot>."""
    return pd.DataFrame({"game_id": game_id, "team_id": team_id, "slot": range(players),
                         "player_id": [f"{game_id}-{s}" for s in range(players)]})


def _scuttlers(game_id: str, *kills: tuple[int, int]) -> pd.DataFrame:
    """Invented scuttler events: one (slot, clock_s) tuple per kill."""
    return pd.DataFrame({"game_id": game_id, "kind": "scuttler", "clock_s": [c for _, c in kills],
                         "player_id": [f"{game_id}-{s}" for s, _ in kills]})


def _verdict(rosters: pd.DataFrame, events: pd.DataFrame, game_id: str = "g", team_id: str = "T1"):
    """jungle_verified of one game-team as True, False or None."""
    roles = build_roles(rosters, events)
    value = roles[(roles["game_id"] == game_id) & (roles["team_id"] == team_id)]["jungle_verified"].iloc[0]
    return None if pd.isna(value) else bool(value)


def test_jungle_verified_true_when_slot_1_has_unique_top():
    events = _scuttlers("g", (1, 200), (1, 400), (2, 300))
    assert _verdict(_team("g"), events) is True


def test_jungle_verified_false_when_another_slot_has_unique_top():
    events = _scuttlers("g", (2, 200), (2, 400), (1, 300))
    assert _verdict(_team("g"), events) is False


def test_jungle_verified_null_without_scuttler_events():
    other = pd.DataFrame({"game_id": ["g"], "kind": ["kill"], "clock_s": [100], "player_id": ["g-1"]})
    assert _verdict(_team("g"), other) is None
    assert _verdict(_team("g"), pd.DataFrame()) is None


def test_jungle_verified_null_when_top_is_tied():
    assert _verdict(_team("g"), _scuttlers("g", (1, 200), (2, 300))) is None  # jungle ties mid


def test_jungle_verified_null_when_tie_is_between_non_jungle_slots():
    events = _scuttlers("g", (0, 100), (0, 200), (3, 300), (3, 400), (1, 500))
    assert _verdict(_team("g"), events) is None


def test_jungle_verified_window_counts_599_but_not_600():
    assert _verdict(_team("g"), _scuttlers("g", (1, 599))) is True
    assert _verdict(_team("g"), _scuttlers("g", (1, 600))) is None  # outside the window: no events
    assert _verdict(_team("g"), _scuttlers("g", (2, 600), (1, 599))) is True


def test_jungle_verified_null_for_incomplete_team():
    assert _verdict(_team("g", players=4), _scuttlers("g", (1, 100))) is None
    no_slot_1 = _team("g")[lambda d: d["slot"] != 1]
    assert _verdict(no_slot_1, _scuttlers("g", (2, 100))) is None


def test_build_roles_mixed_game_teams_are_independent():
    other_team = _team("a", "T2").assign(player_id=lambda d: "t2-" + d["player_id"])
    rosters = pd.concat([_team("a"), _team("b"), _team("c"), other_team], ignore_index=True)
    events = pd.concat([_scuttlers("a", (1, 100)), _scuttlers("b", (4, 100))], ignore_index=True)
    roles = build_roles(rosters, events)
    assert _verdict(rosters, events, "a") is True
    assert _verdict(rosters, events, "b") is False
    assert _verdict(rosters, events, "c") is None
    assert _verdict(rosters, events, "a", "T2") is None  # other team of the same game has no kills
    assert len(roles) == 20 and roles["jungle_verified"].dtype == "boolean"
    first_team = roles[(roles["game_id"] == "a") & (roles["team_id"] == "T1")]
    assert first_team["jungle_verified"].tolist() == [True] * 5  # repeated on all 5 rows
    assert first_team["role_by_slot"].tolist() == ["top", "jungle", "mid", "bot", "support"]


def test_build_roles_empty_inputs():
    roles = build_roles(_team("g"), pd.DataFrame())
    assert len(roles) == 5 and roles["jungle_verified"].isna().all()
    assert roles["champion"].isna().all()  # no champion mapping given


def test_build_roles_adds_player_champion():
    champions = {"g": {"g-0": "Ornn", "g-1": "Vi"}, "other": {"g-2": "Azir"}}
    roles = build_roles(_team("g"), pd.DataFrame(), champions)
    assert len(roles) == 5  # one row per roster player
    assert roles["champion"].tolist()[:2] == ["Ornn", "Vi"]
    assert roles["champion"].isna().tolist() == [False, False, True, True, True]


def test_build_roles_carries_player_name_only_when_the_roster_has_it():
    rosters = _team("g").assign(player_name=[f"Name{s}" for s in range(5)])
    roles = build_roles(rosters, pd.DataFrame())
    assert roles["player_name"].tolist() == [f"Name{s}" for s in range(5)]
    assert "player_name" not in build_roles(_team("g"), pd.DataFrame()).columns


def test_build_cache_writes_role_columns_and_prints_the_role_report(tmp_path, monkeypatch, capsys):
    """Whole build on invented files: one valid game, so there is no ordered reference yet."""
    (tmp_path / "meta").mkdir()
    (tmp_path / "lol").mkdir()
    pd.DataFrame({"title": "lol", "game_id": ["g1"], "series_id": ["S1"], "team1_id": ["T1"],
                  "team2_id": ["T2"], "winner_team_id": ["T1"], "session_valid": [True],
                  "game_number": [1], "started_at": ["2025-01-02T10:00:00Z"]}).to_csv(
        tmp_path / "meta" / "games.csv", index=False)
    rosters = pd.DataFrame({"title": "lol", "series_id": "S1", "game_id": "g1",
                            "team_id": ["T1"] * 5 + ["T2"] * 5,
                            "player_id": [f"p{i}" for i in range(10)]})
    rosters.to_csv(tmp_path / "meta" / "rosters.csv", index=False)
    pd.DataFrame({"series_id": ["S1"], "file": ["S1.jsonl.zst"], "event": ["LCK - Spring"],
                  "stage": ["Playoffs"], "scheduled_start": ["2025-01-02T09:00:00Z"]}).to_csv(
        tmp_path / "lol" / "series.csv", index=False)
    drafts = [{"series_id": "S1", "game_id": "g1", "seq": i, "kind": "pick", "team_id": "T1",
               "champion": f"c{i}"} for i in range(10)]
    events = [{"series_id": "S1", "game_id": "g1", "clock_s": 100, "kind": "kill", "subtype": None,
               "team_id": "T1", "side": "blue", "player_id": "p0", "target_id": "x", "x": 1.0,
               "y": 2.0, "net_worth": 4000}]
    champions = {"g1": {f"p{i}": f"c{i}" for i in range(10)}}
    team_nw = [{"game_id": g, "team_id": t, "clock_s": 905, "net_worth": 9000.0, "mark": 900}
               for g in ("g1", "orphan") for t in ("T1", "T2")]
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(extract, "parse_series",
                        lambda root, todo: (drafts, events, {"g1": 1800}, champions, team_nw, set()))
    out = extract.build_cache(out=tmp_path / "cache.duckdb")
    printed = capsys.readouterr().out
    con = duckdb.connect(str(out), read_only=True)
    columns = [r[0] for r in con.execute("describe roles").fetchall()]
    assert columns == ["game_id", "team_id", "player_id", "slot", "champion", "role", "role_method",
                       "role_confidence", "role_usable", "role_by_slot", "jungle_verified"]
    assert con.execute("select game_order, event, league, stage from games").fetchall() == [
        (1, "LCK - Spring", "LCK", "Playoffs")]
    assert con.execute("select count(*) from roles").fetchone()[0] == 10
    assert con.execute("select game_id, team_id, clock_s, net_worth, mark from team_nw order by team_id"
                       ).fetchall() == [("g1", "T1", 905, 9000.0, 900), ("g1", "T2", 905, 9000.0, 900)]
    assert con.execute("select count(role) from roles").fetchone()[0] == 0  # nothing to learn from
    con.close()
    assert "no ordered game-teams" in printed
    assert "started_at: 1" in printed and "series_id_fallback: 0" in printed
    assert "team_nw rows kept: 2" in printed
    assert "roles: 2 game-teams, 2 without a role" in printed
    assert "margin distribution: no inferred game-teams" in printed
