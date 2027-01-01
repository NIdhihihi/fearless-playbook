# Methodology: Fearless Playbook

This document describes how Fearless Playbook turns local GRID League of Legends match feeds into verified, aggregate-only coaching insights, along with the current data limits.

## 1. Data pipeline and cleaning

Raw `.jsonl.zst` GRID feeds stay outside the repository (`STL_DATA_DIR`) and are streamed locally into a git-ignored DuckDB cache by `src/fearless_playbook/extract.py`:

- **Valid sessions and drafts:** invalid game sessions, aborted drafts (fewer than 10 picks), substitute roster slots (slot ≥ 5), and orphan draft/event rows are dropped. Full run: **1,698 → 1,697 clean games**, **728 series**, **3,394 game-teams**, **16,970 starter roster rows**.
- **Draft phases (`A2`):** 98.9% of kept games follow the standard 6 bans / 6 picks / 4 bans / 4 picks order; the rest miss a ban. Each action's `phase` (1 or 2) is assigned by pick position (phase 2 if at least 6 picks appear earlier in `seq`), never by counting bans.
- **Hard Fearless verification:** across all 20 events, own-pick and opponent-pick repeats are both 0%. A champion picked by either team is locked for the rest of the series.
- **Chronological ordering (`A3`):** every kept game receives a global `game_order` integer ordered by `started_at` from `meta/games.csv` (all 1,697 kept games had `started_at`; 0 fell back to `scheduled_start` or numeric `series_id`).
- **Event merging:** typed drake and generic dragon events are merged into one `dragon` kind with the drake type preserved.
- **Team net worth spike (`B4`):** `team_nw` samples `games[current].teams[].netWorth` at 600, 900, and 1,200 s. Coverage at 900 s (15:00) is **100%** (1,697 / 1,697 games), all non-zero and changing from 600 s, passing the ≥ 95% gate. So `gold_lead_15` is included alongside `kills_lead_15`.

## 2. Role assignment and validation (`A1`)

Roster slot order (`0` top, `1` jungle, `2` mid, `3` bot, `4` support) is trusted only in ordered game-teams (**1,402 of 3,394 game-teams**). For the remaining game-teams, `src/fearless_playbook/roles.py` infers roles from champions and player history, assigning `role_method` (`slot_order`, `inferred_series`, `inferred_game`) and `role_confidence` (`high`, `medium`, `low`).

- **Usability gate:** `role_usable` is `True` for `slot_order` rows and for inferred rows with `high` confidence only when 5-fold cross-validation by series (Check 11) reaches **≥ 90% team accuracy** (all five roles right) and **≥ 95% jungle accuracy**.
- **Measured result:** team accuracy **97.4%** (1,402 game-teams), jungle accuracy **98.9%** (1,402 players) — gate passed and recorded as `INFERRED_ROLES_USABLE = True`.
- **Real cache coverage:** **16,945 of 16,970** role rows usable (99.9%); the 5 unusable game-teams are 4 `medium` and 1 `low`.
- **Thresholds:** `HIGH_MARGIN = 3.0` and `MEDIUM_MARGIN = 1.0` were kept rather than lowered to Check 11's smallest held-out margin (1.43).
- **Optimism caveat:** held-out games are ordered game-teams with strong champion evidence, and one-game series scored **88.4%** team accuracy (below 90%; documented, not gated). `medium` rows scored 65% per player / 25% per team (1 of 4 game-teams), too few to trust.

## 3. Core metrics

All metrics are pure Python functions on DataFrames using shared constants from `src/fearless_playbook/constants.py` (`MIN_N = 8`, `STRONG_N = 15`, `TOP_K = 10`, `MIN_SERIES = 5`, `TABLE_ROWS = 15`).

- **Draft (`metrics/draft.py`):** ban rates (phase 1 and 2), pick rates (overall, blue, red), first-pick share, and per-player pools keyed by `player_id` internally and output by public `player_name` only.
- **Fearless pool collapse (`metrics/fearless.py`):** for game numbers 1–5, measures the mean share of the team's 10 usual picks (in the selected window) already locked by earlier games of the series. Games after a missing game number are excluded (`pool.py` gap rule). Values require `series_n >= 5`.
- **Macro fingerprint (`metrics/macro.py`):** first drake, herald, tower, and kill (rate + median `clock_s` when taken first; ties in the same second count for neither team), mean Void grubs, Baron first rate, game length median, win rate, `kills_lead_15` / `gold_lead_15`, and **objective priority** (average per-game share of decided first dragon, Herald, Void Grubs, and first tower races won by 900 s). League baseline pools every team-game (two per game), so rates are ~50% by construction.
- **Series board (`metrics/series_board.py`, `D1`):** takes prior game picks (Games 1–4) and the team's usual picks, returning the sorted locked set, remaining usual picks, and suggested bans ranked by pick rate (ties: count, name).

