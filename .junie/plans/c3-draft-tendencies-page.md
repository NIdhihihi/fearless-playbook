---
sessionId: session-261215-200603-tuqc
---

# Requirements

### Overview & Goals
BACKLOG **C3: Draft tendencies page** (`app/pages/2_Draft_tendencies.py`, currently a placeholder). It answers the coach question "What do they repeat?" for the team and window picked in the sidebar. Nothing is changed until you approve this plan.

### League of Legends terms in plain language
- **Draft:** the champion-selection phase before a game starts.
- **Champion:** a playable character. Each player controls one per game.
- **Ban:** a team removes a champion so the opponent cannot use it. There are two ban rounds: **phase 1** and **phase 2**.
- **Pick:** the champion a team chooses to play. **Blue** and **red** are the two sides; the side changes the pick order.
- **First pick:** the first champion a team locks in. It shows what the team values most.
- **Player pool:** the champions one player is seen playing, with counts.
- **Role:** top, jungle, mid, bot or support, the five positions on a team.
- **Fearless draft:** a champion used by either team in a game is locked for the rest of the series. That is C4, not this task.

### Scope
**In scope**
- Ban tables for phase 1 and phase 2.
- Pick table with a side toggle (All, Blue, Red).
- First-pick table.
- Per-player pool table: player name, top champions with counts, role when usable.
- Plotly horizontal bar charts, each with a data table that shows the rate and `n`.
- Empty, thin-sample and old-snapshot states.
- Player names from the data, if a name column exists (see Open questions).

**Out of scope**
- League and patch filters (still not built; the existing filter note stays).
- League baseline lines on the draft charts (D3).
- Fearless pool collapse (C4), macro (C5), bridge (C6).
- Any change to a metric definition, threshold or label rule.

### User stories
- As a coach, I want to see which champions the opponent bans in each ban phase, so I know what they protect or fear.
- As a coach, I want to see their picks by side and their first picks, so I can prepare for their opening choices.
- As a coach, I want each player's champion pool and role, so I can plan bans against specific players.
- As a coach, I want every number to show its game count and thin samples greyed out, so I never over-read a small sample.

### Functional requirements
- The page follows the sidebar team and window (existing `start_page`).
- Every row shows count, `n_games` and rate. Rows with `n_games` under 8 (`MIN_N`) are grey, with the standard note and no emphasis.
- A window with 0 games shows the empty state naming the filter. An old snapshot lacking draft tables shows a rebuild message instead of crashing.
- Player table: a role is shown only when the snapshot has one (usable); otherwise "role unclear".
- Only rates and counts are shown. No causal wording.

### Open questions flagged
1. **Player names (your decision: check first).** The cache has only `player_id`. I cannot read the data. Please run the checks with `--name-column`, or paste only the header names of `meta/rosters.csv` (no rows). If a name column exists, it goes into the cache and snapshot. If none exists, the fallback is to hide the player table with a note.
2. **Name privacy (your decision: publish handles).** This changes a privacy rule: `player_id` stays forbidden, `player_name` is allowed. Pro in-game names are public, but this edits a hard rule and a test, so I will document it in ARCHITECTURE.md and RULES.md.
3. **Per-player `n` under 8.** Many players have few games in `last_10`. I propose the same grey rule per player.
4. **Top-15 limit.** Tables hold at most 15 rows (`TABLE_ROWS`). The charts show the top 10 and the table shows all 15. Tell me if you prefer 15 in the chart.
5. **Phase wording.** Phase 1 and phase 2 bans are shown as "Ban round 1" and "Ban round 2", with a one-line help text.
6. **A rule I may be inheriting.** Under 8 games a number is grey. A first-pick share with n of 8 or more is shown normally. No label (Strong, Suggestive) is used here, since those apply to comparisons.

# Technical Design

