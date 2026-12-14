---
sessionId: session-261214-190244-h3k8
---

# Requirements

### Overview & Goals
BACKLOG **B6** adds `src/fearless_playbook/metrics/bridge.py`. For one team and one window (`all`, `last_20`, `last_10`) it answers: *when the draft situation changes, does the way the team plays change?* Output is plain Python dicts (no UI, no snapshot yet). Every result carries `n`, an interval, a confidence label and the same difference for the whole league.

### League of Legends terms in plain language
| Term | Meaning |
|---|---|
| **Fearless draft** | In a Bo3/Bo5 series, a champion picked by *either* team in one game is locked for the rest of the series. Pools shrink as the series goes on. |
| **Usual picks** | The team's 10 most-picked champions inside the window (`TOP_K`). |
| **Denial** | At the start of game n, how many of the team's usual picks are already locked. 0 = full comfort pool, 3 = the team has lost three favourites. |
| **Game 1 vs Game 2+** | Game 1 has no locked champions; later games do. |
| **Side (blue/red)** | Starting corner of the map; blue picks first in the draft, red gets the last pick. |
| **First drake / first tower** | The team that kills the first dragon (neutral monster) or destroys the first tower (defensive building). Early objectives; getting them first is a sign of early-game control. |
| **Kills / towers / gold lead at 15:00** | The team's count minus the opponent's at 15 minutes of game time; gold lead is total team gold. |
| **Median** | The middle value; not pulled by one very long or short game. |
| **Interval** | The range the true difference plausibly lies in (95%). If it excludes 0, the difference is unlikely to be chance. |

### Scope
**In:** `metrics/bridge.py`; the outcome list in `constants.py`; a small aggregate-only CLI; tests with invented data; doc updates in `ARCHITECTURE.md` (bridge section), `BACKLOG.md` (B6 done), `.junie/AGENTS.md` layout.

**Out:** snapshot writing (B7), Streamlit cards and plain-language sentences (C6), changes to `stats.py`, `macro.py`, `pool.py`, extractor or cache schema, any other metric definition or threshold.

### Functional Requirements
1. **Fearless denial (primary).** Use only usable games with `game_number >= 2` (gap rule from `pool.usable_games`). Game 1 is excluded because it always has denial 0, which would confound denial with game number. Usual picks come from the team's window via `pool.usual_picks`. Groups: `low` = 0 or 1 usual picks locked, `high` = 2 or more. No third level. If either group has fewer than `MIN_N` (8) games, return `not_enough_data` with both counts and no difference or interval. Output also includes `denial_counts`: games at each denial count (0, 1, 2, 3, 4 or more) next to the low/high split, so the split can be checked.
2. **Game 1 vs Game 2+** and **Blue vs Red side**, same outcomes.
3. **Outcomes** for conditions 1 to 3: first-drake rate, median first-drake time, first-tower rate, median first-tower time, kills lead at 15:00, towers lead at 15:00, gold lead at 15:00 (B4 passed), game length median, win rate. Definitions are exactly B3's (what rates divide by, what time medians cover); `bridge.py` reuses B3 helpers and does not recompute them.
4. **Exploratory champion cards.** For each usual pick: games with the champion vs without, for first-drake rate, win rate and game length median. Label capped at `suggestive`, `exploratory = true`.
5. **Result shape:** `condition`, `outcome`, `value_a`, `value_b`, `n_a`, `n_b`, `diff`, `ci_low`, `ci_high`, `label`, `league_diff`. Team-level `n_comparisons` (outcomes x conditions evaluated, plus the champion comparisons), also carried on each exploratory result.
6. **Lead outcomes** (kills, towers, gold) use the median per-game lead with `bootstrap_median_diff` (no new stats helper). Each also carries `share_zero_a`, `share_zero_b` (share of games with lead exactly 0) and `interval_degenerate` (`ci_low == ci_high`).
7. **League baseline.** `league_diff` is the same difference over all teams' games, each team-game classified by that team's own usual picks.
8. After a run the CLI prints aggregates only: per lead outcome, the share of results with a degenerate interval and the share labelled strong or suggestive.

### Non-Functional Requirements
- Associations, not causes; no per-game rows, ids or event lists in output (snapshot-safe).
- Small pure functions; every number has its `n`; intervals and labels come from `stats.py`, never recomputed.
- Done when `pytest` and `bash scripts/check_no_data.sh` pass; the user runs the real-data check for Cloud9 Kia, T1 and G2 Esports (at least one strong or suggestive result per team, or an honest `not_enough_data`).

# Technical Design

