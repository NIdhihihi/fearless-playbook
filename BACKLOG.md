# Backlog: everything left to build

Each task is written to be pasted into Junie. Do tasks in order; `Needs` lists hard dependencies.
Tasks marked **[Should]** or **[Could]** are done only if the MVP is deployed and ahead of schedule.

## How to run every task (the wrapper)

1. **Ask mode.** Paste: `Read .junie/AGENTS.md, ARCHITECTURE.md, PRD.md and DESIGN.md. Do not change anything yet. Propose a plan for the task below and flag anything ambiguous.` then the task text.
2. **Code mode.** Paste: `Implement the plan. Add tests with invented data. Run pytest and bash scripts/check_no_data.sh and show me the output. Summarise what you changed and what you were unsure about.`
3. You review the diff, run the acceptance step yourself, commit, and add two lines to the build log.

## Shared definitions (put these in `src/fearless_playbook/constants.py`; `WINDOWS` already lives in `windows.py`, so import it from there)

- `MIN_N = 8`, `STRONG_N = 15`, `TOP_K = 10`, confidence level 95%, bootstrap 2000 resamples, seed 42.
- **Window:** `all` (every game of the team), `last_20` (the team's 20 most recent games), `last_10`. Order is `games.game_order`; the rule and its date sources are in `ARCHITECTURE.md`, and `windows.last_n_games` returns a team's window.
- **Team key:** `team_id`; display the most recent `team_name`.
- **First of team X** (drake, herald, tower, kill): the team of the earliest event of that kind in the game, by `clock_s`.
- **Locked champions at game n:** every champion picked by either team in games 1 to n-1 of the same series (hard Fearless).
- **Usual picks:** the `TOP_K` most picked champions of the team inside the window.
- **Denial count (game n):** how many of the team's usual picks are locked at game n.

---

## Part A: finish the foundation

### A1. Role decision and wiring (done)
Needs: Check 9 and Check 11 output.
- Add `role_usable` (boolean) to `roles`: True when `role_method == 'slot_order'` or `role_confidence == 'high'`.
- If Check 11 shows team-level accuracy below 90% or jungle accuracy below 95% on held-out series, set `role_usable` to False for every inferred row and keep only slot-order rows usable.
- Document the rule and the measured accuracy in `ARCHITECTURE.md`.
- Done when: `pytest` passes, the cache rebuilds, and Check 9 prints the share of usable role rows.

### A2. Draft phase column (done)
- Add `phase` (1 or 2) to `drafts`. Bans before the first pick are phase 1; picks 1 to 6 are phase 1; picks 7 to 10 and bans after the sixth pick are phase 2. Do not count bans.
- Done when: tests cover a normal draft, a missed phase-2 ban and two missed phase-1 bans.

### A3. Chronological game order (done)
- Add `game_order` (integer, one global order per game; a team's order is its games sorted by it) to `games`, using the rule in the shared definitions, plus `league`, `event` and `stage` columns.
- Done when: a test shows the order is stable and `last_20` returns the 20 most recent games.

---

## Part B: metrics and snapshot (no UI yet)

All outputs are plain Python dicts built from DataFrames; every number has its `n`.

### B1. Draft metrics: `metrics/draft.py` (done)
For each team and window:
- Ban rate per champion, split by phase 1 and 2: games the team banned it / games in window.
- Pick rate per champion, overall and by side (blue, red).
- First-pick share per champion (the team's first pick action).
- Player pools: for each `player_id` (name), games and pick counts per champion; attach `role` only if `role_usable`.
- Return top 15 per table sorted by count, each row `{champion, count, n_games, rate}`.
- Done when: tests check one hand-computed team; the output for Cloud9 Kia `all` looks plausible against its real drafts.

### B2. Fearless pool collapse: `metrics/fearless.py` (done)
For each team and window, for game numbers 1 to 5:
- `series_n`: series that reached that game.
- `locked_share_of_usual`: mean over those games of (locked usual picks / `TOP_K`). Usual picks come from the window.
- `top_fallbacks`: the 5 champions the team picks most at game n when two or more usual picks are locked, with counts.
- Value is null when `series_n < 5`.
- Done when: game 1 always has locked share 0; the share is non-decreasing on average across games; tests cover a Bo3.

### B3. Macro metrics: `metrics/macro.py` (done)
For each team and window, plus a league baseline (all teams, all games):
- First drake, herald, tower, kill: rate the team took it first, and median `clock_s` over the games where the team took it.
- Void grubs per game (mean), Baron first rate, game length median, win rate.
- Objective priority: average, per game, the share of first dragon, Herald, Void Grubs and first tower races won by 900 s; ties and races with no first taker are excluded. Its `n` is games with at least one decided race.
- Kills and towers lead at 15:00: team count minus opponent count of kill and tower events with `clock_s <= 900`, mean and median.
- Done when: tests with an invented game; medians are shown only when `n >= MIN_N`.

### B4. [Spike] Team net worth at 15:00 (done: passed, `gold_lead_15` added to B3)
- Inspect the extractor: each event's series state contains team-level `netWorth`. Add a table `team_nw` with `game_id`, `team_id`, `clock_s`, `net_worth`, sampled from the first envelope at or after 600, 900 and 1200 seconds.
- Report coverage, how many games have both teams at 900 s, and whether the values change over time (not frozen).
- If coverage is at least 95% and values vary, add `gold_lead_15` (team minus opponent at 900 s) to B3; otherwise leave the kills and towers lead as the early-game measure.
- Done when: a short report is printed and the decision is recorded in `ARCHITECTURE.md`.

### B5. Statistics helpers: `stats.py` (done)
- `wilson(k, n)` 95% interval; `newcombe_diff(k1, n1, k2, n2)` interval for a difference of proportions (Wilson-based).
- `bootstrap_median_diff(a, b)` percentile interval with the fixed seed.
- `label(n1, n2, ci_low, ci_high)` returns `strong`, `suggestive` or `not_enough_data` using the rules in `ARCHITECTURE.md`.
- Done when: tests compare against hand-calculated values and cover n below 8, between 8 and 14, and 15 or more.

### B6. The bridge: `metrics/bridge.py` (done)
For each team and window:
1. **Fearless denial (primary).** Use only games with `game_number >= 2` (game 1 is always denial 0, which would confuse the effect with game number). Split into `low` (0 or 1 usual picks locked) and `high` (2 or more). If either side has fewer than `MIN_N` games, return `not_enough_data` and the counts.
2. **Game 1 vs Game 2+.** **Side:** blue vs red.
3. **Exploratory champion cards.** For each of the team's usual picks: games with the champion vs without. Outcomes per comparison: first-drake rate, win rate, game length median. These get label at most `suggestive` plus `exploratory = true`, and the result carries `n_comparisons`.
- Outcomes for conditions 1 and 2 (`OUTCOMES` in `constants.py`): first-drake rate, median first-drake time, first-tower rate, median first-tower time, kills, towers and gold lead at 15:00 (B4 passed), game length median, win rate. Lead outcomes use the median per-game lead and also carry `share_zero_a`, `share_zero_b` and `interval_degenerate`.
- Each result: `condition`, `outcome`, `value_a`, `value_b`, `n_a`, `n_b`, `diff`, `ci_low`, `ci_high`, `label`, `league_diff` (same definition computed over all teams, each team classified by its own usual picks).
- Done when: tests with invented games; every result includes the league baseline; a run for Cloud9 Kia, T1 and G2 prints at least one `strong` or `suggestive` result per team (or an honest `not_enough_data`).

### B7. Snapshot builder: `snapshot.py` (done)
- Command: `python -m fearless_playbook.snapshot` writes `snapshot/manifest.json` (build date, windows, counts, software version), `snapshot/league.json` and `snapshot/teams/<team_id>.json` containing B1, B2, B3 and B6 for each window.
- No `game_id`, `series_id`, timestamps, event lists or per-game rows anywhere.
- Done when: a test scans every snapshot file and fails if it finds an id-like string or a per-game list; total size is under 15 MB; `scripts/check_no_data.sh` still passes with the snapshot committed (`.json` is allowed).

---

## Part C: the app (Streamlit + Plotly)

Reads only `snapshot/`. No access to the cache.

### C1. Skeleton and shared components (done)
- `app/Home.py` with multipage files for each screen, `.streamlit/config.toml` theme from `DESIGN.md`, a cached snapshot loader.
- Sidebar on every page: team (searchable, shows games), window (`all`, `last_20`, `last_10`).
- Components in `app/components.py`: `metric_card(value, unit, n, baseline)`, `confidence_badge(label)`, `thin_sample(value, n)` (grey), `bridge_card(result)`, `empty_state(message)`.
- Done when: tests on formatting and label logic; the app starts with the snapshot and shows the team selector.

### C2. Opponent overview page (done)
- Header with team name, games, series, window; a short note listing the filters used.
- Done when: switching team or window updates the header.

### C3. Draft tendencies page (done)
- Top bans by phase 1 and 2, top picks by side toggle, first-pick share, per-player pool table (player name, top champions with counts, role if usable).
- Player names come from `meta/rosters.csv` (`player_name`) into `roles`; the snapshot's draft `players` table holds names, never `player_id`.
- Every number shows `n`; rows under `MIN_N` are grey.
- Done when: page renders for Cloud9 Kia, a small team and a team with no data.

### C4. Fearless pool collapse page (done)
- Chart of locked share by game number with `series_n` labels, and a table of top fallbacks for game 3 and later.
- Done when: values with `series_n < 5` are hidden or greyed with an explanation.

### C5. Macro fingerprint page (done)
- Cards: first drake, herald, tower, kill, grubs, Baron, objective priority (B3), game length, lead at 15:00. Each shows the team value, the league baseline, `n`.
- Done when: medians below `MIN_N` show "not enough data".

### C6. Bridge page (done)
- Denial card first, then game number, then side, then a collapsed "exploratory champion splits" section.
- Each card: plain-language sentence, both values with `n`, interval, league baseline, confidence badge, footer "association, not cause".
- Done when: a card with `not_enough_data` shows the counts and no claim.

### C7. Game plan page (done)
- `plan_text.py`: template-based text only (no AI text) from the snapshot: top 3 bans with rates and `n`, expected game flow from macro cards, the two strongest bridge results with labels, data source and build date.
- Print stylesheet so the page prints to one page; no custom print button (use the browser print dialog or the page's export).
- Done when: tests on text generation with invented snapshots; the page fits one page in print preview.

### C8. Polish pass (done)
- Apply `DESIGN.md`: palette, Plotly template, tabular numbers, chart titles and units, empty and thin-sample states, contrast and font checks.
- Done when: a walk-through of all pages has no unlabelled number, no unreadable text and no missing `n`.

---

## Part D: optional features

### D1. [Should] Fearless series board (done)
- Page where the user selects the champions picked in each game of a hypothetical series; shows the locked set, which of the opponent's usual picks remain, and a ranked list of suggested bans (their unlocked usual picks by pick rate).
- Pure function in `metrics/series_board.py`, tested with invented data.

### D2. [Should] Self-scouting preset (done)
- A link or toggle that opens every page for Cloud9 Kia with the label "our team".

### D3. [Should] League baseline lines on the draft charts (done: chart support wired; awaits `league.json` `draft` block).

### D4. [Could, in this order] Explainable win estimate (logistic model with shown feature contributions); anti-strat ban ranking; approximate jungle route heatmap. (partial: win estimate and anti-strat ranking done; jungle route heatmap omitted because the snapshot excludes map coordinates and timestamps per `RULES.md`.)

---

## Part E: quality, CI and deploy

### E1. CI (done)
- GitHub Actions workflow: Python 3.12, install, `pytest`, `bash scripts/check_no_data.sh` on every push.

### E2. App requirements and deploy (done)
- `requirements.txt` for the app only (streamlit, pandas, plotly); the pipeline dependencies stay in `pyproject.toml`.
- Deploy on Streamlit Community Cloud from the public repo; main file `app/Home.py`.
- Verify what the platform does after inactivity and confirm the demo is reachable on the first visit; it must stay live and free through Feb 3, 2027.
- Done when: the link works in a private window on desktop and mobile; load time under 3 seconds after wake-up.

### E3. Outside tester
- One person uses the demo with no help for 10 minutes; record where they hesitate; fix the top three problems.

### E4. Data-safety audit (done)
- Run `scripts/check_no_data.sh` including history; search the repo for ids, paths and keys; confirm the snapshot test passes.

---

## Part F: submission

### F1. README final (done)
- Pitch, screenshots, live demo link, install and run steps, the data setup, a short methodology summary, the JetBrains tools used, limitations, license and the Riot disclaimer.

### F2. `METHODOLOGY.md` (done)
- Pipeline, metric definitions, the bridge method and its statistics, the role inference and its validation numbers, data cleaning decisions, and an honest limitations section (small samples, associations not causes, confounders).

### F3. `AI_WORKFLOW.md` (bonus case study) and tooling explanation (done)
- From the build log: what Junie did well, where it failed and how you corrected it, concrete before and after examples; which JetBrains tool did what.
- Commit `.idea` and `.junie` after checking for secrets and personal paths.

### F4. Demo video
- Record with the script in the Submission Checklist doc; at most 3 minutes; public on YouTube.

### F5. Final submission
- Run the pre-submit checklist, open the demo link in a private window, complete the Devpost form with repo, demo, video, description, methodology, tools and the bonus link, submit by **Jan 10**, and save a screenshot of the confirmation.

---

## Definition of done for the whole project

- Snapshot built from the full data; app deployed and public.
- Every displayed number has `n`; no number is shown under `MIN_N` as an insight.
- At least two bridge results a coach could act on, or an honest statement of what the data does not support.
- All required Devpost items submitted; repo contains no GRID data and passes the data check.
