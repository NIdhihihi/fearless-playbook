---
sessionId: session-261215-145549-1v9t
---

# Requirements

### Overview & Goals
BACKLOG **C2 (Opponent overview page)**: the first real screen of the app. It answers the coach question *"Who are we preparing for?"* with a header (team name, games, series, window) and a short note listing the filters used. Done when switching team or window in the sidebar updates the header.

Nothing is changed yet; this is the plan only.

### Plain-language glossary (League of Legends)
- **Game**: one match of League of Legends (about 32 minutes in this data).
- **Series**: a best-of-3 or best-of-5 match between two teams, made of several games (a Bo3 has 2 or 3 games). Pro teams meet in series, not single games.
- **Fearless Draft**: before a game, each team *bans* and *picks* champions (the playable characters). In Fearless, a champion picked by either team in an earlier game of the series is locked for the rest of that series. This is the core idea of the whole product.
- **Window**: which of the team's games we look at: `all` games, the `last_20` or the `last_10` most recent ones.
- **Patch**: a game version. Champions get stronger or weaker between patches. The app has no patch filter yet.
- **League**: the competition (for example a regional league). The app has no league filter yet.

### Scope
**In scope**
- Header on `app/pages/1_Opponent_overview.py`: team name, number of games, number of series, window label.
- A filter note: team, window, and the scope statement that all leagues and patches are included (no league or patch filter yet).
- Exact per-window series count (`n_series`) added to the snapshot (decided with you).
- Plain-language wording that carries `n` (the game count), as the design guide requires.
- Tests with invented data; docs and BACKLOG updated.

**Out of scope**
- Summary cards, charts, win rate or game length (those belong to C3 to C5).
- League or patch filters.
- Any new metric or change to a metric definition.

### User Stories
- As a coach, I want to see at a glance which team and which games I am looking at, so that I trust the numbers on the other pages.
- As a coach, I want the header to change when I pick another team or window, so that I never read stale numbers.
- As the builder, I want a warning when the sample is thin, so that I do not over-read a small team.

### Functional Requirements
1. Title stays the coach question *"Who are we preparing for?"* (via `start_page`).
2. Header shows: **team name**, **"N games"**, **"M series"** (singular forms handled), and the **window label** (All games / Last 20 games / Last 10 games).
3. Filter note, e.g. *"Filters: team Cloud9 Kia, last 20 games. All leagues and patches are included (there is no league or patch filter yet)."*
4. The numbers come from the snapshot for the selected window, not from the whole-team total: with `last_20` the header says 20 games (or fewer if the team has fewer).
5. A team with fewer than `MIN_N` (8) games: the game count is shown greyed with the standard thin-sample note, not as an insight.
6. A team or window with 0 games shows the `empty_state` message naming what to change.
7. If the snapshot was built before this change (no `n_series`), the header still renders games and shows *"series: rebuild the snapshot"* instead of crashing.

### Non-Functional Requirements
- The app only reads `snapshot/` and computes no metric.
- No ids or per-game rows enter the snapshot (the privacy check must still pass).
- Contrast and wording follow `DESIGN.md`.

### Flagged ambiguities (and how this plan resolves them)
| Point | Resolution |
|---|---|
| BACKLOG says "series" but the snapshot has no exact count | You chose: add `n_series` to the snapshot. Needs a snapshot rebuild by you (`python -m fearless_playbook.snapshot`). |
| League and patch filters are in the PRD (M2) but not built | Not built in C2. The note says so honestly. They remain a gap against PRD M2; worth a BACKLOG item or a deliberate cut. |
| "Games" in the manifest is the team's total, the header needs the window's count | The header uses the window count from the new per-window counts field; the sidebar label keeps the total. |
| Team name is the most recent name | Reuse the existing label logic; no change. |
| Thin-sample rule for a header count | A count under 8 is greyed with the standard note; the header is still shown. |
| Date range of the window | Not shown: dates are forbidden in the snapshot (privacy check). |

# Technical Design

