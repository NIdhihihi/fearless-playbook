# Architecture and Metric Spec

Status key: **built** = in the repo and tested, **planned** = next on the task list, **partly built** = some parts built.

## Overview

A Python pipeline turns GRID feeds into small aggregate tables; a Streamlit dashboard
reads only those aggregates. Raw feeds and the local cache never leave the developer's machine.

```
GRID feeds (.jsonl.zst, local)
   -> extract.py            [built]   streams events into a DuckDB cache
   -> checks.py             [built]   week-1 data checks
   -> metrics / aggregate   [built] per team and window (all, last 20, last 10); draft, Fearless pool, macro and bridge metrics and stats.py (intervals, label)
   -> snapshot (aggregates) [built]   the only data file that is committed (see Snapshot below)
   -> Streamlit app         [built]      skeleton, dossier sidebar navigation, top command bar (team, window, Filters popover with self-scout toggle, league, patch), shared components, Opponent overview, Draft tendencies (with optional baseline line), Fearless pool collapse, Macro fingerprint, Bridge, Game plan (`plan_text.py` words the plan), Fearless series board, and Win estimate & anti-strat pages built; C8 polish complete; deployed on Streamlit Community Cloud; reads the snapshot
```

## Stack

| Layer | Choice |
|---|---|
| Language | Python 3.10+ |
| Feed reading | `zstandard` streaming |
| Local store | DuckDB (git-ignored cache) |
| Analysis | pandas, Wilson and bootstrap intervals |
| Dashboard | Streamlit with Plotly |
| Tests | pytest on an invented feed |
| Hosting | Streamlit Community Cloud, aggregate snapshot only |
| JetBrains tools | PyCharm (code), Junie or Air (scaffolding, tests, refactors), DataGrip (cache browsing) |

## Cache tables (built)

| Table | Contents |
|---|---|
| `games` | One row per clean game (valid session, exactly 10 picks): series, number, patch, teams, sides, winner, `length_s`, `ban_count`, `event`, `league`, `stage`, `game_order` (see below) |
| `rosters` | Players of kept games per team in file order, with `slot` 0 to 4 (slots 5 and higher dropped) |
| `series` | Series metadata (event, stage, teams) |
| `drafts` | Ordered pick and ban actions of kept games with team, champion and `phase` (1 or 2) |
| `events` | Dragons, Baron, Herald, grubs, Atakhan, scuttlers, towers, kills with game-clock second, team, player, position, net worth |
| `team_nw` | Team net worth (gold) of kept games: `game_id`, `team_id`, `clock_s`, `net_worth`, `mark` (600, 900 or 1200). One row per team from the first state at or after the mark that has `games[current].teams[].netWorth` (current = highest `sequenceNumber`); `clock_s` is that state's real clock, however late. Player gold is not used |
| `roles` | One row per roster player of kept games: `game_id`, `team_id`, `player_id`, `player_name` (from `meta/rosters.csv`, only when it has the column), `slot`, `champion` (`games[].teams[].players[].character.name` of the series state), `role` (top, jungle, mid, bot, support), `role_method` (`slot_order`, `inferred_series` or `inferred_game`), `role_confidence` (`high`, `medium`, `low`; null for `slot_order`), `role_usable` (boolean, never null: true for `slot_order` rows and for inferred rows with `high` confidence, see below), `role_by_slot` (from roster order: 0 top, 1 jungle, 2 mid, 3 bot, 4 support), `jungle_verified`. `role`, `role_method` and `role_confidence` are null for game-teams that cannot be assigned (fewer than 5 roster rows, or no ordered game-team to learn from) |

**`game_order`.** One global chronological position per kept game (1 = oldest), so a team's window is its
games sorted by `game_order` (`windows.last_n_games`). Date: `started_at` from `meta/games.csv`, else the
series' `scheduled_start`; ties by `game_number`, then `game_id`. A game with neither date is a proxy: it is
placed before all dated games, in numeric `series_id` order, so it never enters a recent window. The build
report prints the games per source. `event` and `stage` come from `series`; `league` is the `event` text
before " - " (the whole text if there is none); a game without a series row gets `unknown`.

Roster order is role order only in ordered game-teams (Check 10). In other game-teams roles are inferred in
`roles.py` from champions and player history; `role_method` and `role_confidence` say how. The scuttler test
(`jungle_verified`) is informational only, because laners also take scuttlers, and must not gate any metric.
Check 11 validates the inference. The confidence thresholds (`HIGH_MARGIN`, `MEDIUM_MARGIN`) are provisional
until confirmed from Check 11.

