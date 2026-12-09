# Architecture and Metric Spec

Status key: **built** = in the repo and tested, **planned** = next on the task list.

## Overview

A Python pipeline turns GRID feeds into small aggregate tables; a Streamlit dashboard
reads only those aggregates. Raw feeds and the local cache never leave the developer's machine.

```
GRID feeds (.jsonl.zst, local)
   -> extract.py            [built]   streams events into a DuckDB cache
   -> checks.py             [built]   week-1 data checks
   -> metrics / aggregate   [planned] per team, league and patch window
   -> snapshot (aggregates) [planned] the only data file that is committed
   -> Streamlit app         [planned] six screens, reads the snapshot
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
| `games` | One row per valid game: series, number, patch, teams, sides, winner, `length_s` |
| `rosters` | Players per game and team in file order, with `slot` 0 to 4 |
| `series` | Series metadata (event, stage, teams) |
| `drafts` | Ordered pick and ban actions with team and champion |
| `events` | Dragons, Baron, Herald, grubs, Atakhan, scuttlers, towers, kills with game-clock second, team, player, position, net worth |

## Data findings so far (from the extractor and tests)

- Draft actions carry a sequence number and arrive in a six bans, six picks, four bans,
  four picks pattern in the sampled games.
- Events carry the game clock inside the series state; an event belongs to the game
  with the highest game sequence number at that moment.
- Some feeds emit only typed drake events, others only a generic dragon event, others
  both for one kill. The extractor merges them into one `dragon` kind, keeping the type.
- Game length comes from the final clock value on the game-ended event.
- Player roles are not labeled. Roster order is being checked as a role order
  (jungle objectives concentrate in one slot in the sample).

These are verified on a small sample and are re-checked on the full data by `checks.py`.

## Metric definitions (planned)

A game belongs to a team if the team played it. Every rate carries its game count.
Phase 1 bans are the first six ban actions of a game; phase 2 bans are the last four.

| Metric | Definition | Minimum n |
|---|---|---|
| Ban rate | Games where the team banned X / games the team played | 8 |
| Pick rate | Games where the team picked X / games played, also by side | 8 |
| Opened-with pick | Share of games where the team's first pick was X | 8 |
| Player pool | Distinct champions per player and pick concentration | 8 per player |
| Pool collapse | For Game n, share of the team's Game-1 top-10 picks already used earlier in the series | 5 series per game number |
| First drake, herald, tower, grub, Baron | Median game-clock second of the team's first such kill, and how often they take it first | 8 |
| Objective priority | Share of early objectives taken before the opponent | 8 |
| Game length | Median seconds at game end | 8 |
| Early gold gap | Team net worth minus opponent at a fixed minute (coverage is partial; verify first) | verify |

## The bridge (planned)

Question: when the draft condition changes, how does the way the team plays change?

- **Conditions:** champion X present or absent; usual first pick available or locked by
  Fearless; Game 1 versus Game 2 and later; Blue versus Red side.
- **Outcomes:** first-drake rate, median first-drake time, first-tower time, game length, win rate.
- **Method:** outcome with and without the condition, the difference, and an interval
  (Wilson for rates, bootstrap for medians), next to the same difference for the league.

| Label | Rule |
|---|---|
| Strong | At least 15 games on each side and the interval excludes zero |
| Suggestive | At least 8 games on each side, interval includes zero |
| Not enough data | Fewer than 8 games on either side; greyed, never shown as an insight |

If single-champion splits are too thin, the bridge uses Game 1 versus Game 2 and later,
or side, and pools champions by role or archetype.

The tool reports associations, not causes. Opponent strength, patch and side can confound
a difference, so each card states `n`, the interval and the league baseline.

## Licensing guardrails

See `RULES.md`. In short: data stays local, only aggregates are committed, and
`scripts/check_no_data.sh` plus a pre-commit hook enforce it.
