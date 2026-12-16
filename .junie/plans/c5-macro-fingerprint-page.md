---
sessionId: session-261216-225625-7qnw
---

# Requirements

### Overview & Goals
BACKLOG **C5** replaces the placeholder `app/pages/4_Macro_fingerprint.py` with the screen that answers the coach question **"How do their games start?"** (DESIGN.md screen 4). It shows one card per macro measure for the selected team and window, each next to the league baseline and its sample size `n`. The macro numbers already exist in the snapshot (`windows.<window>.macro` per team, `macro` in `league.json`), so this task is display-only: **no metric, snapshot or definition changes.**

### Game terms in plain language
- **Macro**: how a team plays the whole map (grabbing neutral monsters and towers, how fast), as opposed to the draft (champion choices).
- **Drake (dragon)**: a neutral monster; killing it gives the whole team lasting bonuses. **Herald**: a neutral monster that helps smash towers early.
- **Void grubs**: small neutral monsters killed early; they help the team's attack on towers.
- **Baron**: the biggest neutral monster, taken late; a large power boost for the team that kills it.
- **First tower / first kill**: the first enemy tower destroyed / first champion kill of a game.
- **Lead at 15:00**: how far ahead a team is at the 15-minute mark: extra champion kills, or extra gold earned.
- **Median**: the middle value (half the games are faster, half slower); it ignores a few extreme games.

### Scope
**In scope**
- Nine cards in three rows (at most four per row, DESIGN.md):
  1. Row 1, two-number cards: **First drake, First herald, First tower, First kill**. Headline: how often the team took it first (rate, `n` = games). Second line: median time it did so (min:sec, `n` = games where the team was first). Each number has its own league baseline.
  2. Row 2: **Void grubs** (mean per game), **Baron first** (rate of games), **Game length** (median min:sec).
  3. Row 3: **Gold lead at 15:00** and **Kills lead at 15:00** (median lead; positive means the team is ahead).
- A plain one-line explanation of the game term on each card.
- Same guards as the other pages: empty state for 0 games, rebuild note for an old snapshot, thin-sample greying.
- Tests with invented data; docs status lines updated.

**Out of scope (by your decisions)**
- The **tower lead at 15:00** card (its median is 0 in most games).
- **Objective priority**: listed in PRD.md and ARCHITECTURE.md but `metrics/macro.py` never computes it and BACKLOG C5 does not list it. Left out; I will not edit or invent the definition.
- Win rate (computed in the snapshot but not on the C5 list), the bridge, any chart, league and patch filters.

### User Stories
- As a coach, I want to see how often and how early this opponent takes the first drake, herald, tower and kill, so I know how their games usually start.
- As a coach, I want each number beside the league norm, so I can tell what is unusual.
- As a coach, I want thin numbers greyed with "Not enough data", so I never act on a handful of games.

### Functional Requirements
- Every number shows `n` ("in 18 games"). A rate or mean with `n < 8` is greyed with the standard thin note. A median that the snapshot stores as `null` (fewer than 8 games) reads **"Not enough data"**, greyed, with its `n`.
- Each value shows `League: X` when the league baseline exists. A thin team value shows no baseline (existing `metric_card` behaviour).
- Header caption: team, games in the window, and the filter note (`display.filter_note`), plus one sentence on what the league baseline covers (see flag 2).
- Switching team or window updates every card. A team with 0 games in the window shows the empty state naming the window.
- A snapshot without a `macro` block shows "Rebuild it with: python -m fearless_playbook.snapshot". A missing league baseline still shows team values, with a one-line note that there is no baseline.

### Non-Functional Requirements
- Contrast, tabular numbers and the card style come from `style.css` and DESIGN.md; no new colours.
- The app reads only `snapshot/` and computes no metric; formatting and wording stay in pure `display.py`.

### Flags and ambiguities (please read)
1. **Decided with you:** two-number cards; gold and kills leads only; objective priority left out.
2. **League baseline is fixed.** `league.json` has one macro baseline over all teams and all games; it does **not** change with the window. A team's "Last 10 games" is compared to the all-time league. The page says so once.
3. **First-objective rate baselines are about 50% by construction** (the league pools both teams of every game, and ties count for neither). They are shown for consistency, but the informative baseline is the **median time**.
4. **Thin medians will be common in short windows.** A median time needs 8 games where the team was first. In `last_10`, a team that takes first herald about half the time has about 5 such games, so many time lines will read "Not enough data". This is correct per the rule, not a bug.
5. **Grubs is a mean** (ARCHITECTURE.md); there is no median in the snapshot, and its `n` is all games, so it is greyed only under 8 games. **Baron has no time value** in the snapshot (rate only).
6. **Doc mismatch (not touched):** ARCHITECTURE.md and PRD.md list "Objective priority", which no code computes. Decide later whether to implement it or delete the row.
7. `format_value` has no `grubs` kind; the fallback would print `2.13333 grubs`. C5 adds a `grubs` kind with one decimal (a display change, not a metric change).