**`role_usable`.** Metrics that show a player's role use only rows with `role_usable` true: `role_method`
is `slot_order`, or `role_confidence` is `high`. Rows without a role, and inferred `medium` or `low` rows, are
false. Gate: inferred roles are usable only if Check 11 (5-fold by series, held-out ordered game-teams) shows
team accuracy (all five roles right) of at least 90% and jungle accuracy of at least 95%; otherwise every
inferred row is false and only `slot_order` rows stay usable. Measured: team 97.4% (1,402 game-teams), jungle
98.9% (1,402 players), so the gate passes. Check 11 is too slow for the cache build, so the result is recorded
as `INFERRED_ROLES_USABLE` in `roles.py`; after a re-run that fails, set it to false and rebuild. Check 9 prints
the usable share of roles rows. The accuracy is optimistic: the held-out games are ordered, so they have clear
champion evidence, and teams with one game in the series scored only 88.4% team accuracy (below the 90% line;
documented, not gated). `medium` rows scored 65% per player and 25% per team (1 of 4 game-teams), too few to judge.
`HIGH_MARGIN` 3.0 and `MEDIUM_MARGIN` 1.0 stay: the 1.43 that Check 11 suggests is just the smallest held-out
margin, and only 5 game-teams lie below 3.0.

## Data findings (full run: 728 series, 1,697 kept games, 3,394 game-teams)

| Check | Result | Consequence |
|---|---|---|
| Draft order | 98.9% of the 1,697 kept games follow 6 bans, 6 picks, 4 bans, 4 picks; the rest miss a ban | Keep games with all 10 picks; drop aborted drafts; `phase` is set by position |
| Draft rows vs games | Before cleaning: 1,739 drafted games vs 1,698 game rows; after cleaning: 1,697 games, no orphan rows | Drop orphan draft and event rows from invalid sessions |
| Fearless variant | 0% own-pick and 0% opponent-pick repeats in all 20 events | Hard Fearless: a pick by either team locks that champion for the rest of the series |
| Roles | Roster slot 1 takes 57% of jungle objectives; other slots 4% to 14%; only 1,402 of 3,394 game-teams have an ordered roster (Checks 10, 11) | Slot order is trusted only for those; other roles are inferred (`roles` table) |
| Game length | 1,697 games, min 1,312 s, median 1,919 s, max 3,556 s | Final game clock is usable for game length |
| Net worth | `events.net_worth` is one player at a time: 72.6% (minute 10) and 79.0% (minute 15) of team-games. Team level (`team_nw`, B4): both teams read at 600, 900 and 1,200 s in 1,697 of 1,697 games (100%), all non-zero; the 900 s value differs from the 600 s value in 100%; 1 game with a reading over 30 s late at 600 s, 0 at 900 s, 1 at 1,200 s | Gate passed (900 s coverage, non-zero and changed all >= 95%; the 95% for the last two was proposed, as BACKLOG gives no number): `gold_lead_15` added to the macro metrics |
| Teams | 53 teams, 38 with at least 30 games; Cloud9 Kia has 142 games in 53 series | Show all teams, grey out thin ones |
| Bridge samples | Champions with n >= 8 on both sides: 40 (Cloud9 Kia), 31 (T1), 30 (G2); with n >= 15: 14, 5, 4 | Single-champion splits cannot carry the bridge |

Other facts: events carry the game clock inside the series state and belong to the game
with the highest game sequence number at that moment. Some feeds emit only typed drake
events, others only a generic dragon event, others both; the extractor merges them into
one `dragon` kind and keeps the type.

## Metric definitions (draft, Fearless pool, macro and bridge metrics built)

A game belongs to a team if the team played it. Every rate carries its game count.
Each draft action has a `phase`, set from its position relative to the picks, not from a ban
count (some games have missed bans): an action is phase 2 when at least six picks come before it
in `seq` order, otherwise phase 1. So picks 1 to 6 and bans before the sixth pick are phase 1;
picks 7 to 10 and bans after the sixth pick are phase 2.

| Metric | Definition | Minimum n |
|---|---|---|
| Ban rate | Games where the team banned X / games the team played, split by phase 1 and 2 | 8 |
| Pick rate | Games where the team picked X / games played; by side: / games played on that side | 8 |
| First-pick share | Share of games where the team's first pick (lowest `seq`) was X | 8 |
| Player pool | Per player: games and pick counts per champion, from `roles` (games the player played for the team); `role` only when `role_usable`. Players are grouped by `player_id` but output as `player_name` (the latest name in the window; a shared name gets ' (1)', ' (2)'), never the id; sorted by games, then name | 8 per player |
| Pool collapse | For game n, the share of the team's usual picks (its ten most picked champions in the window) that are locked at the start of game n (picked by either team in games 1 to n-1 of the series); a share needs at least 5 usable series that reached game n, and a window needs at least 5 games for usual picks. Game n of a series is usable only if every game number 1 to n-1 of that series is among the kept games | 5 series per game number |
| First drake, herald, tower, kill | Games where the team took it first / games played (a tie in the same second counts for neither team; elder drakes and events without a team are ignored), and the median game-clock second over the games where the team took it first; the median is null below 8 such games | 8 |
| Void grubs, Baron | Mean grubs the team killed per game; Baron: games where the team took it first / games played | 8 |
| Objective priority | In each game, the share of first dragon, Herald, Void Grubs and first tower races won by the team by 900 s; average per-game shares over games with at least one decided race. Ties and races with no first taker by 900 s are excluded; `n` counts those games | 8 |
| Game length, win rate | Median seconds at game end; games won / games with a recorded winner | 8 |
| Early lead at 15:00 | Team champion kills and towers minus the opponent's, each counted up to `clock_s` 900 (inclusive); mean and median per game, the median null below 8 games | 8 |
| Gold lead at 15:00 (`gold_lead_15`) | Team net worth minus the opponent's at the 900 s `team_nw` reading (first state at or after 900 s); mean and median per game, the median null below 8 games; only games where both teams have a reading count in `n` | 8 |

