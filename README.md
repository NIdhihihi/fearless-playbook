# Fearless Playbook

An opponent playbook for League of Legends coaches. It connects **what a team drafts** to **how their games actually play out**, using official GRID match data, and shows how many games (`n`) back every claim.

Built for the Cloud9 x JetBrains "Sky's The Limit" hackathon 2026, Category 2 (Macro Scouting and Draft Management). Solo project.

- **Live demo:** [https://fearless-playbook-agccigvjrktmregwdi3eux.streamlit.app/](https://fearless-playbook-agccigvjrktmregwdi3eux.streamlit.app/)
- **Snapshot:** 44 teams, 1,697 cleaned games across 728 series (`snapshot/`, 11.50 MB aggregate-only JSON)
- **Status:** MVP, CI, deploy, data-safety audit (`E4`), and optional features (`D1`–`D4`, excluding the jungle heatmap) are complete. Remaining submission steps are tracked in `BACKLOG.md` and `TASKS.md` (outside testing and demo video).

## What it does

1. **Opponent overview:** team, games, series, window (`all`, `last_20`, `last_10`), league/patch filters, and a Cloud9 Kia self-scouting toggle (`Our team`).
2. **Draft tendencies:** ban rates by round (phase 1 and 2), pick rates overall and by side, first-pick share, and per-player pools with reliable roles only. Optional dashed league baseline lines render when `snapshot/league.json` includes a `draft` block.
3. **Fearless pool collapse:** tracks how much of a team's top 10 usual picks are already locked by Game 1 to 5 under Hard Fearless Draft, plus fallback picks from Game 3 onwards.
4. **Macro fingerprint:** first drake, herald, tower, kill (rates + median times), Void grubs, Baron first, objective priority by 15:00, game length, and 15:00 gold/kills leads compared to league baselines.
5. **The bridge:** compares outcomes under Fearless denial (low 0–1 vs high 2+ locked usual picks, Games 2+), Game 1 vs later, and Blue vs Red side — with Newcombe/bootstrap 95% confidence intervals, league baselines, and `Strong` / `Suggestive` / `Not enough data` labels.
6. **Game plan:** one-page printable summary (top bans, expected game flow, two strongest bridge results, footer with build date).
7. **Fearless series board (`D1`):** enter champions picked in Games 1–4 to view the locked set, remaining usual picks, and suggested bans ranked by pick rate.
8. **Win estimate & anti-strat (`D4`):** transparent heuristic logistic win estimate (explicit additive log-odds weights vs league baseline) and anti-strat ban ranking (`pick_rate + 0.5 * first_pick_share`).

## Screenshots

Screenshots can be captured from the live demo and added here before final Devpost submission (no Riot game assets or raw match data).

## Setup & run

### Run the dashboard only (aggregate snapshot)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app/Home.py
```

### Run the full pipeline and tests

```bash
pip install -e ".[dev,app]"
cp .env.example .env                                  # set STL_DATA_DIR to your local clone
bash scripts/install_hooks.sh                         # blocks commits containing raw data
pytest
```

Clone the GRID starter repo **next to** this project, never inside it:

```
workspace/
  fearless-playbook/                 <- this repo
  stl-hackathon-2026-grid-starter/   <- GRID data, local only
```

```bash
python -m fearless_playbook.extract --limit 5         # quick smoke test
python -m fearless_playbook.extract                   # full build into local DuckDB cache
python -m fearless_playbook.checks --teams "Cloud9 Kia" "T1" "G2 Esports"
python -m fearless_playbook.snapshot                  # refresh committed aggregate snapshot/
bash scripts/check_no_data.sh                         # scans working tree and git history
```

## Methodology summary

Full details live in [METHODOLOGY.md](METHODOLOGY.md) and [ARCHITECTURE.md](ARCHITECTURE.md):

- **Evidence first:** every number shows its sample size `n`; anything below `MIN_N = 8` games is greyed out and never highlighted as an insight.
- **Associations, not causes:** no black-box models, no chatbot, no free-text AI output in the app.
- **Privacy by design:** only aggregate JSON (`snapshot/`) is committed, validated automatically by `check_snapshot` and `scripts/check_no_data.sh`.

## JetBrains & AI tools

See [AI_WORKFLOW.md](AI_WORKFLOW.md) for the full write-up:

- **PyCharm:** pipeline, metrics, Streamlit app, debugging, and test runs.
- **Junie / Air:** scaffolding, refactoring, test generation, and doc updates under `.junie/AGENTS.md` guardrails.
- **DataGrip:** browsing the local DuckDB cache during data checks.

The `.idea/` and `.junie/` folders are committed (audited in `E4` with zero secrets or personal paths).

## Limitations

- Small samples in recent windows, league/patch slices, and high-denial Fearless states limit statistical power; thin cells are greyed or hidden honestly.
- Bridge differences are associations, not causes — opponent strength, patch, and side can confound comparisons.
- Role inference accuracy is optimistic on held-out ordered game-teams (97.4% team, 98.9% jungle; one-game series scored 88.4%).
- The D4 win estimate uses fixed, transparent heuristic weights (not fitted on hidden labels), and the jungle route heatmap is omitted because the snapshot excludes map coordinates and timestamps.
- League baseline lines on the Draft tendencies charts appear once `snapshot/league.json` includes a `draft` block.

## Documentation

| File | Purpose |
|---|---|
| `PRD.md` | Product scope, users, success criteria |
| `ARCHITECTURE.md` | Data flow, cache schema, metric specs, snapshot format |
| `METHODOLOGY.md` | Pipeline, statistical methods, role validation, limitations |
| `AI_WORKFLOW.md` | JetBrains tooling and AI-assisted build workflow |
| `DESIGN.md` | Screens, visual style, components, copy, accessibility |
| `RULES.md` | Data licensing and evidence standards |
| `TASKS.md` | Week-by-week plan and status |
| `BACKLOG.md` | Task list with done-when checks |
| `BUILD_LOG.md` | Dated log of what was built and measured |

## Data, licensing, and disclaimer

GRID source data and the local DuckDB cache are never committed. Only aggregate outputs are published, as described in [RULES.md](RULES.md). Data is provided by GRID for the hackathon and is not part of this repository.

This is a **hackathon project**; it does not claim Cloud9 adoption or live production users. Not endorsed by Riot Games.

## License

MIT — see [LICENSE](LICENSE).