### Current Implementation
- `metrics/pool.py`: `usual_picks(team_drafts, window_ids)`, `usable_games(games)`, `locked_before(drafts, games)` (built in B2 for B6).
- `metrics/macro.py`: `team_games` (one row per game-team: `won`, `length_s`, `opponent_id`), `first_taker` (tie = nobody), `lead_at`, `gold_lead_at`, `_median`/`_first_metric` semantics, `league_macro` pooling.
- `stats.py`: `newcombe_diff` (rates), `bootstrap_median_diff` (medians, seed 42), `label(n1, n2, ci_low, ci_high)` (never `strong` below 15 per side; 8-14 is always `suggestive`).
- `draft.py`: `find_team_id`, `load_tables`, `_sides` (team side from `team1_side`/`team2_side`). `windows.last_n_games` gives the window.
- `constants.py` holds `MIN_N`, `STRONG_N`, `TOP_K`, `MIN_SERIES`.

### Key Decisions
- **One per-game outcome table, many splits.** Build one row per game-team with columns for every outcome plus condition flags (`denial`, `is_game1`, `side`, `has_<champion>`). Each condition is then just a boolean split of this table, so all conditions and the league baseline share one code path.
- **Reuse B3 pieces, do not edit macro.py.** The outcome table is built from `team_games`, `first_taker`, `lead_at`, `gold_lead_at`. A test asserts that a group over the whole window reproduces `macro_metrics` values, so the two cannot drift.
- **Rates** use `newcombe_diff`; **medians** (times, game length, leads) use `bootstrap_median_diff`. For a time median, `n` is the number of games where the team took the objective first (B3's `n_median`).
- **Label** from `stats.label(n_a, n_b, ci_low, ci_high)`; exploratory results cap `strong` to `suggestive`. `not_enough_data` results carry counts and `diff`/interval = None.
- **League baseline** pools every team-game; each is classified by its own team's usual picks computed in the same window name.

### Data Models / Contracts
```python
OUTCOMES: tuple[str, ...]  # constants.py: first_drake, first_drake_time, first_tower, first_tower_time,
                           # kills_lead_15, towers_lead_15, gold_lead_15, game_length, win_rate

def team_bridge(games, drafts, events, team_id, window, team_nw=None) -> dict:
    # {team_id, team_name, window, n_games, usual_picks_n, n_comparisons,
    #  denial: {low_n, high_n, denial_counts: {0,1,2,3,'4+'}, results: [Result]},
    #  game_number: {...}, side: {...}, champions: [Result]}

def league_bridge(games, drafts, events, window, team_nw=None) -> dict   # baseline diffs
```
`Result` = `{condition, outcome, value_a, value_b, n_a, n_b, diff, ci_low, ci_high, label, league_diff}` plus `share_zero_a/b`, `interval_degenerate` on lead outcomes and `exploratory`, `n_comparisons`, `champion` on cards.
Group `a`: low denial, Game 1, blue, with-champion; `b` is the other group; `diff = a - b`.

### Architecture Diagram
```mermaid
graph LR
  G[games drafts events team_nw] --> P[pool.py usual picks locked usable]
  G --> M[macro.py team_games first_taker leads]
  P --> B[bridge.py]
  M --> B
  S[stats.py newcombe bootstrap label] --> B
  B --> T[team_bridge]
  B --> L[league_bridge]
```

### Risks
- **Degenerate lead intervals:** leads are small integers, so medians repeat and the bootstrap interval can collapse (`ci_low == ci_high`); hence the extra flags and the printed share.
- **Many comparisons:** with 9 outcomes x 3 conditions plus up to 30 champion cards, some differences are chance; the exploratory cap and `n_comparisons` address this.
- **Short pools:** a window with fewer than 5 games has no usual picks, so denial is `not_enough_data`.
- **Confounding:** denial correlates with series length and opponent; wording stays associational (C6).

# Open Points

### Flagged ambiguities (assumptions I will use unless you object)
1. **Your last answer was cut off** after "...number of conditions evaluated for that team, plus the". I assume it continues "...exploratory champion comparisons", so `n_comparisons` = 9 outcomes x 3 conditions + 3 x number of usual picks.
2. **Sign of the difference.** You said `a` = low or condition-true group. For denial that makes `diff = low - high`, so a negative diff means the team does better under high denial. The card wording in C6 must respect this. Tell me if you prefer `high - low`.
3. **League window for usual picks.** I assume the league baseline for window `last_20` uses each team's own last 20 games (and its usual picks from them); for `all`, all games.
4. **Game 1 vs 2+ and side use all window games**, not only usable ones; only denial uses the gap rule. Game-number split needs `game_number`; games without it are skipped.
5. **Exploratory cards:** with = the team picked the champion in that game; without = all other window games (game 1 included).
6. **Degenerate-interval report:** I assume shares are taken over results that have an interval, across all teams and the three windows, per lead outcome. Real-data run is yours.
7. **Docs vs code:** ARCHITECTURE.md bridge section is updated as you directed (two groups, Game 1 excluded and why, new outcome list, B3 definition line, `Planned` status to `built`).

# Testing

### Validation Approach
Pytest with invented games, drafts and events (pattern of `tests/test_macro.py`, `tests/test_fearless_metrics.py`, `tests/synth.py`); no real data. New file `tests/test_bridge.py`.

### Key Scenarios
- A hand-computed Bo3/Bo5 where denial counts per game are known: low/high membership, `denial_counts` buckets (incl. 4+), game 1 excluded.
- Gap rule: a game after a missing game number is not in either denial group.
- Hand-checked rate diff and interval (via `newcombe_diff`) and a median diff for one outcome per type.
- Whole-window group reproduces `macro_metrics` values (first drake, first tower, game length, win rate, leads).
- League baseline: every result has `league_diff`; a two-team league where each team is classified by its own usual picks.
- Lead outcomes carry `share_zero_a/b` and `interval_degenerate` (true for a constructed all-identical case).
- Exploratory cards: `exploratory` true, label never `strong` even with 15+ games, `n_comparisons` correct.

### Edge Cases
- Either denial group under 8 games gives `not_enough_data`, counts present, no diff/interval.
- Unknown team, window under 5 games (no usual picks), missing winner, tied first objective, missing `team_nw`.
- CLI report prints no game ids.

### Test Changes
Add `tests/test_bridge.py`; no existing test changes expected. Run `pytest` and `bash scripts/check_no_data.sh`.

# Delivery Steps

### ✓ Step 1: Build the per-game outcome table and comparison engine
`bridge.py` can turn any boolean split of a team's games into labelled results for all outcomes.

- Add `OUTCOMES` to `constants.py`.
- In `metrics/bridge.py`, build one row per game-team with first drake, first tower (and times), kills/towers/gold lead at 15:00, game length and win, reusing `team_games`, `first_taker`, `lead_at`, `gold_lead_at` from `macro.py`.
- Add a generic `compare(table, mask_a, outcome)` that uses `newcombe_diff` for rates and `bootstrap_median_diff` for medians, applies `stats.label`, returns `not_enough_data` with counts only when a side is under `MIN_N`, and adds `share_zero_a/b` and `interval_degenerate` for lead outcomes.
- Tests in `tests/test_bridge.py`: hand-computed rate and median diffs, and a check that a whole-window group matches `macro_metrics`.

### ✓ Step 2: Add the Fearless denial condition with denial counts
`team_bridge` returns the primary low vs high denial comparison for games 2+ with a visible denial-count breakdown.

- Classify usable games with `game_number >= 2` using `pool.usual_picks`, `pool.usable_games` and `pool.locked_before`; low = 0 or 1 locked, high = 2 or more.
- Return `denial_counts` (0, 1, 2, 3, 4+) and the low/high game counts next to the results.
- Return `not_enough_data` with both counts when either group has fewer than 8 games or the window has no usual picks.
- Tests: Bo3/Bo5 invented series, the gap rule, game 1 excluded, thin-group case.

### ✓ Step 3: Add Game 1 vs Game 2+, side and the league baseline
Every condition result carries `league_diff` computed from all teams.

- Add the Game 1 vs 2+ split and the Blue vs Red split (side from `team1_side`/`team2_side`, as in `draft._sides`).
- Add `league_bridge`: pool every team-game, classify each by its own team's usual picks within the same window, compute the same differences, and attach them as `league_diff` in `team_bridge`.
- Tests: two-team league with different usual picks, league diff present on every result.

### ✓ Step 4: Add exploratory champion cards and n_comparisons
Each usual pick gets a with/without comparison for first-drake rate, win rate and game length median, capped at `suggestive`.

- Split the window games by whether the team picked the champion; compute the three outcomes through the shared engine.
- Set `exploratory = true`, cap `strong` to `suggestive`, and add team-level `n_comparisons` (also carried on each card).
- Tests: a 15+ game split never labelled `strong`, correct `n_comparisons`, champion with fewer than 8 games on a side.

### ✓ Step 5: Add CLI report, docs and full verification
The bridge is runnable on real data by the user and documented; tests and data-safety check pass.

- Add `main()` CLI (`--team`, `--window`, aggregates only) printing the denial counts, results and, per lead outcome, the share of degenerate intervals and the share strong or suggestive.
- Update the ARCHITECTURE.md bridge section (two groups, why Game 1 is excluded, new outcome list, B3 definition line, status built), mark B6 done in `BACKLOG.md`, update the layout line in `.junie/AGENTS.md`.
- Run `pytest` and `bash scripts/check_no_data.sh`; report results, then suggest two `BUILD_LOG.md` lines and name B7 as the next task.