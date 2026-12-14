---
sessionId: session-261212-214546-iher
---

# Requirements

### Overview & Goals
BACKLOG **B1** adds `src/fearless_playbook/metrics/draft.py`. For one team and one window (`all`, `last_20`, `last_10`) it returns plain Python dicts that describe **what the team bans and picks**. Each row carries its sample size `n`. There is no UI, no snapshot and no statistics yet. B2 (pool collapse), B3 (macro), B6 (bridge) and B7 (snapshot) all build on this module.

### League of Legends terms in plain language
| Term | Plain meaning |
|---|---|
| **Champion** | The character a player controls in a game (e.g. Ahri). There are 160+. |
| **Draft** | The phase before the game where both teams take turns choosing champions. Every game starts with one. |
| **Ban** | A team forbids a champion. Neither team can use it in that game. Teams ban what they fear or what the opponent loves. |
| **Pick** | A team claims a champion for one of its 5 players. Each team gets 5 picks per game. |
| **Phase 1 / Phase 2** | The draft has two rounds. Phase 1: first 6 bans and the first 6 picks (3 per team). Phase 2: the last 4 bans (if they happened) and the last 4 picks. Phase 2 is when teams react to what the other side picked. |
| **Side (blue / red)** | The team's starting corner of the map. Blue picks first, red gets the last pick. So blue and red drafts differ systematically. |
| **First pick** | The first champion a team chooses. It is usually the one they value most or fear losing. Blue's first pick is draft pick 1. Red's first pick is overall pick 2 or 3. |
| **Fearless draft** | Special rule: a champion used by *either* team in one game of a series is locked for the rest of that series. Pools shrink, so draft habits change in Games 2 to 5 (B2 and B6 measure this). |
| **Series / game** | A series is a Bo3 or Bo5 match. It is made of several games. |
| **Player pool** | The set of champions one player is seen playing, with counts. |
| **Role** | The lane a player takes: top, jungle, mid, bot, support. |
| **Window** | The slice of a team's games used: all, last 20 or last 10 (by `games.game_order`). |

### Scope
**In scope** (from BACKLOG B1), for each team and window:
- Ban rate per champion, split by phase 1 and phase 2.
- Pick rate per champion, overall and by side (blue, red).
- First-pick share per champion.
- Player pools: per `player_id`, games and pick counts per champion, with `role` only when `role_usable`.
- Every table is the top 15 rows sorted by count, each row `{champion, count, n_games, rate}`.
- Tests on one hand-computed invented team.
- Creating `src/fearless_playbook/constants.py`, which BACKLOG says to do, with the shared definitions.

**Out of scope:** intervals and labels (B5), pool collapse (B2), macro (B3), bridge (B6), snapshot file (B7), any Streamlit code, any change to the extractor or the cache schema, and any change to a metric definition or threshold.

### Functional Requirements
- **Denominator for ban and pick rates:** games the team played in the window. `n_games` in each row is that denominator, so the UI can grey rows when `n_games < MIN_N` (8).
- **By side:** the denominator is the team's games on that side, so `n_games` is the blue-game or red-game count.
- **Ban rate:** games where the team banned X / games in window, per phase. A game with a missed ban just has no row for it. It still counts in the denominator.
- **First-pick share:** games where the team's earliest pick (lowest `seq`) was X / games in window.
- **Player pools:** per player, `n_games` is the player's games for that team in the window. Each champion row is `{champion, count, n_games, rate}` with `rate = count / n_games`.
- **Output is JSON-safe:** native Python `int`, `float`, `str`, `None`, and no `game_id` or `series_id`. B7 writes it straight to snapshot JSON.
- **Deterministic:** rows sort by count descending, then champion name ascending.
- **Empty or unknown team:** returns `n_games = 0` and empty tables. It must not crash.
- **Team name:** shown as the most recent `team_name` (from the latest game in the window).

### Non-Functional
Pure functions on DataFrames, type hints on public functions, no new dependency, and tests that use invented data only.

# Technical Design

### Current Implementation
- `windows.py`: `WINDOWS = {all: None, last_20: 20, last_10: 10}` and `last_n_games(games, team_id, n)`. It returns the team's games sorted by `game_order`, trimmed to the N most recent.
- `games` table: `game_id`, `series_id`, `game_number`, `team1_id/team2_id`, `team1_name/team2_name`, `team1_side/team2_side` (`'blue'` or `'red'`, as used in `checks.py`), `game_order`, `winner_team_id`, and more.
- `drafts` table: `game_id`, `seq`, `kind` (`'ban'` or `'pick'`), `team_id`, `champion`, `phase` (1 or 2).
- `roles` table: `game_id`, `team_id`, `player_id`, `slot`, `champion`, `role`, `role_usable`, and more. It is the **only** place where a player is tied to a champion.
- Missing: `constants.py` and the `metrics/` package. `MIN_GAMES` in `roles.py` and the constants in `checks.py` are separate and must not be confused with the shared `MIN_N`.
- Tests live in `tests/` and use small hand-made DataFrames (see `tests/test_windows.py`) or the invented feed in `tests/synth.py`.

