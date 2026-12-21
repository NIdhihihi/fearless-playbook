---
sessionId: session-261221-205100-199v
---

# Requirements

### Overview & Goals
Next task in `BACKLOG.md` is **C7: Game plan page** (the only placeholder page left; C1-C6 are done, 422 tests pass, git tree is clean). It answers the coach question "What do I bring to the meeting?" with one printable page built from the committed snapshot. All text is template-based (no AI text), every number carries its `n`, and nothing is computed in the app.

Nothing is changed yet; this is the plan only.

### Scope
**In scope**
- New pure module `app/plan_text.py`: builds the plan content from the snapshot dicts.
- Fill in `app/pages/6_Game_plan.py` (currently a 5-line placeholder).
- Print stylesheet so the page prints on one page via the browser print dialog (no custom print button).
- Tests with invented snapshots; replace the placeholder smoke test.
- Doc ticks: BACKLOG C7, TASKS 'One-page game plan', layout lines in `.junie/AGENTS.md` / README / ARCHITECTURE status.

**Out of scope**
- Any new metric, snapshot field or threshold change. No PDF export, no print button, no AI text.
- C8 polish pass; `BUILD_LOG.md` (only when you ask).

### Page content (from BACKLOG C7 + DESIGN.md)
1. Header: opponent, window, games, series, filters note (same wording as other pages).
2. Top 3 bans, each with rate and `n`.
3. Expected game flow (from macro cards), each line with team value, league baseline, `n`.
4. The two strongest bridge results with confidence labels, interval, league change and 'association, not cause'.
5. Footer: data source (GRID match data) and snapshot build date.

### Functional Requirements
- Follows the sidebar team and window like every page; no games -> empty state naming the filter; old snapshot without a block -> rebuild hint (same helpers `has_draft_tables`, `has_macro`, `has_bridge`).
- Thin data rule: anything under 8 games is greyed/omitted as an insight, never a recommendation; `not_enough_data` results make no claim.
- Bridge items show the label via `display.badge_key` (so 15+ games with an interval including zero reads 'No clear difference').
- If fewer than two readable bridge results exist, show what exists plus an honest line: 'The data do not support a second insight for this window.'
- Print: sidebar, Streamlit header and toolbar hidden; white background, dark text; fits one A4/Letter page.

### League terms used on this page (plain language)
- **Ban / pick:** before a game each team *bans* champions (removes them from the game) and *picks* the ones it will play. Ban round 1 happens before the sixth pick, round 2 after.
- **Fearless draft:** a champion played in an earlier game of a series is locked for both teams in later games, so pools shrink.
- **Usual picks:** the team's 10 most-picked champions in the window. **Denial** = how many of them are already locked.
- **Drake (dragon), Herald, Void grubs, Baron:** neutral monsters (not played by either team). Killing them gives lasting bonuses; 'first drake' means which team killed one first. Baron is the biggest and comes late.
- **First tower:** towers are defensive structures; taking the first one usually means early map control.
- **Lead at 15:00:** gold or kills ahead (or behind) at minute 15 of the game.
- **Blue / red side:** which side of the map a team starts on; blue picks first in the draft.
- **Window:** all games, last 20 or last 10 games of the team.

# Technical Design

### Current Implementation
- `app/pages/6_Game_plan.py` is a placeholder: `start_page(...)` + `empty_state('Coming in C7...')`.
- Pages follow one pattern (see `5_The_bridge.py`): `start_page` -> `team(selection.team_id)` -> `loader.window_block` / `window_counts` -> empty states -> render via `display.py` helpers and `components.py`.
- `display.py` (pure, no Streamlit) already has what C7 needs: `bridge_view`, `bridge_sentence`, `badge_key`, `badge_text`, `format_value`, `format_change`, `format_interval`, `macro_cards`, `games_text`, `is_thin`, `filter_note`, `NO_DATA`, `has_draft_tables/has_macro/has_bridge`.
- Snapshot: team window blocks `draft` (`bans_phase1`, `bans_phase2` as `{champion,count,n_games,rate}`), `macro`, `bridge` (`denial`, `game_number`, `side`, `champions`); `league.json` has `macro` baseline; `manifest.json` has `built_on`.
- `components.py` has `_html`, `_e`, `_table`, `_badge_html`, `empty_state`; `style.css` is the only CSS and has **no** print rules; theme is dark navy in `.streamlit/config.toml`.
- Tests: `tests/test_app_display.py` (pure helpers), `tests/test_app_smoke.py` (AppTest with an invented snapshot fixture; contains `test_every_placeholder_page_runs_with_the_sidebar`, which asserts 'Coming in C' and will fail after C7).

