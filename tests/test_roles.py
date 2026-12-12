"""Role inference on invented data (small champion pools, so numbers can be checked by hand)."""
import math

import numpy as np
import pandas as pd

from fearless_playbook.roles import (HIGH_MARGIN, MEDIUM_MARGIN, ROLES, assign_roles,
                                     best_assignment, confidence_level, infer_pass, infer_roles,
                                     log_probs, player_priors, reference_counts, role_report,
                                     role_usable, score_matrix)

CLEAN = ["Ornn", "Vi", "Azir", "Ezreal", "Rell"]  # one champion per role, in slot order


def _team(lineup, players, game_id, team_id="T", series_id="S"):
    """Invented roles rows of one game-team: slot = position in the list."""
    return [{"game_id": game_id, "team_id": team_id, "player_id": p, "slot": s, "champion": c,
             "series_id": series_id} for s, (p, c) in enumerate(zip(players, lineup))]


def _frame(*teams) -> pd.DataFrame:
    return pd.DataFrame([row for team in teams for row in team])


def _reference(n_games: int = 6) -> pd.DataFrame:
    """Ordered game-teams of other players: every role always has its own champion."""
    return _frame(*[_team(CLEAN, [f"r{i}p{s}" for s in range(5)], f"o{i}", series_id=f"O{i}")
                    for i in range(n_games)])


def _no_priors() -> pd.DataFrame:
    return player_priors(pd.DataFrame(columns=["player_id", "slot"]))


def test_reference_counts_use_slot_as_role_and_skip_missing_champions():
    ordered = _frame(_team(["A", "B", None, "A", "B"], list("abcde"), "g1"),
                     _team(["A", "B", "C", "A", "B"], list("abcde"), "g2"))
    counts = reference_counts(ordered)
    assert counts.loc["A"].tolist() == [2, 0, 0, 2, 0]
    assert counts.loc["B"].tolist() == [0, 2, 0, 0, 2]
    assert counts.loc["C"].tolist() == [0, 0, 1, 0, 0]
    assert reference_counts(ordered.iloc[0:0]).empty


def test_log_probs_matches_hand_calculation_and_unseen_pair_is_finite():
    counts = pd.DataFrame({0: [3, 0], 1: [1, 0], 2: [0, 2], 3: [0, 0], 4: [0, 0]}, index=["A", "B"])
    logp = log_probs(counts, alpha=0.5)
    # V = 2 champions; picks per role are 3, 1, 2, 0, 0
    assert math.isclose(logp.loc["A", 0], math.log((3 + 0.5) / (3 + 0.5 * 2)))  # 3.5 / 4
    assert math.isclose(logp.loc["A", 1], math.log(1.5 / 2))
    assert math.isclose(logp.loc["B", 2], math.log(2.5 / 3))
    assert math.isclose(logp.loc["B", 3], math.log(0.5 / 1))  # role with no picks at all
    assert np.isfinite(logp.to_numpy()).all()  # unseen champion-role pair has a small probability
    assert logp.loc["A", 2] < logp.loc["A", 0]


def test_player_priors_need_three_ordered_game_teams():
    ordered = _frame(
        _team([None] * 5, list("abcde"), "g1"), _team([None] * 5, list("abcde"), "g2"),
        _team([None] * 5, list("abcde"), "g3"),
        _team([None] * 5, list("fbcde"), "g4"))  # f has only one game, and b..e have four
    priors = player_priors(ordered)
    assert "f" not in priors.index and set(priors.index) == set("abcde")
    assert math.isclose(priors.loc["a", 0], math.log((3 + 1) / (3 + 5)))
    assert math.isclose(priors.loc["a", 1], math.log((0 + 1) / (3 + 5)))
    assert math.isclose(priors.loc["b", 1], math.log((4 + 1) / (4 + 5)))
    two_games = ordered[ordered["game_id"].isin(["g1", "g2"])]
    assert player_priors(two_games).empty


