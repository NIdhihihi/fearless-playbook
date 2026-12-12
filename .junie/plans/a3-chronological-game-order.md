---
sessionId: session-261212-192410-pi7n
---

# Requirements

### Overview & Goals
BACKLOG task **A3**: give every kept game a chronological position so later metrics can pick "the team's 20 most recent games" (`last_20`, `last_10`). Also add `league` and `event` columns to `games`. Nothing is changed yet; this is the plan.

### Game terms in plain language
- **Series**: one match-up between two teams, played as best-of-3 or best-of-5 (Bo3/Bo5). Each map played inside it is a **game** (`game_number` 1, 2, 3...).
- **Event / league**: the tournament (event) and the competition it belongs to (league, e.g. a regional league). `series.csv` already has an `event` column; `league` is not used anywhere in the repo yet.
- **Window**: which slice of a team's games a statistic uses: `all`, `last_20` or `last_10`. A recent window shows how the team plays *now*, not a year ago. It needs a reliable time order, which is what A3 builds.
- **Fearless draft**: champions picked in earlier games of a series are locked for the rest of that series. This makes the order of games inside a series matter (already handled by `game_number`).

### Scope
**In scope**
- `games` gets `game_order`, `league`, `event`.
- A small, tested way to take a team's last N games by `game_order`.
- Update `ARCHITECTURE.md` (cache table + window rule), tick A3 in `BACKLOG.md` and `TASKS.md` if listed.

**Out of scope**
- Metrics, snapshot, app (Parts B and C).
- Changing any metric definition, threshold or label rule.
- New dependencies; reading any real data (you run `extract` and paste output).

### Functional Requirements
- Order rule (from BACKLOG shared definitions): by a date column if `meta/games.csv` or `lol/series.csv` has one; otherwise by `series_id`, then `game_number`. The build report prints which basis was used.
- The order is **stable**: the same input always gives the same numbers; ties are broken deterministically (by `game_id`).
- `last_20` returns exactly the team's 20 highest `game_order` games (or all of them if fewer than 20), oldest-to-newest consistent.
- Done when (BACKLOG): a test shows the order is stable and `last_20` returns the 20 most recent games. `pytest` passes and `bash scripts/check_no_data.sh` prints OK.

### Ambiguities to settle before coding
1. **Is there a real date column?** I cannot open the data. Please paste only the header lines (column names, no rows) of `meta/games.csv` and `lol/series.csv`. If a date or start-time column exists it must be used; the code and docs only know `event`, `stage`-like fields via `checks.py` and none is a date.
2. **"Per team" vs one row per game.** `games` has one row per game with `team1_*` / `team2_*` columns, so one integer cannot be a per-team order. Options: (a) `team1_game_order` and `team2_game_order` columns, (b) one global chronological `game_order` per game; a team's order is then just its games sorted by it (rank gaps do not matter for `last_20`). **Recommended: (b)**, because it is a single column, matches the column name in the backlog, and gives identical `last_N` results. Your call.
3. **Fallback ordering is weak.** `series_id` is a string; sorted as text, "10" comes before "9". Also ids may reflect when GRID created the record, not when the series was played. The fallback is therefore a proxy and must be reported as such. Numeric-aware sorting is proposed if ids are numeric.
4. **Where does `league` come from?** Unknown until the headers are seen. If neither CSV has it, the column is created as null and flagged rather than invented. Please confirm that is acceptable.
5. **Dropped games.** Order is computed over kept games only (valid session, 10 picks). So `last_20` means the 20 most recent *usable* games. Please confirm.
6. **Where the `last_N` helper lives.** `metrics/` does not exist yet. Proposed: a tiny pure function in a new `src/fearless_playbook/windows.py`. Confirm, or say to keep it inside `extract.py`.
7. **Mixed events.** A team's last 20 games can span several events (e.g. regular season and playoffs); that is intended, per the definition, but worth knowing.

# Technical Design

### Current Implementation
- `extract.py::load_meta` reads `meta/games.csv`, `meta/rosters.csv`, `lol/series.csv` (ids as `str`).
- `clean_games` keeps valid sessions with exactly 10 picks and adds `ban_count`; `build_cache` then adds `length_s` and writes tables via `write_cache`.
- `series` is a separate table; `checks.py::_load_game_events` already joins `games` to `series` on `series_id` to get `event` (falling back to 'unknown').
- `games` columns known from code: `game_id`, `series_id`, `game_number`, `team1_id/2_id`, `team1_name/2_name`, `team1_side/2_side`, `winner_team_id`, `session_valid`, `patch`, `length_s`, `ban_count`. No date, no `league`.
- Tests: `tests/test_extract.py` builds small invented frames and a full invented `build_cache` run; `tests/synth.py` is the invented feed.

