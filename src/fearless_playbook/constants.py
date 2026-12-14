"""Shared definitions (BACKLOG). WINDOWS lives in windows.py; import it from there."""
from __future__ import annotations

MIN_N = 8  # below this many games a number is greyed out, not an insight
STRONG_N = 15
TOP_K = 10  # a team's "usual picks" (B2, B6)
MIN_SERIES = 5  # fewest games for usual picks, and fewest series per game number (B2, B6)
CONFIDENCE = 0.95
BOOTSTRAP_RESAMPLES = 2000
SEED = 42
TABLE_ROWS = 15  # rows kept per draft table (B1)
# What the bridge (B6) compares between two groups of games. Same names as the B3 macro metrics.
OUTCOMES = ("first_drake", "first_drake_time", "first_tower", "first_tower_time",
            "kills_lead_15", "towers_lead_15", "gold_lead_15", "game_length", "win_rate")
