# Agent guidelines: Fearless Playbook

Python project that turns official GRID League of Legends match data into a coach-facing
opponent playbook (draft tendencies, macro fingerprint, and the bridge between them).
Hackathon entry; solo build. Read `RULES.md`, `ARCHITECTURE.md` and `PRD.md` before large changes.

## Commands

- Install: `pip install -e ".[dev]"`
- Tests: `pytest` (must pass before any change is considered done)
- Build local cache: `python -m fearless_playbook.extract` (add `--limit 5` for a smoke test)
- Data checks: `python -m fearless_playbook.checks --teams "Cloud9 Kia" "T1" "G2 Esports"`
- Data safety: `bash scripts/check_no_data.sh` (must print OK before every commit)

## Environment

- Windows with PowerShell; the virtual environment is `.venv`. Set `STL_DATA_DIR` (the data clone)
  before `extract`. `bash scripts/check_no_data.sh` may print a harmless `-u` error line; the
  result line (OK) is what counts.
- The agent never reads real data. The agent implements and runs `pytest`; the user runs
  `extract` and `checks` on the real data and pastes the output for review. Do not repeat the
  caveat that real-data runs were skipped.

## Layout

- `src/fearless_playbook/`: `config.py` (paths from env), `extract.py` (feeds to DuckDB cache),
  `roles.py` (role inference), `windows.py` (a team's last N games), `checks.py` (data checks),
  `constants.py` (shared thresholds), `stats.py` (Wilson, Newcombe, bootstrap intervals and the label),
  `metrics/draft.py` (draft metrics, with an aggregate-only CLI), `metrics/fearless.py`, `metrics/macro.py`,
  `metrics/series_board.py` (D1 Fearless series board), `metrics/win_estimate.py` and `metrics/anti_strat.py` (D4),
  `metrics/bridge.py` (denial, Game 1, side and champion comparisons, with an aggregate-only CLI),
  `snapshot.py` (writes the committed `snapshot/` JSON folder, with a privacy check).
- `app/` (Streamlit, reads only `snapshot/`): `Home.py` and `pages/` (the Opponent overview, Draft tendencies, Fearless pool collapse, Macro fingerprint, Bridge, Game plan, Fearless series board, and Win estimate & anti-strat pages are built), `components.py` (cards, badge, sidebar with self-scout toggle, draft and player tables, macro cards, bridge sections, plan page, cached loads), `display.py`, `plan_text.py` (game plan wording), `charts.py` and `snapshot_loader.py` (pure, no Streamlit), `style.css` (with the print rules). Theme in `.streamlit/config.toml`. Install with `pip install -e ".[dev,app]"`, run with `streamlit run app/Home.py`.
- `tests/`: pytest; use the invented feed in `tests/synth.py`.
- `scripts/`: data-safety scripts. `cache/` and the data clone are local only.

## Hard rules: data

- Never read, print in bulk, copy, commit or upload GRID data or the `cache/` folder.
  Do not open files in the data clone or the cache directly; work through the project code.
- Never write data into the repo. Allowed committed outputs: code, tests, docs, and
  aggregate snapshots as `.json` or `.csv` only (counts, rates, medians, intervals, sample sizes).
- Never add `.parquet`, `.duckdb`, `.sqlite`, `.jsonl` or `.zst` files to the repo.
- Tests use invented data only. Never put real match data in fixtures.
- When showing results in chat, show aggregates or a few rows, never raw event streams.

## Hard rules: product and statistics

- Every statistic carries its sample size `n`. Below 8 games it is greyed out, not an insight.
- Report associations, not causes. No black-box models, no chatbot, no free-text AI output in the app.
- Metric definitions live in `ARCHITECTURE.md`. Do not change a definition, threshold or
  label rule without asking; if code and doc disagree, stop and ask.
- Ask before adding a dependency.

## Code style

- Python 3.10+, type hints on public functions, small pure functions for metrics.
- Keep functions short and readable; the owner must be able to explain every line.
- Add or update tests with every behaviour change. Prefer plain pandas and DuckDB SQL.
- Do not refactor unrelated code in the same change.
- Before writing code or docs, check whether the fact is already there. Update the existing
  line instead of adding a second one; never state the same thing in two places.

## Working style

- Plan first, then change. Keep each task small enough to review as one diff.
- After changes, run `pytest` and `bash scripts/check_no_data.sh` and report the results.
- Summarise what changed and what you were unsure about at the end.
- One `BACKLOG.md` task per session. You only know what is in the repo files, not earlier chats,
  so keep context in the repo and do not start a second task in the same session.
- The user is new to League of Legends: explain game terms in plain language.
- At the end of every successful task, suggest two lines for `BUILD_LOG.md`, name the next
  `BACKLOG.md` task, and prompt the user to start a new session for it.
- Write `BUILD_LOG.md` only when asked. Layout: one dated `##` section per day, one bullet per
  line, no blank lines between bullets.
- When a task is done, mark it done in `BACKLOG.md` (and `TASKS.md` if it has an item); keep the
  details in `BUILD_LOG.md`, not in both.
- Finished plans in `.junie/plans/` stay in the repo as a record; do not delete them.

## Git

- Commit and push only when asked. One commit per task, with a short conventional message
  (`feat:`, `fix:`, `docs:`) and no `Co-authored-by` trailer.
- Run `git status` first and say if earlier tasks left uncommitted changes.
