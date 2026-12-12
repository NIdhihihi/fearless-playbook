import duckdb
import numpy as np
import pandas as pd

from fearless_playbook.checks import (accuracy_table, by_role, check_role_consistency,
                                      check_role_inference,
                                      check_roles_verified, make_folds, run_validation,
                                      scramble_slots, suggest_thresholds, validate_fold,
                                      champion_slots, flex_champions,
                                      in_slot_share, jungle_shares, off_slot_by_event,
                                      off_slot_distribution, off_slot_per_team,
                                      cause_shares, check_roster_order_causes,
                                      find_name_column, game_teams_per_event, order_status,
                                      ordered_by_event, reference_slots, roster_flags,
                                      select_events, team_event_stability, top_champions_by_slot,
                                      _load_names)


def _roles(verified: dict[str, object]) -> pd.DataFrame:
    """Invented roles frame: 5 rows per game-team, one game-team per key (value True/False/None)."""
    rows = [{"game_id": g, "team_id": "T1", "slot": s, "player_id": f"{g}-{s}", "jungle_verified": v}
            for g, v in verified.items() for s in range(5)]
    roles = pd.DataFrame(rows)
    roles["jungle_verified"] = roles["jungle_verified"].astype("boolean")
    return roles


def test_jungle_shares_counts_game_teams_not_rows():
    roles = _roles({"a": True, "b": True, "c": False, "d": None})
    shares = jungle_shares(roles).set_index("jungle_verified")
    assert shares["game_teams"].to_dict() == {"True": 2, "False": 1, "null": 1}
    assert shares["pct"].to_dict() == {"True": 50.0, "False": 25.0, "null": 25.0}


def test_jungle_shares_empty_frame_has_zero_rows_for_each_label():
    empty = pd.DataFrame({"game_id": [], "team_id": [], "jungle_verified": pd.array([], dtype="boolean")})
    shares = jungle_shares(empty)
    assert shares["game_teams"].tolist() == [0, 0, 0]


def test_top_champions_by_slot_limits_sorts_and_skips_missing():
    roles = pd.DataFrame({
        "slot": [1, 1, 1, 1, 1, 1, 2, 2],
        "champion": ["Vi", "Vi", "Zac", "Zac", "Elise", None, "Azir", "Ahri"]})
    top = top_champions_by_slot(roles, n=2)
    slot_1 = top[top["slot"] == 1]
    assert slot_1["champion"].tolist() == ["Vi", "Zac"]  # tie on 2 picks broken by name; Elise cut
    assert slot_1["picks"].tolist() == [2, 2]
    assert top[top["slot"] == 2]["champion"].tolist() == ["Ahri", "Azir"]  # tie on 1 pick, by name
    assert top.groupby("slot").size().max() <= 2


def test_check_8_prints_a_rebuild_message_without_roles_table(capsys):
    con = duckdb.connect(":memory:")
    check_roles_verified(con)
    assert "rebuild" in capsys.readouterr().out


def test_check_8_prints_shares_and_champions(capsys):
    roles = _roles({"a": True, "b": None})
    roles["champion"] = ["Ornn", "Vi", "Azir", "Ezreal", "Rell"] * 2
    con = duckdb.connect(":memory:")
    con.register("roles_df", roles)
    con.execute("create table roles as select * from roles_df")
    check_roles_verified(con)
    out = capsys.readouterr().out
    assert "game-teams: 2" in out and "10 of 10" in out
    assert "slot 1 (jungle)" in out and "Vi" in out


CLEAN = ["Ornn", "Vi", "Azir", "Ezreal", "Rell"]


def _lineups(lineups: list[list[str]], team_id: str = "T1", prefix: str = "g") -> pd.DataFrame:
    """Invented roles frame: one game-team per lineup, slot = position in the list."""
    rows = [{"game_id": f"{prefix}{i}", "team_id": team_id, "slot": s, "champion": c,
             "player_id": f"{prefix}{i}p{s}"}
            for i, lineup in enumerate(lineups) for s, c in enumerate(lineup)]
    return pd.DataFrame(rows)


def test_champion_slots_clean_roster_has_no_flex_pick():
    roles = _lineups([CLEAN] * 4)
    slots = champion_slots(roles, min_picks=3)
    assert slots.set_index("champion")["modal_slot"].to_dict() == {
        "Ornn": 0, "Vi": 1, "Azir": 2, "Ezreal": 3, "Rell": 4}
    assert (slots["role_share"] == 1.0).all() and (slots["picks"] == 4).all()
    share = in_slot_share(roles, slots)
    assert share == {"picks": 20, "champions": 5, "in_modal_slot": 20, "share": 1.0}
    assert flex_champions(slots).empty


def test_champion_slots_one_flex_pick_and_under_threshold_champion():
    flex = ["Ornn", "Vi", "Zed", "Ezreal", "Rell"]
    swapped = ["Ornn", "Vi", "Azir", "Zed", "Rell"]  # Zed in slot 3, Azir in slot 2
    roles = _lineups([flex] * 4 + [swapped] * 2)
    slots = champion_slots(roles, min_picks=3).set_index("champion")
    assert "Azir" not in slots.index  # 2 picks, under the threshold
    zed = slots.loc["Zed"]
    assert (zed["picks"], zed["modal_slot"]) == (6, 2)
    assert zed["role_share"] == 4 / 6
    assert [int(zed[f"slot_{s}"]) for s in range(5)] == [0, 0, 4, 2, 0]
    share = in_slot_share(roles, slots.reset_index())
    assert share["picks"] == 28 and share["in_modal_slot"] == 26  # Zed's 2 slot-3 picks are off
    assert share["champions"] == 5
    flex_rows = flex_champions(slots.reset_index())
    assert flex_rows["champion"].tolist() == ["Zed"]
    assert flex_rows.loc[0, SLOT_COLS].tolist() == [0, 0, 4, 2, 0]


