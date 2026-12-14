---
sessionId: session-261214-204556-16ej
---

# Requirements

### Overview & Goals
BACKLOG **C1**: a Streamlit app skeleton that reads only the committed `snapshot/` JSON and provides the shared pieces every later screen (C2 to C7) will reuse: theme, cached snapshot loader, sidebar (team and window), and five UI components. Nothing here computes a metric (RULES.md section 4: the app never recomputes metrics).

### Scope
**In scope**
- `app/Home.py` plus one placeholder page per later screen (C2 to C6, and the C7 game plan page), each showing the sidebar and an `empty_state`.
- `.streamlit/config.toml` dark navy theme with a cyan accent, from `DESIGN.md`; one CSS file for tabular numbers and the grey thin-sample style.
- Snapshot loader (`manifest.json`, `league.json`, `teams/<team_id>.json`) with Streamlit caching.
- Sidebar on every page: searchable team selector showing game counts, and the window selector (`all`, `last_20`, `last_10`).
- Components in `app/components.py`: `metric_card(value, unit, n, baseline)`, `confidence_badge(label)`, `thin_sample(value, n)`, `bridge_card(result)`, `empty_state(message)`.
- Tests for formatting and label logic; an `app` optional-dependency extra in `pyproject.toml`.

**Out of scope**
- Real content on any page (C2 to C7), Plotly charts (C3 and C4), print stylesheet (C7), final polish (C8).
- League and patch filters (PRD M2 mentions them; the snapshot has no such split). You chose team and window only.
- `requirements.txt` and deployment (E2), CI (E1), per-player names (C3 decision).
- No change to any metric definition, threshold or label rule.

### User Stories
- As a coach, I pick an opponent and a window once and every page follows it, so I do not re-enter it.
- As a coach, I see every number next to its game count, and numbers from fewer than 8 games are grey, so I never read a thin sample as an insight.
- As the owner, I can explain every component and test its formatting without launching Streamlit.

### Functional Requirements
- The app starts with `streamlit run app/Home.py` and shows the team selector and the window selector.
- Team list comes from `manifest.json` (44 teams today). Each option shows the team name and games, e.g. `Cloud9 Kia (142 games)`. A team with fewer than `MIN_N` games is marked `(under 8 games)`. A null `team_name` falls back to the `team_id`.
- The selection persists when the user switches pages.
- `metric_card`: big value, unit, small `n games` line, baseline marker (the league value). Value below `MIN_N` renders via `thin_sample` (grey, with a note, no highlight). A null value shows `Not enough data`.
- `confidence_badge`: `Strong`, `Suggestive`, `Not enough data`, with the rule in a tooltip. A `suggestive` result with at least 15 games on each side and an interval that includes zero shows as `No clear difference` (ARCHITECTURE.md label rule).
- `bridge_card(result)`: sentence "When [condition], [outcome] moves from X to Y (n = a vs b)", interval, league baseline, badge, footer "Association, not cause". An exploratory result also shows an `Exploratory` tag. A `not_enough_data` result shows only the counts and no claim.
- `empty_state(message)`: says what to change in the filters.

### Non-Functional Requirements
- Contrast of at least 4.5:1 for text, tabular figures, Inter with system sans fallback, no team or Riot logos (DESIGN.md).
- The snapshot loads once per session (cached); the app never opens `cache/` or imports DuckDB.
- `pytest` and `bash scripts/check_no_data.sh` pass.

# Technical Design

### Current Implementation
- No `app/` and no `.streamlit/` folder exist. `pyproject.toml` declares only `zstandard`, `duckdb`, `pandas`; `pytest` config has `pythonpath = ["src"]`. Streamlit and Plotly are not installed in `.venv`.
- Snapshot (built by `snapshot.py`, 44 team files): `manifest.json` = `{built_on, software_version, windows, counts, teams:[{team_id, team_name, n_games}]}`; `league.json` = `{macro, bridge:{window:...}}`; `teams/<id>.json` = `{team_id, team_name, windows:{all|last_20|last_10:{draft, fearless, macro, bridge}}}`. Draft `players` table is not in the snapshot.
- A bridge result (`metrics/bridge.py::compare`) is `{condition, outcome, value_a, value_b, n_a, n_b, diff, ci_low, ci_high, label, league_diff}`, plus `exploratory`, `share_zero_a/b` and `interval_degenerate` (lead outcomes). `value_*`, `diff`, `ci_*` are null when a side has under 8 games. `a` minus `b` means: low minus high denial, Game 1 minus Game 2+, blue minus red. Champion cards add `champion` and `n_comparisons`, with `league_diff` null.
- Shared thresholds live in `src/fearless_playbook/constants.py` (`MIN_N`, `STRONG_N`, `OUTCOMES`); `config.snapshot_dir()` returns the snapshot folder (override `FP_SNAPSHOT`); `stats.label` is the only place the label is computed.

