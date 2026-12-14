---
sessionId: session-261214-183006-94j4
---

# Requirements

### Overview & Goals
BACKLOG **B5**: add `src/fearless_playbook/stats.py`, a small set of pure functions that turn counts and samples into honest uncertainty ranges and a confidence label. B6 (the bridge) will call them; nothing else changes. Nothing is implemented yet; this is the plan.

### Game terms in plain language
- **Fearless draft:** before each game, both teams pick and ban champions (the playable characters). In Fearless, a champion picked in one game of a series is locked for the rest of that series. A **series** is a best-of-3 or best-of-5 set of games.
- **Window:** which of a team's games we look at (`all`, `last_20`, `last_10`).
- **First drake / tower:** drakes are neutral monsters and towers are defensive buildings. Taking one first is an early-game sign. A rate is the share of games where the team did so.
- **Confidence interval (CI):** a range the true value plausibly sits in. A wide range means a small sample. If the interval for a *difference* includes 0, we cannot rule out 'no real difference'.
- **Wilson interval:** a CI for a proportion such as 6 of 10 games won. It behaves well for small samples.
- **Newcombe interval:** a CI for the difference of two proportions (for example, first-drake rate with vs without a champion), built from the two Wilson intervals.
- **Bootstrap:** re-draw the data with replacement many times to see how much a statistic (here, the median) wobbles; the middle 95% of results is the interval.

### Scope
**In scope**
- `wilson(k, n)`, `newcombe_diff(k1, n1, k2, n2)`, `bootstrap_median_diff(a, b)`, `label(n1, n2, ci_low, ci_high)`.
- Tests with hand-calculated values.
- Docs: update the label table in `ARCHITECTURE.md`; mark B5 done in `BACKLOG.md` (and `TASKS.md` if it has an item).

**Out of scope**
- Any bridge result dict, including an `interval_excludes_zero` field (B6 derives it from `ci_low`/`ci_high`).
- A fourth label, multiple-comparison correction, any new dependency.

### Functional Requirements (decided with you)
- `wilson(k, n)`: 95% interval for k successes in n; returns `(low, high)`; `None` when `n == 0`.
- `newcombe_diff(k1, n1, k2, n2)`: difference `p1 - p2` with a Wilson-based (Newcombe method 10) interval; returns `Interval(diff, ci_low, ci_high)`; `None` if either n is 0.
- `bootstrap_median_diff(a, b)`: takes two numeric sequences, drops NaN and None, returns `Interval(diff, ci_low, ci_high)` with `diff = median(a) - median(b)` and the 2.5th and 97.5th percentiles of the bootstrapped differences; `None` if either group is empty after cleaning. Deterministic: the random generator is created inside the function from `SEED`.
- `label(n1, n2, ci_low, ci_high)` takes the interval as a plain pair and never recomputes it:
  - `not_enough_data`: fewer than 8 games on either side.
  - `strong`: at least 15 on each side AND the interval excludes zero.
  - `suggestive`: at least 8 on each side and not strong. This covers 8-14 games with any interval, and 15+ games whose interval includes zero.
- Only three labels exist. A `suggestive` result with 15+ per side and an interval including zero is displayed (by the UI later) as 'no clear difference', not as a hint.

### Non-Functional
- Python 3.10+, type hints, short pure functions. Use plain numpy and the standard library only (numpy already comes with pandas; no new dependency).
- Thresholds come from `constants.py`: `MIN_N`, `STRONG_N`, `CONFIDENCE`, `BOOTSTRAP_RESAMPLES`, `SEED`.

# Technical Design

