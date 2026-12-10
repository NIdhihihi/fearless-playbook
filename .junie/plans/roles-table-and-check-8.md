---
sessionId: session-261210-195057-9tfp
---

# Requirements

### Overview & Goals
Roster order is only assumed to be role order (Check 3 found slot 1 takes 57% of jungle objectives). This change verifies the jungle slot per game-team from early scuttler kills, stores the result in a new `roles` cache table, and adds Check 8 to report how often the assumption holds and which champions each slot plays.

### In Scope
- `roles` table in the DuckDB cache: `game_id, team_id, player_id, slot, role_by_slot, jungle_verified`.
- `role_by_slot` from slot order: 0 top, 1 jungle, 2 mid, 3 bot, 4 support. Only jungle is verified; the rest are unverified labels.
- `jungle_verified` per game-team: scuttler kills by roster players with `clock_s < 600`.
  - True: slot 1 has the unique highest count.
  - False: another slot has the unique highest count.
  - Null: no scuttler events, or the top count is tied.
- Check 8 in `checks.py`: (a) share of game-teams that are True, False, null; (b) per slot 0 to 4, the 10 most picked champions with counts (aggregates only, no hardcoded lists).
- Tests on invented data for True, False and null. Docs update in `ARCHITECTURE.md`.

### Out of Scope
- Verifying top, mid, bot or support.
- Re-assigning slots when `jungle_verified` is False. The result is reported only.
- Changing any metric definition or threshold. No new dependency.

### Open points (the plan uses the stated default)
1. **Champion per slot is not available today (blocks 4b).** `drafts` has only `team_id` and `champion`. It has no player, so a pick cannot be tied to a roster slot. Default: extend `parse_feed` to also read each player's champion for the game from the series state, and store it as `champion` on `roles`. I cannot confirm the feed field from the repo and must not open the data. I'd assume something like `games[].teams[].players[].character.name` and make the synthetic feed match. Please tell me the real field, or point me to the schema. Check 8b will also print how many roles rows have a champion, so a wrong field shows up at once.
2. **Where `jungle_verified` lives.** Default: the game-team value is repeated on all 5 rows of the team, because the spec lists it as a column of every row. Check 8a counts game-teams, not rows. Alternative: only on the slot-1 row, null elsewhere. That would mix up 'null' with 'not applicable'.
3. **Boundary and window.** `clock_s < 600` is strict, so a kill at exactly 600 s does not count. Only kind `scuttler` counts (Top and Bot are already merged). Grub and herald are ignored, unlike Check 3.
4. **Players with zero kills.** Players with no scuttler events count 0. If slot 1 has 0 and another slot has a positive unique top, the result is False. If slot 1 is not the top but the top is tied between two other slots, the result is null (the spec says tied top gives null).
5. **Incomplete teams.** `rosters` is already limited to slots 0 to 4. A team with fewer than 5 players, or without slot 1, gets null.
6. **Source of the count.** Counts come from the cleaned `events` and `rosters` of kept games. The join is on `game_id` and `player_id`. Roster team wins over the event's `team_id`.
7. **Rebuild needed.** `roles` appears only after `python -m fearless_playbook.extract`. I cannot rebuild here (`STL_DATA_DIR` unset), so I cannot report real shares. The `ARCHITECTURE.md` finding 'Roles 57%' stays as is until you run Check 8.
8. **Slot semantics.** Slot is still file order (see the earlier cleaning plan). Check 8a measures whether that assumption holds.

### Functional Requirements
- `roles` has 5 rows per game-team with a full roster, only for kept games.
- Check 8a prints counts and percentages of True, False and null with the game-team total.
- Check 8b prints, for each slot 0 to 4, up to 10 rows of `champion, picks`, sorted by count then name for a stable order.
- Check 8 is called from `main()` after Check 7. If `roles` is missing, it prints a one-line message to rebuild the cache and does not crash.
- Output is aggregates only. This follows the data rules in `.junie/AGENTS.md`.

# Technical Design