### Key Decisions
| Decision | Choice | Why |
|---|---|---|
| Code split (chosen by you) | Pure modules with no Streamlit import, plus thin widget layer | Formatting and label logic testable without Streamlit |
| Dependencies (chosen by you) | `app` extra in `pyproject.toml`: `streamlit`, `plotly` | Keeps pipeline install light; E2 adds `requirements.txt` later |
| Module layout | Flat modules in `app/`; `pytest` `pythonpath = ["src", "app"]` | Streamlit puts the main script's folder on `sys.path`, so pages and tests import the same names |
| Thresholds | Import `MIN_N`, `STRONG_N` from `fearless_playbook.constants` | One definition (no-repeat rule) |
| Label rule | Display only; never recompute `label` | Rule lives in `stats.label` and ARCHITECTURE.md |
| Selection state | Sidebar widgets with fixed keys, re-assigned into `st.session_state` at the top of each page | Streamlit drops widget state when a widget is not rendered on a page |
| Default team | The team with the most games in the manifest (assumption, see Open Questions) | Avoids an empty first screen |
| Custom CSS | One file `app/style.css`, injected once by a helper in `components.py` | DESIGN.md: custom CSS in one file |

### Proposed Changes
**Pure logic (no Streamlit)**
- `app/snapshot_loader.py`: `load_manifest(root)`, `load_league(root)`, `load_team(root, team_id)` (plain `json` reads, strict), `team_options(manifest)` returning `[{team_id, label, n_games, thin}]` sorted by name, and `window_block(team, window)` that returns the four blocks. Root defaults to `fearless_playbook.config.snapshot_dir()`.
- `app/display.py`: formatting and label helpers: `is_thin(n)`, `format_value(value, kind)` (rate to `%`, seconds to `m:ss`, lead to signed count or gold), `badge_key(label, n_a, n_b, ci_low, ci_high)` (maps to `strong`, `suggestive`, `no_clear_difference`, `not_enough_data`), `badge_tooltip(key)`, `outcome_text(outcome)` and `condition_text(condition)` plain-language maps, `bridge_sentence(result)`, `n_text(n)` ("in 18 games").

**Streamlit layer**
- `app/components.py`: `inject_css()`, `metric_card`, `confidence_badge`, `thin_sample`, `bridge_card`, `empty_state`, and `render_sidebar() -> Selection(team_id, window)`. Snapshot loading is wrapped with `st.cache_data` here (or in a tiny `app/state.py`), so `snapshot_loader.py` stays importable without Streamlit.
- `app/Home.py`: page config, CSS, sidebar, short "what this is" text, build date and games count from the manifest, an `empty_state` if the snapshot folder is missing.
- `app/pages/1_Opponent_overview.py`, `2_Draft_tendencies.py`, `3_Fearless_pool_collapse.py`, `4_Macro_fingerprint.py`, `5_The_bridge.py`, `6_Game_plan.py`: each sets the page title (the coach question from `DESIGN.md`), calls the sidebar, and shows `empty_state("Coming in C2")` style text. Real content arrives in C2 to C7.
- `.streamlit/config.toml`: `base = "dark"`, navy `backgroundColor`, slightly lighter `secondaryBackgroundColor`, light `textColor`, cyan `primaryColor`, sans font. Grey for thin samples and the league baseline marker go in `app/style.css`.

**Config and docs**
- `pyproject.toml`: add `app = ["streamlit>=1.36", "plotly>=5.20"]` (versions to confirm at install) and add `"app"` to pytest `pythonpath`.
- Docs, updated in place without duplicating facts: ARCHITECTURE.md Streamlit line to `partly built`, the layout line in `.junie/AGENTS.md`, README run instructions, BACKLOG C1 marked done. `BUILD_LOG.md` only when you ask.