Draft metrics (`metrics/draft.py`) are tables of the top 15 rows by count, then champion name. Each row is
`{champion, count, n_games, rate}`, where `n_games` is the denominator above. Rows under the minimum n are kept
with their `n_games`, so the UI can grey them. Only bans made by the team count.

Macro metrics (`metrics/macro.py`) are dicts that carry `n`; the league baseline pools every team-game (two per
game), so its first-objective rates and objective-priority share are about 50% by construction.

## The bridge (built)

Question: when the draft condition changes, how does the way the team plays change?

**Primary condition: Fearless denial.** For each game from Game 2 on, take the team's usual top
picks (the ten most picked champions across its games in the selected window) and count how many
are already locked by earlier games of the series. Only usable games count (the gap rule of Pool
collapse). Two groups: **low** (0 or 1 usual picks locked) and **high** (2 or more); the difference
is low minus high. Game 1 is left out because it always has denial 0, which would confound denial
with game number. The output lists the games at each denial count (0, 1, 2, 3, 4 or more) next to
the split so it can be checked. Fewer than 8 games in either group gives `not_enough_data` with
both counts and no difference. It is the one insight specific to Fearless.

**Secondary conditions:** Game 1 minus Game 2 and later; Blue minus Red side. Both use every game
of the window.

**Champion-level cards (exploratory):** only for a team's usual picks (games with the champion
minus games without it; first-drake rate, win rate, game length), always labelled exploratory.
With many outcomes and champions, some differences appear by chance, so a card is never labelled
Strong and each result carries `n_comparisons` (outcomes x conditions, plus 3 per usual pick).

**Outcomes** (`OUTCOMES` in `constants.py`): first-drake rate, median first-drake time,
first-tower rate, median first-tower time, kills, towers and gold lead at 15:00 (medians of the
per-game lead), game length median, win rate. Definitions are exactly the macro metrics' above (a
rate divides by the games with a value; a time median covers only the games where the team was
first, and `n` counts those games); `bridge.py` reuses the macro helpers. A lead result also
carries `share_zero_a` and `share_zero_b` (share of games with a lead of exactly 0) and
`interval_degenerate` (the bootstrap interval is a single value, likely with leads this small).

**Method:** outcome in group a minus group b, and an interval (Newcombe, built from Wilson
intervals, for rates; bootstrap for medians), next to the same difference for the league (every
team's games, each classified by that team's own usual picks).

| Label | Rule |
|---|---|
| Strong | At least 15 games on each side and the interval excludes zero |
| Suggestive | At least 8 games on each side and not Strong (8 to 14 games with any interval, or 15 or more games with an interval that includes zero) |
| Not enough data | Fewer than 8 games on either side; greyed, never shown as an insight |

A Suggestive result with at least 15 games on each side and an interval that includes zero is displayed as
'no clear difference', not as a hint.

The tool reports associations, not causes. Opponent strength, patch and side can
confound a difference, so each card states `n`, the interval and the league baseline.

## Snapshot (built)

`python -m fearless_playbook.snapshot [--cache PATH] [--out DIR]` (`snapshot.py`) reads the cache once, runs the
existing draft, Fearless pool, macro and bridge functions for every team and window, and writes strict,
sorted-key JSON (default folder `snapshot/`, or `FP_SNAPSHOT`). It adds no metric logic.

| File | Contents |
|---|---|
| `manifest.json` | `built_on` (date only), `software_version`, `windows`, `counts` (teams, games), `teams` (`team_id`, `team_name`, `n_games`), plus `leagues`, `patches` (`{name, n_games}`) and `slice_teams` per filter slice |
| `league.json` | `macro` (league baseline) and `bridge` per window, plus `slices` per league/patch filter |
| `teams/<team_id>.json` | `team_id`, `team_name`, and per window (`all`, `last_20`, `last_10`) `counts` (`n_games`, and `n_series`: series with at least one game in the window) and the blocks `draft`, `fearless`, `macro`, `bridge`, plus `slices` per league/patch filter |

Privacy rule: only aggregates with their `n`; no game or series ids, timestamps, events or per-game rows. The draft
`players` table is published by `player_name` (public pro handles), never by `player_id`. `team_id` is the one id kept,
as the key and file name. `check_snapshot` runs after every build and removes the files it just wrote if it finds a
forbidden key (`game_id`, `series_id`, `seq`, `player_id`, `started_at`, ...), a date-like value other than
`built_on`, a list of more than 10 plain values, a non-JSON file, or a total size over 15 MB. Rebuilding replaces
the old `teams/*.json`, so a team that disappears leaves no stale file.

## Licensing guardrails

See `RULES.md`. In short: data stays local, only aggregates are committed, and
`scripts/check_no_data.sh` plus a pre-commit hook enforce it.