### Current Implementation
- `app/pages/1_Opponent_overview.py` is a 4-line placeholder: `start_page(...)` then `empty_state("Coming in C2 ...")`.
- `app/components.py`: `render_sidebar()` stores team and window under `selected_team` and `selected_window`; `start_page()` returns a `Selection(team_id, window)`, sets the title, and prints a caption with the team label and window label. Cached loaders `manifest()`, `league()`, `team(team_id)`. Helpers `empty_state`, `thin_sample`, `metric_card`; `WINDOW_LABELS`.
- `app/snapshot_loader.py`: `window_block(team, window)` returns only the four `BLOCKS` (draft, fearless, macro, bridge); `team_options` builds labels from manifest `n_games` (the team total, not the window).
- `app/display.py`: pure helpers (`n_text`, `is_thin`, `format_value`).
- `src/fearless_playbook/snapshot.py`: `team_file()` writes `windows[window] = {draft, fearless, macro, bridge}`; the manifest holds `n_games` per team. The Fearless block has `n_games` for the window but its `series_n` only counts usable series per game number, so it is not an exact series count.
- `windows.last_n_games(games, team_id, N)` returns the window's games (with `series_id`).

### Key Decisions
1. **Exact `n_series` in the snapshot** (your choice). Computed from `last_n_games(...)['series_id'].nunique()` inside `snapshot.py`; only the count is written, so no `series_id` leaves the cache. Rationale: exact, and the app keeps computing nothing.
2. **Placement**: a `counts` entry next to the four blocks in each window: `windows[window]['counts'] = {'n_games': int, 'n_series': int}`. Rationale: the blocks stay exactly as the metric functions return them (ARCHITECTURE.md rule); the counts are snapshot metadata, not a metric.
3. **Header text is a pure function in `display.py`** (no Streamlit), so it is unit-tested like the other formatting helpers.
4. **Filter note states scope honestly**: team, window, and "all leagues and patches".
5. **No new dependency; no metric definition changes.**

### Proposed Changes
**`src/fearless_playbook/snapshot.py`**
- Add `_window_counts(games, team_id, window) -> dict` using `last_n_games(games, team_id, WINDOWS[window])`; returns `{'n_games': len(mine), 'n_series': int(mine['series_id'].nunique())}`.
- In `team_file`, add `'counts': _window_counts(...)` to each window dict.
- `FORBIDDEN_KEYS` already blocks `series_id`; `n_series` is a different key, so `check_snapshot` still passes.

**`app/snapshot_loader.py`**
- Add `window_counts(team, window) -> dict` returning `{'n_games', 'n_series'}`; `n_series` is `None` when an old snapshot lacks it; unknown window raises `SnapshotError` like `window_block`. `BLOCKS` stays unchanged.

**`app/display.py`**
- Add `games_text(n)` and `series_text(n)` (singular/plural; `None` series gives *"series count not in this snapshot"*).
- Add `overview_header(team_name, window_label, n_games, n_series) -> dict` (title, facts line, thin flag) and `filter_note(team_name, window_label) -> str`.
- Reuse `is_thin` and `MIN_N`; no duplicated wording elsewhere.

**`app/components.py`**
- Add a small `overview_header(...)` renderer (HTML card using existing `fp-card` / `fp-thin` classes, escaped with `_e`), reusing `thin_sample` for under-8 counts. Minimal CSS only if a class is missing in `style.css`.

**`app/pages/1_Opponent_overview.py`**
- Replace the placeholder: `selection = start_page(...)`, load `team(selection.team_id)`, get `window_counts`, show `empty_state` when `n_games == 0`, otherwise render the header and the filter note.

**Docs**
- `ARCHITECTURE.md`: Snapshot table row for `teams/<team_id>.json` gains `counts`; app status line mentions the overview page.
- `BACKLOG.md`: mark C2 done; `TASKS.md` item ticked if present. `BUILD_LOG.md` only when you ask.

### Data Models / Contracts
```python

# snapshot/teams/<team_id>.json, per window

{"counts": {"n_games": 20, "n_series": 9},
 "draft": {...}, "fearless": {...}, "macro": {...}, "bridge": {...}}

# snapshot_loader.py

def window_counts(team: dict, window: str) -> dict:  # {'n_games': int, 'n_series': int | None}

# display.py

def overview_header(team_name: str, window_label: str, n_games: int, n_series: int | None) -> dict
def filter_note(team_name: str, window_label: str) -> str
```

### Architecture Diagram
```mermaid
graph LR
  cache[(DuckDB cache)] --> snap[snapshot.py]
  snap --> json[snapshot/teams JSON with counts]
  json --> loader[snapshot_loader.window_counts]
  loader --> page[1_Opponent_overview.py]
  side[Sidebar team and window] --> page
  disp[display.overview_header and filter_note] --> page
  page --> comp[components renderer]
```

