---
sessionId: session-261225-162042-1g1m
---

# Requirements

### Overview & Goals
Next task in `BACKLOG.md` is **C8. Polish pass**: apply `DESIGN.md` to the finished pages (C2 to C7) so that a walk-through shows **no unlabelled number, no unreadable text and no missing `n`**. C8 itself adds no new feature, metric or page; it makes what exists consistent and readable. The user later approved the objective-priority metric follow-up below.

C8 is already complete. The user-approved objective-priority follow-up is in progress; final checks and delivery are pending.

### Scope
**In scope**
- Plotly template: one shared chart style (palette, fonts, titles with unit and `n`, axis labels) used by every chart.
- One palette in one place (`style.css` and `.streamlit/config.toml` already use the same hex values; `charts.py` repeats them).
- Tabular numbers, thin-sample and empty states, contrast (>= 4.5:1) and chart text (>= 12 px) checked by tests.
- An audit of every page for a number without its `n`, and fixes for any gap found.
- Mark C8 done in `BACKLOG.md` and tick "Polish, low-sample and empty states" in `TASKS.md`.
- Approved follow-up: implement objective priority in the macro metrics and page using the agreed definition below.
- Update `BUILD_LOG.md` with verified results, as requested.

**Out of scope**
- League and patch filters, baseline lines on draft charts (D3), self-scouting preset (D2).
- Any other change to a metric definition, threshold (`MIN_N = 8`) or label rule.
- New dependencies (including web fonts), deploy (E2), outside tester (E3).

### Plain-language guide to the game terms you will see
- **Series / Game:** teams play a best-of-3 or best-of-5 *series*; each match in it is a *game*.
- **Fearless draft:** before a game, teams take turns *banning* (blocking) and *picking* (choosing) champions (the playable characters). In Fearless, every champion picked by either team in earlier games of the same series is **locked** and cannot be picked again. Teams run out of favourites as the series goes on: that is the "pool collapse".
- **Usual picks:** a team's 10 most picked champions. **Denial** = how many of them are already locked.
- **Side:** blue or red; the two starting sides of the map.
- **Drake, Herald, Void grubs, Baron:** neutral monsters. Killing them gives the team bonuses; "first drake" is a common early-game measure of who controls the map. **Baron** is the big late-game monster.
- **Lead at 15:00:** gold, kills or towers ahead of the opponent 15 minutes in (a measure of how well the early game went).
- **Role:** top, jungle, mid, bot, support (position on the map).

### Acceptance (from `BACKLOG.md` C8)
Walk-through of all pages: no unlabelled number, no unreadable text, no missing `n`. Everything stays aggregate-only and reads `snapshot/` only.

# Technical Design

### Current Implementation
- `.streamlit/config.toml`: dark theme, accent `#22D3EE`, bg `#0B1426`, cards `#13213B`, text `#E6EDF7`, generic `sans serif`.
- `app/style.css`: the only custom CSS. Already has the font stack (Inter first, system fallback), `tabular-nums`, `.fp-card`, `.fp-thin` (grey, dashed), `.fp-badge-*`, `.fp-table` (real `<th scope="col">` headers), `.fp-empty`, and the print block for the game plan.
- `app/charts.py`: `bar_figure` and `collapse_figure` repeat the colours (`ACCENT`, `GREY`, `TEXT`, `GRID`) and the `update_layout` block (transparent background, font 13, margins). There is no shared template. Thin bars are grey and hatched (not colour alone, good).
- `app/components.py` (cards, tables, macro/bridge/plan builders) and `app/display.py` (pure formatting) are covered by `tests/test_app_display.py`, `test_app_charts.py` and the AppTest smoke suite `tests/test_app_smoke.py` (thin, empty and old-snapshot cases for each page).

### Gaps found against `DESIGN.md`
1. No shared Plotly template; layout and colours duplicated in two figure functions.
2. Inter is named but never loaded, so the font depends on the viewer's machine.
3. No test enforces contrast (4.5:1), chart text size (12 px) or "chart title has unit and n".
4. No automated check for "every number has its `n`" across all pages (only per-page string checks).
5. Print fit of the game plan is still unconfirmed (BUILD_LOG C7); needs a human browser preview.