### Key Decisions
- **Pure text builder** `app/plan_text.py` returns a structured dict (sections -> lines with text, `n`, label, thin flag), no Streamlit import, matching `display.py`. The page only renders it. Rationale: testable without Streamlit, one place for wording.
- **Reuse, don't duplicate:** wording and formatting come from `display.py` helpers; plan_text only selects and orders.
- **No new numbers:** only snapshot values are shown; selection (top 3, two strongest) is sorting/filtering, not a new metric. Flagged below for the ban merge.
- **Print via CSS `@media print`** appended to `style.css` (single CSS file per DESIGN.md), scoped by a wrapper class `fp-plan`, so other pages are unaffected.

### Proposed Changes
**`app/plan_text.py`** (new)
```python
def top_bans(draft: dict, k: int = 3) -> list[dict]       # {champion, rate_text, n_text, thin}
def game_flow(macro: dict, league: dict | None) -> list[dict]  # sentence + n + baseline, thin-aware
def strongest_bridge(bridge: dict, k: int = 2) -> list[dict]   # ranked, readable only, with badge key
def build_plan(team_name, window_label, counts, window_block, league, built_on) -> dict
```
- Game flow lines (plain sentences, e.g. 'Takes the first drake in 60% of games (league 50%, in 30 games); median time 7:30'), for first drake, herald, tower, game length, gold lead at 15:00. A median under 8 games reads 'Not enough data'; a thin value shows no baseline (same rule as `display._macro_line`, which can be reused via `display.macro_cards`).
- Bridge ranking (proposed default, see Open Questions): drop `not_enough_data`, drop champion (exploratory) cards; order by label (`strong` before `suggestive`; `no_clear_difference` last/excluded), then condition priority denial > game_number > side, then larger `min(n_a, n_b)`. Text from `display.bridge_sentence` + `format_change` + `format_interval` + league change.
- Footer: 'Source: GRID League of Legends match data (aggregated). Snapshot built {built_on}.' plus 'Association, not cause.'

**`app/pages/6_Game_plan.py`**: same guard sequence as `5_The_bridge.py` (SnapshotError, 0 games, missing blocks), then `build_plan(...)` and a render function wrapped in `<div class="fp-plan">`.

**`app/components.py`**: add `plan_page(plan: dict)` that renders the sections as one HTML block (using `_e`, `_table`, `_badge_html`); no logic.

**`app/style.css`**: `.fp-plan` layout (compact cards, no 3-column Streamlit grid) and `@media print`: hide sidebar, header, toolbar and footer; white background, black text; `@page { size: A4; margin: 12mm }`; avoid page breaks inside sections; keep badge text readable without colour (badge text is already a label).

### Risks
- **One-page fit cannot be verified by the agent** (needs a browser print preview). Mitigation: compact fixed-size content (3 bans, 5 flow lines, 2 bridge items), print CSS, and you check print preview on a thin and a full team.
- **Streamlit prints only the first screen** if its scroll container is not unlocked; print CSS must set `overflow: visible` / `height: auto` on `.stApp` and main containers.
- **Dark theme in print:** colours must be overridden to white/black or ink is wasted and text may vanish.
- **'Strongest' can mislead:** the side first-drake gap is a league-wide effect (BUILD_LOG B6). Show league change on the line so the coach can see it; consider ranking by difference from league (open question).
- **Thin teams:** the plan could be near-empty; handled with explicit notices rather than hiding sections.

# Open Questions

### Ambiguities to settle before coding (each has a proposed default)

1. **Top 3 bans across two rounds.** The snapshot stores `bans_phase1` and `bans_phase2` separately; there is no combined table. Options: (a) top 3 of ban round 1 only, labelled 'first-round bans' (default; no new number, and these are the bans made before seeing any picks); (b) top 3 of each round (6 lines, longer page); (c) sum the two counts per champion (a team cannot ban the same champion twice in a game, so it is exact, but the app would compute a new number and C1 decided the app computes no metric).
2. **'Two strongest bridge results'** is not defined in BACKLOG or ARCHITECTURE. Default: readable results only (not `not_enough_data`, not 'no clear difference', not exploratory champion cards), `strong` before `suggestive`, then denial > game number > side, then larger sample. Alternative: rank by size of effect or by difference from the league change. Should the primary Fearless denial result always be included when it is readable?
3. **Which macro cards form 'expected game flow'.** Default: first drake, first herald, first tower (rate and median time), game length, gold lead at 15:00. Skip Baron, grubs and kills lead to save space. OK?
4. **'Print stylesheet ... or the page's export'** in C7: Streamlit has no export feature, and DESIGN.md says browser print only. Default: browser print only (Ctrl+P), no export.
5. **Footer wording / disclaimer.** Default: 'Source: GRID League of Legends match data, aggregated. Snapshot built <date>. Association, not cause.' The Riot disclaimer is planned for README (F1), not this page. Never 'Cloud9 uses this'.
6. **Paper size:** A4 vs Letter (DESIGN.md says either). Default: `@page` without a fixed size so the browser's paper choice applies, with compact content that fits both.
7. **Thin teams (under 8 games overall):** default is to render the page with greyed values, the standard thin note and no bridge claims, not an empty state.
8. **Doc bookkeeping:** BACKLOG/TASKS ticks and layout lines are updated in the same change; `BUILD_LOG.md` only when you ask (I will suggest two lines at the end).

