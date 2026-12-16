---
sessionId: session-261216-211605-6ip4
---

# Requirements

### Overview & Goals
Turn the placeholder `app/pages/3_Fearless_pool_collapse.py` (coach question: *What happens by Game 3?*) into the C4 page. It shows how much of the opponent's favourite champions are already unavailable at each game of a series, and what they pick instead.

### Game terms in plain language
- **Champion**: the character a player controls in a game. **Draft**: the pick-and-ban phase before each game.
- **Fearless draft**: in a series (best of 3 or 5 games), a champion picked by either team in an earlier game is **locked**. Nobody can pick it again in that series.
- **Usual picks**: the team's 10 most-picked champions in the selected window.
- **Locked share**: the average share of those 10 that are locked at Game n. It is 0% at Game 1 and tends to rise.
- **Pool collapse**: the locked share climbing, so the team has fewer comfortable champions.
- **Fallbacks**: what the team picks most often once 2 or more usual picks are locked.
- **series_n**: how many series reached that game number. Few series reach Game 5, so Game 5 is often hidden.

### Scope
In scope:
- A line chart of locked share for Games 1 to 5, with `n = X series` under each game.
- A fallbacks table for Games 3 to 5.
- Hidden values, grey rows and explanations for thin samples.
- Tests.

Out of scope:
- Any change to the metric, thresholds or snapshot format.
- Other pages (C5 to C7).
- League and patch filters.
- A third-party dependency.

### Functional Requirements (decisions you made)
1. **Game numbers with `series_n < 5` (MIN_SERIES)**: no point and no fallbacks. The game stays on the axis with its series count, and a note explains the 5-series minimum. This is how the metric is built, and it satisfies the BACKLOG 'hidden or greyed with an explanation'.
2. **Chart**: line with markers (DESIGN.md allows line or step). Each point is labelled with its percentage. The line breaks where a game is hidden. It states 'Association, not cause', its n and the window.
3. **Fallbacks table**: Games 3, 4 and 5 only. Columns are Game, Champion, Count, Games behind it, and Share. A row is grey when its own `n_games` is under 8 (MIN_N). The standard thin note is shown. The caption says the table covers only games where 2 or more usual picks were locked.
4. **Header facts**: the window's games, the number of usual picks, and the excluded games from the gap rule ('games after a missing game number are excluded').
5. **Usual picks list**: show the 10 usual picks with their counts, so the coach knows what 'locked share' is measured against.
6. **Empty states**: 0 games in the window gives the empty state naming the window. A snapshot without the `fearless` block asks for a rebuild. A team with no usual picks (fewer than 5 games) says so.

### Non-Functional
- The app only reads the snapshot and computes no metric (RULES.md section 4).
- `display.py` and `charts.py` stay free of Streamlit imports and are tested directly.

### Flagged ambiguities
- **Two thresholds**: 5 series hides a value (metric rule), while 8 games greys it (RULES.md). I follow your choice: hide under 5 series, and grey fallback rows under 8 games. The locked-share points themselves are not greyed between 5 and 7 series. The page shows `n` for them, but the chart doesn't mark them as thin. Say so if you want 5 to 7 series shown in grey.
- **Series versus games**: the chart's n is series, while the fallbacks' n is games. Captions will say which is which.
- **Fallback rows under 8 games are shown in grey, not hidden.** This follows the rule for draft tables.
- **Possible mismatch in the fallback wording**: the metric counts games with 2 or more usual picks locked, but a game number can have 5 or more series and an empty fallback list. The table then shows 'no game had 2 or more usual picks locked'.
- **Dependent on the window**: usual picks come from the selected window, so Last 10 gives a smaller, noisier pool. The caption says this.
- **Real-data check**: the snapshot shape is read from `snapshot.py` and `fearless.py`. The invented smoke-test snapshot has no `fearless` block yet, so tests must add one.

# Technical Design

### Current Implementation
- `src/fearless_playbook/metrics/fearless.py::team_fearless_metrics` returns, per team and window: `n_games`, `usual_picks` (rows of `{champion, count, n_games, rate}`), `usual_picks_n`, `excluded_games`, `excluded_series` and `by_game`. `by_game` has five rows `{game_number, series_n, locked_share_of_usual | None, top_fallbacks | None}`. The share and fallbacks are `None` when `series_n < MIN_SERIES (5)`. Fallback rows reuse the draft row shape (`champion, count, n_games, rate`) over at most 5 champions.
- `snapshot.py` stores this block as `windows.<window>.fearless`. The loader's `window_block(team, window)` already returns it.
- `app/pages/3_Fearless_pool_collapse.py` is a 5-line placeholder using `start_page`/`empty_state`.
- Patterns to follow: `2_Draft_tendencies.py` (guards, captions, `filter_note`), `components.draft_table`, `charts.bar_figure`, `display.draft_rows` and thin-row greying through `_table`, `fp-row-thin` and `thin_note`.

### Key Decisions
- **No metric or snapshot change.** The page only formats stored values.
- **Plotly line chart** in `charts.py` (Plotly is already used). A line with markers has gaps (`None`) where a game is hidden, and the x-axis tick labels carry `n = X series`.
- **Formatting in `display.py`** (pure, tested without Streamlit), and **rendering in `components.py`** (`fearless_chart`, `fallback_table`), mirroring how C3 was built.

