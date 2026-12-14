---
sessionId: session-261214-172335-1my1
---

# Requirements

### Overview & Goals
BACKLOG **B2** adds `src/fearless_playbook/metrics/fearless.py`. For one team and one window (`all`, `last_20`, `last_10`) it reports, for game numbers 1 to 5 of a series, how much of the team's **usual pool** is already **locked**, and what the team picks instead. Plain Python dicts, every number with its `n`, no UI, no snapshot, no statistics intervals. Nothing is changed in this planning step.

### League of Legends terms in plain language
| Term | Meaning |
|---|---|
| **Draft** | Before a game, both teams take turns **banning** (forbidding) and **picking** (claiming) champions, the playable characters. |
| **Series / game** | A match is a best-of-3 or best-of-5 *series* made of several *games*. Game 1 is the first. |
| **Fearless draft** | Special rule here: a champion **picked** by either team in any game of a series is **locked** (unusable by both teams) for the rest of that series. Bans do not lock. |
| **Usual picks** | A team's 10 most-picked champions in the chosen window. |
| **Pool collapse** | As a series goes on, more of a team's usual picks are locked, so it must play unfamiliar champions. B2 measures this. |
| **Fallbacks** | Champions the team picks in game n when it has lost at least two usual picks to the lock. |
| **Window** | Slice of a team's games used: `all`, `last_20`, `last_10`. |

### Scope
**In:** `metrics/pool.py` (shared helpers for B2 and B6), `metrics/fearless.py`, tests, a small aggregate-only CLI like `draft.py`, the `TOP_K`/min-series constant, and updating the ARCHITECTURE.md Pool collapse row.

**Out:** intervals and labels (B5), bridge (B6), macro (B3), snapshot (B7), Streamlit, extractor or cache schema changes, any other metric definition or threshold.

### Functional Requirements (decided with you)
1. **Usual picks:** the 10 (`TOP_K`) champions the team picked in most of its window games. Ties at the cut and in the order: pick count descending, then champion name A to Z. A window with fewer than 5 games gives no usual picks (`usual_picks_n = 0`).
2. **Locked at game n:** every champion picked by either team in games 1 to n-1 of the same series (picks only; bans never lock).
3. **Usable game:** game n of a series counts only if every game number 1 to n-1 of that series is among the kept games. Game 1 is always usable; games after a gap are excluded. The result reports how many window games (`excluded_games`) and series (`excluded_series`) were excluded.
4. **Per game number 1 to 5** the output has:
   - `series_n`: usable series in the window that reached that game (always output).
   - `locked_share_of_usual`: mean over those games of (locked usual picks / `usual_picks_n`), so a short pool divides by its real size.
   - `top_fallbacks`: the 5 champions the team picked most in game n, counted over the games where 2 or more usual picks were locked; rows `{champion, count, n_games, rate}` with `n_games` = those qualifying games. An empty list when none qualify.
5. **Null rule:** if `series_n < 5`, both `locked_share_of_usual` and `top_fallbacks` are `None`. Same for game 1 (no special case). Game 1 with `series_n >= 5` has share 0 and an empty fallback list.
6. Output also carries `usual_picks` (rows `{champion, count, n_games, rate}`), `usual_picks_n`, `n_games`, `team_id`, `team_name`, `window`; no game or series ids.

### Non-Functional
Pure pandas functions, type hints, short functions, JSON-safe native types, deterministic ordering. No new dependency.

