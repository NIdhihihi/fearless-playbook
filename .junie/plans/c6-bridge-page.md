---
sessionId: session-261216-232635-1oqj
---

# Requirements

### Overview & Goals
Build BACKLOG task **C6, the Bridge page** (`app/pages/5_The_bridge.py`, now a 4-line placeholder). Coach question: *"What changes when we deny X?"* The page reads only the snapshot and shows how the selected team's results differ under three draft or game conditions, each with sample size, interval, league baseline and a confidence badge.

### Game terms in plain language
- **Fearless series:** in a best-of-3/5, a champion played by *either* team in an earlier game is banned for the rest of the series.
- **Usual picks:** the 10 champions the team picked most in the selected window.
- **Denial:** how many of those usual picks are already locked at the start of a game. *Low* = 0 or 1 locked, *high* = 2 or more. Game 1 is excluded (always 0 locked).
- **Drake / tower / herald:** neutral monsters and defensive buildings; "first drake" means the team got the first one of the game. **Lead at 15:00:** the team's kills, towers or gold minus the opponent's at 15 minutes.
- **Blue / red side:** the two starting sides of the map; blue picks first in the draft.

### Scope
**In scope**
1. Denial section first: 9 outcome cards (low vs high), plus a small table of games per denial count (0, 1, 2, 3, 4+).
2. Game-number section (Game 1 vs Game 2+): 9 cards.
3. Side section (blue vs red): 9 cards.
4. Collapsed *"Exploratory champion splits"* expander: only cards with at least 8 games on each side, with an "Exploratory" tag, a count of cards hidden for thin data, and the multiple-comparisons note.
5. Empty, error and thin-data states; tests; doc status updates.

**Out of scope:** any metric, threshold, label rule or snapshot change; the Game plan page (C7); new dependencies; charts (cards only, as in the backlog).

### Functional Requirements
- Each card (existing `bridge_card`): plain-language sentence "When [condition], [outcome] moves from X to Y (n = a vs b)", change with 95% interval, league change for the same split, confidence badge, footer "Association, not cause. Compared in N and M games."
- A `not_enough_data` card shows the counts and **no claim** (no values, no interval, no baseline).
- Under a section, a short plain-language intro explains the condition and which group is the reference.
- A page-level note says how many comparisons were made (`n_comparisons`) so some differences appear by chance.
- Empty window (0 games), missing bridge block (old snapshot) or missing snapshot give an `empty_state` with what to change.

### Non-Functional
Every number shows `n`; thin numbers are grey and never an insight (RULES.md, DESIGN.md). No free-text AI output.

### Ambiguities flagged (my proposed defaults; please confirm or correct)
1. **Many identical "Not enough data" cards.** The build log says the low-denial group is thin for some teams (T1 had 4 games). Nine cards that all say the same thing are noisy. *Default:* when every result in a section is `not_enough_data`, show **one** notice with both group counts instead of nine cards; otherwise show all nine (as you chose). This is a small deviation from "all 9" in that one case.
2. **Which outcome is "the denial card".** The backlog says "denial card first" (singular) but the data has 9 outcomes per condition. *Default:* the denial section comes first and its cards follow `OUTCOMES` order (first drake, first tower, kills/towers/gold lead, game length, win rate), with no extra headline card.
3. **League baseline for champion cards.** Champion cards have `league_diff = None` (no league counterpart exists). The backlog asks for a league baseline on each card, which is impossible there. *Default:* show no baseline and say "No league comparison for single-champion splits" once in the expander.
4. **Footer on thin cards.** The backlog says each card has the footer, but also that thin cards make no claim. *Default:* keep current `bridge_card` behaviour (no footer on `not_enough_data`; the page-level note carries the association caveat).
5. **Direction.** The snapshot stores a-minus-b; `display.bridge_view` already flips it so the story reads low→high, Game 1→Game 2+, blue→red, without→with champion. No change.
6. **Docs.** ARCHITECTURE.md says the denial counts table is included; I will add it to the page as you chose. `BUILD_LOG.md` is written only if you ask; I will suggest two lines at the end.

# Technical Design

