---
sessionId: session-261214-175202-1kp2
---

# Requirements

### Overview
BACKLOG B3 adds `src/fearless_playbook/metrics/macro.py`. For a team and window (`all`, `last_20`, `last_10`) and for a league baseline (all teams, all games) it returns plain dicts describing how the team plays the map. Every number carries `n`. Medians are shown only when `n >= MIN_N` (8).

### Game terms in plain language
- **Macro**: the big-picture, map-wide play (objectives, tempo), as opposed to draft.
- **Drake (dragon)**: a neutral monster. Killing it gives the team permanent buffs.
- **Herald**: a neutral monster that helps break towers early.
- **Void grubs**: small neutral monsters in the early game. Killing them gives bonuses.
- **Baron**: the strongest neutral monster, killed late for a big team boost.
- **Tower**: a defensive structure. Destroying towers opens the map.
- **First X**: the team that takes that objective before the opponent.
- **Lead at 15:00**: the team's count minus the opponent's count of kills or towers by 900 s. It is an early-game strength measure.
- **clock_s**: seconds on the in-game clock.

### Metrics (from BACKLOG B3)
- First drake, herald, tower and kill: rate the team took it first, plus median `clock_s` over the games where the team took it.
- Void grubs per game (mean), Baron first rate, game length median, win rate.
- Kills and towers lead at 15:00 (`clock_s <= 900`), mean and median.
- Out of scope: gold lead (B4), intervals and labels (B5), bridge (B6), snapshot (B7), UI, extractor or schema changes, any change to a definition or threshold.

### Ambiguities to settle before coding
1. **Grubs**: the ARCHITECTURE.md table lists a 'first grub' row, but BACKLOG asks only for grubs per game. Proposal: follow BACKLOG (mean per game) and do not add first grub.
2. **Objective priority** row in ARCHITECTURE.md is not in B3. Proposal: leave it out.
3. **Events with no team** (`team_id` null) and the generic dragon event with no subtype: proposal is to skip null-team events and count dragons by kind only.
4. **Elder drake** is a separate kind. Proposal: exclude it from first drake.
5. **Ties** at the same `clock_s`: proposal is that no team counts as first. Alternative is lowest sequence. Please choose.
6. **Rate denominator**: games in the window where the objective happened at all, or all games? Proposal: all games in the window, so the rate is `first / n_games`. For the median, `n` is the number of games where the team took it.
7. **Baron first rate** may be small. Proposal: report it with its `n` and let the existing MIN_N rule grey it out.
8. **Kills lead**: whether 'kill' events include only champion kills (not monsters). Proposal: champion kills only. I need to confirm the kind name in `extract.py` `EVENT_KINDS`.
9. **League baseline** definition: per team-game pooled over all teams. Because every game has two teams, the baseline first-X rate is about 50%. Please confirm that is wanted.
10. **Win rate**: it needs the winner column in `games`, which I still need to confirm by reading `extract.py`.

### Done when
Tests on an invented game pass, and medians are null below `MIN_N`.

# Technical Design

### Current Implementation
- `events` table has `game_id`, `clock_s`, `kind` (dragon, herald, grub, scuttler, elder and more), `subtype`, `team_id`, `player_id`. Defined in `extract.py` (`EVENT_KINDS`).
- `constants.py` has `MIN_N=8`, `STRONG_N=15`, `TOP_K=10`.
- `windows.py` provides a team's last N games. `metrics/draft.py` and `metrics/fearless.py` are the pattern to copy: pure functions over DataFrames, plus an aggregate-only CLI.

### Proposed Changes
- Add `metrics/macro.py`.
  - `first_taker(events, kind)` gives one row per game with the team that took the objective first and its `clock_s`. This is a pure function.
  - `team_macro(con, team_id, window)` and `league_macro(con)` build per-game rows and call the shared aggregators.
  - `lead_at(events, kinds, 900)` gives team minus opponent counts.
  - Output shape: `{metric: {value, median_s, n}}`. A median is `None` when `n < MIN_N`.
- Add an aggregate-only CLI as in `draft.py` (`python -m fearless_playbook.metrics.macro --team ...`). It prints no per-game rows.
- Add `tests/test_macro.py` using `tests/synth.py` with an invented game. Cover a tie, a missing objective, a thin sample and the 900 s boundary.
- Update the ARCHITECTURE.md macro rows once to match the approved wording. Do not change any definition without approval.

### Risks
- The dragon merge in the extractor may create duplicate events. I will rely on the already merged `dragon` kind.
- The code and ARCHITECTURE.md may disagree on a definition. If so I will stop and ask.

# Testing

### Validation
- `pytest` passes, including the new `tests/test_macro.py` on the invented feed.
- `bash scripts/check_no_data.sh` prints OK.

### Scenarios
- Team takes first drake in 3 of 4 games, so the rate is 0.75 and the median uses only those 3 games.
- Lead at 15:00 ignores events after 900 s.
- `n < 8` gives a null median.
- League baseline is computed over all teams.

The user runs the CLI on real data and pastes the aggregate output.

# Delivery Steps

### ✓ Step 1: Implement macro metric functions in metrics/macro.py
Pure first-objective, count and lead functions exist and are tested on invented data.

- Add `first_taker` and `lead_at` helpers.
- Compute first rates, medians, grubs per game, Baron first rate, game length median and win rate.
- Null medians below `MIN_N`.
- Add tests in `tests/test_macro.py` for ties, missing objectives and the 900 s boundary.

### ✓ Step 2: Add team and league entry points, CLI and docs
A team and window, or the league baseline, returns a full macro dict through an aggregate-only CLI.

- Add `team_macro` and `league_macro` using `windows.py`.
- Add the aggregate-only CLI.
- Test windows and the baseline.
- Update the ARCHITECTURE.md macro rows once.
- Run `pytest` and `bash scripts/check_no_data.sh`.
- Suggest `BUILD_LOG.md` lines and name B4 as next.