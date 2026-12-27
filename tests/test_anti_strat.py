"""Tests for D4 anti-strat ban ranking (invented data only)."""
import math

from fearless_playbook.metrics.anti_strat import rank_anti_strat_bans


def test_ranks_by_pick_rate_plus_weighted_first_pick_share():
    usual = [
        {"champion": "Azir", "count": 10, "n_games": 20, "rate": 0.5},
        {"champion": "Orianna", "count": 10, "n_games": 20, "rate": 0.5},
        {"champion": "Vi", "count": 12, "n_games": 20, "rate": 0.6},
    ]
    first_picks = [
        {"champion": "Orianna", "count": 8, "n_games": 20, "rate": 0.4},
        {"champion": "Azir", "count": 2, "n_games": 20, "rate": 0.1},
    ]
    # Orianna: 0.5 + 0.5*0.4 = 0.70; Vi: 0.6 + 0 = 0.60; Azir: 0.5 + 0.5*0.1 = 0.55
    ranked = rank_anti_strat_bans(usual, first_picks)
    assert [r["champion"] for r in ranked] == ["Orianna", "Vi", "Azir"]
    assert math.isclose(ranked[0]["score"], 0.70)
    assert math.isclose(ranked[1]["score"], 0.60)
    assert math.isclose(ranked[2]["score"], 0.55)


def test_excludes_locked_champions():
    usual = [
        {"champion": "Azir", "count": 10, "n_games": 20, "rate": 0.5},
        {"champion": "Vi", "count": 8, "n_games": 20, "rate": 0.4},
    ]
    ranked = rank_anti_strat_bans(usual, [], locked=["Azir"])
    assert [r["champion"] for r in ranked] == ["Vi"]
