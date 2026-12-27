"""D4 Explainable win estimate: transparent logistic model with per-feature contributions.

Pure Python (no extra dependencies, no DuckDB, no Streamlit). This is an explicit heuristic
log-odds model comparing a team's macro profile against the league baseline — NOT a fitted
black-box model. Every weight and contribution is returned for display.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ..constants import MIN_N

# (macro_key, field, label, unit, scale, weight)
# Each contribution is weight * ((team_value - league_value) / scale).
FEATURES: tuple[tuple[str, str, str, str, float, float], ...] = (
    ("first_drake", "value", "First drake rate", "rate", 1.0, 1.2),
    ("first_tower", "value", "First tower rate", "rate", 1.0, 1.0),
    ("first_herald", "value", "First herald rate", "rate", 1.0, 0.6),
    ("baron_first", "value", "Baron first rate", "rate", 1.0, 1.8),
    ("objective_priority", "value", "Objective priority", "rate", 1.0, 1.2),
    ("gold_lead_15", "median", "Gold lead at 15:00", "gold", 1000.0, 0.35),
    ("kills_lead_15", "median", "Kills lead at 15:00", "kills", 1.0, 0.12),
)


def sigmoid(log_odds: float) -> float:
    """Numerically safe logistic sigmoid mapping log-odds to (0, 1)."""
    if log_odds >= 0:
        z = math.exp(-log_odds)
        return 1.0 / (1.0 + z)
    z = math.exp(log_odds)
    return z / (1.0 + z)


def _read_feature(block: Mapping[str, Any] | None, key: str, field: str) -> tuple[float | None, int]:
    if not isinstance(block, Mapping):
        return None, 0
    item = block.get(key)
    if not isinstance(item, Mapping):
        return None, 0
    value = item.get(field)
    n = int(item.get("n") or 0)
    if value is None or isinstance(value, bool):
        return None, n
    return float(value), n


def estimate_win_rate(team_macro: Mapping[str, Any] | None,
                      league_macro: Mapping[str, Any] | None) -> dict[str, Any]:
    """Estimate win probability from explicit additive log-odds vs the league baseline.

    Features with fewer than `MIN_N` games or missing values are excluded and returned in
    `skipped` so thin samples never drive the estimate.
    """
    contributions: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    total_log_odds = 0.0

    for key, field, label, unit, scale, weight in FEATURES:
        team_val, n_team = _read_feature(team_macro, key, field)
        league_val, _ = _read_feature(league_macro, key, field)
        if team_val is None or league_val is None or n_team < MIN_N:
            reason = (f"under {MIN_N} games" if n_team < MIN_N and team_val is not None
                      else "missing team or league value")
            skipped.append({"feature": key, "label": label, "n": n_team, "reason": reason})
            continue
        delta = team_val - league_val
        contribution = weight * (delta / scale)
        total_log_odds += contribution
        contributions.append({
            "feature": key,
            "label": label,
            "unit": unit,
            "team_value": team_val,
            "baseline_value": league_val,
            "delta": delta,
            "weight": weight,
            "scale": scale,
            "contribution": contribution,
            "n": n_team,
        })

    contributions.sort(key=lambda row: (-abs(row["contribution"]), row["label"]))
    thin = len(contributions) == 0
    return {
        "probability": None if thin else sigmoid(total_log_odds),
        "log_odds": None if thin else total_log_odds,
        "base_rate": 0.5,
        "contributions": contributions,
        "skipped": skipped,
        "thin": thin,
        "n_min_feature": min((row["n"] for row in contributions), default=0),
    }
