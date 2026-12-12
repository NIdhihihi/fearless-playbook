import pandas as pd

from fearless_playbook.windows import WINDOWS, last_n_games


def _games() -> pd.DataFrame:
    """Invented games: T1 plays 25 (even orders as team1, odd as team2), T2 plays 5, T3 the rest."""
    rows = []
    for order in range(1, 31):
        t1_plays = order <= 25
        team1, team2 = ("T1", "T3") if t1_plays and order % 2 == 0 else ("T3", "T1") if t1_plays else ("T3", "T2")
        rows.append({"game_id": f"g{order}", "game_order": order, "team1_id": team1, "team2_id": team2})
    return pd.DataFrame(rows)


def test_windows_are_defined_once():
    assert WINDOWS == {"all": None, "last_20": 20, "last_10": 10}


def test_last_20_returns_the_20_most_recent_games_of_a_25_game_team():
    games = _games().sample(frac=1, random_state=1)  # input order must not matter
    out = last_n_games(games, "T1", WINDOWS["last_20"])
    assert out["game_order"].tolist() == list(range(6, 26))
    assert set(out["team1_id"]) == {"T1", "T3"}  # played as team1 and as team2


def test_last_10_and_short_history_and_all():
    games = _games()
    assert last_n_games(games, "T1", 10)["game_order"].tolist() == list(range(16, 26))
    assert last_n_games(games, "T2", 20)["game_order"].tolist() == [26, 27, 28, 29, 30]  # only 5
    assert len(last_n_games(games, "T1", None)) == 25


def test_last_n_games_unknown_team_and_zero_are_empty():
    games = _games()
    assert last_n_games(games, "nobody", 20).empty
    assert last_n_games(games, "T1", 0).empty
