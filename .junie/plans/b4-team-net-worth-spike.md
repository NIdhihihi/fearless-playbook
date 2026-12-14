---
sessionId: session-261214-180935-1v48
---

# Requirements

### Overview & Goals
BACKLOG **B4** is a *spike*: a short experiment that decides whether team gold at 15:00 is reliable enough to replace or sit beside the kills/towers lead (B3) as the early-game measure.

**Game terms in plain language**
- **Net worth** = total gold a team has earned so far. Gold buys items, so it is the usual "who is ahead" number.
- **15:00** = 15 minutes of game time. It is the end of the *early game* (laning phase, first objectives). A team's gold lead there says how well it started.
- **Envelope** = one line of the GRID feed: a snapshot of the full game state at some moment (not only kills and objectives).
- **Gold lead at 15:00** = team net worth minus opponent net worth at 900 s.
- **Frozen** = a value that never changes between snapshots (a sign the field is not live data).

**Why a spike:** today `events.net_worth` is read from the *acting player* of a kill/objective event (`extract.py` line 145), so it is one player, only on event lines, and covers 72.6% (10:00) / 79.0% (15:00) of team-games (ARCHITECTURE.md). B4 reads the *team* total from every envelope instead.

### Scope
**In scope**
- New cache table `team_nw(game_id, team_id, clock_s, net_worth)` sampled at the first envelope at or after 600, 900 and 1200 s.
- Aggregate-only report (printed, no per-game rows).
- Decision rule from BACKLOG: if coverage >= 95% and values vary, add `gold_lead_15` to B3 (`metrics/macro.py`); otherwise keep kills and towers lead.
- Record the outcome in `ARCHITECTURE.md` (table list, Data findings row, metric table if passed).

**Out of scope**
- Player-level net worth (`teams[].players[]`), any change to existing definitions or thresholds, intervals and labels (B5), bridge (B6), snapshot (B7), UI.
- Guessing a different JSON path if coverage is 0%: the report says so and we stop.

### Functional Requirements
1. Source path (confirmed by you): `seriesState.games[<current game>].teams[].netWorth`, current game = highest `sequenceNumber` (same rule as `current_game`), team entry matched by its `id`.
2. For each game and each mark in (600, 900, 1200): the **first envelope whose game clock is >= mark** gives one row per team. The real `clock_s` of that envelope is stored (no cutoff for late readings; the report counts readings more than 30 s late).
3. Only kept games are written (same `keep_games` filter as other tables).
4. Report (aggregates only), per mark and overall:
   - share of kept games with a non-null team netWorth for **both** teams at/after 600, 900, 1200 s;
   - share where the value is non-null **and** non-zero;
   - share of games where the 900 s value differs from the 600 s value (not frozen);
   - median and 5th/95th percentile of (team minus opponent) at 900 s, plain numbers;
   - number of readings over 30 s late;
   - a mark with 0% coverage is stated as such.
5. Decision: apply the BACKLOG rule and record it in `ARCHITECTURE.md`.

### Non-Functional Requirements
- No real data read by the agent; tests use invented envelopes only. The user runs `extract` and the report and pastes the output.
- Nothing per-game is printed or committed; `scripts/check_no_data.sh` must still pass.
- No new dependency.

### Ambiguities flagged
| # | Question | Proposed handling |
|---|---|---|
| 1 | Coverage denominator | Kept games with `length_s` > mark (a game that ended before 15:00 cannot have a 900 s reading), same idea as `check_net_worth`. Report the denominator. **Please confirm.** |
| 2 | "Coverage >= 95%" at which mark | Use the 900 s mark with **both** teams present (the one `gold_lead_15` needs). 600/1200 are informational. **Please confirm.** |
| 3 | "Values vary" threshold | BACKLOG gives none. Proposed: the 900 s value differs from the 600 s value in >= 95% of games with both readings, and non-zero in >= 95%. This is a new threshold, so I will not hard-code it silently; the report prints the shares and the decision is stated next to them. **Please confirm or give your number.** |
| 4 | Late readings | No cutoff (your choice); tracked in the report. A very late 900 s reading would blur "at 15:00", so it is visible. |
| 5 | If it passes: name and window | `gold_lead_15` mean and median added to `macro_metrics` like `kills_lead_15`, median null below `MIN_N` (8). The B3 events-only `load_tables` would need the new table. Done in this task only if the gate passes. **Confirm that the B3 change belongs in this same task.** |
| 6 | Doc/code mismatch risk | ARCHITECTURE.md Data findings says net worth is per player; it stays true for `events`. I will add a `team_nw` table row rather than edit that line, then update the Net worth finding row with the new result. |
| 7 | Not verified | Whether the real feed actually has `teams[].netWorth` is unknown until you run it; the 0% case is an expected possible outcome of the spike. |