# Testing

### Validation Approach
`pytest` and `bash scripts/check_no_data.sh` (the second prints OK). Invented data only; real-data runs and the print preview are done by you.

### Test Changes
- **New `tests/test_app_plan_text.py`** (pure, invented snapshot dicts): top bans order and `n`; ties sorted by champion name; thin ban rows flagged; game flow sentences with baseline and no baseline next to a thin value; median under 8 games shows 'Not enough data'; strongest bridge picks strong over suggestive, skips `not_enough_data`, 'no clear difference' and champion cards; returns fewer than two when fewer are readable; footer holds the build date and 'Association, not cause'; no `game_id`-like strings.
- **`tests/test_app_smoke.py`**: remove `test_every_placeholder_page_runs_with_the_sidebar` (no placeholder pages remain) and add Game plan page tests with the existing `snapshot` fixture: renders for Bravo (30 games) with bans, flow and two bridge items; thin team Alpha greyed with no claims; window with 0 games shows the empty state naming the filter; old snapshot without blocks asks for a rebuild; team/window switch updates the header.
- A small test that `style.css` contains an `@media print` rule hiding the sidebar (guards against accidental removal).

### Edge Cases
- Team with null name falls back to the id; missing `league.json` macro gives no baselines with the standard note; missing `built_on` prints 'unknown'.
- Denial `not_enough_data` while side is strong: plan shows side and says denial lacks data.

### Not verifiable by the agent
One-page fit in print preview (you check: Cloud9 Kia all games, a thin team, last 10 window).

# Delivery Steps

### ✓ Step 1: Build plan_text.py with tests
`app/plan_text.py` builds the full plan content from invented snapshot dicts, and its pure tests pass.

- Add `top_bans`, `game_flow`, `strongest_bridge` and `build_plan`, reusing `display.py` helpers (`format_value`, `bridge_sentence`, `badge_key`, `macro_cards`, `games_text`, `is_thin`).
- Apply the agreed rules for merging bans and ranking the bridge results (see Open Questions).
- Add `tests/test_app_plan_text.py` covering ordering, thin-sample handling, baselines, readable-only bridge selection, fewer than two insights, and footer text.
- Run `pytest`.

### ✓ Step 2: Render the Game plan page
`6_Game_plan.py` shows the plan for the selected team and window, with the usual empty and rebuild states.

- Replace the placeholder with the same guard sequence as `5_The_bridge.py` (SnapshotError, 0 games, missing draft/macro/bridge blocks).
- Add `plan_page` in `app/components.py` that renders the dict inside a `fp-plan` wrapper, using `_e`, `_table` and the badge helper.
- Read `built_on` from the manifest and the league baseline from `league.json`.
- Replace the placeholder smoke test with Game plan tests (full team, thin team, 0-game window, old snapshot, team/window switch).

### ✓ Step 3: Add print stylesheet and update docs
The page prints cleanly on one sheet from the browser print dialog, and the docs show C7 as done.

- Append `.fp-plan` layout and `@media print` rules to `app/style.css`: hide sidebar, header and toolbar; unlock Streamlit scroll containers; white background and dark text; `@page` margin; no page breaks inside sections.
- Add a small test that the print rule exists.
- Mark C7 done in `BACKLOG.md`, tick 'One-page game plan' in `TASKS.md`, and update layout/status lines in `.junie/AGENTS.md`, `README.md` and `ARCHITECTURE.md` (without repeating facts).
- Run `pytest` and `bash scripts/check_no_data.sh`; then suggest two `BUILD_LOG.md` lines, name the next task (C8 Polish pass) and ask you to check print preview and start a new session.