### Architecture Diagram
``` mermaid
graph LR
  S[snapshot JSON] --> L[snapshot_loader.py]
  L --> C[components.py cached]
  D[display.py pure] --> C
  K[constants.py MIN_N] --> D
  C --> H[Home.py]
  C --> P[pages 1 to 6]
  T[tests] --> L
  T --> D
```

### Data Models / Contracts
```python

# app/components.py

@dataclass(frozen=True)
class Selection:
    team_id: str
    window: str  # 'all' | 'last_20' | 'last_10'

def metric_card(value: float | None, unit: str, n: int, baseline: float | None = None) -> None: ...
def confidence_badge(label: str, n_a: int | None = None, n_b: int | None = None,
                     ci_low: float | None = None, ci_high: float | None = None) -> None: ...
def thin_sample(value: str, n: int) -> None: ...
def bridge_card(result: dict) -> None: ...
def empty_state(message: str) -> None: ...
```
`confidence_badge(label)` keeps the BACKLOG signature; the optional counts and interval are only used to detect the `No clear difference` case.

### Risks
- **Deploy import path:** the app imports `fearless_playbook.constants` and `config`, but E2 plans an app-only `requirements.txt`. Mitigation: settle in E2 (add the package to requirements, or copy two constants); C1 keeps the import in one place.
- **Widget state across pages** can reset; covered by the keyed-widget pattern and the AppTest check.
- **Plain-language wording** (condition and outcome text) can mislead, especially the direction of `a minus b`; covered by explicit unit tests on the mapping.
- **Streamlit not installed** in the test environment: Streamlit tests use `pytest.importorskip`.

# Open Questions

### Ambiguities found (please confirm or correct)
1. **League and patch filters.** PRD M2 and DESIGN screen 1 mention league, patch and recent-games filters; the snapshot only supports team and window. You chose team and window only, so I will leave the PRD and DESIGN wording alone and treat league and patch filters as a known gap for you to cut or schedule.
2. **Team count mismatch.** ARCHITECTURE.md's data findings say 53 teams; the snapshot and BUILD_LOG have 44 team files. Probably 53 is the count before filtering. Not touched in C1; flagging only.
3. **Home versus Opponent overview.** DESIGN screen 1 ("Opponent setup") overlaps with Home. Assumption: Home is a short landing page with the build date, and the selector lives in the sidebar on every page; C2 (Opponent overview) adds the header. Tell me if you want Home to be the setup screen.
4. **Default team.** Nothing says which team is preselected. Assumption: the team with the most games. D2 (self-scouting preset for Cloud9 Kia) comes later.
5. **Thin teams.** ARCHITECTURE.md says show all teams and grey out thin ones, but a dropdown cannot grey an option. Assumption: a text suffix `(under 8 games)`.
6. **Window versus team size.** A team with fewer than 20 games has the same data in `last_20` as `all`. C1 shows only the team's total games in the selector; per-window `n_games` appears in C2.
7. **Deploy import path** (see Risks), and **per-player names** for C3 are not decided here.
8. **Page file names and numbering.** BACKLOG says "multipage files for each screen"; I use six numbered placeholder pages that match C2 to C7. The first mention of a path in BACKLOG's wrapper is `.junie/AGENTS.md`; the file is there, so no issue.

### Plain-language glossary (League of Legends terms used by the app)
- **Fearless draft:** before each game, both teams ban and pick champions (the playable characters). In Fearless, a champion picked by either team in an earlier game of the same series is locked for the rest of the series, so pools shrink in Games 2 to 5.
- **Series, Bo3 and Bo5:** a match of best-of-3 or best-of-5 games.
- **Ban and pick, phase 1 and 2:** bans remove a champion for that game; picks choose one. Phase 1 is the first bans and first six picks; phase 2 is the last four picks and later bans.
- **Blue and red side:** the two sides of the map; the side is assigned per game and has small built-in effects.
- **Usual picks:** a team's 10 most picked champions in the chosen window. **Denial:** how many of those are locked at the start of a game. This is the main idea of the bridge page.
- **Drake (dragon), Herald, Void grubs, Baron:** neutral monsters that give a team bonuses when killed. **First drake** means the team that kills the first dragon.
- **Tower:** a defensive structure; destroying towers opens the map.
- **Lead at 15:00:** how far ahead a team is in kills, towers or gold at the 15 minute mark. **Net worth** is total gold earned.
- **Window:** the part of a team's history used: all games, the last 20 or the last 10.
- **Baseline:** the same number computed across the whole league, so a coach sees what is unusual.
- **Strong, Suggestive, Not enough data:** the confidence label; it describes sample size and the interval, and always means an association, not a cause.

