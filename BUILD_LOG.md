# Build Log: Fearless Playbook

## Dec 9, 2026
- Finalized PRD, Technical Design, Task Plan, and Submission Checklist.
- Set up PyCharm + Air environment and isolated GRID starter data outside repo.
- Built local DuckDB cache (1,698 games) and ran all 7 data checks; confirmed Hard Fearless across all 20 events and validated Bridge sample sizes (30-40 champions >= n=8 per major team).
- Implemented data cleaning with Junie (Ask -> Code mode): filtered invalid sessions, aborted drafts (<10 picks), substitute roster slots, and orphan rows; added unit tests.
- Step 3 complete: cleaned cache to 1,697 valid games, 16,970 starter roster rows, and 98.9% standard draft match rate with zero orphans.
- Step 4a complete: added position-based draft phase column (1 vs 2) handling missed bans, updated ARCHITECTURE.md, and added unit tests.
- Step 4b complete: added player champion extraction (99.9% coverage), built roles table (16,970 rows), and verified via Check 8 that slots 0..4 cleanly map to Top, Jungle, Mid, Bot, and Support.

## Dec 12, 2026
- A1 complete: added roles.role_usable (slot_order, or inferred high when the Check 11 gate passes: team 97.4% >= 90%, jungle 98.9% >= 95%). Real cache: 16,945 of 16,970 role rows usable (99.9%); the 5 unusable game-teams are 4 medium and 1 low. Check 9 prints the usable share.
- Gate is a recorded constant (INFERRED_ROLES_USABLE) in roles.py; weakest slice is one-game series at 88.4% team accuracy, documented not gated. HIGH_MARGIN and MEDIUM_MARGIN unchanged.
- Docs: added Environment and Git rules and the no-repeat rule to .junie/AGENTS.md, marked A1 and A2 done in BACKLOG.md, ticked finished items in TASKS.md.
- A3 complete: games gets game_order (started_at, then series scheduled_start, then numeric series_id as a proxy), plus event, league (event text before " - ") and stage; windows.last_n_games returns a team's N most recent games. Fixed a pandas date-format guess that turned differently written dates into missing ones; the build report lists games per date source.
- Real-data build after A3: all 1,697 kept games ordered by started_at (0 scheduled_start, 0 fallback); 1 game dropped for an invalid session.
- Re-ran checks: totals reconcile (1,697 games, 3,394 game-teams, 728 series) and the Check 11 gate still passes (team 97.4%, jungle 98.9%). Kept HIGH_MARGIN 3.0 and MEDIUM_MARGIN 1.0: the suggested 1.43 is just the minimum held-out margin, not evidence.
- Docs: refreshed stale counts and the roles row in ARCHITECTURE.md, the window rule in BACKLOG.md, status and doc list in README.md, layout in .junie/AGENTS.md. Next task: B1.