### Current Implementation
- `constants.py` already holds `MIN_N = 8`, `STRONG_N = 15`, `CONFIDENCE = 0.95`, `BOOTSTRAP_RESAMPLES = 2000`, `SEED = 42`. The backlog text says `N_BOOTSTRAP`; the real name is `BOOTSTRAP_RESAMPLES`.
- `metrics/macro.py` uses small private helpers (`_median`, `_rate`) and returns plain dicts with `n`; `stats.py` follows the same style but sits at package level (`src/fearless_playbook/stats.py`) because it is shared by B6.
- `ARCHITECTURE.md` (bridge section) has the label table; its Suggestive row says 'interval includes zero', which leaves 8-14 games with a clear gap and 15+ with no gap undefined. That is what you resolved.
- pandas, numpy, DuckDB are already dependencies (`pyproject.toml`).

### Key Decisions
- **z value:** `statistics.NormalDist().inv_cdf(1 - (1 - CONFIDENCE) / 2)` (about 1.96) so the interval follows `CONFIDENCE`; no scipy.
- **One result type for the two difference helpers:** `class Interval(NamedTuple): diff: float; ci_low: float; ci_high: float`, so B6 treats `newcombe_diff` and `bootstrap_median_diff` identically. `wilson` returns a plain `(low, high)` tuple.
- **Missing intervals:** `label` accepts `None` for `ci_low`/`ci_high` and treats it as 'does not exclude zero' (only matters at 15+, giving `suggestive`).
- **Bootstrap method:** percentile interval; resample each group with replacement `BOOTSTRAP_RESAMPLES` times as one numpy matrix (`rng.integers`, then `np.median(axis=1)`), `rng = np.random.default_rng(SEED)` created inside the function.

### Data Models / Contracts
```python
class Interval(NamedTuple):
    diff: float
    ci_low: float
    ci_high: float

def wilson(k: int, n: int) -> tuple[float, float] | None: ...
def newcombe_diff(k1: int, n1: int, k2: int, n2: int) -> Interval | None: ...
def bootstrap_median_diff(a, b) -> Interval | None: ...
def label(n1: int, n2: int, ci_low: float | None, ci_high: float | None) -> str: ...
```
Wilson: `centre = (p + z²/2n) / (1 + z²/n)`, `half = z·sqrt(p(1-p)/n + z²/4n²) / (1 + z²/n)`, clipped to [0, 1].
Newcombe: with Wilson `(l1,u1)`, `(l2,u2)` and `d = p1 - p2`: `low = d - sqrt((p1-l1)² + (u2-p2)²)`, `high = d + sqrt((u1-p1)² + (p2-l2)²)`.
Label: excludes zero means `ci_low > 0 or ci_high < 0`.

### File Structure
- Added: `src/fearless_playbook/stats.py`, `tests/test_stats.py`.
- Modified: `ARCHITECTURE.md` (label table and one sentence), `BACKLOG.md` (B5 done), `TASKS.md` if it lists B5.

### Doc changes in ARCHITECTURE.md
- Label table becomes: Not enough data: fewer than 8 games on either side. Strong: at least 15 on each side and the interval excludes zero. Suggestive: at least 8 on each side and not Strong (8-14 games with any interval, or 15+ games with an interval that includes zero).
- Add one sentence under the table: a Suggestive result with at least 15 games on each side and an interval that includes zero is displayed as 'no clear difference', not as a hint.
- Update the `ARCHITECTURE.md` status line for the bridge only if it mentions B5; make no other rule changes.

### Risks
- **Wilson edge cases:** k = 0 or k = n must not produce NaN or values outside [0, 1]; covered by tests.
- **Newcombe sign:** `diff` is group 1 minus group 2; keep the order consistent with `bootstrap_median_diff` (a minus b).
- **Bootstrap with tiny groups:** works, but the interval is wide; `label` is what protects against over-reading, not the bootstrap.
- **Floating point at thresholds:** `label` uses integer counts, so no tolerance issues; interval comparison is strict (`>0`, `<0`).

# Testing

### Validation Approach
Pure-function tests in `tests/test_stats.py` with invented numbers only (no data access). Then run `pytest` and `bash scripts/check_no_data.sh`.