# Technical Design

### Current Implementation
- `app/pages/4_Macro_fingerprint.py` is a 5-line placeholder (`start_page` plus `empty_state("Coming in C5...")`).
- Reference page: `app/pages/3_Fearless_pool_collapse.py` (C4): `start_page`, then `team(selection.team_id)`, then `loader.window_block(data, window)[block]` with `SnapshotError`, 0-games and missing-block guards, then render helpers from `components.py` fed by pure helpers in `display.py`.
- `components.metric_card(value, unit, n, baseline)` renders one number; thin values go to `thin_sample`; `None` renders "Not enough data" in a grey card. `display.format_value` handles `rate`, `seconds`, `kills`, `towers`, `gold`. CSS classes `fp-card`, `fp-value`, `fp-caption`, `fp-n`, `fp-baseline`, `fp-thin`, `fp-note` exist in `app/style.css`.
- Snapshot macro dict (`metrics/macro.py`): `first_drake`, `first_herald`, `first_tower`, `first_kill` are `{value, count, n, median_s, n_median}`; `baron_first` is `{value, count, n}`; `grubs` is `{value, n}`; `game_length` is `{median_s, n}`; `kills_lead_15` and `gold_lead_15` are `{mean, median, n}`. Medians are already `null` below 8. The league macro has the same shape (`n` counts team-games, two per game) and lives at `league()["macro"]`; the team's is at `window_block(...)["macro"]`.
- Smoke tests (`tests/test_app_smoke.py`) use an invented snapshot whose team windows have no `macro` and whose `league.json` has an empty `macro`, and run every page not in the built list as a placeholder.

### Key Decisions
- **Logic in pure `display.py`, drawing in `components.py`** (the pattern of C2 to C4): one function builds the card data, one function draws it. The page stays thin.
- **Two-number card** is one new component (`macro_card`), not two `metric_card`s, per your choice. `metric_card` is left unchanged.
- **No metric logic:** the app only reads values and `n`; the thin rule reuses `is_thin` and the snapshot's own nulls.
- **Baseline per number:** the headline rate and the median time each carry their own league value.

### Data Models / Contracts
```python
MACRO_KEYS = ("first_drake", "first_herald", "first_tower", "first_kill", "grubs", "baron_first",
              "game_length", "gold_lead_15", "kills_lead_15")

def has_macro(block: dict | None) -> bool:
    """True when all MACRO_KEYS are present."""

def macro_cards(team: dict, league: dict | None) -> list[list[dict]]:
    """Three rows of cards. A card is
    {title, help, lines: [{label, kind, value, n, baseline, value_text, n_text, baseline_text, thin}]}
    kind is rate, seconds, grubs, gold or kills; thin is true when a rate or mean has n under MIN_N,
    or a median is null.
    """
```
- First-objective card lines: a rate line (`value`, `n`, league `value`) and a median line (`median_s`, `n_median`, league `median_s`).
- Grubs: `value`, `n`, kind `grubs`. Baron: `value`, `n`, kind `rate`. Game length: `median_s`, `n`, kind `seconds`. Leads: `median`, `n`, kinds `gold` and `kills`.
- `league` may be `None` or empty: baselines become `None` and no `League:` line is drawn.
- `format_value` gains `kind == "grubs"` returning one decimal plus " grubs"; `CAPTIONS["grubs"]` is "per game".

### Proposed Changes
- `app/display.py`: `MACRO_KEYS`, `has_macro`, `macro_cards`, `baseline_note()` (one sentence: the baseline is all teams and all games, not window-specific), the `grubs` kind, and plain-language help strings for each card.
- `app/components.py`: `macro_card(card)` building one `fp-card` with the title, help, and per line the label, value, `n_text` and `League:` baseline, using `fp-thin` for thin lines; `macro_rows(rows)` laying each row out with `st.columns(len(row))`. A null median line shows "Not enough data" plus its `n` and the thin note.
- `app/style.css`: only a small rule for the line label inside a card (`.fp-line-label`), reusing existing colours.
- `app/pages/4_Macro_fingerprint.py`: the same guard sequence as C4 (`SnapshotError`, 0 games via the window counts, `has_macro` rebuild note), then header caption, `filter_note`, `baseline_note`, and the card rows from `macro_cards`. The league macro is read with `components.league()` inside a `try/except SnapshotError` that falls back to `None`.
- Docs (one line each, no duplication): `ARCHITECTURE.md` status lines (Macro page built; two screens planned); `.junie/AGENTS.md` layout line (C5 built, C6 and C7 placeholders); `BACKLOG.md` C5 marked done; `TASKS.md` item ticked; `README.md` status if it lists pages. `BUILD_LOG.md` only when you ask; I will suggest two lines.