# Technical Design

### Current Implementation
- `extract.parse_feed(path, series_id)` loops envelopes; for event types in `EVENT_KINDS` it builds event rows and reads `actor.state.game.netWorth` (one player). Returns `(drafts, events, lengths, champions)`.
- `extract.parse_series` aggregates those over series and returns a 5-tuple with skipped ids; `build_cache` filters to kept games with `keep_games` and writes tables via `write_cache`.
- `current_game(series_state)` returns `(game_id, clock_s)` of the game with the highest `sequenceNumber`.
- `checks.check_net_worth` (Check 5) measures the per-player coverage from `events`.
- `metrics/macro.py`: `team_games`, `lead_at`, `_lead_metric`, `macro_metrics`, `load_tables`; `kills_lead_15` and `towers_lead_15` use `LEAD_SECONDS = 900`.
- `tests/synth.py` invented feed has only event envelopes with per-player netWorth; no team gold.

### Key Decisions
- **Sampling inside `parse_feed`** (your choice): one pass per file, no second read of the large feeds.
- **Path is fixed** (your choice): `games[current].teams[].netWorth`; no path guessing.
- **Real `clock_s` stored**, no lateness cutoff; late readings counted in the report.
- **Report in a new module** `src/fearless_playbook/team_nw_report.py` (pure `team_nw_report(team_nw, games) -> dict` + CLI `python -m fearless_playbook.team_nw_report`), following the `metrics/macro.py` pattern (pure functions, `print_report`, `--cache`). This keeps `checks.py` untouched and the report re-runnable without rebuilding the cache. Alternative: add it as a new Check 12 in `checks.py`; say if you prefer that.

### Proposed Changes
1. **`extract.py`**
   - Constants: `NW_MARKS = (600, 900, 1200)`.
   - New pure helper `team_networths(series_state) -> tuple[str|None, int|None, dict[str, float]]`: uses `current_game`, then `{team['id']: team.get('netWorth')}` for `games[current].teams`, skipping null values. Never touches `players`.
   - New pure helper `update_nw_samples(samples, series_id, state)`: for each mark not yet sampled for `(game_id, mark)`, if clock >= mark, store one row per team with its own `clock_s`. First envelope wins; later ones are ignored. Envelopes without a team netWorth do not consume a mark, so the first envelope that *has* the value at or after the mark is used.
   - `parse_feed` calls it for every envelope's `seriesState` (also non-event envelopes) and returns a fifth value `team_nw` (list of dicts).
   - `parse_series` returns a sixth value; `build_cache` makes `team_nw = keep_games(pd.DataFrame(rows, columns=...), kept_ids)` and adds `"team_nw"` to `tables`; `format_report` adds a `team_nw rows kept` line.
2. **New `team_nw_report.py`**: aggregate report described in Requirements, plus the decision line (pass/fail against the rule).
3. **If the gate passes:** `metrics/macro.py` gets `gold_lead_at(team_nw, tg, seconds=900)` and `out["gold_lead_15"] = _lead_metric(...)` (needs `team_nw` passed to `macro_metrics`/`team_macro`/`league_macro`, `load_tables` also loading `team_nw`). Skipped entirely if it fails.
4. **Docs:** `ARCHITECTURE.md` (cache table row `team_nw`; Data findings Net worth row; metric row for gold lead only if passed), `BACKLOG.md` mark B4 done. `BUILD_LOG.md` only when asked (two lines suggested at the end).

### Data Models / Contracts
```text
team_nw(game_id TEXT, team_id TEXT, clock_s INT, net_worth DOUBLE, mark INT)
```
`mark` (600/900/1200) is an extra column beyond the BACKLOG list so a late reading can still be tied to its mark; clock_s is the real envelope clock. **Flagged:** this adds a column to the BACKLOG spec; confirm or drop it (the mark could be derived as the nearest of the three, but is ambiguous when readings are late).

```python
def parse_feed(path, series_id) -> tuple[list[dict], list[dict], dict, dict, list[dict]]  # + team_nw
def parse_series(root, todo) -> tuple[..., set[str]]  # team_nw added before skipped
def team_nw_report(team_nw: pd.DataFrame, games: pd.DataFrame) -> dict  # aggregates only
```

### Architecture Diagram
```mermaid
graph LR
  F[feed envelopes] --> P[parse_feed]
  P --> E[events]
  P --> N[team_nw rows]
  N --> B[build_cache]
  B --> T[cache team_nw]
  T --> R[team_nw_report]
  R --> D{gate passes?}
  D -->|yes| M[macro gold_lead_15]
  D -->|no| K[keep kills and towers lead]
```