### Current Implementation
- `src/fearless_playbook/metrics/draft.py::team_draft_metrics` returns per window: `n_games`, `n_games_blue`, `n_games_red`, `bans_phase1`, `bans_phase2`, `picks_all`, `picks_blue`, `picks_red`, `first_picks`, and `players`. Every table is up to 15 rows of `{champion, count, n_games, rate}`.
- `snapshot.py::team_file` pops `players` (`DROPPED_DRAFT_KEYS`), because the cache has no names and `FORBIDDEN_KEYS` includes `player_id`. The other draft keys are already in `snapshot/teams/<id>.json` under `windows.<window>.draft`.
- The roles table has `player_id`, `role`, `role_usable`, `champion`. Names would have to come from `meta/rosters.csv` in `extract.py` (the CSV is read at about line 205; `checks.py` already tries `player_name`, `name`, `nickname`, `ign`).
- App: `app/pages/2_Draft_tendencies.py` is a 4-line placeholder. `app/snapshot_loader.py::window_block`, `components.py::start_page`, `thin_sample`, `empty_state`, and pure formatting in `app/display.py` (`is_thin`, `n_text`, `thin_note`). Pages `1_Opponent_overview.py` show the pattern. `plotly` is already in the `app` extra, so no new dependency.

### Key Decisions
| Decision | Choice | Reason |
|---|---|---|
| Player names | Check for a name column first | You chose it; no guessing without data |
| Privacy | Allow `player_name`, keep `player_id` forbidden | You chose to publish pro handles |
| Pool in snapshot | A new `player_pools` block with name, `n_games`, role, champion rows; no `player_id` | `player_id` is forbidden in the snapshot |
| Layout | Plotly bars plus a table with `n` | You chose it; matches DESIGN.md |
| Logic split | Row shaping in pure `display.py`; widgets in `components.py`; Plotly figure built in a pure helper | Same split as C1 and C2, testable without Streamlit |
| Metrics | No new metric. Only a name column is added to the pool output | Metric definitions stay as is |

### Proposed Changes
**Pipeline (only if a name column exists)**
- `extract.py`: carry the roster name into `roles` (as `player_name`), same style as `champions_frame`; rebuild the cache.
- `metrics/draft.py::_players`: group by `player_id` for correctness, but output `player_name` and drop `player_id` from the returned rows (or keep it only inside the function). Duplicate names are merged by id first, then labelled `name (id suffix)` only if two players share a name.
- `snapshot.py`: stop dropping the pool block; remove `players` from `DROPPED_DRAFT_KEYS`. Keep `player_id` in `FORBIDDEN_KEYS`. `MAX_SCALAR_LIST` stays as is; the `players` list holds dicts.
- Docs: ARCHITECTURE.md draft row and privacy note; RULES.md line on names.

**App**
- `app/display.py` (pure): `draft_rows(rows) -> list[dict]` giving champion, count text, rate text (`format_value(rate, 'rate')`), `n` text and a `thin` flag; `side_rows(draft, side)` picks `picks_all|blue|red`; `phase_help()` texts; `role_text(role)`.
- `app/charts.py` (new, pure Plotly, no Streamlit): `bar_figure(rows, title)`; grey bars when `thin`; axis in percent; title states the unit and `n`.
- `app/components.py`: `draft_table(rows, title)` renders the chart and a table; a thin table is rendered with the `fp-thin` style and `thin_note`; `player_pool_table(players)`.
- `app/pages/2_Draft_tendencies.py`: `start_page`, load `window_block`, handle empty and old-snapshot states, then show: ban round 1, ban round 2, picks with `st.radio` (All, Blue, Red) showing blue/red game counts, first picks, and the player pools.
- `app/style.css`: only small additions if needed for grey table rows.

### Data Models / Contracts
Draft row (unchanged): `{champion: str, count: int, n_games: int, rate: float}`.
New snapshot block (name-dependent): `draft.players = [{player_name: str, n_games: int, role: str|None, champions: [row, ...]}]`, sorted by `n_games` descending. No `player_id` key.

### Architecture Diagram
```mermaid
graph LR
  R[rosters.csv name] --> E[extract.py roles]
  E --> D[metrics/draft.py]
  D --> S[snapshot.py]
  S --> J[snapshot JSON]
  J --> L[snapshot_loader.py]
  L --> P[2_Draft_tendencies.py]
  P --> C[components.py]
  C --> F[display.py and charts.py]
```