### Key Decisions
1. **Pure core plus thin loader.** `team_draft_metrics(games, drafts, roles, team_id, window)` takes DataFrames. A small `load_tables(con)` and a `__main__` CLI (like `checks.py`) read the DuckDB cache via `config.cache_path`. The CLI prints only aggregates, so you can run it on real data for the acceptance check. The CLI is the one thing not explicitly in B1, so it is flagged below.
2. **Reuse `last_n_games`.** Do not re-implement windows.
3. **Side of a game** is read from `team1_side` or `team2_side`, depending on which slot the team is in.
4. **Player pools come from `roles`** (player to champion per game, filtered by team and window game ids), not from `drafts`.
5. **Player role** (when `role_usable`): the most common usable role of that player in the window. It is `None` if the player has no usable role rows. Flagged below because the spec does not say which role to show.
6. **Row shape** is `{champion, count, n_games, rate}` everywhere. `TABLE_ROWS = 15` is added to `constants.py` (flagged).

### Data Models / Contracts
```python
Row = dict  # {champion: str, count: int, n_games: int, rate: float}

def team_draft_metrics(games, drafts, roles, team_id: str, window: str) -> dict:
    # {
    #  team_id, team_name, window, n_games, n_games_blue, n_games_red,
    #  bans_phase1: list[Row], bans_phase2: list[Row],
    #  picks_all: list[Row], picks_blue: list[Row], picks_red: list[Row],
    #  first_picks: list[Row],
    #  players: list[{player_id, n_games, role: str|None, champions: list[Row]}]
    # }
```
Small pure helpers: `_top_rows(counts, n_games)` for sorting, limiting to 15 and computing the rate, and one helper per table.

### File Structure
- Add `src/fearless_playbook/constants.py` with `MIN_N=8`, `STRONG_N=15`, `TOP_K=10`, `CONFIDENCE=0.95`, `BOOTSTRAP_RESAMPLES=2000`, `SEED=42` and `TABLE_ROWS=15`. `WINDOWS` stays in `windows.py`.
- Add `src/fearless_playbook/metrics/__init__.py` and `metrics/draft.py`.
- Add `tests/test_draft_metrics.py`.
- Edit `ARCHITECTURE.md` (the metric definitions rows), `BACKLOG.md` and `TASKS.md` (tick when done).

### Architecture Diagram
```mermaid
graph LR
  cache[(DuckDB cache)] --> loader[load_tables]
  loader --> core[team_draft_metrics]
  win[windows.last_n_games] --> core
  core --> out[dict with n per row]
  out --> b7[B7 snapshot later]
  out --> cli[CLI aggregate print]
```

### Risks
- **Wrong denominator** for side tables or player pools is the most likely bug. Tests assert each denominator explicitly.
- **Players who changed teams.** Filter `roles` by both `team_id` and the window's `game_id`s.
- **Null champions** in `drafts` or `roles`. Drop them from counts but keep them in `n_games`.
- **numpy types** would break JSON in B7. Convert to native types in the row helper.
- **Real-data check is yours.** The agent never reads real data. You run the CLI and paste the aggregates.

# Ambiguities and Contradictions