### Risks
- Field may not exist or be named differently: coverage 0%, reported, decision = keep B3 measure.
- Net worth may be present only in some envelope kinds, or be frozen at 0: covered by non-null/non-zero and "changes over time" shares.
- Mid-game reconnects or clock resets could produce a late first-at-or-after reading: tracked via the late-reading count.
- Changing `parse_feed`/`parse_series` return shapes breaks existing tests that unpack them: update `tests/test_extract.py` lines 22 and 334.
- Gate thresholds not in the docs (item 3 above) must not become an invented definition without your OK (guidelines: ask before changing thresholds).

# Testing

### Validation Approach
`pytest` and `bash scripts/check_no_data.sh` (the `-u` error line is harmless; the result line counts). Only invented data. The user runs `python -m fearless_playbook.extract` and the new report on real data and pastes the aggregates.

### Key Scenarios (tests with invented envelopes)
- `tests/synth.py`: add envelopes that carry `seriesState.games[].teams[].netWorth` for two teams at clocks such as 590, 610, 905, 1210 (and one non-event envelope), without breaking the existing `test_parse_feed` expectations.
- `team_networths`: reads teams of the highest `sequenceNumber` game only; ignores `players` netWorth; skips null.
- Sampling: 600 mark takes the 610 envelope, 900 the 905, 1200 the 1210; each (game, mark) once; real `clock_s` stored; a game that ends at 700 s only has the 600 mark.
- `build_cache`: `team_nw` table exists, filtered to kept games (update the monkeypatch in `test_extract.py` ~line 334).
- `team_nw_report` on a hand-built frame: both-teams coverage, non-zero share, changed-since-600 share, median/5th/95th lead, late count, 0% case prints a plain statement.
- If the gate passes: `gold_lead_15` hand-computed on an invented game; median null below 8; league baseline works.

### Edge Cases
- Only one team has a reading (not counted as "both").
- Frozen value (same at 600 and 900) and zero value.
- Missing `teams` key, no `netWorth` anywhere, empty `team_nw` frame.
- Duplicate envelopes at the same clock.

### Test Changes
Update `test_parse_feed` (5-tuple), the `parse_series` monkeypatch in `test_build_cache*`, add `tests/test_team_nw.py`.

# Delivery Steps

### ✓ Step 1: Sample team net worth in the extractor and write the team_nw table
The cache build produces a `team_nw` table with team-level net worth at the first envelope at or after 600, 900 and 1200 s.

- Add `NW_MARKS`, `team_networths` and `update_nw_samples` to `src/fearless_playbook/extract.py` (path `games[current].teams[].netWorth`, current game = highest `sequenceNumber`, players ignored).
- Make `parse_feed` call it on every envelope and return a fifth value; extend `parse_series` and `build_cache` (filter with `keep_games`, add `team_nw` to `tables`, add a row-count line to `format_report`).
- Extend `tests/synth.py` with team-level netWorth envelopes and add `tests/test_team_nw.py` plus updates to `tests/test_extract.py` (tuple shapes, build_cache monkeypatch).
- Run `pytest`.

### ✓ Step 2: Add the aggregate-only coverage and variation report
A runnable report prints coverage, non-zero share, not-frozen share, lead spread and the pass/fail decision, with no per-game output.

- Create `src/fearless_playbook/team_nw_report.py` with a pure `team_nw_report(team_nw, games)`, `print_report` and a `--cache` CLI, modelled on `metrics/macro.py`.
- Compute both-teams coverage at 600/900/1200 (denominator: kept games longer than the mark), non-null and non-zero shares, share changed between 600 and 900, median and 5th/95th percentile of the 900 s lead, late readings over 30 s; state 0% coverage plainly.
- Print the gate result using the BACKLOG rule and the confirmed variation threshold.
- Add tests with hand-built frames; run `pytest` and `bash scripts/check_no_data.sh`.

### ✓ Step 3: Apply the decision: gold_lead_15 in macro metrics or documented fallback
The outcome of the spike is recorded in ARCHITECTURE.md and, only if the gate passed, `gold_lead_15` exists in B3.

- After the user runs extract and the report on real data and pastes the aggregates, apply the rule (>= 95% coverage and varying values).
- If passed: add `gold_lead_at` and `gold_lead_15` to `src/fearless_playbook/metrics/macro.py` (also load `team_nw` in `load_tables`), with tests; median null below `MIN_N`.
- If failed: leave `macro.py` unchanged and state that kills and towers lead stays the early-game measure.
- Update `ARCHITECTURE.md` (cache table row, Net worth finding, metric row if passed), mark B4 done in `BACKLOG.md`; suggest two `BUILD_LOG.md` lines and name B5 as the next task.