### Key Decisions
- **One chart style module, no new dependency:** add a single `apply_style(figure, title, ...)` helper (or a registered `plotly.io.templates` entry) in `charts.py` and make both figure functions use it. Rationale: DESIGN.md asks for a "Plotly template"; keeping it in pure `charts.py` (no Streamlit import) keeps it testable.
- **Palette defined once:** colours live as constants in `charts.py` matching `style.css`/`config.toml`; a test asserts they agree so they cannot drift.
- **Contrast and font size as tests**, computed from the palette (WCAG ratio) rather than eyeballed.
- **Font:** keep the Inter-first system fallback unless you approve a web font (see Ambiguities).

### User-approved objective-priority follow-up
- Count first dragon, first Herald, first Void Grubs and first tower at or before 900 seconds (15:00).
- Per game, divide the number of decided objective races the team won by the number of decided races; exclude ties and objectives with no first taker by 15:00. Average those per-game shares. `n` is games with at least one decided race; keep `MIN_N = 8`.
- Add the metric to the macro aggregate and macro page with its `n` and league baseline; use invented-data tests and do not read or rebuild real snapshots.

### Proposed Changes
- `app/charts.py`: shared template/helper; every figure gets title with unit and `n`, axis titles, font >= 12 px (tick, label and bar text), marker or pattern in addition to colour.
- `app/style.css` and `.streamlit/config.toml`: only edits the audit proves necessary (e.g. any text colour under 4.5:1 on its background, consistent spacing, at most four cards per row). No second stylesheet.
- `app/components.py`, `app/display.py`, `app/plan_text.py`, `app/pages/*`: fix any number found without `n`, any unreadable or inconsistent thin/empty state, and wording that breaks the copy rules ("in N games", "association, not cause" in bridge footers, never "Cloud9 uses this").
- Docs: `BACKLOG.md` C8 marked done, `TASKS.md` tick. One-line wording only, no repeated facts.

### Risks
- AppTest cannot render CSS or charts visually, so the final visual walk-through and print preview are yours (the snapshot is aggregates, safe to view).
- Changing chart layout may break exact-string assertions in `tests/test_app_charts.py`; update those tests with the behaviour change.
- Over-polishing: keep one reviewable diff; no refactor of unrelated code.

# Ambiguities

Things I could not settle from the repo. Default assumption in bold; tell me if you want otherwise.

1. **Which file is `AGENTS.md`?** It lives at `.junie/AGENTS.md` (the BACKLOG wrapper names that path). **Assuming that is the one.**
2. **Web font (Inter).** DESIGN.md asks for Inter, but loading it means an external font request (and arguably a new dependency: ask-first rule). **Default: keep Inter-with-system-fallback, no download, and note it.** Alternative: bundle the font file in `app/`.
3. **Two-team colours.** DESIGN.md wants blue/orange for two teams, but the app only ever shows one team (cyan) plus a grey league baseline. **Default: no orange added now;** it matters only if D2 (self-scouting) or a comparison view is built.
4. **How to verify "walk-through".** I cannot see the screen. **Default: automated checks (AppTest + pure tests for contrast, font size, `n` on every number) and you do the eyeball walk-through and print preview with `streamlit run app/Home.py`.** This also closes the open C7 print-fit note.
5. **Overlapping docs.** `TASKS.md` has one line "Polish, low-sample and empty states" and BACKLOG has C8; **I treat them as the same task** and tick both. Note `BACKLOG.md` is the only place describing C8, so no duplicate wording is added.
6. **Tooltip for confidence badge.** DESIGN.md says the badge shows its rule in a tooltip; I will confirm this in the audit and fix if missing, but I have not verified it yet.
7. **Home page.** C8 lists "all pages"; **I include `Home.py`** in the audit.
8. **Tasks not done in earlier sessions** (TASKS.md still shows objective-timings and the Dec 28 decision unticked, and the LoL cheat sheet): **out of scope here**; I only flag that the checkbox state looks behind the BUILD_LOG.
9. **Session rule:** one backlog task per session; after C8 the next task is **E1 (CI)** unless you prefer to start Part D (optional).

# Testing

### Validation Approach
Run `pytest` (all must pass) and `bash scripts/check_no_data.sh` (result line must say OK). Invented data only (`tests/synth.py`, fixture in `tests/test_app_smoke.py`).

