"""Tests for D4 explainable win estimate (invented data only)."""
import math

from fearless_playbook.metrics.win_estimate import estimate_win_rate, sigmoid


def _macro(rate: float = 0.5, gold: float = 0.0, kills: float = 0.0, n: int = 20) -> dict:
    return {
        "first_drake": {"value": rate, "n": n},
        "first_tower": {"value": rate, "n": n},
        "first_herald": {"value": rate, "n": n},
        "baron_first": {"value": rate, "n": n},
        "objective_priority": {"value": rate, "n": n},
        "gold_lead_15": {"median": gold, "n": n},
        "kills_lead_15": {"median": kills, "n": n},
    }


def test_sigmoid_bounds_and_symmetry():
    assert math.isclose(sigmoid(0.0), 0.5)
    assert math.isclose(sigmoid(10.0) + sigmoid(-10.0), 1.0)
    assert sigmoid(1000.0) == 1.0
    assert sigmoid(-1000.0) == 0.0


def test_equal_to_league_baseline_gives_50_percent():
    result = estimate_win_rate(_macro(), _macro())
    assert not result["thin"]
    assert math.isclose(result["probability"], 0.5)
    assert math.isclose(result["log_odds"], 0.0)
    assert len(result["contributions"]) == 7
    assert result["skipped"] == []


def test_above_baseline_team_gets_higher_probability_and_positive_shifts():
    team = _macro(rate=0.7, gold=1000.0, kills=2.0, n=30)
    league = _macro(rate=0.5, gold=0.0, kills=0.0, n=400)
    result = estimate_win_rate(team, league)
    assert result["probability"] > 0.5
    assert result["n_min_feature"] == 30
    assert all(row["contribution"] > 0 for row in result["contributions"])
    # Contributions sum exactly to log_odds
    assert math.isclose(sum(r["contribution"] for r in result["contributions"]), result["log_odds"])


def test_thin_and_missing_features_are_skipped():
    team = _macro(rate=0.7, gold=1000.0, kills=2.0, n=5)
    result = estimate_win_rate(team, _macro())
    assert result["thin"]
    assert result["probability"] is None
    assert len(result["skipped"]) == 7
    assert all("under 8 games" in s["reason"] for s in result["skipped"])