## Dec 14, 2026
- B1 complete: metrics/draft.py returns ban (phase 1 and 2), pick (all, blue, red), first-pick and per-player pool tables, top 15 rows each as {champion, count, n_games, rate}; constants.py added with the shared thresholds and TABLE_ROWS = 15.
- Decisions: player_id only (the cache has no player names); rows under n = 8 are kept with n_games; first-pick share is overall only; only bans the team made count; player role is the most common role_usable role, else None.
- Aggregate-only CLI added (python -m fearless_playbook.metrics.draft --team ... --window ...). Cloud9 Kia all-window output checked on real data: 142 games (69 blue, 73 red), player and pick counts consistent. 14 new tests, 124 pass.
- Re-ran checks: totals reconcile (1,697 games, 3,394 game-teams) and Check 11 still passes (team 97.4%, jungle 98.9%). Kept HIGH_MARGIN 3.0 and MEDIUM_MARGIN 1.0; the suggested 1.43 is the minimum held-out margin, not evidence.
- Docs: ARCHITECTURE.md metric rows and status labels, README.md status and usage, .junie/AGENTS.md layout, BACKLOG.md and TASKS.md ticked. Not yet checked on real data: T1 and G2 Esports. Next task: B2 (Fearless pool collapse, metrics/fearless.py).
- B2 done: metrics/fearless.py plus shared metrics/pool.py (usual picks, gap rule, locked champions); usual picks come from the window, and games after a missing game number are excluded.
- Share and fallbacks are null under 5 series (game 1 too); a short pool divides by its real size; real-data runs on Cloud9 Kia, T1 and G2 show 0% at game 1 and a rising share; pytest and check_no_data.sh pass. Next task: B3.
- B3 done: metrics/macro.py (first drake/herald/tower/kill, grubs, Baron, game length, win rate, kills and towers lead at 15:00) for team windows and league baseline; ties in the same second count for neither team, medians null below 8; 15 new tests, 159 pass
- B3 verified on real data: Cloud9 Kia 142, T1 108, G2 117 games; league win rate and first-drake rate exactly 0.5; Cloud9 Kia last_20 first-drake 0.75 vs 0.55 overall. Next task: B4 (net worth spike).
- B4 spike: extractor samples team net worth (games[].teams[].netWorth) at 600/900/1200 s into team_nw; aggregate-only team_nw_report; real run: 100% both-teams coverage, non-zero and changing, gate passed.
- B4 decision: gold_lead_15 added to macro metrics (team minus opponent at 900 s, median null below 8); kills and towers lead kept alongside. Next task: B5 (stats.py).
- B5 done: stats.py with Wilson, Newcombe and bootstrap-median intervals (seed 42, 2,000 resamples) and the three-way label; 23 new tests with hand-calculated values, 203 pass.
- B5 label rule resolved in ARCHITECTURE.md: 8 to 14 games is always Suggestive; 15 or more with an interval including zero is shown as 'no clear difference'. Next task: B6 (the bridge, metrics/bridge.py).
- B6 done: metrics/bridge.py with Fearless denial (low 0-1 vs high 2+ locked usual picks, games 2+ only), Game 1 vs 2+, side, exploratory champion cards and a league baseline; lead outcomes use median plus bootstrap with share_zero and interval_degenerate flags; 235 tests pass.
- B6 real-data run: Cloud9 Kia, T1 and G2 Esports all give strong or suggestive results or an honest not_enough_data; the side first-drake gap is a league-wide effect; low-denial group is thin (T1 4, G2 8, Cloud9 Kia 15 games); towers_lead_15 median is mostly 0 (65% degenerate intervals); champion card printout ranks within each outcome. Next task: B7 (snapshot builder).
- B7 done: snapshot.py writes manifest.json, league.json and teams/<team_id>.json (draft, Fearless, macro, bridge for all three windows) as strict sorted-key JSON, with a built-in privacy check (forbidden keys, date-like values, long lists, 15 MB limit); player pools left out until names exist; 261 tests pass.
- B7 real-data run: cache rebuilt (1,697 games, 10,182 team_nw rows); snapshot wrote 44 teams, 46 files, 2.71 MB and the privacy check passed. Next task: C1 (app skeleton and shared components).
- C1 done: Streamlit skeleton in app/ (navy theme, team and window sidebar, metric_card, confidence_badge, thin_sample, bridge_card, empty_state, six placeholder pages for C2 to C7); pure display.py and snapshot_loader.py are tested without Streamlit; the app reads only snapshot/ and computes no metric.
- C1 decisions: bridge sentences run from the reference group to the 'When' group (signs flipped from the stored a minus b); default team is the one with the most games; league and patch filters not built; app extra added to pyproject.toml; 319 tests pass. Next task: C2 (Opponent overview).

## Dec 15, 2026
- C2 done: Opponent overview page with a header (team, games, series, window) and a filter note that follow the sidebar team and window; 0 games shows the empty state, under 8 games is grey with the standard note.
- Snapshot teams/<team_id>.json now carries counts (n_games, n_series) per window, so the page shows the window's numbers; an old snapshot shows 'series: rebuild the snapshot'. League and patch filters are still not built and the note says so; 344 tests pass. Next task: C3 (Draft tendencies page).
- C3 done: Draft tendencies page with ban rounds 1 and 2, picks by side, first picks and player pools, each with a chart and a table with n; rows under 8 games are grey.
- Player names (player_name from rosters.csv) are now in the snapshot draft players table, never player_id; RULES.md and ARCHITECTURE.md updated; 367 tests pass. Next task: C4 (Fearless pool collapse page).

## Dec 16, 2026
- C4 done: Fearless pool collapse page with a locked-share line per game number (n = series under each game), a usual picks table and Games 3 to 5 fallbacks.
- C4 decisions: hidden under 5 series, fallback rows grey under 8 games; locked-share points with 5 to 7 series are shown with n, not grey; 384 tests pass, data check OK. Next task: C5 (Macro fingerprint page).
- C5 done: Macro fingerprint page with nine cards (first drake, herald, tower and kill each show a rate and a median time; grubs, Baron first, game length, gold and kills lead at 15:00), each with n and a league baseline.
- C5 decisions: median times under 8 games show 'Not enough data'; league baseline is all teams and all games, not per window; added a grubs display kind; tower lead and objective priority left out; 403 tests pass, data check OK. Next task: C6 (Bridge page).