### Assumptions to confirm (smaller ambiguities I resolved)
- **Locks come from the whole series**, even if the window cuts a series in half (the window picks which of the team's games are measured, not which games lock).
- **Fallbacks count all of the team's picks in game n**, including usual picks that are still unlocked.
- **Games 6 and above** (not possible in a Bo5) are ignored.
- **Games with no `series_id` or `game_number`** cannot be placed in a series, so they count in `excluded_games`.
- **Short window (< 5 games)** is already null through the `series_n < 5` rule; I only add the empty usual-picks rule.
- Both the 5-game and 5-series minimums use one new constant `MIN_SERIES = 5`.

# Technical Design

### Current Implementation
- `metrics/draft.py` (B1) is the pattern: pure functions over the `games`, `drafts` DataFrames, `last_n_games(games, team_id, WINDOWS[window])`, `_games_per_champion`, `_top_rows`, `_team_name`, `load_tables`, `find_team_id`, `print_report`, `main`.
- `games` has `game_id, series_id, game_number, game_order, team1_id, team2_id, team1_name, team2_name, ...`. `drafts` has `game_id, seq, kind ('pick'|'ban'), team_id, champion, phase`. Hard Fearless is confirmed in ARCHITECTURE.md (0% repeats in all events).
- `constants.py` has `TOP_K = 10`, `MIN_N = 8`, `TABLE_ROWS = 15`.
- Tests (`tests/test_draft_metrics.py`) build hand-made DataFrames and hand-count results; `tests/synth.py` is only a raw-feed writer.

### Key Decisions
- **Shared helpers in one place:** new `metrics/pool.py` owns `usual_picks` and the gap rule, so B6 imports them instead of copying (as you asked).
- **Series-level base table:** lock sets and usability are computed from the **full** `games` and `drafts` tables, not from the window slice.
- **Reuse B1 helpers** (`_games_per_champion`, `_top_rows`, `_team_name`) by import rather than duplicating; no change to `draft.py`.

### Proposed Changes
1. `constants.py`: add `MIN_SERIES = 5` (min series per game number and min window games for usual picks).
2. `metrics/pool.py` (new):
   - `usual_picks(team_drafts, window_game_ids) -> list[Row]`: top `TOP_K` by games picked, ties by name; `[]` when fewer than `MIN_SERIES` window games.
   - `usable_games(games) -> pd.DataFrame`: `game_id, series_id, game_number` for games whose earlier numbers 1..n-1 are all present in their series; rows with null series or number are unusable. One vectorised pass: per series, `game_number` must equal its rank in sorted order (consecutive from 1).
   - `locked_before(drafts, games) -> dict[game_id, set[str]]`: champions picked by either team in earlier games of the same series (cumulative per series, picks only, null champions ignored).
3. `metrics/fearless.py` (new): `team_fearless_metrics(games, drafts, team_id, window) -> dict` builds the window, usual picks, usable window games, then per game number 1 to 5 computes `series_n`, mean share, fallbacks, applying the null rule. `print_report` and `main` (`--team`, `--window`, `--cache`) mirror `draft.py` and print aggregates only.
4. Docs: rewrite the ARCHITECTURE.md **Pool collapse** row to the wording you approved and add the gap rule once; keep the `(planned)` status text accurate.

### Data Models / Contracts
```python

# metrics/pool.py

def usual_picks(team_drafts: pd.DataFrame, window_game_ids: set[str]) -> list[Row]: ...
def usable_games(games: pd.DataFrame) -> pd.DataFrame: ...
def locked_before(drafts: pd.DataFrame, games: pd.DataFrame) -> dict[str, set[str]]: ...

# metrics/fearless.py

def team_fearless_metrics(games, drafts, team_id: str, window: str) -> dict:
    # {team_id, team_name, window, n_games, usual_picks: [Row], usual_picks_n: int,
    #  excluded_games: int, excluded_series: int,
    #  by_game: [{game_number: 1..5, series_n: int,
    #             locked_share_of_usual: float | None,
    #             top_fallbacks: list[Row] | None}]}
```

### Architecture Diagram
```mermaid
graph LR
  G[games table] --> W[last_n_games window]
  G --> U[pool.usable_games]
  D[drafts table] --> UP[pool.usual_picks]
  D --> L[pool.locked_before]
  W --> UP
  W --> F[fearless.team_fearless_metrics]
  U --> F
  UP --> F
  L --> F
  F --> B6[B6 bridge reuses pool.py]
```

### Risks
- **Gap rule trims samples** on teams with many dropped games; `excluded_games` and `series_n` make that visible.
- **Bo5 game 5 samples are small** (`series_n` often under 5), so the null rule matters; the UI (C4) greys them.
- **Real-data checks** (game 1 share is 0, average share non-decreasing) are run by you with the CLI; I only run `pytest` on invented data.

# Testing

### Validation Approach
Hand-built DataFrames in new `tests/test_pool.py` and `tests/test_fearless_metrics.py`, hand-counted like `test_draft_metrics.py`. Then run `pytest` and `bash scripts/check_no_data.sh`. You run the CLI on real data for Cloud9 Kia, T1 and G2 and paste the aggregates.

### Key Scenarios
- A Bo3 with known picks: game 1 share 0, game 2 and game 3 shares hand-computed, fallbacks from games with 2+ locked usual picks.
- A Bo5 across 5+ series: `series_n` per game number, values non-null at `series_n >= 5`.
- Locks come from both teams' picks, not bans.
- Windows: `last_10` keeps usual picks from the window only, while locks use the whole series.

### Edge Cases
- Series with Game 1 and Game 3 but no Game 2: Game 3 excluded, counted in `excluded_games` and `excluded_series`, not in `series_n`.
- Team with 7 distinct picks: share divides by 7, `usual_picks_n = 7`.
- `series_n` of 4 vs 5 at the same game number: null vs value; game 1 follows the same rule.
- `series_n >= 5` but no game with 2+ locked: `top_fallbacks == []`.
- Tie at rank 10 broken by count, then name; window under 5 games gives no usual picks.
- Null `series_id`/`game_number`, null champion, unknown team (zero games, nulls); output is JSON-safe with no ids.

### Test Changes
New `tests/test_pool.py` (`usual_picks`, `usable_games`, `locked_before`) and `tests/test_fearless_metrics.py`. No existing tests change.

# Delivery Steps

### ✓ Step 1: Add shared pool helpers and the MIN_SERIES constant
`metrics/pool.py` provides usual picks, the gap rule and per-game locked sets, tested and ready for B2 and B6.

- Add `MIN_SERIES = 5` to `constants.py`.
- Create `metrics/pool.py` with `usual_picks` (top `TOP_K` by games picked, ties by name, empty under 5 window games), `usable_games` (consecutive game numbers from 1, null series or number excluded) and `locked_before` (picks of both teams in earlier games of the series).
- Reuse `_games_per_champion` and `_top_rows` from `metrics/draft.py` without changing it.
- Add `tests/test_pool.py`: tie-break at rank 10, short window, a series with Game 1 and Game 3 but no Game 2, bans not locking, null champions.

### ✓ Step 2: Implement team_fearless_metrics in metrics/fearless.py
`team_fearless_metrics` returns, per game number 1 to 5, `series_n`, `locked_share_of_usual` and `top_fallbacks` with the agreed null rule.

- Build the team window with `last_n_games`, the usual picks from the window, and the usable window games.
- For each game number compute `series_n`, the mean of locked usual picks divided by `usual_picks_n`, and the top 5 fallbacks over games with 2 or more locked usual picks.
- Set share and fallbacks to `None` when `series_n < 5` (game 1 included); empty list when no game qualifies.
- Output `usual_picks`, `usual_picks_n`, `excluded_games`, `excluded_series`, `team_name`, window and `n_games`.
- Add `tests/test_fearless_metrics.py`: hand-counted Bo3 and Bo5 cases, a 7-pick team, `series_n` 4 vs 5, game 1 share 0, windows, unknown team, JSON-safe output with no ids.

### ✓ Step 3: Add aggregate-only CLI and update ARCHITECTURE.md
You can run the metric on real data and the docs match the approved definition.

- Add `print_report` and `main` in `fearless.py` (`--team`, `--window`, `--cache`), reusing `load_tables` and `find_team_id`; print aggregates only, with `n` next to each value and `n < 5` marked.
- Add a test that the report prints no ids.
- Update the ARCHITECTURE.md Pool collapse row to the wording you approved and state the gap rule once.
- Run `pytest` and `bash scripts/check_no_data.sh` and report the results.
- After you run the CLI on real data and confirm, tick B2 in `BACKLOG.md` (and `TASKS.md` if it has an item), suggest two `BUILD_LOG.md` lines and name B3 as the next task.