### Risks
- **Stale snapshot**: the committed `snapshot/` has no `counts` until you rebuild it; the page degrades gracefully (series text says to rebuild). You run the rebuild on real data and paste the aggregate output; I never read real data.
- **Snapshot diff size**: rewriting all team files changes the committed JSON; size stays far under 15 MB.
- **Window vs total mismatch**: sidebar label shows the team total, header shows the window count; the header wording names the window to avoid confusion.
- **Series straddling a window**: a series may be only partly inside `last_10`; the count is series with at least one game in the window. The note should say "series with games in this window" (wording to confirm).

# Testing

### Validation Approach
Pure functions are tested without Streamlit using invented data (as in `tests/test_app_display.py`, `tests/test_app_snapshot_loader.py`, and the snapshot tests). The page is covered by the existing smoke test pattern in `tests/test_app_smoke.py`. Then `pytest` and `bash scripts/check_no_data.sh` are run and reported.

### Key Scenarios
- `_window_counts` on an invented feed (`tests/synth.py`): `all` gives the right games and series; `last_20` / `last_10` count series that have games in the window.
- `team_file` output contains `counts` for every window; the snapshot privacy check still passes (no id-like strings).
- `window_counts` returns both numbers; returns `n_series = None` for an old-format team dict; raises `SnapshotError` for an unknown window.
- `overview_header` and `filter_note`: singular/plural ("1 game", "1 series"), window labels, scope statement, `None` series text.
- Smoke test: the overview page renders for the invented snapshot, and switching team/window changes the header text.

### Edge Cases
- Team with 0 games in the window shows the empty state naming the filter.
- Team with under 8 games is greyed with the standard thin-sample note.
- Team whose name is null falls back to the team id.
- Old snapshot without `counts` does not crash.

### Test Changes
- Add cases to `tests/test_app_display.py`, `tests/test_app_snapshot_loader.py`, `tests/test_app_smoke.py`, and the existing snapshot test file for `counts`.
- No real data in fixtures. Real-data check (rebuild and look at the header) is yours to run.

# Delivery Steps

### ✓ Step 1: Add per-window counts (n_games, n_series) to the snapshot
Each team file carries `counts` per window with an exact series count, and the privacy check still passes.

- In `src/fearless_playbook/snapshot.py` add `_window_counts(games, team_id, window)` using `windows.last_n_games` and `series_id.nunique()`; write only the counts.
- Add `counts` next to draft, fearless, macro and bridge in `team_file`.
- Add tests with the invented feed in `tests/synth.py`: counts for `all`, `last_20`, `last_10`, and a snapshot privacy test showing no id-like value appears.
- Update the Snapshot table in `ARCHITECTURE.md` (one line, no duplicate statement).

### ✓ Step 2: Add loader accessor and pure header text helpers
The app can read the window's counts and turn them into plain-language header and filter-note text, tested without Streamlit.

- `app/snapshot_loader.py`: add `window_counts(team, window)`; `n_series` is `None` for an old snapshot; unknown window raises `SnapshotError`.
- `app/display.py`: add `games_text`, `series_text`, `overview_header` and `filter_note` (scope sentence: all leagues and patches included, no league or patch filter yet), reusing `is_thin` and `MIN_N`.
- Add tests in `tests/test_app_snapshot_loader.py` and `tests/test_app_display.py` (plural forms, thin flag, missing series, null team name).

### ✓ Step 3: Build the Opponent overview page
Switching team or window in the sidebar updates the overview header and filter note; empty and thin states are handled.

- `app/components.py`: add an overview header renderer reusing `fp-card`, `fp-thin` and `thin_sample`; escape all text; add CSS to `app/style.css` only if needed.
- Replace the placeholder in `app/pages/1_Opponent_overview.py`: `start_page`, load team, `window_counts`, `empty_state` for 0 games, otherwise header plus filter note.
- Extend `tests/test_app_smoke.py` for the page and for team/window switching.
- Run `pytest` and `bash scripts/check_no_data.sh` and report both.

### ✓ Step 4: Update docs and hand over the real-data step
Docs and task lists match the code, and you have the exact commands to see the real header.

- Mark C2 done in `BACKLOG.md` (and `TASKS.md` if listed); refresh the app status line in `ARCHITECTURE.md` and `README.md` if they list built pages.
- Tell you to run `python -m fearless_playbook.snapshot` on real data and open `streamlit run app/Home.py`, switching team and window, then paste what you see.
- Suggest two lines for `BUILD_LOG.md`, name the next task (C3, Draft tendencies page, which also needs the player-name decision), and prompt a new session for it.