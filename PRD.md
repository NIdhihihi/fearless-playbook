# Product Requirements: Fearless Playbook

Cloud9 x JetBrains "Sky's The Limit" 2026, Category 2 (League of Legends).
Hackathon deadline: Jan 13, 2027, 12:30am IST. Solo build, target submission Jan 10.

## Pitch

An opponent playbook for League of Legends coaches that connects **what a team drafts**
to **how their games actually play out**, so a coach sees in one page which bans and
picks push the opponent out of their comfort zone, and how many games back each claim.

## Problem

Coaches prepare for a series from spreadsheets and VODs. Fearless Draft makes this
harder: champions used in earlier games of a series are locked, so the pool shrinks in
Games 2 to 5 and older tendencies stop applying. Existing tools stop at "ban this, pick
that". Coaches also need to know what a draft leads to once the game starts.

## User

Primary: a pro coach or analyst preparing a Bo3/Bo5 against a named opponent. Not
technical; reads a screen in under a minute; wants numbers with sample sizes, not a chatbot.

## Core idea

1. **Draft tendencies:** what the opponent picks and bans, by phase and side, and how
   their pool collapses across Games 1 to 5.
2. **Macro fingerprint:** first drake, herald and tower timing, objective priority, game length.
3. **The bridge:** how the draft changes the macro profile, with `n`, an interval and a
   league baseline on every claim.

## Scope

| # | Must have (MVP) |
|---|---|
| M1 | Data pipeline: stream GRID feeds locally, output aggregate tables |
| M2 | Opponent selector with league, patch and recent-games filters |
| M3 | Draft tendencies: ban and pick rates, per-player pools, with `n` |
| M4 | Fearless pool collapse across games of a series |
| M5 | Macro fingerprint with league baselines |
| M6 | The bridge: macro metrics split by draft condition, with confidence labels |
| M7 | One-page printable game plan |

Should: Fearless series board, self-scouting view for Cloud9 Kia, league baseline lines.
Could (only if ahead of schedule): explainable win estimate, anti-strat ban suggestions,
approximate jungle route heatmap.

Non-goals: chatbot, live API, black-box models, any claim of Cloud9 adoption.

## Success criteria

- Every statistic shows `n`; thin samples are visibly flagged.
- The demo runs end to end in under 3 minutes.
- The pipeline processes all valid LoL series without manual fixes.
- All required submission items delivered by Jan 10.

## Decisions

- Frontend: Streamlit with Plotly (Python only, PyCharm).
- Hosted demo: aggregate-only; must stay live and free through Feb 3, 2027.
- Win estimate: out of the MVP (later added as an optional, transparent heuristic log-odds D4 view with fixed weights — never fitted or black-box).
- Name: Fearless Playbook.
