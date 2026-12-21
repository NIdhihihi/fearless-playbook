# Fearless Playbook

An opponent playbook for League of Legends coaches. It links what a team **drafts** to
how their games **play out**, using official GRID match data, and shows how many games
back every claim.

Built for the Cloud9 x JetBrains "Sky's The Limit" hackathon 2026, Category 2
(Macro Scouting and Draft Management). Solo project.

> **Status:** the data pipeline is done: extractor, cleaning, roles, game order, data checks
> and tests, the draft, Fearless pool, macro and bridge metrics, the statistics helpers (`stats.py`)
> and the snapshot builder (`snapshot.py`). The Streamlit app is partly built (sidebar, shared components,
> the Opponent overview, Draft tendencies, Fearless pool collapse, Macro fingerprint and Bridge pages, a placeholder for the Game plan page); the last page is next
> (see `BACKLOG.md` and `TASKS.md`).

## What it does (target)

1. **Draft tendencies:** what an opponent picks and bans, and how their pool shrinks
   across a Fearless series.
2. **Macro fingerprint:** how fast they take early objectives, with league baselines.
3. **The bridge:** how the draft changes the macro profile, with sample sizes, intervals
   and a confidence label on every claim.
4. **Game plan:** a one-page printable summary for the coach.

## Documentation

| File | Purpose |
|---|---|
| `PRD.md` | Product scope, users, success criteria |
| `ARCHITECTURE.md` | Data flow, tables, metric definitions, the bridge method |
| `DESIGN.md` | Screens, visual style, components, copy |
| `RULES.md` | Data licensing and evidence rules for everyone, including AI agents |
| `TASKS.md` | Week-by-week plan and status |
| `BACKLOG.md` | Detailed task list with done-when checks |
| `BUILD_LOG.md` | Dated log of what was built and measured |
| `.env.example` | Environment variables |

## Setup

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev,app]"                           # `app` adds Streamlit and Plotly
cp .env.example .env                                  # then edit if your paths differ
bash scripts/install_hooks.sh                         # blocks commits that contain data
```

Clone the GRID starter repo **next to** this project, never inside it:

```
workspace/
  fearless-playbook/                 <- this repo
  stl-hackathon-2026-grid-starter/   <- GRID data, local only
```

If it lives elsewhere, set `STL_DATA_DIR`.

## Usage

```bash
python -m fearless_playbook.extract --limit 5   # quick smoke test
python -m fearless_playbook.extract             # full build into a local DuckDB cache
python -m fearless_playbook.checks --teams "Cloud9 Kia" "T1" "G2 Esports"
python -m fearless_playbook.metrics.draft --team "Cloud9 Kia" --window all   # draft aggregates
streamlit run app/Home.py                       # the app; reads only the committed snapshot/ folder
pytest
```

## JetBrains tools

PyCharm for the pipeline and app, Junie or Air for scaffolding, tests and refactors,
and DataGrip for browsing the local cache. The `.idea` and `.junie` folders are committed.

## Data and licensing

GRID data and anything derived from it is never committed or published; only code and
aggregate results are public. See `RULES.md`. The data is provided by GRID for the
hackathon and is not part of this repository. This project is not endorsed by Riot Games.

## License

MIT, see `LICENSE`.