def test_score_matrix_unknown_or_missing_champion_is_neutral():
    logp = log_probs(reference_counts(_reference()))
    known = _frame(_team(CLEAN, list("abcde"), "g1"))
    extra = _frame(_team(CLEAN, list("abcde"), "g1"),
                   _team(["Unknown", None, "Zed", "Teemo", "Nami"], list("abcde"), "g2"))
    players, plain = score_matrix(known, logp, _no_priors())
    players2, with_unknown = score_matrix(extra, logp, _no_priors())
    assert players == players2 == list("abcde")
    assert np.allclose(plain, with_unknown)
    assert plain[0, 0] > plain[0, 1]  # Ornn fits top better than jungle


def test_best_assignment_margin_by_hand():
    score = np.where(np.eye(5, dtype=bool), 0.0, -10.0)
    roles, margin = best_assignment(score)
    assert roles.tolist() == [0, 1, 2, 3, 4]
    assert margin == 20.0  # best total 0, any single swap gives 2 * -10


def test_best_assignment_tie_gives_zero_margin_and_first_permutation():
    roles, margin = best_assignment(np.zeros((5, 5)))
    assert margin == 0.0 and roles.tolist() == [0, 1, 2, 3, 4]


def test_confidence_boundaries():
    assert confidence_level(HIGH_MARGIN) == "high"
    assert confidence_level(HIGH_MARGIN - 1e-9) == "medium"
    assert confidence_level(MEDIUM_MARGIN) == "medium"
    assert confidence_level(MEDIUM_MARGIN - 1e-9) == "low"
    assert confidence_level(0.0) == "low"


def test_shuffled_series_is_recovered_with_high_confidence():
    logp = log_probs(reference_counts(_reference()))
    players = ["q4", "q2", "q0", "q3", "q1"]  # roster order is not role order
    true_role = {p: int(p[1]) for p in players}  # q<k> plays role k
    lineup = [CLEAN[true_role[p]] for p in players]
    series = _frame(*[_team(lineup, players, f"n{i}") for i in range(3)])
    out = infer_pass(series, logp, _no_priors())
    assert len(out) == 15 and set(out["role_method"]) == {"inferred_series"}
    assert all(true_role[p] == r for p, r in zip(out["player_id"], out["role_idx"]))
    assert out["margin"].nunique() == 1 and confidence_level(out["margin"].iloc[0]) == "high"


def test_only_unknown_champions_and_no_prior_gives_margin_zero_and_low():
    logp = log_probs(reference_counts(_reference()))
    series = _frame(_team(["Zed", None, "Teemo", "Nami", "Vex"], list("abcde"), "n1"))
    out = infer_pass(series, logp, _no_priors())
    assert out["margin"].tolist() == [0.0] * 5 and confidence_level(0.0) == "low"


def test_more_than_five_players_is_inferred_per_game():
    logp = log_probs(reference_counts(_reference()))
    game1 = _team(CLEAN, list("abcde"), "n1")
    game2 = _team(CLEAN[::-1], list("abcdf"), "n2")  # f replaces e, roster reversed
    out = infer_pass(_frame(game1, game2), logp, _no_priors())
    assert set(out["role_method"]) == {"inferred_game"}
    roles = out.set_index(["game_id", "player_id"])["role_idx"]
    assert [roles["n1", p] for p in "abcde"] == [0, 1, 2, 3, 4]
    assert [roles["n2", p] for p in "abcdf"] == [4, 3, 2, 1, 0]


def test_incomplete_game_team_is_left_out():
    logp = log_probs(reference_counts(_reference()))
    full = _team(CLEAN, list("abcde"), "n1")
    short = _team(CLEAN, list("abcde"), "n2")[:4]
    out = infer_pass(_frame(full, short), logp, _no_priors())
    assert set(out["game_id"]) == {"n1"}
    assert infer_pass(_frame(short), logp, _no_priors()).empty
    assert infer_pass(pd.DataFrame(), logp, _no_priors()).empty


def _priors_from(n_ordered_games: int) -> pd.DataFrame:
    """Priors of players a..e, each always in the role of their letter (a = top ... e = support)."""
    return player_priors(_frame(*[_team([None] * 5, list("abcde"), f"o{i}", series_id=f"O{i}")
                                  for i in range(n_ordered_games)]))