### Contradictions between documents
1. **Player "name" vs. what the cache has.** B1 says "for each `player_id` (name)". The `roles` table has only `player_id`. `rosters` is read from the CSV and `checks.py` only *guesses* a name column (`player_name`, `name`, `nickname`, `ign`), so a name may not exist. B1 can currently output ids only. Getting names would need an extractor and cache change, which is outside B1.
2. **"Top 15" vs. `TOP_K = 10`.** These are different things: `TOP_K` is the number of "usual picks" for B2 and B6, and 15 is B1's table length. 15 is also `STRONG_N`. No `TABLE_ROWS` constant exists, so I propose adding one.
3. **Player pool definition.** `ARCHITECTURE.md` says "distinct champions per player and **pick concentration**". B1 says "games and pick counts per champion". Concentration is not in B1. Per the rules, if code and doc disagree I stop and ask. I propose B1 follows the BACKLOG wording and the ARCHITECTURE row gets updated to match.
4. **Naming.** ARCHITECTURE calls it "Opened-with pick" and B1 calls it "first-pick share". Same metric, so one name should be used.
5. **Minimum n.** ARCHITECTURE and RULES say min n is 8 per metric ("8 per player" for pools). B1 does not say whether low-n rows are dropped. I propose keeping them with their `n_games`, because the UI greys them and B2 to B6 need counts.
6. **TASKS.md vs. BACKLOG.md.** TASKS Week 1 still has an open item "Ban and pick rates for 2 or 3 teams, sanity-checked" (that is B1's acceptance check). Week 2 lists the draft screens and the snapshot builder together, while BACKLOG puts all metrics (Part B) before any UI (Part C). They are not strictly in conflict, but B1 should tick the Week 1 item.
7. **"Plausible against its real drafts"** (B1 done-when) vs. the rule that the agent never reads real data. It works if you run the CLI and review it, and the agent only runs `pytest`.
8. **File name.** You said `AGENTS.md`. It lives at `.junie/AGENTS.md`, and BACKLOG says the same. Not a real conflict.
9. **Doc status.** ARCHITECTURE still labels the metric section `(planned)` and README says metrics are "next". Both need a small update when B1 is done.
10. **DESIGN screen 1** lists league, patch and recent-games filters, while BACKLOG C1 has only team and window. This matters later, not for B1.

### Open questions (my recommended default in bold)
1. **Player identity:** **output `player_id` only now and add names in a separate cache task**, or add the name column to the extractor first.
2. **Role to show for a player:** **the most common `role_usable` role in the window, else `None`**, or the role from the player's latest game.
3. **First-pick share:** **overall only, as written**, or also split by side. Red's first pick is not comparable to blue's.
4. **Acceptance tooling:** **add a small CLI (`python -m fearless_playbook.metrics.draft --team "Cloud9 Kia" --window all`) that prints aggregates only**, or leave it out and review in tests only.
5. **`constants.py` contents:** **create the full shared block listed in BACKLOG plus `TABLE_ROWS = 15`**, or only the constants B1 uses.
6. **Rows below `MIN_N`:** **keep with `n_games`**, or drop them.
7. **Tie-break:** **count descending, then champion name ascending** (nothing is specified in the docs).
8. **Ban scope:** only bans *made by the team* count. Bans made against the team are not included. This matches the "games the team banned it" wording, so I assume it is intended.

# Testing

### Validation Approach
Hand-built DataFrames (like `tests/test_windows.py`) feed `team_draft_metrics`. One invented team, T1, plays a few games, and every expected number is computed by hand and written in the test. Then run `pytest` and `bash scripts/check_no_data.sh`.

### Key Scenarios
- Ban rate in phase 1 vs. phase 2: counts and rates against the games denominator.
- Pick rate overall, and by side where the team is `team1` in some games and `team2` in others. The side denominators are right.
- First-pick share uses the lowest `seq` pick of the team, not the lowest `seq` of the game.
- Player pools: counts per champion, `n_games` per player, and `role` present only for `role_usable` rows.
- Window `last_10` or `last_20` excludes older games, and the output is identical for shuffled input.
- Sorting is count descending then champion ascending, and is limited to 15 rows.

### Edge Cases
- Game with a missed ban: still counts in the denominator, with no phantom ban.
- Team with zero games or an unknown id: empty tables, `n_games = 0`.
- Player with no usable role: `role` is `None`.
- Null champion rows are ignored.
- Result passes `json.dumps` (native types, no ids).

### Test Changes
Add `tests/test_draft_metrics.py`. No existing tests change. The real-data plausibility check for Cloud9 Kia is yours to run through the CLI.

# Delivery Steps

### ✓ Step 1: Add shared constants and ban, pick and first-pick tables in metrics/draft.py
`team_draft_metrics` returns the team header, ban rates by phase, pick rates (overall, blue, red) and first-pick share, with `n_games` on every row.

- Create `src/fearless_playbook/constants.py` with the shared definitions from BACKLOG (`MIN_N`, `STRONG_N`, `TOP_K`, confidence, bootstrap, seed) plus `TABLE_ROWS = 15`. Import `WINDOWS` from `windows.py`, not redefine it.
- Create the `metrics/` package and `metrics/draft.py` with the pure helper `_top_rows` (sort by count then champion, top 15, native types) and one helper per table.
- Use `windows.last_n_games` for the window and read the side from `team1_side` or `team2_side`.
- Write `tests/test_draft_metrics.py` for one hand-computed team: phase split, missed ban, side denominators, first-pick from the team's lowest `seq`, windows, empty team.

### ✓ Step 2: Add per-player pools with usable role
The metrics dict has a `players` list with per-champion counts and a role only when it is usable.

- Build pools from `roles`, filtered by `team_id` and the window's game ids, ignoring null champions.
- Per player: `player_id`, `n_games`, `role` (most common `role_usable` role, else `None`), and top-15 champion rows.
- Sort players by `n_games` descending, then `player_id`.
- Tests: a player who switched teams, a player with no usable role, and a JSON round trip (`json.dumps` works, no `game_id` or `series_id` in the output).

### ✓ Step 3: Add aggregate-only CLI, sync docs and run checks
You can run B1 on real data and see aggregates only; the docs match the code; `pytest` and the data check pass.

- Add `load_tables(con)` and a `__main__` entry in `metrics/draft.py` (`--team`, `--window`) that prints aggregates only, using `config.cache_path`.
- Update the `ARCHITECTURE.md` metric rows (pick rate by side, opened-with pick as first-pick share, player pool wording) and the `(planned)` status. Update the README status line. Do not repeat facts across files.
- Run `pytest` and `bash scripts/check_no_data.sh` and report the results.
- After you run the CLI for Cloud9 Kia and confirm it looks right: tick B1 in `BACKLOG.md` and the Week 1 ban and pick item in `TASKS.md`. Suggest two `BUILD_LOG.md` lines and name B2 as the next task.