SLOT_COLS = [f"slot_{s}" for s in range(5)]


def test_champion_slots_tie_goes_to_lowest_slot_and_shows_as_flex():
    roles = _lineups([["Ornn", "Vi", "Azir", "Ezreal", "Rell"]] * 2
                     + [["Rell", "Vi", "Azir", "Ezreal", "Ornn"]] * 2)
    slots = champion_slots(roles, min_picks=4).set_index("champion")
    assert slots.loc["Ornn", "modal_slot"] == 0 and slots.loc["Ornn", "role_share"] == 0.5
    flex = flex_champions(slots.reset_index())
    assert flex["champion"].tolist() == ["Ornn", "Rell"]  # same share and picks, sorted by name


def test_champion_slots_ignores_null_champions_and_empty_frames():
    roles = _lineups([CLEAN] * 3)
    roles.loc[roles["champion"] == "Rell", "champion"] = None
    slots = champion_slots(roles, min_picks=3)
    assert "Rell" not in set(slots["champion"]) and len(slots) == 4
    assert in_slot_share(roles, slots)["picks"] == 12
    empty = champion_slots(pd.DataFrame(columns=["game_id", "slot", "champion"]))
    assert empty.empty and in_slot_share(pd.DataFrame(), empty)["share"] == 0.0
    assert flex_champions(empty).empty


def test_flex_champions_orders_and_limits():
    slots = pd.DataFrame({"champion": ["B", "A", "C", "D"], "picks": [30, 30, 50, 40],
                          "role_share": [0.7, 0.7, 0.5, 0.8], **{c: 0 for c in SLOT_COLS}})
    out = flex_champions(slots, n=3)
    assert out["champion"].tolist() == ["C", "A", "B"]  # D at exactly 0.8 is not flex


def _off_slot(roles: pd.DataFrame, min_picks: int = 3) -> pd.DataFrame:
    return off_slot_per_team(roles, champion_slots(roles, min_picks)).set_index("game_id")


def test_off_slot_clean_roster_has_no_off_slot_players():
    teams = _off_slot(_lineups([CLEAN] * 4))
    assert teams["off_slot"].tolist() == [0, 0, 0, 0]
    assert teams["full_coverage"].all()


def test_off_slot_one_flex_pick_gives_one_and_untracked_champion_breaks_coverage():
    flex = ["Ornn", "Vi", "Zed", "Ezreal", "Rell"]
    swapped = ["Ornn", "Vi", "Azir", "Zed", "Rell"]  # Azir has 2 picks: not judged
    teams = _off_slot(_lineups([flex] * 4 + [swapped] * 2))
    assert teams["off_slot"].tolist() == [0, 0, 0, 0, 1, 1]  # only Zed is off its slot
    assert teams["full_coverage"].tolist() == [True] * 4 + [False] * 2


def test_off_slot_two_swapped_slots_give_two_and_land_in_the_2_bucket():
    swapped = ["Azir", "Vi", "Ornn", "Ezreal", "Rell"]  # slots 0 and 2 swapped
    roles = _lineups([CLEAN] * 6 + [swapped])
    teams = off_slot_per_team(roles, champion_slots(roles, min_picks=3))
    assert teams.set_index("game_id")["off_slot"].to_dict()["g6"] == 2
    dist = off_slot_distribution(teams).set_index("off_slot")
    assert dist["game_teams"].to_dict() == {"0": 6, "1": 0, "2": 1, "3+": 0}
    events = pd.DataFrame({"game_id": [f"g{i}" for i in range(7)], "event": "Open"})
    by_event = off_slot_by_event(teams, events)
    assert by_event.loc[0, "game_teams"] == 7 and by_event.loc[0, "share_2plus"] == 14.3
    assert bool(by_event.loc[0, "low_n"])


def test_off_slot_ignores_null_champions_and_empty_roles():
    roles = _lineups([CLEAN] * 3)
    roles.loc[roles["champion"] == "Rell", "champion"] = None
    teams = _off_slot(roles)
    assert teams["off_slot"].tolist() == [0, 0, 0] and not teams["full_coverage"].any()
    assert off_slot_per_team(pd.DataFrame(), champion_slots(pd.DataFrame())).empty


def test_off_slot_distribution_has_four_buckets_and_adds_to_100():
    dist = off_slot_distribution(pd.DataFrame({"off_slot": [0, 0, 1, 2, 5]}))
    assert dist["off_slot"].tolist() == ["0", "1", "2", "3+"]
    assert dist["game_teams"].tolist() == [2, 1, 1, 1]
    assert dist["pct"].sum() == 100.0
    empty = off_slot_distribution(pd.DataFrame({"off_slot": pd.Series([], dtype=int)}))
    assert empty["game_teams"].tolist() == [0, 0, 0, 0] and empty["pct"].sum() == 0