### Current Implementation
- `app/pages/5_The_bridge.py` is a placeholder: `start_page(...)` then `empty_state("Coming in C6...")`.
- `app/components.py` already has `bridge_card(result)`, `confidence_badge`, `_badge_html`, `empty_state`, `_table`, `_html`, `start_page`, and cached `team()` / `league()` loaders.
- `app/display.py` (no Streamlit) already has `bridge_view` (direction flip), `bridge_sentence`, `badge_key` (adds *No clear difference*), `badge_tooltip`, `format_change`, `format_interval`, `condition_text`, `OUTCOME_KIND`, `OUTCOME_TEXT`, `thin_note`, `games_text`, `filter_note`, `has_macro`.
- `app/snapshot_loader.py`: `window_block(team, window)['bridge']`, `window_counts`.
- Snapshot bridge block (from `metrics/bridge.py::team_bridge`): `n_games`, `usual_picks_n`, `n_comparisons`; per condition `denial` / `game_number` / `side`: group sizes (`low_n`/`high_n`, `game1_n`/`later_n`, `blue_n`/`red_n`) and `results` (9 dicts with `condition`, `outcome`, `value_a/b`, `n_a/n_b`, `diff`, `ci_low/high`, `label`, `league_diff`, lead extras); `denial.denial_counts`; `champions` list of exploratory cards (`champion`, `exploratory`, `n_comparisons`, `league_diff=None`).
- Reference page: `app/pages/4_Macro_fingerprint.py` (load block, handle `SnapshotError`, zero games, missing block, notes, render).

### Key Decisions
- **Reuse, don't rebuild:** the card, sentence, badge and formatting code stays as is; C6 adds the page, a few pure helpers in `display.py` and two thin renderers in `components.py`.
- **Logic in `display.py`, rendering in `components.py`,** matching the existing split (the module docstrings state it). Helpers are pure and unit-tested.
- **No league.json read needed:** every result already carries `league_diff`.
- **No metric or label changes;** the page never recomputes a label (`badge_key` rule only).

### Proposed Changes
**`app/display.py`** (pure helpers)
- `has_bridge(block) -> bool`: the bridge block exists with the three condition keys (analogue of `has_macro`); old snapshots get a rebuild note.
- `bridge_sections(bridge) -> list[dict]`: ordered `denial`, `game_number`, `side`; each `{key, title, intro, results, group_text, all_thin}` where `all_thin` is true when every result is `not_enough_data`, and `group_text` states both group sizes (e.g. "Low denial: 15 games; high denial: 22 games").
- `denial_count_rows(counts) -> list[tuple[bool, list[str]]]`-style rows for the 0, 1, 2, 3, 4+ table (games per count; rows under `MIN_N` grey).
- `exploratory_cards(champions) -> {shown, hidden_count}`: keep cards whose label is not `not_enough_data`, sorted by champion then `OUTCOMES` order.
- `comparisons_note(n_comparisons)`: plain-language chance warning.
- Intro/section texts as module constants beside `OUTCOME_TEXT`, to keep wording in one place.

**`app/components.py`**
- `bridge_section(section)`: subheader, intro, group counts, then cards in rows of up to three columns via `st.columns` (DESIGN.md: at most four per row), or one condensed notice when `all_thin`.
- `denial_count_table(rows)`: uses `_table`, with the standard grey-row note.
- `exploratory_section(cards, hidden_count, n_comparisons)`: `st.expander(..., expanded=False)` containing the cards, the hidden count, and the no-league-baseline note.
- `bridge_card` unchanged unless a test shows a gap.

**`app/pages/5_The_bridge.py`**
- Follow `4_Macro_fingerprint.py`: `start_page("What changes when we deny X?", "The bridge")`, load team and window block inside `try/except loader.SnapshotError`, handle zero games and `not has_bridge`, then caption notes (`filter_note`, direction note, `comparisons_note`), the three `bridge_section`s (denial first, plus its count table), the expander, and a closing "Association, not cause" caption.

**`app/style.css`:** only if the card grid or the section notice needs a class (reuse `fp-note`, `fp-card`, `fp-thin` first).

