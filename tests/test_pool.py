import pandas as pd

from fearless_playbook.metrics.pool import locked_before, usable_games, usual_picks


def _drafts(rows: list[tuple]) -> pd.DataFrame:
    """Rows are (game_id, kind, team_id, champion)."""
    return pd.DataFrame([(g, i, kind, team, champ) for i, (g, kind, team, champ) in enumerate(rows)],
                        columns=["game_id", "seq", "kind", "team_id", "champion"])


def _games(rows: list[tuple]) -> pd.DataFrame:
    """Rows are (game_id, series_id, game_number)."""
    return pd.DataFrame(rows, columns=["game_id", "series_id", "game_number"])


def _row(champion: str, count: int, n_games: int) -> dict:
    return {"champion": champion, "count": count, "n_games": n_games, "rate": count / n_games}


def _team_picks(per_game: list[list[str]]) -> pd.DataFrame:
    return _drafts([(f"g{i}", "pick", "T1", c) for i, champs in enumerate(per_game, 1) for c in champs])


def test_usual_picks_break_ties_at_rank_10_by_count_then_name():
    # 5 games: "Top" in all 5; c01..c12 in 2 games each except c11, c12 in 1 game
    games = [["Top", "c01", "c02", "c03", "c04", "c05"], ["Top", "c06", "c07", "c08", "c09", "c10"],
             ["Top", "c01", "c02", "c03", "c04", "c05"], ["Top", "c06", "c07", "c08", "c09", "c10"],
             ["Top", "c11", "c12"]]
    out = usual_picks(_team_picks(games), {f"g{i}" for i in range(1, 6)})
    assert [r["champion"] for r in out] == ["Top"] + [f"c{i:02d}" for i in range(1, 10)]
    assert out[0] == _row("Top", 5, 5) and out[-1] == _row("c09", 2, 5)  # c10 (2) is cut by name


def test_usual_picks_count_a_champion_once_per_game_and_ignore_bans_null_and_other_games():
    drafts = pd.concat([_team_picks([["A", "A", "B"], ["A"], ["A"], ["A"], ["A"], ["B"]]),
                        _drafts([("g1", "ban", "T1", "Z"), ("g2", "pick", "T1", None)])])
    out = usual_picks(drafts, {"g1", "g2", "g3", "g4", "g5"})  # g6 is outside the window
    assert out == [_row("A", 5, 5), _row("B", 1, 5)]


def test_usual_picks_are_empty_for_a_window_under_five_games():
    assert usual_picks(_team_picks([["A"]] * 4), {"g1", "g2", "g3", "g4"}) == []
    assert usual_picks(_team_picks([]), set()) == []


def test_usual_picks_can_be_shorter_than_ten():
    out = usual_picks(_team_picks([["A", "B"]] * 5), {f"g{i}" for i in range(1, 6)})
    assert out == [_row("A", 5, 5), _row("B", 5, 5)]


def test_usable_games_skip_games_after_a_gap_and_games_without_a_place():
    games = _games([("a1", "S1", 1), ("a2", "S1", 2), ("a3", "S1", 3),
                    ("b1", "S2", 1), ("b3", "S2", 3), ("b4", "S2", 4),  # no game 2: b3 and b4 unusable
                    ("c2", "S3", 2),  # no game 1: unusable
                    ("n1", None, 1), ("n2", "S4", None)])
    out = usable_games(games.sample(frac=1, random_state=1))
    assert sorted(out["game_id"]) == ["a1", "a2", "a3", "b1"]
    assert list(out.columns) == ["game_id", "series_id", "game_number"]


def test_usable_games_with_an_empty_table_is_empty():
    assert usable_games(_games([])).empty


def test_locked_before_collects_picks_of_both_teams_from_earlier_games_only():
    games = _games([("g1", "S1", 1), ("g2", "S1", 2), ("g3", "S1", 3), ("h1", "S2", 1)])
    drafts = _drafts([("g1", "pick", "T1", "Ahri"), ("g1", "pick", "X", "Zed"), ("g1", "ban", "T1", "Vi"),
                      ("g2", "pick", "X", "Jinx"), ("g2", "pick", "T1", None), ("g2", "ban", "X", "Lulu"),
                      ("g3", "pick", "T1", "Gnar"), ("h1", "pick", "T1", "Orn")])
    out = locked_before(drafts.sample(frac=1, random_state=4), games.sample(frac=1, random_state=2))
    assert out == {"g1": set(), "g2": {"Ahri", "Zed"}, "g3": {"Ahri", "Zed", "Jinx"}, "h1": set()}


def test_locked_before_leaves_out_games_that_cannot_be_placed():
    games = _games([("g1", "S1", 1), ("n1", None, 1), ("n2", "S1", None)])
    assert locked_before(_drafts([("g1", "pick", "T1", "Ahri")]), games) == {"g1": set()}
