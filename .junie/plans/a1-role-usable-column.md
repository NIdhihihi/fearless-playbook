---
sessionId: session-261212-173348-m6s8
---

# Requirements

### Overview & Goals
BACKLOG task **A1: Role decision and wiring**. Add a `role_usable` flag to the `roles` table, so later metrics (B1 player pools) only show a player's role (top, jungle, mid, bot, support) when we trust it. Check 9 must print the share of usable rows.

No code is changed until you approve this plan.

### Plain-language terms used here
- **Role:** a player's position on the team. Top, jungle, mid, bot (the damage dealer) and support. The **jungler** roams the neutral monsters between lanes.
- **Roster order:** the order the data file lists the five players. In some tournaments it matches roles (top first, support last). In others it is shuffled. Games where it matches are called **ordered**.
- **`slot_order` rows:** ordered games. The role is simply the roster position, so we trust it.
- **Inferred rows:** shuffled games. We guess each player's role from which champions they played and their history. **Confidence** says how clear-cut the guess was: `high`, `medium` or `low`.
- **Held-out accuracy (Check 11):** we hide the roles of known (ordered) games, guess them, and count how often the guess is right. It is a test of the guesser.

### Scope
**In scope**
- New boolean column `roles.role_usable`: True when `role_method == 'slot_order'` or `role_confidence == 'high'`, else False.
- A gate: if Check 11 team accuracy is below 90% or jungle accuracy is below 95%, every inferred row becomes False and only `slot_order` rows stay usable.
- Check 9 prints the share of usable role rows.
- Document the rule and the measured accuracy in `ARCHITECTURE.md`.
- Tests with invented data.

**Out of scope**
- Changing `HIGH_MARGIN` or `MEDIUM_MARGIN`. Check 11 suggests 1.43 for both against the current 3.0 and 1.0, but the rules say not to change a threshold without asking.
- Any metric or app code that uses `role_usable` (that is B1 and C3).
- Re-running Check 11 inside the cache build.

### Decision from your numbers (gate passes)
| Gate | Measured | Needed | Result |
|---|---|---|---|
| Team accuracy (all 5 roles right), 11a | 97.4% (1,402 game-teams) | at least 90% | pass |
| Jungle accuracy, 11d | 98.9% (1,402 players) | at least 95% | pass |

So inferred `high` rows stay usable. From your extract output the expected result is 1,402 `slot_order` plus 1,987 inferred `high` game-teams usable, and 5 game-teams (4 `medium`, 1 `low`) not usable. That is 3,389 of 3,394 game-teams, about **99.9%** usable. 11c shows `medium` rows are only 65% accurate (n = 4, too few to judge), so excluding them is right.

### Acceptance
`pytest` passes, the cache rebuilds, and Check 9 prints the usable share.

# Technical Design

### Current Implementation
- `roles.py::assign_roles(roles, games, series)` returns the roles table with columns `game_id, team_id, player_id, slot, champion, role, role_method, role_confidence, role_by_slot, jungle_verified` plus the margins. Ordered game-teams get `role_method = 'slot_order'` and null confidence. Inferred ones get `inferred_series` or `inferred_game` with `high`, `medium` or `low`. Game-teams that cannot be assigned have null role fields.
- `extract.py::build_cache` calls `assign_roles` and writes the table. `role_report` prints the method and confidence cross-table.
- `checks.py::check_role_consistency` (Check 9) uses `by_role`, which drops null-role game-teams, and prints 9a to 9d. It has no usable-share line.
- `tests/test_roles.py` asserts the exact column list of `assign_roles` (`test_assign_roles_ordered_unchanged_and_shuffled_series_inferred`), so it must be updated.

### Key Decisions
1. **Where the gate lives.** Keep the gate as constants in `roles.py` (`MIN_TEAM_ACC = 90.0`, `MIN_JUNGLE_ACC = 95.0`) plus a switch `INFERRED_ROLES_USABLE: bool = True`, set from the recorded Check 11 result. Rationale: Check 11 needs a 5-fold validation run, and `checks.py` imports `roles.py`, so calling it from the cache build would invert the layering and slow the build. If Check 11 is ever re-run and fails, flip the switch and rebuild.
2. **`role_usable` is never null.** Rows with a null role (incomplete rosters, 5 game-teams or fewer) get False, so later code can filter with a plain boolean.
3. **Row-level share.** Check 9 reports the share of roles rows (players), and also the breakdown by `role_method` and `role_confidence`.