## Dec 21, 2026
- C6 done: Bridge page with denial, game number and side sections (nine cards each), a games-per-denial-count table and a collapsed exploratory champion expander with a chance-comparisons note.
- C6 decisions: a section where every result is not_enough_data shows one notice with both group counts instead of nine identical cards; champion cards under 8 games on a side are hidden and counted, with no league baseline; 422 tests pass, data check OK. Next task: C7 (Game plan page).
- C7 done: Game plan page (plan_text.py for wording, plan_page for layout, print CSS) with top bans, expected game flow, the two strongest bridge results and a source and build-date footer.
- C7 decisions: first-round bans only; bridge results ranked strong, then suggestive, then denial, game number, side, then larger sample; a thin team gets a greyed page with no bridge claims; 445 tests pass, data check OK. Print fit in a browser preview still to confirm. Next task: C8 (Polish pass).

## Dec 25, 2026
- C8 polish is complete, with shared chart styling, contrast checks and number-with-sample page tests. A later user-approved follow-up adds objective priority to the macro metric and page; `MIN_N` remains 8.
- Objective priority averages each game's share of decided first dragon, Rift Herald, Void Grubs and first tower races won by 15:00; ties and no-taker races are excluded. Gold lead uses the first net-worth sample at or after the 15:00 target. Verification: 496 tests passed; `scripts/check_no_data.sh` reported OK. Browser walk-through and game-plan print preview remain manual; next task: E1 (CI).

## Dec 26, 2026
- E1 done: added GitHub Actions CI workflow (.github/workflows/ci.yml) running Python 3.12, pytest and check_no_data.sh with full git history on push and pull_request.
- Verification: 496 tests passed and git data-safety check reported OK; next task: league/patch filters (separate session) and E2 (deploy).

## Dec 27, 2026
- Filters done: added pre-computed league and patch slices in snapshot.py and mutually-resetting League/Patch sidebar filters across all app pages.
- Verification: 500 tests passed and git data-safety check reported OK; run snapshot builder locally before E2 (deploy).
- E2 done: added app-only requirements.txt, src/ sys.path guards, and slimmed league/patch slices to the all window without exploratory champion cards (snapshot 37.2 MB -> 11.50 MB, build 46m -> 11m45s; 500 tests passed).
- Deployed NIdhihihi/fearless-playbook (main, app/Home.py, Python 3.12) to Streamlit Community Cloud at https://fearless-playbook-agccigvjrktmregwdi3eux.streamlit.app/; verified Home, Opponent overview, Draft tendencies and LEC filter (44 teams, 1697 games, 0 errors).
- D1 done: added pure metrics/series_board.py and app/pages/7_Fearless_series_board.py with Games 1-4 pick selectors, locked/remaining usual picks, and suggested bans ranked by pick rate (511 tests passed, check_no_data.sh OK).
- Docs updated: marked D1 done in BACKLOG.md, ticked implemented macro item in TASKS.md, and refreshed status in ARCHITECTURE.md, README.md and .junie/AGENTS.md.
- E4 done: check_no_data.sh (including git history) reported OK; tracked-file scans found 0 forbidden extensions, IDs, personal paths or secrets (including .idea/ and .junie/).
- Snapshot audit passed: check_snapshot validated 46 files (11.50 MB) and tests/test_snapshot.py passed (35 passed); marked E4 done in BACKLOG.md.
- D2 and D3 done: added Cloud9 Kia self-scout sidebar toggle ("Our team" header tag) and optional dashed league baseline lines in bar_figure() wired to league.json draft block when present.
- D4 partial: added pure metrics/win_estimate.py (explicit heuristic log-odds model), metrics/anti_strat.py, and app/pages/8_Win_estimate_and_anti_strat.py; jungle heatmap omitted because snapshot excludes coordinates/timestamps (524 tests passed, check_no_data.sh OK).
- F1, F2 and F3 done: finalized README.md and wrote METHODOLOGY.md and AI_WORKFLOW.md covering pipeline, statistics, role validation, JetBrains tooling, before/after corrections and limitations.
- Marked F1-F3 done in BACKLOG.md and TASKS.md; check_no_data.sh reported OK.