**Docs:** mark C6 done in `BACKLOG.md`; update the status lines in `README.md`, `ARCHITECTURE.md` (overview and Streamlit line) and the page list in `AGENTS.md` layout section if it is listed there; `TASKS.md` item if present. Details stay in `BUILD_LOG.md` only when you ask for an entry.

### Architecture Diagram
```mermaid
graph LR
  S[snapshot teams json] --> L[snapshot_loader.window_block]
  L --> P[5_The_bridge.py]
  P --> D[display.py helpers]
  D --> C[components.py renderers]
  C --> B[bridge_card and badge]
```

### Risks
- **Thin groups:** common for short windows; handled by the condensed notice and grey states, never a claim.
- **Page length:** 27 cards plus an expander; mitigated by three-column rows and section intros.
- **Direction confusion:** reuse `bridge_view` only; add a test that denial/side/game-number sentences read low→high, blue→red, Game 1→Game 2+.
- **Old snapshots** without `bridge` or `denial_counts`: explicit empty state, no crash.

# Testing

### Validation Approach
All tests use invented data (`tests/synth.py` style or hand-built dicts); the agent never reads real data. `pytest` and `bash scripts/check_no_data.sh` must pass.

### Key Scenarios
- `bridge_sections` returns denial, game number, side in that order, each with 9 results in `OUTCOMES` order.
- A section whose results are all `not_enough_data` is flagged `all_thin` and carries both group counts; a mixed section is not.
- `not_enough_data` card text contains counts and no values (existing `bridge_sentence` behaviour, covered by a regression test).
- `exploratory_cards` drops thin cards, reports the hidden count, and sorts deterministically.
- `denial_count_rows` greys rows under 8 games and handles a missing key.
- `has_bridge` is false for a block without bridge data.

### Edge Cases
- Team with 0 games in the window; snapshot built before `denial_counts`; empty `champions` list; `n_comparisons` missing; interval missing; degenerate lead interval.

### Test Changes
Add tests to `tests/test_app_display.py` next to the existing `badge_key` tests. No Streamlit rendering tests unless the project already has them. A manual check is left to you: run `streamlit run app/Home.py` and open The bridge for Cloud9 Kia, a small team and a team with no data.

# Delivery Steps

### ✓ Step 1: Add pure bridge display helpers with tests
`display.py` can turn a snapshot bridge block into ordered sections, a denial-count table, exploratory cards and notes, all tested with invented data.

- Add `has_bridge`, `bridge_sections`, `denial_count_rows`, `exploratory_cards` and `comparisons_note` to `app/display.py`, plus section intro texts beside `OUTCOME_TEXT`.
- Reuse `bridge_view`, `bridge_sentence` and `badge_key`; no metric, label or threshold changes.
- Add tests to `tests/test_app_display.py` for ordering, all-thin detection, hidden-card counts, grey rows, missing keys and direction wording.

### ✓ Step 2: Add bridge section renderers to components.py
`components.py` can draw a condition section, the denial-count table and the collapsed exploratory expander.

- Add `bridge_section`, `denial_count_table` and `exploratory_section` using `bridge_card`, `_table`, `_html` and `st.columns` (at most three or four cards per row).
- Show one condensed notice with both group counts when a whole section is `not_enough_data`.
- Put the "no league comparison for single-champion splits" note and the chance-comparisons note in the expander.
- Add CSS classes to `app/style.css` only if existing `fp-*` classes are not enough.

### ✓ Step 3: Build the Bridge page and update docs
The Bridge page renders denial, game number, side and the exploratory expander for any team and window, with clear empty states.

- Replace the placeholder in `app/pages/5_The_bridge.py`, following the structure of `4_Macro_fingerprint.py` (SnapshotError, zero games, missing bridge block).
- Order: notes, denial section with count table, game-number section, side section, expander, closing "Association, not cause" caption.
- Mark C6 done in `BACKLOG.md`; update status lines in `README.md`, `ARCHITECTURE.md` and the layout line in the agent guidelines/TASKS.md where C6 is listed as a placeholder.
- Run `pytest` and `bash scripts/check_no_data.sh`; summarise changes and doubts, then suggest two BUILD_LOG lines and name the next task (C7 Game plan page).