### Current Implementation
- `extract.py` builds the cache. `parse_feed` returns drafts, events and lengths. `clean_rosters` adds `slot` (0 to 4, file order). `build_cache` assembles `tables` and calls `write_cache`, which writes every DataFrame in the dict. `events` rows have `kind='scuttler'`, `clock_s`, `player_id` and `game_id`.
- `checks.py` holds one function per check (`check_roles` is Check 3), each taking a read-only DuckDB connection. It prints `_title(n, ...)` plus tables. `main()` calls them in order. Check 3 already joins `events` to `rosters` on `game_id` and `player_id`.
- `tests/test_extract.py` tests pure DataFrame functions with invented data. There is no `tests/test_checks.py` yet.

### Key Decisions
- **Build `roles` in `extract.py`** as a pure function of the `rosters` and `events` DataFrames, then add it to `tables`. The cache is rebuilt there, `checks.py` is read-only, and the join logic can be tested without DuckDB.
- **Keep the verification rule in one function** and have Check 8 only read `roles`. Check 8 does not recompute it.
- **Check 8 splits into pure helpers** (`jungle_shares`, `top_champions_by_slot`) that take a DataFrame, plus a thin `check_roles_verified(con)` that loads `roles` and prints. This follows the existing split between logic and printing.
- **Plain pandas and DuckDB SQL only**, no new dependency.

### Data Models / Contracts
```python

# extract.py

ROLE_BY_SLOT = {0: "top", 1: "jungle", 2: "mid", 3: "bot", 4: "support"}
JUNGLE_SLOT = 1
EARLY_SECONDS = 600

def scuttler_counts(rosters, events) -> pd.DataFrame:
    """Per roster row: scuttler kills with clock_s < 600 (0 when none). Join on game_id + player_id."""

def verify_jungle(counts: pd.DataFrame) -> pd.Series:
    """Per (game_id, team_id): True / False / pd.NA from the slot with the unique top count.
    NA when all counts are 0 (no scuttler events), the top is tied, or slot 1 is missing."""

def build_roles(rosters, events) -> pd.DataFrame:
    """game_id, team_id, player_id, slot, role_by_slot, jungle_verified [, champion]."""
```
`jungle_verified` uses the pandas nullable `boolean` dtype so DuckDB stores a BOOLEAN with NULLs.

Algorithm in `verify_jungle`: group by game-team, take `max` of count, `n_top = (count == max).sum()`. If `max == 0` or `n_top > 1`, the result is NA. Otherwise it is `slot_of_top == 1`.

```python

# checks.py

def jungle_shares(roles: pd.DataFrame) -> pd.DataFrame:
    """One row per game-team (drop_duplicates on game_id, team_id): True/False/null counts and %."""
def top_champions_by_slot(roles: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """slot, champion, picks: top n per slot 0 to 4."""
def check_roles_verified(con) -> None:  # Check 8
```
Champion column for 8b: see open point 1. Needs a small addition in `parse_feed` (a per-game `{player_id: champion}` mapping returned next to `lengths`) and in `parse_series`. This changes the return arity of `parse_feed`, so the existing `test_parse_feed` is updated.

### File Structure
- Modified: `src/fearless_playbook/extract.py` (new functions, `build_cache` adds `roles`, feed parsing of player champions).
- Modified: `src/fearless_playbook/checks.py` (Check 8 and helpers, call in `main`, docstring unchanged).
- Modified: `tests/test_extract.py` (roles tests, updated parse test), `tests/synth.py` (invented player-champion data in the feed).
- Added: `tests/test_checks.py` (Check 8 helpers).
- Modified: `ARCHITECTURE.md` (cache table row for `roles`).

### Risks
- **Feed field for the player's champion is unverified.** A wrong field gives null champions. Check 8b reports the share with a champion, so this is visible. This is the main risk.
- **Early scuttlers.** Both scuttlers can be taken by non-junglers in some drafts. That is why the result is a share, not a hard rule, and null when tied.
- **Duplicate `player_id` in a game** (a player listed twice in rosters) would double the join rows. The rosters join counts per roster row, so I'll dedupe events by counting before the join, then merge.
- **`more than 5` slot rows** are already dropped by `clean_rosters`. If a substitute took part, they would not count. That is the known limitation of the 'slots 0 to 4' fallback.

