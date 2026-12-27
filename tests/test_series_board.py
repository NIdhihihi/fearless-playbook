"""Tests for D1 Fearless series board (invented data only)."""
from fearless_playbook.metrics.series_board import champion_options, series_board


def _usual():
    return [
        {"champion": "Orianna", "count": 10, "n_games": 20, "rate": 0.50},
        {"champion": "Azir", "count": 10, "n_games": 20, "rate": 0.50},
        {"champion": "Vi", "count": 8, "n_games": 20, "rate": 0.40},
        {"champion": "Jinx", "count": 5, "n_games": 20, "rate": 0.25},
    ]


def test_game_1_empty_locked_set_keeps_and_ranks_all_usual_picks():
    board = series_board(_usual(), [[], []])
    assert board["locked"] == []
    assert board["locked_count"] == 0
    assert board["locked_usual"] == []
    assert board["remaining_count"] == 4
    assert board["usual_count"] == 4
    assert board["n_games"] == 20
    # Tie on rate (0.50) and count (10) breaks alphabetically: Azir before Orianna
    assert [r["champion"] for r in board["suggested_bans"]] == ["Azir", "Orianna", "Vi", "Jinx"]


def test_bo3_and_bo5_picks_accumulate_across_games_and_deduplicate():
    board = series_board(
        _usual(),
        [
            ["Azir", "Lee Sin", "  "],
            ["Vi", "Azir", "Ahri"],
            ["Jinx", "Thresh"],
        ],
    )
    assert board["locked"] == ["Ahri", "Azir", "Jinx", "Lee Sin", "Thresh", "Vi"]
    assert board["locked_count"] == 6
    assert [r["champion"] for r in board["locked_usual"]] == ["Azir", "Vi", "Jinx"]
    assert [r["champion"] for r in board["remaining_usual"]] == ["Orianna"]
    assert [r["champion"] for r in board["suggested_bans"]] == ["Orianna"]


def test_ranking_breaks_rate_ties_by_count_then_name():
    rows = [
        {"champion": "Braum", "count": 4, "n_games": 10, "rate": 0.4},
        {"champion": "Aatrox", "count": 6, "n_games": 15, "rate": 0.4},
        {"champion": "Ahri", "count": 6, "n_games": 15, "rate": 0.4},
        {"champion": "Zeri", "count": 5, "n_games": 10, "rate": 0.5},
    ]
    board = series_board(rows, [])
    assert [r["champion"] for r in board["suggested_bans"]] == ["Zeri", "Aatrox", "Ahri", "Braum"]


def test_empty_usual_picks_returns_empty_lists():
    board = series_board([], [["Azir", "Vi"]])
    assert board["locked"] == ["Azir", "Vi"]
    assert board["locked_count"] == 2
    assert board["usual_count"] == 0
    assert board["suggested_bans"] == []
    assert board["n_games"] == 0


def test_champion_options_unions_draft_fearless_and_player_pools():
    draft = {
        "picks_all": [{"champion": "Ahri"}, {"champion": "Vi"}],
        "bans_phase1": [{"champion": "Azir"}],
        "bans_phase2": [{"champion": " "}, {"champion": "K'Sante"}],
        "first_picks": [{"champion": "Vi"}],
        "players": [{"champions": [{"champion": "Thresh"}, {"champion": "Ahri"}]}],
    }
    fearless = {"usual_picks": [{"champion": "Orianna"}, {"champion": "Azir"}]}
    assert champion_options(draft, fearless) == ["Ahri", "Azir", "K'Sante", "Orianna", "Thresh", "Vi"]
    assert champion_options(None, None) == []