### Proposed Changes
- `roles.py`
  - Add the constants above.
  - Add a small pure function `role_usable(method, confidence, inferred_ok) -> bool` (vectorised with pandas): True when `method == 'slot_order'`, or when `inferred_ok` and `confidence == 'high'`.
  - In `assign_roles`, add `role_usable` right after `role_confidence` in the output columns. Add `inferred_roles_usable` as a parameter that defaults to the constant, so tests can pass False.
  - Extend `role_report` with a `usable role rows: X of Y (Z%)` line, so the cache build also prints it.
- `checks.py`
  - In `check_role_consistency`, read `role_usable` from the roles table and print `usable role rows: X of Y (Z%)` with the split by method and confidence. If the column is missing (old cache), print the rebuild hint, as the other checks do.
  - Leave `by_role` unchanged.
- `ARCHITECTURE.md`
  - Add `role_usable` to the `roles` table row.
  - Add a short paragraph with the rule, the gate, the measured accuracy (team 97.4%, jungle 98.9%, 1,402 game-teams, 5-fold by series) and a note that this accuracy is optimistic, as Check 11 says.
  - Leave the `HIGH_MARGIN` and `MEDIUM_MARGIN` provisional note as it is.
- `BUILD_LOG.md`: two lines suggested at the end (not written unless you say so). I will also remove nothing else.

### Risks
- **Optimistic accuracy.** The test games are ordered, so they have clear champion evidence. Game-teams with a team that has only 1 game in the series scored 88.4% team accuracy (11b), under the 90% line. The overall number passes, but the weakest slice does not. Documented, not gated.
- **Provisional margin thresholds.** `high` currently means margin of at least 3.0. Check 11 suggests this could be looser (1.43), but only 4 game-teams sit between 1.43 and 3.0, so the usable share barely moves. Left for your decision.
- **Old caches.** A cache built before this change has no `role_usable`; Check 9 must say to rebuild instead of crashing.

# Testing

### Validation Approach
All tests use the invented data in `tests/test_roles.py` (`_mixed_world`) and `tests/test_checks.py`. No real data is read.

### Test Changes
- Update the column list assertion in `test_assign_roles_ordered_unchanged_and_shuffled_series_inferred` and assert: ordered rows have `role_usable` True, scrambled `high` rows True.
- New test: with `inferred_roles_usable=False`, only `slot_order` rows are True.
- New test for `role_usable` itself: `slot_order` True; `high` True; `medium` and `low` False; null method False; never null.
- Incomplete team (`short` game-team): `role_usable` False.
- `role_report`: contains the usable-share line with correct counts.
- `test_checks.py`: Check 9 prints the usable-share line on an invented roles table, and prints the rebuild hint when the column is missing.

### Commands to run
- `pytest`
- `bash scripts/check_no_data.sh` (must print OK)
- You rebuild the cache (`python -m fearless_playbook.extract`) and run `python -m fearless_playbook.checks --teams "Cloud9 Kia" "T1" "G2 Esports"`. Expect about 99.9% usable.

# Delivery Steps

### ✓ Step 1: Add role_usable column and gate in roles.py
`assign_roles` returns a non-null boolean `role_usable` column and `role_report` prints the usable share.

- Add `MIN_TEAM_ACC`, `MIN_JUNGLE_ACC` and `INFERRED_ROLES_USABLE` constants to `src/fearless_playbook/roles.py`.
- Add a small pure helper that returns True for `slot_order` rows, or for `high` rows when the inferred switch is on; null roles give False.
- Add `role_usable` after `role_confidence` in the `assign_roles` output, with an `inferred_roles_usable` parameter.
- Add a `usable role rows: X of Y (Z%)` line to `role_report`.
- Update `tests/test_roles.py`: new column list, usable per method and confidence, gate switched off, incomplete team, report line.

### ✓ Step 2: Print usable share in Check 9
Check 9 prints the share of usable role rows, split by method and confidence, and handles old caches.

- Update `check_role_consistency` in `src/fearless_playbook/checks.py` to read `role_usable` and print the usable-share lines before 9a.
- If the column is missing, print the rebuild hint instead of failing.
- Add tests in `tests/test_checks.py` for both cases using invented roles tables.

### ✓ Step 3: Document the rule and accuracy in ARCHITECTURE.md, then verify
The rule, the gate and the measured accuracy are written down, and the test and data-safety commands pass.

- Add `role_usable` to the `roles` table row in `ARCHITECTURE.md`.
- Add a short paragraph: the rule, the 90% team and 95% jungle gate, the measured 97.4% and 98.9%, and the optimism caveat plus the 88.4% one-game-series slice.
- Run `pytest` and `bash scripts/check_no_data.sh` and report both results.
- Ask you to rebuild the cache and run Check 9 yourself to confirm the usable share (expected about 99.9%).
- Finish with two suggested `BUILD_LOG.md` lines, name A2 (skip, already merged) and A3 as next, and prompt you to start a new session for A3.