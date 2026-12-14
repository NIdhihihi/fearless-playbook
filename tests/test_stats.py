"""Tests for stats.py with invented numbers and hand-calculated values."""
from __future__ import annotations

import math

import pytest

from fearless_playbook.stats import Interval, bootstrap_median_diff, label, newcombe_diff, wilson

EXCLUDES_ZERO = (0.1, 0.4)
INCLUDES_ZERO = (-0.1, 0.4)


def test_wilson_five_of_ten():
    low, high = wilson(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-3)
    assert high == pytest.approx(0.7634, abs=1e-3)


def test_wilson_zero_successes():
    low, high = wilson(0, 10)
    assert low == 0.0
    assert high == pytest.approx(0.2775, abs=1e-3)


def test_wilson_all_successes_mirrors_zero():
    low, high = wilson(10, 10)
    zero_low, zero_high = wilson(0, 10)
    assert high == 1.0
    assert low == pytest.approx(1 - zero_high)


def test_wilson_one_of_one():
    low, high = wilson(1, 1)
    assert low == pytest.approx(0.2065, abs=1e-3)
    assert high == 1.0


def test_wilson_no_games_is_none():
    assert wilson(0, 0) is None


def test_newcombe_six_of_ten_vs_three_of_ten():
    result = newcombe_diff(6, 10, 3, 10)
    assert isinstance(result, Interval)
    assert result.diff == pytest.approx(0.3)
    assert result.ci_low == pytest.approx(-0.1177, abs=2e-3)
    assert result.ci_high == pytest.approx(0.6012, abs=2e-3)


def test_newcombe_equal_proportions_include_zero():
    result = newcombe_diff(4, 10, 8, 20)
    assert result.diff == pytest.approx(0.0)
    assert result.ci_low < 0 < result.ci_high


def test_newcombe_swapping_groups_flips_and_mirrors():
    forward = newcombe_diff(6, 10, 3, 10)
    backward = newcombe_diff(3, 10, 6, 10)
    assert backward.diff == pytest.approx(-forward.diff)
    assert backward.ci_low == pytest.approx(-forward.ci_high)
    assert backward.ci_high == pytest.approx(-forward.ci_low)


def test_newcombe_no_games_on_either_side_is_none():
    assert newcombe_diff(0, 0, 3, 10) is None
    assert newcombe_diff(3, 10, 0, 0) is None


def test_bootstrap_identical_groups_diff_zero():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    result = bootstrap_median_diff(values, values)
    assert result.diff == 0
    assert result.ci_low <= 0 <= result.ci_high


def test_bootstrap_shifted_group_reports_the_shift():
    b = [float(x) for x in range(20)]
    a = [x + 5 for x in b]
    result = bootstrap_median_diff(a, b)
    assert result.diff == pytest.approx(5.0)
    assert result.ci_low <= 5.0 <= result.ci_high


def test_bootstrap_is_deterministic():
    a, b = [1, 4, 6, 9, 12, 15], [2, 3, 5, 8, 8, 10, 11]
    assert bootstrap_median_diff(a, b) == bootstrap_median_diff(a, b)


def test_bootstrap_empty_or_all_nan_is_none():
    assert bootstrap_median_diff([], [1, 2, 3]) is None
    assert bootstrap_median_diff([1, 2, 3], []) is None
    assert bootstrap_median_diff([math.nan, None], [1, 2, 3]) is None


def test_bootstrap_order_matters():
    a, b = [10, 11, 12, 13, 14], [1, 2, 3, 4, 5]
    forward = bootstrap_median_diff(a, b)
    backward = bootstrap_median_diff(b, a)
    assert forward.diff == 9 and backward.diff == -9
    assert forward.ci_low > 0 and backward.ci_high < 0


def test_bootstrap_drops_nan_and_none():
    with_missing = bootstrap_median_diff([1, math.nan, 2, None, 3], [4, None, 5, 6])
    assert with_missing == bootstrap_median_diff([1, 2, 3], [4, 5, 6])
    assert with_missing.diff == pytest.approx(-3.0)


def test_label_seven_games_is_not_enough_data():
    assert label(7, 20, *EXCLUDES_ZERO) == "not_enough_data"


def test_label_min_n_boundary_on_each_side():
    assert label(7, 20, *EXCLUDES_ZERO) == "not_enough_data"
    assert label(20, 7, *EXCLUDES_ZERO) == "not_enough_data"
    assert label(8, 20, *EXCLUDES_ZERO) == "suggestive"
    assert label(20, 8, *EXCLUDES_ZERO) == "suggestive"


def test_label_eight_vs_eight_clear_gap_is_suggestive():
    assert label(8, 8, *EXCLUDES_ZERO) == "suggestive"


def test_label_small_sample_is_never_strong():
    assert label(14, 40, *EXCLUDES_ZERO) == "suggestive"


def test_label_strong_needs_interval_excluding_zero():
    assert label(15, 15, *EXCLUDES_ZERO) == "strong"
    assert label(15, 15, *INCLUDES_ZERO) == "suggestive"


def test_label_strong_n_boundary_on_each_side():
    assert label(14, 40, *EXCLUDES_ZERO) == "suggestive"
    assert label(40, 14, *EXCLUDES_ZERO) == "suggestive"
    assert label(15, 40, *EXCLUDES_ZERO) == "strong"
    assert label(40, 15, *EXCLUDES_ZERO) == "strong"


def test_label_interval_below_zero_excludes_zero():
    assert label(20, 20, -0.4, -0.1) == "strong"


def test_label_missing_interval_is_suggestive_at_15_plus():
    assert label(20, 20, None, None) == "suggestive"