def test_player_prior_breaks_a_tie_with_three_games_but_not_with_two():
    logp = log_probs(reference_counts(pd.DataFrame(columns=["champion", "slot"])))
    scrambled = _frame(_team([None] * 5, list("edcba"), "n1"))  # roster reversed, no champions
    with_prior = infer_pass(scrambled, logp, _priors_from(3))
    by_player = dict(zip(with_prior["player_id"], with_prior["role_idx"]))
    assert by_player == {"a": 0, "b": 1, "c": 2, "d": 3, "e": 4}
    # swapping two players loses log(4) twice: prior 4/8 for their role against 1/8 for the other
    assert math.isclose(with_prior["margin"].iloc[0], 2 * math.log(4))
    ignored = infer_pass(scrambled, logp, _priors_from(2))
    assert ignored["margin"].iloc[0] == 0.0


def _self_training_data():
    """Five teachers (CLEAN with role k replaced by a new champion, high in pass 1) and a team
    that plays only the new champions (neutral in pass 1)."""
    teachers = [_team([f"N{k}" if s == k else c for s, c in enumerate(CLEAN)],
                      [f"t{k}p{s}" for s in range(5)], f"t{k}g{i}", f"T{k}", f"S{k}")
                for k in range(5) for i in range(3)]
    players = ["q3", "q0", "q4", "q1", "q2"]  # q<k> plays role k, in a scrambled roster order
    pupil = [_team([f"N{p[1]}" for p in players], players, f"u{i}", "U", "SU") for i in range(3)]
    return _reference(), _frame(*teachers, *pupil)


def test_self_training_resolves_a_team_that_pass_1_cannot():
    ordered, rest = _self_training_data()
    pass1 = infer_roles(ordered, rest, rounds=0).query("team_id == 'U'")
    assert (pass1["margin"] == 0).all() and set(pass1["role_confidence"]) == {"low"}
    full = infer_roles(ordered, rest, rounds=2)
    teachers = full[full["team_id"] != "U"]
    assert set(teachers["role_confidence"]) == {"high"}  # high after pass 1, so fixed
    pupil = full[full["team_id"] == "U"]
    assert set(pupil["role_confidence"]) == {"high"} and len(pupil) == 15
    assert all(int(p[1]) == r for p, r in zip(pupil["player_id"], pupil["role_idx"]))


def _roles_table(*teams) -> pd.DataFrame:
    """Invented build_roles output: roles rows plus role_by_slot and jungle_verified."""
    roles = _frame(*teams).drop(columns="series_id")
    roles["role_by_slot"] = roles["slot"].map(dict(enumerate(ROLES)))
    roles["jungle_verified"] = pd.array([None] * len(roles), dtype="boolean")
    return roles


def _games_series(game_ids_by_series: dict[str, list[str]], events: dict[str, str]):
    games = pd.DataFrame([{"game_id": g, "series_id": s}
                          for s, ids in game_ids_by_series.items() for g in ids])
    return games, pd.DataFrame({"series_id": list(events), "event": list(events.values())})


def _mixed_world(with_short_team: bool = False):
    """22 ordered game-teams in event A (one with a single off-slot champion), a scrambled
    3-game series in event B, and optionally a scrambled game-team with only 4 roster rows."""
    odd = ["Ornn", "Vi", "Azir", "Ezreal", "Ornn"]  # one player off slot: still ordered
    ordered = [_team(odd if i == 0 else CLEAN, [f"r{i}p{s}" for s in range(5)], f"o{i}")
               for i in range(22)]
    players = ["q4", "q3", "q2", "q1", "q0"]  # roster reversed: q<k> plays role k
    scrambled = [_team(CLEAN[::-1], players, f"n{i}", "TB", "B") for i in range(3)]
    teams = ordered + scrambled
    ids = {"A": [f"o{i}" for i in range(22)], "B": [f"n{i}" for i in range(3)]}
    if with_short_team:
        teams.append(_team(CLEAN[::-1], players, "short", "TC", "C")[:4])
        ids["C"] = ["short"]
    games, series = _games_series(ids, {s: f"event {s}" for s in ids})
    return _roles_table(*teams), games, series