# Testing

### Validation Approach
All tests use invented data (RULES.md): small hand-written JSON snapshots written to `tmp_path`, or one built from `tests/synth.py` through `snapshot.build_snapshot` if the helper in `tests/test_snapshot.py` allows it. No test reads the real `snapshot/` or `cache/`.

### Key Scenarios
- `tests/test_app_display.py`: `is_thin` at 7, 8 and 15 games; `format_value` for rate, `m:ss` time and signed lead; null value gives `Not enough data`; `badge_key` returns `not_enough_data` under 8, `suggestive` at 8 to 14, `strong`, and `no_clear_difference` for 15 or more with an interval containing zero; `bridge_sentence` for each condition shows the correct direction of `a minus b` and includes both `n`; a `not_enough_data` result gives a counts-only text and no claim; exploratory results are tagged.
- `tests/test_app_snapshot_loader.py`: manifest, league and team files load; `team_options` sorts by name, adds the game count and the thin flag, and falls back to `team_id` for a null name; unknown team id and missing folder raise a clear error.
- `tests/test_app_smoke.py` (skipped when Streamlit is not installed): Streamlit's `AppTest` runs `app/Home.py` with `FP_SNAPSHOT` pointing at the invented snapshot and checks there is no exception, a team selector and a window selector exist, and a missing snapshot shows the empty state.

### Edge Cases
- Team with null `team_name`; team with 0 or 1 games; window block present but empty (all values null).
- `suggestive` label with a null interval; lead outcomes with `interval_degenerate` true.
- Manifest with no teams.

### Test Changes
New files only, plus the pytest `pythonpath` change. Run `pytest` and `bash scripts/check_no_data.sh` at the end. Running the app on the real snapshot is left to you.

# Delivery Steps

### ✓ Step 1: Add app dependencies, theme and pure logic modules
The repo has an `app` extra, a dark navy theme, and tested pure modules for snapshot loading and display formatting.

- Add the `app` optional dependency (`streamlit`, `plotly`) to `pyproject.toml` and add `app` to the pytest `pythonpath`.
- Create `.streamlit/config.toml` with the navy dark theme, cyan primary colour and sans font from `DESIGN.md`.
- Create `app/snapshot_loader.py`: `load_manifest`, `load_league`, `load_team`, `team_options`, `window_block`, with a clear error for a missing folder or team.
- Create `app/display.py`: `is_thin`, `format_value`, `badge_key`, `badge_tooltip`, `outcome_text`, `condition_text`, `bridge_sentence`; import `MIN_N` and `STRONG_N` from `fearless_playbook.constants`.
- Add `tests/test_app_display.py` and `tests/test_app_snapshot_loader.py` with invented data.

### ✓ Step 2: Build shared Streamlit components and the sidebar
`app/components.py` provides the five components, the CSS injection and a sidebar that returns the selected team and window.

- Create `app/style.css` (tabular figures, grey thin-sample style, baseline marker) and `inject_css()`.
- Implement `metric_card`, `confidence_badge`, `thin_sample`, `bridge_card` and `empty_state` as thin wrappers over `display.py`.
- Implement `render_sidebar()` with a searchable team select (name plus games, `(under 8 games)` suffix), a window select, keyed widgets that survive page changes, and `st.cache_data` around the snapshot loads.
- Handle null values, `not_enough_data` bridge results (counts only, no claim) and exploratory tags.

### ✓ Step 3: Add Home and placeholder pages, smoke test and doc updates
`streamlit run app/Home.py` starts, shows the selectors on every page, and the docs reflect the new app.

- Create `app/Home.py` (landing text, build date and totals from the manifest, empty state if the snapshot is missing).
- Create `app/pages/1_Opponent_overview.py` to `6_Game_plan.py`, each with the coach question as title, the sidebar and an `empty_state` placeholder.
- Add `tests/test_app_smoke.py` using Streamlit `AppTest` against an invented snapshot (skipped if Streamlit is missing).
- Update ARCHITECTURE.md status line, `.junie/AGENTS.md` layout, README run steps; mark BACKLOG C1 done.
- Run `pytest` and `bash scripts/check_no_data.sh`; end with two suggested `BUILD_LOG.md` lines and name C2 as the next task.