### Architecture Diagram
```mermaid
graph LR
  S[snapshot team and league JSON] --> L[snapshot_loader.window_block]
  S --> C[components.team and league]
  L --> D[display.macro_cards]
  C --> D
  D --> M[components.macro_card]
  M --> P[pages/4_Macro_fingerprint.py]
```

### Risks
- **Many greyed time lines in short windows** (flag 4): mitigated by the clear "Not enough data" text, the thin note, and a caption under the page header explaining it.
- **Two numbers in one card can confuse thin handling:** the rate and the median are judged separately, each with its own `n`; covered by tests.
- **Old or partial snapshot:** the `has_macro` guard and optional baselines avoid exceptions.
- **Streamlit HTML:** card markup must be one block with no blank lines (existing `_html` constraint); text is escaped with `_e`.

# Testing

### Validation Approach
Pure logic is tested without Streamlit; the page is tested with Streamlit's `AppTest` on an invented snapshot (no real data). Then `pytest` and `bash scripts/check_no_data.sh` are run and reported.

### Key Scenarios
- `format_value(2.1333, "grubs")` gives `2.1 grubs`; existing kinds are unchanged.
- `macro_cards` returns 3 rows of 4, 3 and 2 cards in the agreed order, each line with value text, `n` text and baseline text from an invented team and league pair (hand-checked values such as 0.6 as `60%` and 450 s as `7:30`).
- A first-objective card: a rate with `n = 20` is normal; a median of `null` with `n_median = 5` is thin and reads "Not enough data" while the rate stays normal.
- A rate or grubs value with `n < 8` is thin; a lead median shows signed text (`+1,250 gold`, `−1 kills`).
- A missing league (`None` or empty) gives no baseline text and no error.
- Page (smoke): for a team with 30 games the page shows all nine card titles, `League:` lines and `in 30 games`; the 7-game team shows greyed values; a team with 0 games in `last_10` shows the empty state naming the window; a snapshot without `macro` shows the rebuild message; switching the window radio changes the shown `n`.

### Edge Cases
- Team name `None` (falls back to the id).
- Median present with `n_median` exactly 8 (shown) versus 7 (null, grey).
- Gold lead with `n` below the games count (only games with both readings count).
- Baseline `null` for one metric only.

### Test Changes
- `tests/test_app_display.py`: new tests for `format_value` grubs, `has_macro`, `macro_cards`, `baseline_note`.
- `tests/test_app_smoke.py`: add an invented macro block per window and a league macro to the `snapshot` fixture; add `MACRO = "4_Macro_fingerprint.py"` to the pages excluded from the placeholder test; add the page tests above.
- No change to `tests/test_macro.py` or `tests/test_snapshot.py` (metrics untouched).

# Delivery Steps

### ✓ Step 1: Add macro card data and formatting to display.py
`display.py` can turn a team's macro block and the league baseline into three rows of card data, with tests.

- Add the `grubs` kind to `format_value` (one decimal) and its caption in `CAPTIONS`.
- Add `MACRO_KEYS`, `has_macro`, `macro_cards(team, league)` and `baseline_note()` with plain-language help text per card.
- Build the first-objective cards with two lines (rate with `n`, median time with `n_median`), and the grubs, Baron, game length, gold-lead and kills-lead cards from the stored fields; a null median or an `n` under `MIN_N` is flagged thin.
- Tolerate a missing or empty league block (no baseline text).
- Add tests to `tests/test_app_display.py` using invented dicts.

### ✓ Step 2: Add the macro card component and styling
`components.py` can draw one macro card (one or two numbers, each with `n` and a `League:` baseline) and lay out a row of cards.

- Add `macro_card(card)` building one `fp-card` with title, help line and per-line label, value, `n` and baseline; thin lines use `fp-thin` and the standard thin note.
- Add `macro_rows(rows)` using `st.columns` (at most four per row); escape all text with `_e` and keep each markup block free of blank lines.
- Add a small `.fp-line-label` rule to `app/style.css`, reusing existing colours; leave `metric_card` unchanged.

### ✓ Step 3: Build the Macro fingerprint page, smoke tests and doc status
The Macro fingerprint page works for any team and window and the repo docs say C5 is done.

- Replace the placeholder in `app/pages/4_Macro_fingerprint.py` with the C4-style flow: `SnapshotError` guard, 0-games empty state, rebuild note when `has_macro` is false, caption with filter note and baseline note, then the card rows; read the league baseline with `components.league()` and fall back to `None`.
- Extend `tests/test_app_smoke.py`: invented `macro` blocks and league macro in the fixture, exclude the macro page from the placeholder test, and add page tests (full cards, thin team, 0-game window, old snapshot, window switch).
- Run `pytest` and `bash scripts/check_no_data.sh` and report the output.
- Update the status lines once each in `ARCHITECTURE.md`, `.junie/AGENTS.md`, `BACKLOG.md` (C5 done), `TASKS.md` and `README.md` if it lists pages; do not touch `BUILD_LOG.md` (suggest two lines at the end) and name C6 (Bridge page) as the next task.