### Key Scenarios
- **Wilson:** hand-calculated values for 5 of 10 (about 0.237 to 0.763), 0 of 10 (low 0, high about 0.278), 10 of 10 (mirror), and 1 of 1; `n = 0` returns `None`.
- **Newcombe:** hand-calculated difference and interval for a case such as 6/10 vs 3/10; identical proportions give diff 0 with an interval containing 0; swapping groups flips the sign and mirrors the interval; `n = 0` on either side returns `None`.
- **Bootstrap median diff:** identical groups give diff 0; a group shifted by a constant gives that shift as `diff` with an interval containing it; two calls with the same input give identical results; empty and all-NaN input return `None`; order matters (a minus b, not b minus a); NaN and None values are dropped.
- **Label boundaries** (interval passed as a plain pair, `(0.1, 0.4)` excludes zero, `(-0.1, 0.4)` includes it):
  - 7 vs 20 with interval excluding zero: `not_enough_data`.
  - 7/8 boundary tested on each side separately (7 vs 20 and 20 vs 7 are `not_enough_data`; 8 vs 20 and 20 vs 8 are not).
  - 8 vs 8, interval excluding zero: `suggestive`.
  - 14 vs 40, interval excluding zero: `suggestive`.
  - 15 vs 15, interval excluding zero: `strong`.
  - 15 vs 15, interval including zero: `suggestive`.
  - 14/15 boundary on each side separately (14 vs 40 and 40 vs 14 `suggestive`; 15 vs 40 `strong`).
  - `None` interval at 15+ returns `suggestive`.

### Test Changes
- Add `tests/test_stats.py`; no existing test changes. No real-data runs are needed for B5.

# Delivery Steps

### ✓ Step 1: Implement interval helpers in stats.py
`stats.py` provides `wilson`, `newcombe_diff` and `bootstrap_median_diff`, each with tests against hand-calculated values.

- Create `src/fearless_playbook/stats.py` with the `Interval` NamedTuple and a private z-value derived from `CONFIDENCE`.
- Add `wilson(k, n)` returning `(low, high)` clipped to [0, 1]; `None` when `n == 0`.
- Add `newcombe_diff(k1, n1, k2, n2)` using the Wilson-based Newcombe formula; `None` if either n is 0.
- Add `bootstrap_median_diff(a, b)`: drop NaN/None, return `None` if a group is empty, create `np.random.default_rng(SEED)` inside, resample `BOOTSTRAP_RESAMPLES` times as one numpy matrix, return the percentile interval of `median(a) - median(b)`.
- Create `tests/test_stats.py` with the Wilson, Newcombe and bootstrap cases listed in the Testing tab.

### ✓ Step 2: Add label function and update the label rule in ARCHITECTURE.md
`label` returns `not_enough_data`, `suggestive` or `strong` by the approved rule, and the docs state the same rule.

- Add `label(n1, n2, ci_low, ci_high)` to `stats.py`: fewer than `MIN_N` on either side gives `not_enough_data`; at least `STRONG_N` on both sides and an interval excluding zero gives `strong`; everything else gives `suggestive`; a `None` interval counts as not excluding zero.
- Add label tests: 7 vs 20, 8 vs 8 and 14 vs 40 excluding zero, 15 vs 15 excluding and including zero, the 7/8 and 14/15 boundaries on each side, and the `None` interval case.
- Update the label table in the bridge section of `ARCHITECTURE.md` and add the one 'no clear difference' sentence; change no other rule.
- Mark B5 done in `BACKLOG.md` (and `TASKS.md` if it has an item).

### ✓ Step 3: Run the full checks and report
`pytest` and the data-safety script both pass and results are reported with open questions.

- Run `pytest` and `bash scripts/check_no_data.sh` and show the output (the harmless `-u` error line may appear; the OK line counts).
- Summarise what changed and what was uncertain.
- Suggest two lines for `BUILD_LOG.md`, name the next `BACKLOG.md` task (B6, the bridge) and prompt a new session for it.