### Risks
- **No name column:** the player table is hidden with an explanation and the other tables still ship (Delivery stage 1 decides this).
- **Privacy rule edit:** loosening the snapshot check must keep `player_id`, dates and per-game lists forbidden; add a test that a `player_id` key still fails.
- **Duplicate or changed handles:** one player may appear under two names across years; merged by id, displayed with the most recent name.
- **Old snapshot:** missing `players` or tables are handled without error.
- **Real data:** I cannot read it; you run `extract` and `snapshot`, then open the page for Cloud9 Kia, a small team and a team with no games.

# Testing

### Validation Approach
Run `pytest` and `bash scripts/check_no_data.sh`. All tests use invented data (`tests/synth.py`).

### Key Scenarios
- `display.draft_rows` and `side_rows` turn invented rows into the expected text and thin flags (7 games grey, 8 games normal).
- `charts.bar_figure` returns one bar per row, grey for thin rows, and a title with unit and `n`.
- `team_draft_metrics` returns `player_name` and no `player_id` in the pool rows (if names exist).
- `snapshot` test: `players` appears in the team file; `check_snapshot` still fails on a `player_id` key, a date-like value, or a long scalar list.
- Smoke test in `tests/test_app_smoke.py`: the page runs for a team with data, a thin team, and a window with 0 games.

### Edge Cases
- Team with 0 games, old snapshot without `players`, role `None`, two players with the same name, empty ban table.

### Test Changes
Add `tests/test_app_display.py` cases, a charts test, and update `tests/test_draft_metrics.py`, `tests/test_snapshot.py`, `tests/test_extract.py` for names. No test is deleted.

# Delivery Steps

### ✓ Step 1: Resolve player names and carry them into the snapshot
Player pools appear in the snapshot with names and without `player_id`, or the plan falls back to hiding the table.

- Ask you to paste the header names of `meta/rosters.csv` (or run `checks` with `--name-column`) and decide between names and the fallback.
- If a name column exists, carry it into `roles` in `extract.py` and output `player_name` from `metrics/draft.py::_players` with no `player_id`.
- Stop dropping `players` in `snapshot.py` and keep `player_id` in `FORBIDDEN_KEYS`.
- Add or update tests in `test_draft_metrics.py`, `test_extract.py`, `test_snapshot.py`; document the privacy change in ARCHITECTURE.md and RULES.md.

### ✓ Step 2: Add pure display helpers and chart builder for draft tables
Draft rows are turned into display text, thin flags and Plotly figures without any Streamlit code.

- Add `draft_rows`, `side_rows`, `role_text` and help texts to `app/display.py`.
- Add `app/charts.py` with `bar_figure`, grey bars for rows under 8 games and unit and `n` in the title.
- Add tests to `tests/test_app_display.py` and a new charts test.

### ✓ Step 3: Build the Draft tendencies page with bans, picks and first picks
The page shows ban rounds 1 and 2, picks with a side toggle and first picks, each with a chart and a table with `n`.

- Add `draft_table` to `app/components.py` with grey thin-sample styling.
- Replace the placeholder in `app/pages/2_Draft_tendencies.py` using `start_page` and `window_block`.
- Handle 0 games and old snapshots with `empty_state`; keep the filter note from `display.filter_note`.

### ✓ Step 4: Add the per-player pool table and finish with checks and docs
The page also shows each player's name, role and top champions, and the task is verified and recorded.

- Add `player_pool_table` and show it under the other tables (or a note when names are unavailable).
- Extend `tests/test_app_smoke.py` for data, thin team and empty window.
- Run `pytest` and `bash scripts/check_no_data.sh`; mark C3 done in BACKLOG.md and TASKS.md; update the layout line in AGENTS.md and the status in ARCHITECTURE.md/README.md.
- Tell you to run `extract`, `snapshot` and `streamlit run app/Home.py`; suggest two BUILD_LOG lines and name the next task C4.