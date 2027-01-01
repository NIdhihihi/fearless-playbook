# AI Workflow & JetBrains Tooling: Fearless Playbook

Solo build for the Cloud9 x JetBrains "Sky's The Limit" hackathon 2026. This document summarizes which JetBrains tools did what, how AI coding agents were kept honest via repository rules, and concrete examples of what worked and what had to be corrected (sourced from `BUILD_LOG.md` and `.junie/AGENTS.md`).

## 1. JetBrains tools used

| Tool | Role |
|---|---|
| **PyCharm** | Primary IDE for the Python pipeline (`extract.py`, `roles.py`, `metrics/`), Streamlit dashboard (`app/`), debugging, and pytest runs |
| **Junie / Air** | Scaffolding modules, writing unit/smoke tests on invented data (`tests/synth.py`), refactoring, and keeping documentation in sync |
| **DataGrip** | Inspecting the local DuckDB cache tables (`games`, `rosters`, `drafts`, `events`, `team_nw`, `roles`) during Week-1 data checks |

Both `.idea/` and `.junie/` are committed to the repository (audited in `E4` with zero secrets, tokens, or personal paths).

## 2. Guardrails that kept AI work safe

`.junie/AGENTS.md` (alongside `.aiignore` and `RULES.md`) enforced strict boundaries across every agent session:

- **No raw data access:** agents never read the GRID data clone or the local `cache/`. Tests use invented feeds in `tests/synth.py` only.
- **Plan first, then implement:** every task started with inspecting docs/code, proposing a plan, and flagging ambiguities before editing files.
- **One task per session & repo memory:** progress lives in `BACKLOG.md`, `TASKS.md`, `ARCHITECTURE.md`, and `BUILD_LOG.md` so no session relies on hidden chat history.
- **Mandatory verification:** every change required passing `pytest` and `bash scripts/check_no_data.sh` (scanning working tree and full git history).

## 3. What AI agents did well

- **Pure, testable architecture:** kept metric computation (`src/fearless_playbook/metrics/`) strictly separated from display formatting (`app/display.py`), chart styling (`app/charts.py`), and Streamlit rendering (`app/pages/`). This made **524 automated tests** possible without touching real match data.
- **Privacy-by-design enforcement:** built `check_snapshot` inside `snapshot.py` (forbidden keys, date regex, list length cap, 15 MB size cap) and a full parameterized Streamlit walk-through test (`test_app_smoke.py`) verifying every big number (`fp-value`) displays its sample size (`fp-n`).
- **Incremental UI & polish:** delivered all 9 Streamlit pages (`Home`, Opponent overview, Draft tendencies, Fearless pool collapse, Macro fingerprint, The bridge, Game plan, Fearless series board, Win estimate & anti-strat) with a consistent Shurima Gold & Sun-Orange palette and accessible contrast checks (`test_app_contrast.py`).

## 4. Where AI/initial assumptions fell short and how they were corrected

| Area | What happened (Before) | Correction (After) |
|---|---|---|
| **Draft phase splitting (`A2`)** | Naive ban-counting breaks when a team misses a ban (1.1% of games). | Switched to position-based phase detection: phase 2 starts once 6 picks precede an action in `seq` order, with unit tests covering missed bans. |
| **Chronological ordering (`A3`)** | A pandas date-format guess turned differently formatted timestamps into missing (`NaT`) values. | Fixed date parsing so all 1,697 kept games ordered cleanly by `started_at` (0 fallbacks) and printed per-source counts in the build report. |
| **Role confidence thresholds (`A1`)** | Check 11 printed a suggested `HIGH_MARGIN` of `1.43`. | Rejected lowering the threshold: `1.43` was merely the smallest held-out margin, not statistical evidence. Kept `HIGH_MARGIN = 3.0` and `MEDIUM_MARGIN = 1.0`. |
| **Snapshot size for deploy (`E2`)** | Full league/patch slices across all windows ballooned the snapshot to **37.2 MB** (46 min build), breaking the 15 MB limit. | Slimmed league/patch slices to the `all` window without exploratory champion cards: **11.50 MB** (11m45s build), well within budget. |
| **Draft baselines & jungle heatmap (`D3`/`D4`)** | Easy temptation to fabricate a "league average" line or dummy heatmap when the snapshot lacks raw data. | Refused to fake data: wired optional baseline lines in `bar_figure()` to render only when `league.json` supplies a `draft` block, and explicitly omitted the jungle route heatmap because coordinates/timestamps are excluded from `snapshot/`. |
| **Bridge statistical honesty (`B5`/`B6`)** | Small-sample splits and zero-heavy lead medians (e.g. `towers_lead_15` mostly 0) can look significant when they are not. | Added explicit `no_clear_difference` display for `n >= 15` with CIs crossing 0, plus `share_zero` and `interval_degenerate` flags. |

## 5. Verification workflow

Every merged task followed:
1. Automated tests: `.venv\Scripts\pytest.exe -q` (**524 passed**).
2. Data-safety scan: `bash scripts/check_no_data.sh` (**OK**, including git history).
3. GitHub Actions CI (`.github/workflows/ci.yml`): Python 3.12, `pytest`, and `check_no_data.sh` with full history on every push and pull request.