def test_off_slot_by_event_sorts_descending_flags_low_n_and_names_unknown():
    ids = [f"a{i}" for i in range(10)] + ["b0", "b1", "z0"]
    teams = pd.DataFrame({"game_id": ids, "team_id": "T1",
                          "off_slot": [2] * 5 + [0] * 5 + [3, 3, 0]})
    events = pd.DataFrame({"game_id": ids[:12], "event": ["A"] * 10 + ["B"] * 2})
    out = off_slot_by_event(teams, events)
    assert out["event"].tolist() == ["B", "A", "unknown"]
    assert out["share_2plus"].tolist() == [100.0, 50.0, 0.0]
    assert out["game_teams"].tolist() == [2, 10, 1]
    assert out["low_n"].tolist() == [True, False, True]
    assert off_slot_by_event(teams.iloc[0:0], events).empty


def _db(**tables: pd.DataFrame) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    for name, df in tables.items():
        con.register(f"{name}_df", df)
        con.execute(f"create table {name} as select * from {name}_df")
    return con


def _events_data(parts: dict[str, list[list[str]]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Invented roles and game-to-event frames: one list of lineups per event name."""
    roles, events = [], []
    for name, lineups in parts.items():
        roles.append(_lineups(lineups, prefix=f"{name}-"))
        events.append(pd.DataFrame({"game_id": [f"{name}-{i}" for i in range(len(lineups))],
                                    "event": name}))
    return pd.concat(roles, ignore_index=True), pd.concat(events, ignore_index=True)


def test_reference_slots_only_the_ordered_event_is_a_reference_event():
    scrambled = ["Azir", "Vi", "Ornn", "Ezreal", "Rell"]  # slots 0 and 2 swapped
    roles, game_events = _events_data({"A": [CLEAN] * 6, "B": [scrambled] * 3})
    events0, events1, slots = reference_slots(roles, game_events, min_picks0=3, min_picks=3)
    assert events0 == ["A"] and events1 == ["A"]
    assert slots.set_index("champion")["modal_slot"].to_dict() == {
        "Ornn": 0, "Vi": 1, "Azir": 2, "Ezreal": 3, "Rell": 4}
    assert (slots["picks"] == 6).all()  # only rows of event A, not B's 3 extra picks


def test_reference_slots_second_round_can_drop_an_event():
    a1 = ["Q1", "Vi", "Q2", "Ezreal", "Rell"]
    a2 = CLEAN
    d1 = ["Q2", "Vi", "Q1", "Ezreal", "Rell"]  # Q1 and Q2 swapped relative to A
    roles, game_events = _events_data({"A": [a1] * 4 + [a2] * 4, "D": [d1] * 2})
    # Q1 and Q2 have 6 picks: not judged at 8 picks (round 0), judged at 4 picks (rounds 1, 2)
    events0, events1, slots = reference_slots(roles, game_events, min_picks0=8, min_picks=4)
    assert events0 == ["A", "D"] and events1 == ["A"]
    assert slots.set_index("champion").loc["Q1", ["picks", "modal_slot"]].tolist() == [4, 0]


def test_reference_slots_nothing_qualifies_and_unknown_is_never_a_reference_event():
    scrambled = ["Azir", "Vi", "Ornn", "Ezreal", "Rell"]
    roles, game_events = _events_data({"A": [CLEAN] + [scrambled] * 3})
    assert reference_slots(roles, game_events, min_picks0=2, min_picks=2)[:2] == ([], [])
    assert reference_slots(roles, game_events, min_picks0=2, min_picks=2)[2].empty
    clean_roles, _ = _events_data({"A": [CLEAN] * 4})
    no_events = pd.DataFrame({"game_id": pd.Series([], dtype=str), "event": pd.Series([], dtype=str)})
    unknown = reference_slots(clean_roles, no_events, min_picks0=2, min_picks=2)
    assert unknown[0] == [] and unknown[1] == [] and unknown[2].empty


def test_reference_slots_and_select_events_handle_empty_roles():
    empty = pd.DataFrame(columns=["game_id", "team_id", "slot", "champion"])
    game_events = pd.DataFrame(columns=["game_id", "event"])
    events0, events1, slots = reference_slots(empty, game_events)
    assert events0 == [] and events1 == [] and slots.empty
    assert select_events(empty, champion_slots(empty), game_events) == []


def _status(lineups: list[list[object]]) -> pd.DataFrame:
    """order_status of invented lineups judged against CLEAN as the reference slots."""
    ref = champion_slots(_lineups([CLEAN] * 3), min_picks=3)
    return order_status(_lineups(lineups), ref)


def test_order_status_boundaries():
    one_off = ["Ornn", "Vi", "Azir", "Rell", "Ezreal"]  # Ezreal and Rell swapped: 2 off
    flex = ["Ornn", "Vi", "Zed", "Ezreal", "Rell"]  # Zed has no reference slot
    one_player_off = ["Ornn", "Vi", "Azir", "Ezreal", "Ornn"]  # Ornn in slot 4: 1 off
    three_ref = ["Zed", "Zed", "Azir", "Ezreal", "Rell"]  # 3 reference players
    missing = ["Ornn", "Vi", None, "Ezreal", "Rell"]  # 4 reference players, one champion missing
    status = _status([CLEAN, one_player_off, one_off, three_ref, flex, missing]).set_index("game_id")
    assert status["off_slot"].tolist() == [0, 1, 2, 0, 0, 0]
    assert status["ref_players"].tolist() == [5, 5, 5, 3, 4, 4]
    assert status["ordered"].tolist() == [True, True, False, False, True, True]
    assert status["too_few"].tolist() == [False, False, False, True, False, False]
    assert status["unordered"].tolist() == [False, False, True, False, False, False]


def test_order_status_two_off_with_four_reference_players_is_unordered():
    four_ref = ["Azir", "Vi", "Ornn", "Zed", "Rell"]  # slots 0 and 2 swapped, Zed not reference
    status = _status([four_ref])
    assert status.loc[0, "ref_players"] == 4 and status.loc[0, "unordered"]
    assert not status.loc[0, "ordered"] and not status.loc[0, "too_few"]


def test_order_status_without_reference_champions_is_all_too_few():
    empty_ref = champion_slots(pd.DataFrame())
    status = order_status(_lineups([CLEAN] * 2), empty_ref)
    assert status["too_few"].all() and not status["ordered"].any() and not status["unordered"].any()
    assert order_status(pd.DataFrame(), empty_ref).empty


def test_ordered_by_event_percentages_flags_and_sorting():
    scrambled = ["Azir", "Vi", "Ornn", "Ezreal", "Rell"]
    few = ["Zed", "Zed", "Azir", "Ezreal", "Rell"]
    roles, game_events = _events_data({"A": [CLEAN] * 8, "B": [CLEAN] * 2 + [scrambled] * 2 + [few]})
    ref = champion_slots(_lineups([CLEAN] * 3), min_picks=3)
    out = ordered_by_event(order_status(roles, ref), game_events, ["A"]).set_index("event")
    assert out.index.tolist() == ["B", "A"]  # lowest pct_ordered first
    assert out.loc["B", "game_teams"] == 5 and out.loc["B", "pct_ordered"] == 40.0
    assert out.loc["B", "pct_too_few"] == 20.0
    assert out["is_reference"].to_dict() == {"B": False, "A": True}
    assert out["low_n"].to_dict() == {"B": True, "A": False}
    assert out.loc["A", "pct_ordered"] == 100.0
    assert ordered_by_event(order_status(pd.DataFrame(), ref), game_events, []).empty


def test_game_teams_per_event_counts_teams_not_rows():
    roles, game_events = _events_data({"A": [CLEAN] * 3, "B": [CLEAN]})
    assert game_teams_per_event(roles, game_events) == {"A": 3, "B": 1}
    assert game_teams_per_event(pd.DataFrame(), game_events) == {}


def _players(rosters: dict[str, list[str]], team_id: str = "T1") -> pd.DataFrame:
    """Invented roles rows with player ids in slot order (one list per game)."""
    return pd.DataFrame([{"game_id": g, "team_id": team_id, "slot": s, "player_id": p}
                         for g, ids in rosters.items() for s, p in enumerate(ids)])


def _games(rows: list[tuple]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["game_id", "series_id", "game_number"])


def _flags(rosters: dict[str, list[str]], names=None, games=None) -> pd.DataFrame:
    games = games if games is not None else _games([(g, "s", 1) for g in rosters])
    return roster_flags(_players(rosters), games, names).set_index("game_id")


def test_roster_flags_sorted_by_id_is_numeric_and_needs_five_players():
    flags = _flags({"numeric": ["9", "10", "11", "12", "13"],  # as strings "9" would come last
                    "shuffled": ["3", "1", "2", "5", "4"],
                    "mixed": ["10", "9", "x1", "x2", "x3"],  # not all numeric: string order
                    "four": ["1", "2", "3", "4"]})
    assert flags.loc["numeric", "sorted_by_id"] and not flags.loc["shuffled", "sorted_by_id"]
    assert flags.loc["mixed", "sorted_by_id"]  # "10" < "9" < "x1" as strings
    assert pd.isna(flags.loc["four", "sorted_by_id"])


def test_roster_flags_sorted_by_name_is_case_insensitive_and_na_without_names():
    ids = {"g1": ["p0", "p1", "p2", "p3", "p4"], "g2": ["p0", "p1", "p2", "p3", "p4"]}
    names = pd.DataFrame([{"game_id": g, "team_id": "T1", "player_id": f"p{i}", "name": n}
                          for g, ns in {"g1": ["bob", "Carl", "dave", "Eve", "frank"],
                                        "g2": ["Eve", "Carl", "bob", "dave", "frank"]}.items()
                          for i, n in enumerate(ns)])
    flags = _flags(ids, names)
    assert flags.loc["g1", "sorted_by_name"] and not flags.loc["g2", "sorted_by_name"]
    missing = names.assign(name=lambda d: d["name"].where(d["player_id"] != "p2"))
    assert _flags(ids, missing)["sorted_by_name"].isna().all()
    assert _flags(ids)["sorted_by_name"].isna().all()


def test_roster_flags_same_as_previous_true_false_and_na():
    a, b = ["p0", "p1", "p2", "p3", "p4"], ["p1", "p0", "p2", "p3", "p4"]
    rosters = {"g2": a, "g1": a, "g3": b, "g5": b, "other": b, "nonum": a}
    games = _games([("g2", "s", 2), ("g1", "s", 1), ("g3", "s", 3),
                    ("g5", "s", 5),  # game 4 not kept: compared with game 3
                    ("other", "s2", 1), ("nonum", "s", None)])
    flags = _flags(rosters, games=games)["same_as_previous"]
    assert pd.isna(flags["g1"]) and flags["g2"] and not flags["g3"] and flags["g5"]
    assert pd.isna(flags["other"]) and pd.isna(flags["nonum"])  # first game, unknown number


def test_roster_flags_previous_game_is_per_team_and_empty_roles_do_not_crash():
    roles = pd.concat([_players({"g1": list("abcde"), "g2": list("abcde")}, "T1"),
                       _players({"g1": list("vwxyz"), "g2": list("zyxwv")}, "T2")])
    flags = roster_flags(roles, _games([("g1", "s", 1), ("g2", "s", 2)]))
    same = flags.set_index(["game_id", "team_id"])["same_as_previous"]
    assert bool(same[("g2", "T1")]) and not same[("g2", "T2")]
    assert roster_flags(pd.DataFrame(), _games([])).empty


def test_cause_shares_use_unordered_game_teams_only_and_add_a_baseline():
    status = pd.DataFrame({"game_id": ["u1", "u2", "o1", "f1"], "team_id": "T1",
                           "unordered": [True, True, False, False],
                           "ordered": [False, False, True, False]})
    events = pd.DataFrame({"game_id": ["u1", "u2", "o1", "f1"], "event": "A"})
    flags = pd.DataFrame({"game_id": ["u1", "u2", "o1", "f1"], "team_id": "T1",
                          "sorted_by_id": pd.array([True, False, True, True], dtype="boolean"),
                          "sorted_by_name": pd.array([None] * 4, dtype="boolean"),
                          "same_as_previous": pd.array([True, None, False, True], dtype="boolean")})
    out = cause_shares(status, flags, events)
    assert out["group"].tolist() == ["unordered"] * 2 + ["baseline (ordered)"] * 2
    assert out["event"].tolist() == ["all events", "A"] * 2
    row = out.iloc[1]
    assert (row["n"], row["pct_sorted_id"], row["pct_same_as_previous"]) == (2, 50.0, 100.0)
    assert row["n_with_previous"] == 1 and pd.isna(row["pct_sorted_name"])
    base = out.iloc[3]
    assert (base["n"], base["pct_sorted_id"], base["pct_same_as_previous"]) == (1, 100.0, 0.0)
    assert cause_shares(status.iloc[0:0], flags, events).empty


def _stability(teams: dict[str, list[list[str]]], no_event: tuple[str, ...] = (), unordered=True):
    """team_event_stability on invented unordered game-teams (reference slots from CLEAN)."""
    roles = pd.concat([_lineups(lineups, team, prefix=f"{team}-")
                       for team, lineups in teams.items()], ignore_index=True)
    status = roles.drop_duplicates(["game_id", "team_id"])[["game_id", "team_id"]].assign(
        unordered=unordered)
    game_events = status[~status["team_id"].isin(no_event)][["game_id"]].assign(event="E")
    ref = champion_slots(_lineups([CLEAN] * 3), min_picks=3)
    return team_event_stability(roles, ref, status, game_events)


PERMUTED = ["Vi", "Ornn", "Azir", "Ezreal", "Rell"]  # slots 0 and 1 swapped, same every game
SHARED = ["Vi", "Vi", "Azir", "Ezreal", "Rell"]  # slots 0 and 1 both play the jungle role


def test_team_event_stability_consistent_split_shared_and_too_few():
    out = _stability({"T1": [PERMUTED] * 5,                  # stable
                      "T2": [PERMUTED] * 3 + [CLEAN] * 2,    # slot 0 is 60% one role: not stable
                      "T3": [SHARED] * 5,                    # two slots share a role: not stable
                      "T4": [PERMUTED] * 4,                  # 4 games: not judged
                      "T5": [PERMUTED] * 4 + [CLEAN],        # exactly 80% per slot: stable
                      "T6": [PERMUTED] * 5},                 # no event: not judged
                     no_event=("T6",))
    assert out == {"team_events": 4, "stable": 2, "share": 0.5}


def test_team_event_stability_ignores_ordered_and_empty_input():
    assert _stability({"T1": [PERMUTED] * 5}, unordered=False) == {
        "team_events": 0, "stable": 0, "share": 0.0}
    empty = pd.DataFrame(columns=["game_id", "team_id", "unordered"])
    none = team_event_stability(pd.DataFrame(), champion_slots(pd.DataFrame()), empty,
                                pd.DataFrame(columns=["game_id", "event"]))
    assert none == {"team_events": 0, "stable": 0, "share": 0.0}


def test_find_name_column_uses_requested_or_first_known_and_rejects_the_rest():
    columns = ["game_id", "Name", "nickname", "handle"]
    assert find_name_column(columns) == "Name"
    assert find_name_column(columns, "handle") == "handle"
    assert find_name_column(columns, "missing") is None
    assert find_name_column(["game_id", "slot"]) is None


def test_load_names_never_sends_a_bad_column_to_sql():
    con = _check_10_db({"Open": [CLEAN]})
    names, note = _load_names(con, None)
    assert names is not None and "player_name" in note and len(names) == 5
    bad, note = _load_names(con, 'x"; drop table rosters; --')
    assert bad is None and "not available" in note
    assert con.execute("select count(*) from rosters").fetchone()[0] == 5
    bare = _check_10_db({"Open": [CLEAN]}, with_names=False)
    assert _load_names(bare, None)[0] is None


def test_check_10_prints_a_rebuild_message_without_roles_table(capsys):
    check_roster_order_causes(duckdb.connect(":memory:"))
    assert "rebuild" in capsys.readouterr().out


def _check_10_db(parts: dict[str, list[list[str]]], with_names: bool = True):
    """In-memory cache with roles, games, series and rosters for invented events."""
    roles, game_events = _events_data(parts)
    games = game_events.assign(series_id=game_events["event"])[["game_id", "series_id"]]
    games["game_number"] = games.groupby("series_id").cumcount() + 1
    series = pd.DataFrame({"series_id": list(parts), "event": list(parts)})
    rosters = roles[["game_id", "team_id", "player_id", "slot"]].assign(
        player_name=lambda d: d["player_id"].str.upper())
    if not with_names:
        rosters = rosters.drop(columns="player_name")
    return _db(roles=roles, games=games, series=series, rosters=rosters)


def test_check_10_prints_10a_to_10c(capsys):
    scrambled = ["Azir", "Vi", "Ornn", "Ezreal", "Rell"]
    check_roster_order_causes(_check_10_db({"Open": [CLEAN] * 20, "Cup": [scrambled] * 6}))
    out = capsys.readouterr().out
    assert "10a." in out and "10b." in out and "10c." in out and "10d." in out
    assert "1 of 1 (100.0%)" in out  # T1 in Cup: six unordered games, one fixed slot-to-role map
    assert "Open (20 game-teams)" in out and "reference champions" in out
    assert "name column: player_name" in out
    assert "unordered" in out and "baseline (ordered)" in out and "Cup" in out


def test_check_10_without_a_name_column_still_prints_the_rest(capsys):
    scrambled = ["Azir", "Vi", "Ornn", "Ezreal", "Rell"]
    check_roster_order_causes(_check_10_db({"Open": [CLEAN] * 20, "Cup": [scrambled] * 4},
                                           with_names=False))
    out = capsys.readouterr().out
    assert "name hypothesis not available" in out and "10c." in out and "unordered" in out


def test_check_10_handles_no_reference_champions(capsys):
    roles = pd.DataFrame({"game_id": pd.Series([], dtype=str), "team_id": pd.Series([], dtype=str),
                          "slot": pd.Series([], dtype=int), "champion": pd.Series([], dtype=str),
                          "player_id": pd.Series([], dtype=str)})
    games = pd.DataFrame({"game_id": ["g"], "series_id": ["s"], "game_number": [1]})
    series = pd.DataFrame({"series_id": ["s"], "event": ["Open"]})
    check_roster_order_causes(_db(roles=roles, games=games, series=series))
    out = capsys.readouterr().out
    assert "no reference champions" in out and "10c." in out and "10d." in out


def test_check_9_prints_a_rebuild_message_without_roles_table(capsys):
    check_role_consistency(duckdb.connect(":memory:"))
    assert "rebuild" in capsys.readouterr().out


ROLE_NAMES = ["top", "jungle", "mid", "bot", "support"]


def _with_role(roles: pd.DataFrame) -> pd.DataFrame:
    """The invented roles frame with role = the slot's role name (an ordered roster)."""
    return roles.assign(role=roles["slot"].map(dict(enumerate(ROLE_NAMES))))


def test_check_9_prints_all_four_parts(capsys):
    flex = ["Ornn", "Vi", "Zed", "Ezreal", "Rell"]
    other = ["Ornn", "Vi", "Azir", "Zed", "Rell"]
    roles = _with_role(_lineups([flex] * 10 + [other] * 10))  # Zed: 10 picks in role 2, 10 in role 3
    games = pd.DataFrame({"game_id": [f"g{i}" for i in range(20)],
                          "series_id": ["s1"] * 10 + ["s2"] * 10})
    series = pd.DataFrame({"series_id": ["s1", "s2"], "event": ["Open", "Cup"]})
    check_role_consistency(_db(roles=roles, games=games, series=series))
    out = capsys.readouterr().out
    assert "9a." in out and "9b." in out and "9c." in out and "9d." in out
    assert "4 champions" in out  # Ornn, Vi, Rell, Zed reach 20 picks
    assert "Open" in out and "Cup" in out and "Zed" in out


def test_check_9_handles_an_empty_roles_table(capsys):
    roles = pd.DataFrame({"game_id": pd.Series([], dtype=str), "team_id": pd.Series([], dtype=str),
                          "slot": pd.Series([], dtype=int), "champion": pd.Series([], dtype=str),
                          "role": pd.Series([], dtype=str)})
    games = pd.DataFrame({"game_id": ["g"], "series_id": ["s"]})
    series = pd.DataFrame({"series_id": ["s"], "event": ["Open"]})
    check_role_consistency(_db(roles=roles, games=games, series=series))
    assert "9d." in capsys.readouterr().out


def test_check_9_asks_for_a_rebuild_when_the_roles_table_has_no_role_column(capsys):
    old = _lineups([CLEAN] * 3)  # an old cache: roles without the role column
    games = pd.DataFrame({"game_id": ["g0"], "series_id": ["s"]})
    check_role_consistency(_db(roles=old, games=games, series=pd.DataFrame(
        {"series_id": ["s"], "event": ["Open"]})))
    assert "rebuild" in capsys.readouterr().out


def _usable_world() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Invented roles with method, confidence and usable per game-team: g0 slot_order, g1 high,
    g2 medium (not usable), g3 without a role (not usable)."""
    roles = _with_role(_lineups([CLEAN] * 4))
    per_team = {"g0": ("slot_order", None, True), "g1": ("inferred_series", "high", True),
                "g2": ("inferred_game", "medium", False), "g3": (None, None, False)}
    for column, i in (("role_method", 0), ("role_confidence", 1), ("role_usable", 2)):
        roles[column] = roles["game_id"].map({g: v[i] for g, v in per_team.items()})
    roles.loc[roles["game_id"] == "g3", "role"] = None
    games = pd.DataFrame({"game_id": list(per_team), "series_id": ["s"] * 4})
    return roles, games, pd.DataFrame({"series_id": ["s"], "event": ["Open"]})


def test_check_9_prints_the_usable_share_with_the_split_by_method_and_confidence(capsys):
    roles, games, series = _usable_world()
    check_role_consistency(_db(roles=roles, games=games, series=series))
    out = capsys.readouterr().out
    assert "usable role rows: 10 of 20 (50.0%)" in out
    assert "inferred_game" in out and "medium" in out and "none" in out
    assert out.index("usable role rows") < out.index("9a.")
    assert "9d." in out and "rebuild" not in out


def test_check_9_asks_for_a_rebuild_without_role_usable_but_still_runs(capsys):
    roles, games, series = _usable_world()
    check_role_consistency(_db(roles=roles.drop(columns="role_usable"), games=games, series=series))
    out = capsys.readouterr().out
    assert "no role_usable column" in out and "rebuild" in out and "9d." in out


def test_by_role_uses_the_role_not_the_slot_and_skips_game_teams_with_a_null_role():
    roles = _with_role(_lineups([CLEAN] * 3))
    roles.loc[roles["game_id"] == "g0", "role"] = None  # unassigned game-team
    roles.loc[(roles["game_id"] == "g1") & (roles["slot"] == 0), "role"] = "support"  # inferred swap
    roles.loc[(roles["game_id"] == "g1") & (roles["slot"] == 4), "role"] = "top"
    used, skipped = by_role(roles)
    assert skipped == 1 and set(used["game_id"]) == {"g1", "g2"}
    g1 = used[used["game_id"] == "g1"].set_index("champion")["slot"]
    assert (g1["Ornn"], g1["Rell"]) == (4, 0)  # the role index, not the roster slot
    assert by_role(roles.iloc[0:0])[1] == 0


def test_check_9_off_role_share_changes_when_an_inferred_role_is_swapped():
    games = pd.DataFrame({"game_id": [f"g{i}" for i in range(40)],
                          "series_id": ["s1"] * 20 + ["s2"] * 20})
    series = pd.DataFrame({"series_id": ["s1", "s2"], "event": ["Open", "Cup"]})
    roles = _with_role(_lineups([CLEAN] * 40))
    swap = roles["game_id"].isin([f"g{i}" for i in range(20, 30)])  # 10 of the 20 Cup games
    top, support = swap & (roles["slot"] == 0), swap & (roles["slot"] == 4)
    roles.loc[top, "role"], roles.loc[support, "role"] = "support", "top"
    used, _ = by_role(roles)
    teams = off_slot_per_team(used, champion_slots(used))
    by_event = off_slot_by_event(teams, games.merge(series, on="series_id")[["game_id", "event"]])
    shares = by_event.set_index("event")["share_2plus"].to_dict()
    assert shares == {"Open": 0.0, "Cup": 50.0}  # a swap is two off-role players: counts as 2+


def _ordered_team(lineup, players, game_id, team_id, series_id) -> pd.DataFrame:
    """Invented ordered game-team rows with a series_id: slot = position in the list."""
    return pd.DataFrame([{"game_id": game_id, "team_id": team_id, "player_id": p, "slot": s,
                          "champion": c, "series_id": series_id}
                         for s, (p, c) in enumerate(zip(players, lineup))])


def _training() -> pd.DataFrame:
    """Six ordered games of the same five players r0..r4, one champion per role."""
    return pd.concat([_ordered_team(CLEAN, [f"r{s}" for s in range(5)], f"t{i}", "TR", f"TS{i}")
                      for i in range(6)], ignore_index=True)


def _held_out() -> pd.DataFrame:
    """Team A: 3 games, known champions, players with a prior. Team B: 1 game, no champions, and
    players named so that the tie-break (sorted player_id = role 0..4) is right for the middle
    slot only (slot s holds b<4-s>)."""
    team_a = [_ordered_team(CLEAN, [f"r{s}" for s in range(5)], f"a{i}", "TA", "H1") for i in range(3)]
    team_b = _ordered_team([None] * 5, [f"b{4 - s}" for s in range(5)], "b0", "TB", "H2")
    return pd.concat(team_a + [team_b], ignore_index=True)


def test_make_folds_assigns_every_series_to_one_fold_reproducibly():
    ids = [f"S{i}" for i in range(12)] * 2  # repeated ids count once
    folds = make_folds(ids)
    assert set(folds) == {f"S{i}" for i in range(12)} and set(folds.values()) == set(range(5))
    sizes = pd.Series(folds).value_counts()
    assert sizes.max() - sizes.min() <= 1  # position modulo 5 keeps the folds balanced
    assert make_folds(ids) == folds and make_folds(reversed(ids)) == folds  # seed fixed, order free
    assert make_folds(ids, seed=1) != folds


def test_scramble_slots_uses_one_permutation_per_series_team_and_keeps_the_truth():
    held = _held_out()
    scrambled, truth = scramble_slots(held)
    assert scrambled["slot"].index.equals(held.index)
    pairs = pd.DataFrame({"team": held["team_id"], "old": held["slot"], "new": scrambled["slot"]})
    for _, team in pairs.groupby("team"):
        assert len(team.drop_duplicates()) == 5  # the same old-to-new map in every game
        assert sorted(team["new"].unique()) == [0, 1, 2, 3, 4]
    assert (pairs["old"] != pairs["new"]).any()
    assert truth["true_role"].tolist() == held["slot"].tolist()  # mapped back through the permutation
    again, _ = scramble_slots(held)
    assert again["slot"].tolist() == scrambled["slot"].tolist()  # fixed seed


def test_validate_fold_known_accuracies_by_games_confidence_prior_and_jungle():
    results = validate_fold(_training(), _held_out(), rounds=2)
    assert len(results) == 20 and results["correct"].sum() == 16
    overall = accuracy_table(results).iloc[0]
    assert (overall["player_acc"], overall["n_players"]) == (80.0, 20)
    assert (overall["team_acc"], overall["n_teams"]) == (75.0, 4)  # 3 of 4 game-teams all correct
    by_games = accuracy_table(results, "games").set_index("group")
    assert by_games.index.tolist() == ["1", "3+"]  # no team with exactly 2 games
    assert by_games.loc["1", ["player_acc", "n_players", "team_acc", "n_teams"]].tolist() == [
        20.0, 5, 0.0, 1]  # only the middle player is right when the champions say nothing
    assert by_games.loc["3+", ["player_acc", "n_players", "team_acc", "n_teams"]].tolist() == [
        100.0, 15, 100.0, 3]
    assert by_games["low_n"].tolist() == [True, True]  # fewer than 8 game-teams
    by_confidence = accuracy_table(results, "role_confidence").set_index("group")
    assert by_confidence.index.tolist() == ["high", "low"]
    assert by_confidence.loc["high", "n_players"] == 15 and by_confidence.loc["low", "n_players"] == 5
    by_prior = accuracy_table(results, "has_prior").set_index("group")
    assert by_prior.loc[True, ["player_acc", "n_players"]].tolist() == [100.0, 15]
    assert by_prior.loc[False, ["player_acc", "n_players"]].tolist() == [20.0, 5]
    assert by_prior["team_acc"].isna().all()  # a prior belongs to a player, not to a team
    jungle = accuracy_table(results[results["true_role"] == 1]).iloc[0]
    assert (jungle["player_acc"], jungle["n_players"]) == (75.0, 4)


def test_slot_permutation_does_not_change_the_inference():
    train, held = _training(), _held_out()
    keys = ["game_id", "player_id"]
    a = validate_fold(train, held, 2, seed=0).sort_values(keys).reset_index(drop=True)
    b = validate_fold(train, held, 2, seed=7).sort_values(keys).reset_index(drop=True)
    assert a["role_idx"].tolist() == b["role_idx"].tolist()
    assert np.allclose(a["margin"], b["margin"])
    assert a["correct"].tolist() == b["correct"].tolist()  # truth is mapped back, so scores agree


def test_accuracy_table_empty_results():
    assert accuracy_table(pd.DataFrame()).empty


def _threshold_results(margins_correct) -> pd.DataFrame:
    """Five player rows per game-team; margin and team-level correctness from the pairs."""
    rows = [{"game_id": f"g{i}", "team_id": "T", "player_id": f"p{i}{s}", "margin": m,
             "correct": ok} for i, (m, ok) in enumerate(margins_correct) for s in range(5)]
    return pd.DataFrame(rows)


def test_suggest_thresholds_picks_the_smallest_margin_that_reaches_each_target():
    results = _threshold_results([(i, i >= 10) for i in range(30)])
    # margin >= 9: 21 teams, 20 right (95.2%); margin >= 5: 25 teams, 20 right (80%)
    assert suggest_thresholds(results) == {"high": 9.0, "medium": 5.0}


def test_suggest_thresholds_returns_none_when_unreachable_or_too_few_teams():
    wrong = _threshold_results([(i, False) for i in range(30)])
    assert suggest_thresholds(wrong) == {"high": None, "medium": None}
    few = _threshold_results([(i, True) for i in range(10)])
    assert suggest_thresholds(few) == {"high": None, "medium": None}  # under 20 game-teams


def _check_11_roles(n_series: int = 10) -> pd.DataFrame:
    teams = [_ordered_team(CLEAN, [f"r{s}" for s in range(5)], f"g{i}", "T1", f"S{i}")
             for i in range(n_series)]
    return pd.concat(teams, ignore_index=True).assign(role_method="slot_order")


def test_check_11_prints_every_part(capsys):
    roles = _check_11_roles()
    games = roles.drop_duplicates("game_id")[["game_id", "series_id"]]
    check_role_inference(_db(roles=roles.drop(columns="series_id"), games=games))
    out = capsys.readouterr().out
    for part in ("11a.", "11a'.", "11b.", "11c.", "11d.", "11e.", "11f."):
        assert part in out
    assert "10 series, 10 ordered game-teams, 5 folds" in out
    assert "Suggested" in out and "optimistic" in out and "not changed until you confirm" in out


def test_run_validation_covers_every_series_once_and_trains_without_the_held_out_fold():
    ordered = _check_11_roles()
    results = run_validation(ordered, rounds=2)
    assert sorted(results["series_id"].unique()) == sorted(ordered["series_id"].unique())
    assert results.groupby("series_id")["game_id"].nunique().eq(1).all()  # one fold per series
    assert results["correct"].all()  # one champion per role: recovered from the other folds


def test_check_11_prints_a_rebuild_message_without_the_new_roles_columns(capsys):
    check_role_inference(duckdb.connect(":memory:"))
    assert "rebuild" in capsys.readouterr().out
    old = _lineups([CLEAN] * 3)  # a roles table without role_method (an old cache)
    check_role_inference(_db(roles=old, games=pd.DataFrame({"game_id": ["g0"], "series_id": ["s"]})))
    assert "rebuild" in capsys.readouterr().out


def test_check_11_without_ordered_game_teams_says_so(capsys):
    roles = _check_11_roles(3).assign(role_method="inferred_series").drop(columns="series_id")
    games = pd.DataFrame({"game_id": ["g0", "g1", "g2"], "series_id": ["S0", "S1", "S2"]})
    check_role_inference(_db(roles=roles, games=games))
    assert "nothing to validate" in capsys.readouterr().out