## 4. The bridge and statistical intervals

`metrics/bridge.py` tests how a team's macro profile changes across draft conditions, always comparing against the same split computed league-wide:

- **Primary — Fearless denial:** Games 2+ only (Game 1 is excluded because denial is always 0, which would confound denial with game number). Compares **low** (0–1 usual picks locked) vs **high** (2+ locked).
- **Secondary:** Game 1 vs Game 2+; Blue side vs Red side.
- **Exploratory champion splits:** for each usual pick (with vs without on first-drake rate, win rate, game length). Always marked exploratory, never labelled `Strong`, and accompanied by `n_comparisons`.

Statistical helpers live in `src/fearless_playbook/stats.py`:

| Statistic | Method |
|---|---|
| Single rate interval | 95% Wilson score interval |
| Rate difference interval | 95% Newcombe interval (built from Wilson bounds) |
| Median difference interval | Percentile bootstrap, **2,000 resamples**, fixed **seed 42** |
| Confidence label (`label`) | **`Strong`**: `n_a >= 15` and `n_b >= 15` and 95% CI excludes 0. **`Suggestive`**: `n_a >= 8` and `n_b >= 8` and not Strong (note: `>= 15` with CI including 0 is displayed as *No clear difference*). **`Not enough data`**: `< 8` on either side. |

Lead outcomes also emit `share_zero_a`, `share_zero_b`, and `interval_degenerate` (flagging when small discrete leads produce a zero-width bootstrap interval).

## 5. Optional D4 models

- **Explainable win estimate (`metrics/win_estimate.py`):** pure-Python heuristic logistic model using fixed, explicit additive log-odds weights comparing 7 macro features (`first_drake`, `first_tower`, `first_herald`, `baron_first`, `objective_priority`, `gold_lead_15`, `kills_lead_15`) against the league baseline (base rate 50%). Features with `n < 8` or missing values are excluded and listed explicitly. Not fitted on hidden parameters and not a black box.
- **Anti-strat ban ranking (`metrics/anti_strat.py`):** ranks unlocked usual picks by `pick_rate + 0.5 * first_pick_share`.
- **Jungle route heatmap:** omitted because the committed snapshot intentionally excludes per-game coordinates and timestamps (`RULES.md`).

## 6. Snapshot privacy and safety

`src/fearless_playbook/snapshot.py` writes sorted-key aggregate JSON to `snapshot/` (`manifest.json`, `league.json`, `teams/<team_id>.json`). League/patch slices are slimmed to the `all` window without exploratory champion cards to stay well under the 15 MB limit (**46 files, 11.50 MB**).

`check_snapshot` fails and deletes output if it finds forbidden keys (`game_id`, `series_id`, `player_id`, `started_at`, `seq`, etc.), date strings other than `built_on`, lists longer than 10 plain values, non-JSON files, or total size > 15 MB. `scripts/check_no_data.sh` additionally scans the working tree, index, and git history.

## 7. Limitations

1. **Associations, not causes:** opponent strength, patch shifts, and side selection can confound any bridge difference.
2. **Small samples:** recent windows (`last_10`, `last_20`), league/patch slices, and high-denial Fearless states often fall below `MIN_N = 8` or `STRONG_N = 15`.
3. **No raw event replay in the app:** positional/timing visuals (like a jungle route heatmap) cannot be generated from the aggregate-only snapshot.
4. **Heuristic win estimate:** weights in `win_estimate.py` are illustrative and fixed, not empirically calibrated probabilities.
5. **Role-inference slice weakness:** single-game series achieved 88.4% team accuracy in Check 11, below the 90% overall gate.
6. **Draft baseline lines (`D3`):** the UI is wired for dashed league baseline lines on draft charts, which activate only once `snapshot/league.json` includes a `draft` block.