### Key Decisions
- **Pure function, same style as `add_phase`**: `add_game_order(games, series)` in `extract.py`, returning a copy; testable without files.
- **Order basis**: date column if present (decided after you paste the headers), else numeric-aware `series_id`, then `game_number`, then `game_id` as tie-break. One constant/return value names the basis for the report.
- **Single global `game_order`** (recommended option b above), so per-team windows are `games[team plays].sort_values('game_order').tail(N)`.
- **`event` and `league` copied from `series`** by a left join on `series_id` (series assumed unique per id; the join must not change the row count, asserted in a test).

### Proposed Changes
- `extract.py`: add `add_game_order`, call it in `build_cache` after `clean_games` and before `write_cache`; extend `format_report` (or print one line in `build_cache`) with `game order basis: ...`.
- New `windows.py`: `last_n_games(games, team_id, n)` returning the team's rows (either side) with the n largest `game_order`; `WINDOWS = {'all': None, 'last_20': 20, 'last_10': 10}` kept in one place (shared constants file does not exist yet; do not create a broader one).
- `ARCHITECTURE.md`: update the `games` row in the cache table and state the window/order rule once (the BACKLOG shared definition stays the source of the rule; do not restate it in two places).
- `BACKLOG.md`: mark A3 done. `TASKS.md`: tick if it has an item. `BUILD_LOG.md` only when asked.

### Data Models / Contracts
```python
def add_game_order(games: pd.DataFrame, series: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Add game_order (int, 1 = oldest), event, league; return (games, basis)."""

def last_n_games(games: pd.DataFrame, team_id: str, n: int | None) -> pd.DataFrame:
    """Games the team played (either side), the n most recent by game_order; n=None means all."""
```

### Risks
- No date exists and `series_id` order is not real time: mitigated by reporting the basis and documenting it as a proxy.
- `--limit` smoke runs produce a partial order; fine, documented in the report line.
- Join on `series` could duplicate rows if series ids repeat; guarded by a test and `validate='m:1'`.
- Do not change `HIGH_MARGIN`, thresholds or label rules (rule: ask first).

# Testing

### Validation Approach
Invented data only; `pytest` plus `bash scripts/check_no_data.sh`. You run `python -m fearless_playbook.extract` on real data and paste the printed order-basis line and a few aggregate rows.

### Key Scenarios (in `tests/test_extract.py` and a new `tests/test_windows.py`)
- Three invented series across two events: `game_order` is 1..N with no gaps, respects series then game number.
- **Stable**: shuffling the input rows gives identical `game_order` per `game_id`; two runs equal.
- **last_20**: a team with 25 invented games returns exactly its 20 highest-order games; a team with 5 returns 5; `n=None` returns all; the team appearing as team1 and as team2 are both counted.
- `event` (and `league`, or null when absent) are present and the row count is unchanged after the join.
- Full `build_cache` test: `describe games` includes the new columns; report prints the basis.

### Edge Cases
- Numeric-aware `series_id` sort ("9" before "10"), missing `game_number`, tied keys broken by `game_id`.
- Series with no row in `series.csv`: `event` null/'unknown' consistent with `checks.py`, order still assigned.
- Empty games frame returns an empty frame with the new columns.

# Delivery Steps

###   Step 1: Add game_order, event and league to the games table
`games` in the cache carries a stable chronological `game_order` plus `event` and `league`, and the build report names the order basis.

- Paste of header-only column names settles date vs fallback ordering and the source of `league` (before coding).
- Add `add_game_order(games, series)` to `src/fearless_playbook/extract.py` (pure, returns a copy and the basis string).
- Order by date if available, else numeric-aware `series_id`, `game_number`, `game_id` tie-break.
- Left-join `event` and `league` from `series` (null when the source column is absent); guard against row duplication.
- Call it in `build_cache` after `clean_games`; print `game order basis: ...` in the report.
- Tests in `tests/test_extract.py`: order correctness, stability under shuffling, join keeps row count, empty frame, and the invented `build_cache` run checks the new columns.

###   Step 2: Add last_n_games window helper with tests
A tested pure function returns a team's 20 (or 10, or all) most recent games by `game_order`.

- New `src/fearless_playbook/windows.py` with `WINDOWS` mapping and `last_n_games(games, team_id, n)`.
- Counts games where the team is team1 or team2.
- New `tests/test_windows.py`: 25-game team returns exactly the latest 20, short history returns all, `n=None` returns all, both sides counted, stable result.
- Done-when check from BACKLOG A3 is covered by these tests.

###   Step 3: Update docs and run checks
Docs describe the new columns once, and A3 is marked done with all checks passing.

- `ARCHITECTURE.md`: update the `games` row in the cache table (new columns, order basis and its limits); do not duplicate the rule already in BACKLOG.
- `BACKLOG.md`: mark A3 done; `TASKS.md`: tick if it has an item.
- Run `pytest` and `bash scripts/check_no_data.sh`; report both outputs.
- Ask you to rebuild the cache and paste the order-basis line and aggregate counts; then suggest two `BUILD_LOG.md` lines, name the next BACKLOG task (B1) and prompt a new session.