### Proposed Changes
`display.py` adds:
- `FEARLESS_KEYS` and `has_fearless(block)`: false for a missing block or a block without `by_game`.
- `collapse_points(by_game)`: a list of `{game_number, series_n, share, share_text, label, hidden, note}`. A hidden point has `share = None`.
- `hidden_note()`: 'Fewer than 5 series reached this game, so no value is shown.' It reads the constant `MIN_SERIES`.
- `fallback_sections(by_game, first_game=3)`: per game number, `{game_number, series_n, hidden, rows}`. Each row is made by `draft_rows`, so it has its `thin` flag, and an empty list means no game had 2 or more usual picks locked.
- `usual_pick_rows(block)`: reuses `draft_rows`.
- `excluded_text(block)`: games and series dropped by the gap rule, or an empty string when there are none.

`charts.py` adds `collapse_figure(points, title)`: a Plotly line with markers (`ACCENT`), a y-axis of 0 to 100% and x ticks `Game 1\nn = 12 series`. It uses `connectgaps=False`, and the title carries the unit and n.

`components.py` adds:
- `collapse_chart(points)`: subheader, caption, chart, and a hidden-games note when any point is hidden.
- `fallback_table(sections)`: a table per game number, or one table with a Game column, using `_table` and a thin note.

`3_Fearless_pool_collapse.py`: `start_page`, then guards copied from the Draft page (snapshot error, 0 games, missing block, no usual picks). Then the header caption with `filter_note`, the chart, the usual-picks table and the fallbacks tables. An 'Association, not cause' line goes at the end.

### File Structure
Modified: `app/display.py`, `app/charts.py`, `app/components.py`, `app/pages/3_Fearless_pool_collapse.py`, `tests/test_app_display.py`, `tests/test_app_charts.py`, `tests/test_app_smoke.py`. Docs: `BACKLOG.md` and `TASKS.md` (tick C4), `README.md` and `ARCHITECTURE.md` status lines (app pages built). `BUILD_LOG.md` is only written on request.

### Risks
- Snapshots built before `fearless` existed: handled by the rebuild note.
- Hidden placeholder test: `test_every_placeholder_page_runs_with_the_sidebar` expects 'Coming in C' on all non-built pages. It must exclude the new page, as C3 did.
- A team with all five games hidden shows an empty chart. Use the empty state instead, with the reason.
- Line chart on few points (2 to 3): label every point and don't smooth the line.

# Testing

### Validation Approach
Run `pytest` and `bash scripts/check_no_data.sh`. Tests use only invented data (`tests/synth.py` style, or small dicts in the smoke test). Real-data checks are yours to run.

### Key Scenarios
- `display`: `collapse_points` marks series_n 4 hidden and series_n 5 as shown. Percentages are formatted, and Game 1 is 0%.
- `fallback_sections` covers only Games 3 to 5. A row with `n_games` under 8 is thin. An empty list is kept. A hidden game number yields no rows.
- `charts`: `collapse_figure` has gaps for `None`, ticks include `n = X series`, and the title has the unit and n.
- Smoke test (`AppTest`): the page renders for a team with a full `fearless` block, with one chart, the subheaders, the usual picks and the fallbacks tables. It also checks the hidden-game note and the grey rows.

### Edge Cases
- 0-game window gives the empty state naming the window.
- Snapshot with no `fearless` block gives the rebuild note.
- No usual picks (fewer than 5 games) gives an explanation.
- Thin team (under 8 games) shows the standard note.
- Switching team or window via the sidebar updates the page.
- Update the placeholder-page test so it no longer expects 'Coming in C4' on this page.

# Delivery Steps

### ✓ Step 1: Add Fearless display helpers and the collapse chart
`display.py` and `charts.py` can turn a snapshot `fearless` block into chart points, fallback sections and a Plotly figure.

- Add `has_fearless`, `collapse_points`, `hidden_note`, `fallback_sections` (Games 3 to 5), `usual_pick_rows` and `excluded_text` to `app/display.py`. The hide rule uses `MIN_SERIES` and the grey rule uses `MIN_N`.
- Add `collapse_figure` to `app/charts.py`: a line with markers, gaps for hidden games, x ticks with `n = X series`, and a title with unit and n.
- Add unit tests in `tests/test_app_display.py` and `tests/test_app_charts.py` for the hide and grey rules, the Games 3 to 5 filter, empty fallbacks and the gaps.

### ✓ Step 2: Build the Fearless pool collapse page
The page `3_Fearless_pool_collapse.py` shows the chart, the usual picks and the fallbacks tables for the selected team and window.

- Add `collapse_chart` and `fallback_table` to `app/components.py`, reusing `_table`, `empty_state` and the thin note.
- Replace the placeholder page. Guard for a snapshot error, 0 games, a missing `fearless` block and no usual picks, in the order used by the Draft page.
- Show the header caption and filter note, the chart, the hidden-game explanation, the usual picks, the fallbacks tables and the 'Association, not cause' line.
- Extend the smoke-test snapshot in `tests/test_app_smoke.py` with an invented `fearless` block. Exclude the page from the placeholder test and add page tests for the normal, thin, empty-window, old-snapshot and sidebar-switch cases.

### ✓ Step 3: Run checks and update the docs
`pytest` and the data-safety check pass, and the docs show C4 as done.

- Run `pytest` and `bash scripts/check_no_data.sh` and report the results.
- Tick C4 in `BACKLOG.md` and the Fearless screen in `TASKS.md`. Update the app status lines in `README.md` and `ARCHITECTURE.md`, and the page list in `.junie/AGENTS.md`.
- Report anything unsure. Suggest two lines for `BUILD_LOG.md` and name the next task (C5, Macro fingerprint). Ask for a new session for it.