def test_assign_roles_ordered_unchanged_and_shuffled_series_inferred():
    roles, games, series = _mixed_world()
    table, margins = assign_roles(roles, games, series)
    assert list(table.columns) == ["game_id", "team_id", "player_id", "slot", "champion", "role",
                                   "role_method", "role_confidence", "role_usable", "role_by_slot",
                                   "jungle_verified"]
    ordered = table[table["game_id"].str.startswith("o")]
    assert (ordered["role"] == ordered["role_by_slot"]).all()
    assert set(ordered["role_method"]) == {"slot_order"} and ordered["role_confidence"].isna().all()
    assert ordered["role_usable"].all()
    odd_support = ordered[(ordered["game_id"] == "o0") & (ordered["slot"] == 4)]
    assert odd_support["role"].tolist() == ["support"]  # champion evidence says top, slot wins
    scrambled = table[table["game_id"].str.startswith("n")]
    assert set(scrambled["role_method"]) == {"inferred_series"}
    assert set(scrambled["role_confidence"]) == {"high"} and scrambled["role_usable"].all()
    assert all(ROLES[int(p[1])] == r for p, r in zip(scrambled["player_id"], scrambled["role"]))
    assert len(margins) == 3 and margins["unit"].nunique() == 1


def test_assign_roles_gate_off_keeps_only_slot_order_rows_usable():
    roles, games, series = _mixed_world()
    table, _ = assign_roles(roles, games, series, inferred_roles_usable=False)
    usable = table[table["role_usable"]]
    assert len(usable) == 110 and set(usable["role_method"]) == {"slot_order"}
    assert not table.loc[table["role_method"] == "inferred_series", "role_usable"].any()


def test_role_usable_by_method_and_confidence_and_never_null():
    method = pd.Series(["slot_order", "inferred_series", "inferred_game", "inferred_series",
                        "inferred_game", None], dtype="string")
    confidence = pd.Series([None, "high", "high", "medium", "low", None], dtype="string")
    on = role_usable(method, confidence, True)
    assert on.tolist() == [True, True, True, False, False, False]
    assert on.dtype == bool and not on.isna().any()
    assert role_usable(method, confidence, False).tolist() == [True, False, False, False, False, False]
    assert role_usable(method.iloc[0:0], confidence.iloc[0:0]).empty


def test_assign_roles_incomplete_team_keeps_null_role_fields():
    roles, games, series = _mixed_world(with_short_team=True)
    table, margins = assign_roles(roles, games, series)
    short = table[table["game_id"] == "short"]
    assert len(short) == 4 and short[["role", "role_method", "role_confidence"]].isna().all().all()
    assert short["role_usable"].notna().all() and not short["role_usable"].any()
    assert table["role_usable"].dtype == bool
    assert "short" not in set(margins["game_id"])
    report = role_report(table, margins)
    assert "1 without a role" in report and "usable role rows: 125 of 129 (96.9%)" in report


def test_assign_roles_without_ordered_game_teams_gives_null_roles_and_a_warning(capsys):
    roles = _roles_table(_team(CLEAN[::-1], list("abcde"), "n1"))
    games, series = _games_series({"B": ["n1"]}, {"B": "event B"})
    table, margins = assign_roles(roles, games, series)
    assert table["role"].isna().all() and table["role_method"].isna().all()
    assert margins.empty and "no ordered game-teams" in capsys.readouterr().out


def test_assign_roles_empty_roles_does_not_crash():
    roles = _roles_table(_team(CLEAN, list("abcde"), "g"))
    games, series = _games_series({"B": ["g"]}, {"B": "event B"})
    table, margins = assign_roles(roles.iloc[0:0], games, series)
    assert table.empty and margins.empty
    assert "0 game-teams" in role_report(table, margins)


def test_role_report_counts_methods_confidence_and_margins():
    roles, games, series = _mixed_world()
    table, margins = assign_roles(roles, games, series)
    report = role_report(table, margins)
    assert "25 game-teams, 0 without a role" in report
    assert "usable role rows: 125 of 125 (100.0%)" in report
    assert "slot_order" in report and "inferred_series" in report and "high" in report
    assert "margin distribution over 1 units" in report and "median" in report