# Testing

### Validation Approach
Pure-function tests on invented DataFrames (no real data), then `pytest` using the project's `.venv` interpreter and `bash scripts/check_no_data.sh`, with the output shown to you.

### Key Scenarios
- **True:** slot 1 has 2 early scuttlers, others 0 or 1.
- **False:** slot 2 has the unique highest count.
- **Null, no events:** a game-team with no scuttler events at all.
- **Null, tie:** slots 1 and 2 both have the top count. Also a tie between two non-jungle slots.
- **Window:** a kill at `clock_s` 599 counts, 600 does not.
- **Mixed frame:** several game-teams in one frame (True, False and null together) get independent results, and `role_by_slot` maps 0 to 4 to top, jungle, mid, bot, support.
- **Check 8a:** `jungle_shares` returns the right counts and percentages from a `roles` frame. It counts game-teams, not rows.
- **Check 8b:** `top_champions_by_slot` returns at most 10 champions per slot, sorted by count. A small `n` is used in the test to keep data short.
- **Parse test:** the invented feed returns the per-player champion mapping.

### Edge Cases
- Empty events: every game-team gets null, no crash.
- Team with fewer than 5 roster rows or no slot 1: null.
- Missing `roles` table in Check 8: prints a rebuild message.

### Test Changes
- Add to `tests/test_extract.py` and a new `tests/test_checks.py`. Update `test_parse_feed` for the new return value.

# Delivery Steps

### ✓ Step 1: Add jungle verification and roles table to the extract step
`build_roles` produces the `roles` table and `build_cache` writes it, with True, False and null tests passing.

- Add `ROLE_BY_SLOT`, `scuttler_counts`, `verify_jungle` and `build_roles` to `extract.py` as short pure functions.
- Count `scuttler` events with `clock_s < 600`, joined to `rosters` on `game_id` and `player_id`.
- Set `jungle_verified` (True / False / null) per game-team using a unique-top rule, repeated on the team's 5 rows (nullable boolean dtype).
- Add `roles` to the `tables` dict in `build_cache`, built from the cleaned `rosters` and `events`.
- Add tests in `tests/test_extract.py` for True, False, no events, tie, the 599/600 boundary, and mixed game-teams.

### ✓ Step 2: Capture the player's champion for the per-slot champion list
The cache `roles` table carries each player's champion, so picks can be grouped by roster slot.

- Extend `parse_feed` to return a per-game `{player_id: champion}` mapping, read from the series state field you confirm (open point 1). Update `parse_series` for the new return value.
- Join the champion into `build_roles` as a `champion` column.
- Extend `tests/synth.py` with invented player-champion data and update `test_parse_feed` plus a `build_roles` test for the champion column.

### ✓ Step 3: Add Check 8 to checks.py
Check 8 prints the jungle_verified shares and the top 10 champions per slot from the `roles` table.

- Add `jungle_shares` and `top_champions_by_slot` as pure helpers, plus `check_roles_verified(con)` that loads `roles` and prints both parts.
- Print the share of True, False and null game-teams with the game-team total.
- Print the share of roles rows with a champion, so a wrong feed field is visible.
- Handle a missing `roles` table with a rebuild message.
- Call Check 8 from `main()` after Check 7.
- Add `tests/test_checks.py` covering the shares and the top-10 helper on invented data.

### ✓ Step 4: Update docs and run the checks
`ARCHITECTURE.md` lists the `roles` table, and pytest and the data-safety script have been run with output shown.

- Add a `roles` row to the cache tables in `ARCHITECTURE.md`. Leave findings numbers unchanged until a real rebuild.
- Run `pytest -v` with the `.venv` interpreter.
- Run `bash scripts/check_no_data.sh`.
- Report both outputs, the open points I chose defaults for, and that the real shares need your rebuild with `python -m fearless_playbook.extract` and `python -m fearless_playbook.checks`.