"""Uncertainty helpers (B5): Wilson, Newcombe and bootstrap intervals, and the confidence label.

Pure functions, plain numpy and the standard library. B6 (the bridge) calls them.
A difference is always group 1 minus group 2 (`a` minus `b` for the bootstrap).
"""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Iterable, NamedTuple

import numpy as np

from .constants import BOOTSTRAP_RESAMPLES, CONFIDENCE, MIN_N, SEED, STRONG_N

Z = NormalDist().inv_cdf(1 - (1 - CONFIDENCE) / 2)  # about 1.96 for 95%


class Interval(NamedTuple):
    diff: float
    ci_low: float
    ci_high: float


def wilson(k: int, n: int) -> tuple[float, float] | None:
    """Wilson interval (low, high) for k successes in n tries, clipped to [0, 1]; None when n is 0."""
    if n == 0:
        return None
    p = k / n
    denom = 1 + Z**2 / n
    centre = (p + Z**2 / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / denom
    low = 0.0 if k == 0 else max(0.0, centre - half)  # exact bound; avoids float noise like 2.8e-17
    high = 1.0 if k == n else min(1.0, centre + half)
    return low, high


def newcombe_diff(k1: int, n1: int, k2: int, n2: int) -> Interval | None:
    """Difference p1 - p2 with a Newcombe (method 10) interval built from two Wilson intervals."""
    first, second = wilson(k1, n1), wilson(k2, n2)
    if first is None or second is None:
        return None
    (l1, u1), (l2, u2) = first, second
    p1, p2 = k1 / n1, k2 / n2
    diff = p1 - p2
    low = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    high = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return Interval(diff, low, high)


def _clean(values: Iterable[float | None]) -> np.ndarray:
    """Values as a float array without None and NaN."""
    arr = np.array(list(values), dtype=float)  # None becomes NaN
    return arr[~np.isnan(arr)]


def _resampled_medians(values: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Median of each of BOOTSTRAP_RESAMPLES resamples (with replacement) of `values`."""
    idx = rng.integers(0, len(values), size=(BOOTSTRAP_RESAMPLES, len(values)))
    return np.median(values[idx], axis=1)


def bootstrap_median_diff(a: Iterable[float | None], b: Iterable[float | None]) -> Interval | None:
    """median(a) - median(b) with a percentile bootstrap interval; None if a group is empty.

    The random generator is created here from SEED, so the same input gives the same result.
    """
    a, b = _clean(a), _clean(b)
    if len(a) == 0 or len(b) == 0:
        return None
    rng = np.random.default_rng(SEED)
    diffs = _resampled_medians(a, rng) - _resampled_medians(b, rng)
    tail = 100 * (1 - CONFIDENCE) / 2
    low, high = np.percentile(diffs, [tail, 100 - tail])
    return Interval(float(np.median(a) - np.median(b)), float(low), float(high))


def label(n1: int, n2: int, ci_low: float | None, ci_high: float | None) -> str:
    """`not_enough_data`, `suggestive` or `strong` from the game counts and a ready-made interval.

    The interval is never recomputed here. A missing interval (None) does not exclude zero.
    """
    if n1 < MIN_N or n2 < MIN_N:
        return "not_enough_data"
    excludes_zero = ci_low is not None and ci_high is not None and (ci_low > 0 or ci_high < 0)
    if n1 >= STRONG_N and n2 >= STRONG_N and excludes_zero:
        return "strong"
    return "suggestive"