### Key Scenarios
- Palette in `charts.py`, `style.css` and `config.toml` agree; every text/background pair used has contrast >= 4.5:1 (computed WCAG ratio).
- Every figure from `charts.py` uses the shared style, has font sizes >= 12, a title containing a unit and `n`, and axis titles.
- Thin bars carry a hatch pattern, not only grey.
- AppTest over all pages (including `Home.py`) for a normal, a thin (7 games) and an empty (0 games) team: no exception, each card/table value has an accompanying `n`, thin values carry the grey class and no recommendation.

### Edge Cases
- Team with no name, window with 0 games, old snapshot without blocks, missing league baseline: still render the existing notices.
- Game-plan page keeps its print rules intact.

### Test Changes
Extend `tests/test_app_charts.py` (style, fonts, titles) and `tests/test_app_smoke.py` / `tests/test_app_display.py` (n on every number, contrast). Update assertions only where behaviour intentionally changes.

# Delivery Steps

### ✓ Step 1: Add a shared Plotly chart style in charts.py
Both chart functions use one shared style, and a test enforces it.

- Define the palette once in `app/charts.py` and add a single style helper or registered Plotly template (transparent background, font >= 12 px, grid colour, margins).
- Refactor `bar_figure` and `collapse_figure` to use it; keep the hatch pattern on thin bars and the existing title builders (`chart_title`, `collapse_title`) with unit and `n`.
- Add tests in `tests/test_app_charts.py`: font sizes >= 12, titles carry unit and `n`, axis titles present, palette matches `style.css` and `.streamlit/config.toml`.

### ✓ Step 2: Check and fix contrast, typography and spacing
Every text colour meets 4.5:1 on its background, and the style files agree.

- Add a small WCAG contrast test over the palette pairs used in `app/style.css` (text, grey, badge, thin, empty-state colours on card and page backgrounds).
- Fix any failing colour in `app/style.css` or `.streamlit/config.toml`; keep a single stylesheet and tabular numbers.
- Keep the Inter-with-system-fallback font stack (no download) unless you approve otherwise; confirm cards are at most four per row.
- Confirm the game plan print block still works (browser print preview left to you).

### ✓ Step 3: Audit every page for missing n and weak states
A walk-through of all pages (Home plus six pages) shows no number without its n and consistent thin and empty states.

- Add AppTest checks in `tests/test_app_smoke.py` over normal, thin (7 games) and empty (0 games) teams: values appear with `in N games` or `n =`, thin values use the grey classes, empty states name the filter.
- Fix the gaps found in `app/components.py`, `app/display.py`, `app/plan_text.py` or `app/pages/*`, including copy rules ("association, not cause" in bridge footers, plain wording, badge tooltip with the rule).
- Do not change any metric definition, threshold or label rule.

### ✓ Step 4: Update status docs and run the final checks
C8 is recorded as done, and pytest and the data check pass.

- Mark C8 done in `BACKLOG.md` and tick the polish line in `TASKS.md`; no duplicated wording.
- Run `pytest` and `bash scripts/check_no_data.sh`, then report both outputs.
- Summarise what changed and what is uncertain; suggest two lines for `BUILD_LOG.md` (not written unless asked), name the next task (E1, CI) and prompt a new session.

### ✓ Step 5: Implement the approved objective-priority macro metric
The aggregate, macro page, tests and active metric documentation all use the approved definition above.

- Add the per-game share to `metrics/macro.py` and ensure it is included in team and league aggregates and snapshots.
- Add the macro card with a sample size and league baseline; preserve thin and old-snapshot behavior.
- Add invented-data tests with hand-calculated values, including ties, missing objectives and the 15:00 boundary.
- Update the relevant B3/C5 and architecture wording without changing `MIN_N` or bridge outcomes.

### ✓ Step 6: Run final checks, commit and push
The metric and C8 documentation changes are validated and recorded, but the commit action was rejected by the execution environment; no commit or push was made.

- Run `pytest`, `bash scripts/check_no_data.sh` and `git diff --check` after the final edits.
- Update `BUILD_LOG.md` with the actual results and remaining manual browser/print checks.
- Review `git status`; commit and push remain blocked after the explicit rejection.