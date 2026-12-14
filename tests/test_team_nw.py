"""B4: team-level net worth sampling at 600, 900 and 1200 seconds (invented envelopes only)."""
from __future__ import annotations

import pandas as pd

from fearless_playbook.extract import (NW_MARKS, TEAM_NW_COLUMNS, keep_games, parse_feed,
                                       team_networths, update_nw_samples)
from synth import GAME, team_state, write_feed


def _flat(samples: dict) -> list[tuple]:
    rows = [r for key in sorted(samples) for r in samples[key]]
    return [(r["team_id"], r["mark"], r["clock_s"], r["net_worth"]) for r in rows]


def test_team_networths_reads_current_game_teams_and_ignores_players():
    game_id, clock, worth = team_networths(team_state(610, 6000, 5500))
    assert (game_id, clock) == (GAME, 610)
    assert worth == {"T1": 6000, "T2": 5500}  # not the 111 on the players


def test_team_networths_uses_only_the_highest_sequence_game():
    state = team_state(95, 100, 200, game_seq=2)
    state["games"].append({"id": "old", "sequenceNumber": 1, "clock": {"currentSeconds": 1800},
                           "teams": [{"id": "T1", "netWorth": 99999}]})
    game_id, clock, worth = team_networths(state)
    assert (game_id, clock, worth) == (GAME, 95, {"T1": 100, "T2": 200})


def test_team_networths_skips_null_and_handles_missing_parts():
    assert team_networths(team_state(700, None, 5500))[2] == {"T2": 5500}
    assert team_networths(team_state(700, None, None))[2] == {}
    assert team_networths(None) == (None, None, {})
    no_teams = {"games": [{"id": "g", "sequenceNumber": 1, "clock": {"currentSeconds": 700}}]}
    assert team_networths(no_teams) == ("g", 700, {})
    no_clock = {"games": [{"id": "g", "sequenceNumber": 1, "teams": [{"id": "T1", "netWorth": 5}]}]}
    assert team_networths(no_clock) == (None, None, {})


def test_first_state_at_or_after_each_mark_wins_with_its_real_clock():
    samples: dict = {}
    for clock, a, b in [(590, 1, 2), (610, 3, 4), (620, 5, 6), (905, 7, 8), (1210, 9, 10), (1500, 11, 12)]:
        update_nw_samples(samples, team_state(clock, a, b))
    assert NW_MARKS == (600, 900, 1200)
    assert _flat(samples) == [("T1", 600, 610, 3), ("T2", 600, 610, 4),
                              ("T1", 900, 905, 7), ("T2", 900, 905, 8),
                              ("T1", 1200, 1210, 9), ("T2", 1200, 1210, 10)]


def test_one_state_can_serve_several_marks_and_exact_mark_counts():
    samples: dict = {}
    update_nw_samples(samples, team_state(1000, 1, 2))  # a gap: serves 600 and 900, 100 s late
    update_nw_samples(samples, team_state(1200, 3, 4))
    assert sorted({(r[1], r[2]) for r in _flat(samples)}) == [(600, 1000), (900, 1000), (1200, 1200)]


def test_state_without_team_networth_does_not_use_up_a_mark():
    samples: dict = {}
    update_nw_samples(samples, team_state(610, None, None))
    assert samples == {}
    update_nw_samples(samples, team_state(640, 7, None))  # only one team has a value
    assert _flat(samples) == [("T1", 600, 640, 7)]


def test_game_ending_early_has_only_the_marks_it_reached():
    samples: dict = {}
    update_nw_samples(samples, team_state(610, 1, 2))
    update_nw_samples(samples, team_state(700, 3, 4))
    assert {r[1] for r in _flat(samples)} == {600}


def test_games_are_sampled_separately():
    samples: dict = {}
    update_nw_samples(samples, team_state(610, 1, 2))
    second = team_state(610, 5, 6, game_seq=2)
    second["games"][0]["id"] = "game-2"
    update_nw_samples(samples, second)
    assert set(samples) == {(GAME, 600), ("game-2", 600)}


def test_parse_feed_returns_team_rows_in_the_cache_columns(tmp_path):
    f = tmp_path / "feed.jsonl.zst"
    write_feed(f)
    team_nw = parse_feed(f, "S1")[4]
    frame = pd.DataFrame(team_nw, columns=TEAM_NW_COLUMNS).sort_values(["mark", "team_id"])
    assert frame["mark"].tolist() == [600, 600, 900, 900, 1200, 1200]
    assert frame["clock_s"].tolist() == [610, 610, 905, 905, 1210, 1210]
    assert frame["net_worth"].tolist() == [6000, 5500, 9000, 10000, 15000, 14000]
    assert set(frame["game_id"]) == {GAME}


def test_team_rows_are_filtered_to_kept_games():
    frame = pd.DataFrame({"game_id": ["keep", "drop"], "team_id": "T1", "clock_s": 905,
                          "net_worth": 1.0, "mark": 900})
    assert keep_games(frame, {"keep"})["game_id"].tolist() == ["keep"]
    empty = pd.DataFrame([], columns=TEAM_NW_COLUMNS)
    assert keep_games(empty, {"keep"}).empty
