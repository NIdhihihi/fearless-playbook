# Tasks

Gates are fixed. If a gate slips by more than two days, cut scope in this order:
Could items, then Should items, then polish. Never cut the bridge, the deploy or the demo video.
Submit by **Jan 10**; the official deadline is Jan 12, 11:00am PST (12:30am IST on Jan 13).

## Week 1 (Dec 8 to 14): foundations. Gate: aggregates for a few teams

- [x] Register on Devpost and claim the JetBrains trial codes
- [x] Read the full official Rules
- [x] Project skeleton, MIT license, data guardrails, pre-commit check
- [x] Extractor (draft, objectives, kills, clock, game length) with tests
- [x] Week-1 data checks written
- [ ] Learn the LoL basics and write a one-page cheat sheet
- [x] Full extract on the local data
- [x] Run the seven data checks and record the answers in `ARCHITECTURE.md`
- [x] Run the bridge sample-size check on Cloud9 Kia plus 2 teams and choose bridge conditions (Fearless denial is the primary condition)
- [x] Add Junie guidelines (`.junie/AGENTS.md`) and `.aiignore`
- [x] Data cleaning: valid sessions only, complete drafts only, no orphan rows
- [x] Per-game role check and a `roles` table (with `role_usable`, backlog A1)
- [x] Ban and pick rates for 2 or 3 teams, sanity-checked against real games

## Week 2 (Dec 15 to 21): draft layer. Gate: draft screens on real aggregates

- [x] Aggregate snapshot builder
- [x] Opponent setup screen (the Opponent overview page, C2)
- [x] Draft tendencies screen (C3)
- [x] Fearless pool collapse screen and tests on Bo3 and Bo5 (C4)

## Week 3 (Dec 22 to 28): macro layer and the bridge. Gate: two defensible bridge insights

- [x] Objective timings, priority and game length
- [x] Macro fingerprint screen with league baselines (C5)
- [x] Bridge: conditions, outcomes, intervals, labels (C6)
- [ ] Decision on Dec 28: fall back to honest correlations if no insight is strong enough

## Week 4 (Dec 29 to Jan 4): product and deploy. Gate: deployed and usable by someone else

- [x] One-page game plan (C7)
- [x] Polish, low-sample and empty states (C8)
- [x] Deploy the aggregate-only demo; stays live and free through Feb 3, 2027
- [ ] One outside tester with no help
- [x] Should items if on schedule

## Week 5 (Jan 5 to 11): submit. Gate: submitted by Jan 10

- [ ] Feature freeze Jan 5
- [x] README, methodology and tooling write-ups (bonus case study skipped)
- [ ] Demo video (3 minutes max, public on YouTube)
- [ ] Run `scripts/check_no_data.sh`, complete the Devpost form, submit
- [ ] Jan 11 and 12: buffer only

## If you finish early

Explainable win estimate, anti-strat ban suggestions, approximate jungle route heatmap.
