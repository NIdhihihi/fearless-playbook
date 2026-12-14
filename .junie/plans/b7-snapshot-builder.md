---
sessionId: session-261214-201356-1ey7
---

# Requirements

### Overview & Goals
BACKLOG **B7** adds `src/fearless_playbook/snapshot.py`. `python -m fearless_playbook.snapshot` reads the local DuckDB cache once and writes a small folder of JSON files, `snapshot/`. The Streamlit app (Part C) will read only that folder, and the folder is the only data file that gets committed. Nothing is invented here: B1, B2, B3 and B6 already compute everything. B7 runs them for every team and every window and writes the results out safely.

### League of Legends terms in plain language
- **Fearless draft:** in a best-of-3 or best-of-5 series, a champion picked by either team in one game cannot be picked again for the rest of that series. Champions are the playable characters.
- **Pick / ban:** before a game each team bans (forbids) some champions and picks others. The *draft* is this stage.
- **Usual picks:** the 10 champions a team picks most often. **Denial** counts how many of those are already locked at game n, which forces the team onto its fallbacks.
- **Window:** which of a team's games are used: `all`, `last_20` or `last_10`.
- **Drake, herald, Baron, void grubs, towers:** neutral monsters and buildings that give a team advantages. 'First drake' means the team killed the first dragon of the game.
- **Lead at 15:00:** kills, towers or gold ahead of the opponent at 15 minutes of game time.
- **Blue / red side:** the two map sides a team is assigned in each game.
- **League baseline:** the same number computed over all teams, so a team's value can be compared with the average.

### Scope
**In scope**
- `snapshot.py` with a `main()` CLI.
- Output: `snapshot/manifest.json`, `snapshot/league.json`, `snapshot/teams/<team_id>.json`.
- Per team and per window (`all`, `last_20`, `last_10`): B1 draft, B2 Fearless pool, B3 macro, B6 bridge.
- `league.json`: the B3 league macro baseline and the B6 league bridge per window.
- `tests/test_snapshot.py` on invented data, including a privacy scan of every written file and a 15 MB size check.
- A small `config.py` helper for the snapshot folder.

**Out of scope**
- Any change to a metric definition, threshold or label rule.
- The Streamlit app, a new dependency, and reading real data (you run the build on the real cache and paste the aggregate report).
- Committing, and writing `BUILD_LOG.md` (only when asked).

### Functional Requirements
- `python -m fearless_playbook.snapshot [--cache PATH] [--out DIR]` builds the whole folder. Defaults: `cache_path()` and `<repo>/snapshot`.
- Each team file holds `team_id`, `team_name` and one block per window with keys `draft`, `fearless`, `macro`, `bridge`, exactly as the existing metric functions return them.
- Every number keeps its `n`; thin values stay in the file (the app greys them).
- No `game_id`, `series_id`, timestamp, event list or per-game rows anywhere.
- Output is valid strict JSON (no `NaN`), deterministic (sorted team ids and keys) and under 15 MB.
- Rebuilding replaces the old output, so a team that disappears does not leave a stale file.
- Exit with a clear message if the cache or its `team_nw` table is missing, like `bridge.py` does.
- Prints an aggregate-only report: number of teams, files and total size.

### Non-Functional Requirements
- Standard library `json` only; no new dependency.
- `scripts/check_no_data.sh` must still print OK with `snapshot/*.json` committed (it only blocks `.zst .jsonl .parquet .sqlite .duckdb`).

# Technical Design

### Current Implementation
- Entry points already exist and return JSON-ready dicts: `metrics/draft.py::team_draft_metrics(games, drafts, roles, team_id, window)`, `metrics/fearless.py::team_fearless_metrics(games, drafts, team_id, window)`, `metrics/macro.py::team_macro(games, events, team_id, window, team_nw)` and `league_macro(games, events, team_nw)`, `metrics/bridge.py::team_bridge(..., league=...)` and `league_bridge(games, drafts, events, window, team_nw)`.
- `bridge.main` is the pattern to copy: open the cache read-only, load tables once, build each window's league result once and pass it to `team_bridge(league=...)`, enumerate team ids from `team1_id` and `team2_id`.
- `windows.WINDOWS` gives the window names; `config.cache_path()` gives the cache; `constants.py` holds shared thresholds. The version is `0.1.0` in `pyproject.toml`.
- `league_macro` ignores windows (`window = 'league'`), so it is computed once. `league_bridge` is per window.
- `team_id` is a string key and is the file name the BACKLOG asks for.

### Key Decisions
1. **Orchestrate, don't recompute.** `snapshot.py` only loads tables, calls the existing functions, cleans the results and writes files. It adds no metric logic.
2. **Load once.** One read-only cache connection: `games`, `drafts`, `roles` (select *), `events`, `team_nw` (via the existing `load_tables` helpers).
3. **Pure core, thin CLI.** `build_snapshot(games, drafts, roles, events, team_nw, built_on) -> dict[path, dict]` is pure and testable; `write_snapshot(files, out_dir)` and `main()` do the IO.
4. **Strict JSON.** A `clean()` pass converts numpy numbers to native types and `NaN` to `None`, and `json.dumps(..., allow_nan=False, sort_keys=True)` fails loudly on anything else.
5. **Privacy guard is a test and a built-in check.** `check_snapshot(out_dir)` scans every file for forbidden keys and for values that look like timestamps; the same function runs after every build and in `tests/test_snapshot.py`.

### Proposed Changes
- **New `src/fearless_playbook/snapshot.py`**
  - `team_ids(games)`: sorted ids from `team1_id` and `team2_id`.
  - `team_file(...)`: `{team_id, team_name, windows: {w: {draft, fearless, macro, bridge}}}` for the three windows.
  - `league_file(...)`: `{macro: league_macro(...), bridge: {w: league_bridge(...)}}`.
  - `manifest(...)`: build date (date only), `windows`, counts, software version, team list (see Ambiguity 4).
  - `clean(obj)`, `write_snapshot(...)` (deletes `teams/*.json` of the output folder first, then writes), `check_snapshot(out_dir)`, `main()`.
- **`config.py`:** add `snapshot_dir()` (default `<repo>/snapshot`, env `FP_SNAPSHOT` to relocate), mirroring `cache_path()`.
- **Docs:** update `ARCHITECTURE.md` (snapshot status built, file layout, the privacy rule), `AGENTS.md` layout line, and mark B7 done in `BACKLOG.md`/`TASKS.md`.

### Data Models / Contracts
```
snapshot/manifest.json  {built_on, software_version, windows, counts: {teams, games}, teams: [{team_id, team_name, n_games}]}
snapshot/league.json    {macro: {...}, bridge: {all: {...}, last_20: {...}, last_10: {...}}}
snapshot/teams/<team_id>.json
  {team_id, team_name, windows: {all|last_20|last_10: {draft, fearless, macro, bridge}}}
```

### Architecture Diagram
```mermaid
graph LR
  cache[(DuckDB cache)] --> snap[snapshot.py]
  snap --> draft[metrics/draft.py]
  snap --> fear[metrics/fearless.py]
  snap --> macro[metrics/macro.py]
  snap --> bridge[metrics/bridge.py]
  snap --> clean[clean and check]
  clean --> out[snapshot json files]
  out --> app[Streamlit app later]
```

### Risks
- **Player ids (main risk).** `draft.players` is keyed by `player_id`; the cache has no player names. Writing it would put raw GRID ids in a public file, against the 'no id-like string' rule. See Ambiguity 1.
- **Test can't prove 'no id'.** A real id has no recognisable shape. The test therefore plants distinctive sentinel ids in invented data and fails if any appears in any output file, plus forbids key names and timestamp values.
- **Speed.** `team_bridge` and `league_bridge` recompute series context per call (about 53 teams x 3 windows). Likely fine; you time the first real run.
- **Size.** Exploratory champion cards (up to 30 per team and window) dominate the size; the 15 MB limit is checked in the test and the report.
- **NaN and numpy** values would break strict JSON; handled by `clean()`.

# Ambiguities to Decide

These are the points I could not resolve from the docs. I will use the recommended default unless you say otherwise.

1. **Player pools vs 'no id-like string'.** BACKLOG B1 says 'player_id (name)', but the cache holds only `player_id`; no name exists. B7 also forbids id-like strings. Recommended: **drop `players` from the snapshot for now** (not in B7's list of contents either, only B1 as a whole) and note it for the Draft page (C3). Alternatives: keep an opaque pseudonym such as 'Player 1..5' per team ordered by games, or add a name column to the extractor first. Needs your call because C3 expects a per-player table.
2. **`team_id` itself is an id.** B7 requires `teams/<team_id>.json` and the app needs a key, so `team_id` must be allowed. Recommended: allow only the key `team_id` and the team file name; forbid `game_id`, `series_id`, `seq`, `player_id`, timestamps and any list of per-game values. Please confirm team ids are acceptable to publish.
3. **'Timestamps'.** The manifest needs a build date. Recommended: a date only (`YYYY-MM-DD`), and the test rejects any other date-time looking value.
4. **Manifest contents.** B7 lists 'build date, windows, counts, software version'. The app selector (C1) needs team name and games per team; reading 53 files for that is wasteful. Recommended: add a `teams` list (`team_id`, `team_name`, `n_games`) to the manifest.
5. **Which teams.** B7 says each team. Recommended: all teams, including thin ones (53 today); the app greys them. A team with zero games in a window still gets empty blocks.
6. **Repeated fields.** Each metric dict repeats `team_id`, `team_name` and `window`. Recommended: keep them unchanged (smaller risk, 'do not change metric outputs'); size is small.
7. **League draft baseline.** BACKLOG lists draft only per team, so `league.json` has macro and bridge only. D3 (league lines on draft charts) is optional and later.
8. **Software version.** Recommended: `importlib.metadata.version('fearless-playbook')`, falling back to the string in `pyproject.toml`'s `0.1.0` equivalent constant if the package is not installed.
9. **Doc mismatch to watch.** ARCHITECTURE says macro includes 'Objective priority' but `macro.py` has no such metric. Not a B7 change; I will not touch it, only mention it.
10. **Output folder is committed.** The data check passes with `.json`, but RULES.md says nothing derived beyond aggregates. You should review the first real snapshot before committing it.

# Testing

### Validation Approach
`pytest` with invented data only (`tests/test_snapshot.py`), reusing the style of `tests/test_bridge.py` (small hand-built games, an invented DuckDB cache in `tmp_path`, CLI via `monkeypatch` on `sys.argv`). Then `bash scripts/check_no_data.sh`. You run the real build and paste the aggregate report.

### Key Scenarios
- `build_snapshot` on an invented league of 2 to 3 teams returns `manifest`, `league` and one team file per team, each with all three windows and the four blocks.
- Team file values equal the direct output of `team_draft_metrics`, `team_fearless_metrics`, `team_macro` and `team_bridge` for the same inputs (round trip through JSON).
- `league.json` equals `league_macro` and `league_bridge` per window.
- CLI end to end: `main()` on an invented cache writes the folder, prints only aggregates, and a second run replaces a removed team's stale file.

### Edge Cases
- Privacy scan of every written file: planted sentinel ids (game, series, player) never appear; forbidden keys (`game_id`, `series_id`, `seq`, `player_id`, `started_at`) are absent; no date-time looking values except the manifest build date; no long numeric per-game lists.
- `check_snapshot` fails on a hand-made bad file (negative test).
- Strict JSON: a result containing `NaN` or a numpy value is converted; `allow_nan=False` never raises on real output.
- Total size under 15 MB, and output is byte-identical on two runs except `built_on`.
- Team with no games in a window, unknown team, missing `team_nw` table (clear exit message).

### Test Changes
Add `tests/test_snapshot.py`. No existing test changes.

# Delivery Steps

### ✓ Step 1: Build the snapshot assembly and JSON-safe writer in snapshot.py
`build_snapshot` returns the manifest, league file and team files as plain dicts, and `write_snapshot` writes them as strict JSON.

- Add `snapshot_dir()` to `config.py` (default `<repo>/snapshot`, env `FP_SNAPSHOT`).
- Create `snapshot.py` with `team_ids`, `team_file`, `league_file`, `manifest` (date-only build date, windows, counts, version, team list).
- Call `team_draft_metrics`, `team_fearless_metrics`, `team_macro` and `team_bridge` per team and window; compute `league_macro` once and `league_bridge` once per window and pass it to `team_bridge`.
- Add `clean()` (numpy to native, NaN to None) and `write_snapshot` (sorted keys, `allow_nan=False`, replaces old `teams/*.json`).
- Apply the decision on player pools (default: leave `players` out) once you confirm.

### ✓ Step 2: Add privacy check, CLI and size report
`python -m fearless_playbook.snapshot` builds the folder from the cache and refuses to finish if the privacy check fails.

- Add `check_snapshot(out_dir)`: forbidden key names, timestamp-like values, per-game lists, and total size under 15 MB.
- Add `main()` with `--cache` and `--out`, loading tables once (draft, macro helpers) and exiting clearly when the cache or `team_nw` is missing.
- Print an aggregate-only report (teams, files, total size).
- Run `check_snapshot` automatically after writing.

### ✓ Step 3: Write tests with invented data and update docs
`pytest` passes with a snapshot test suite, and the docs show B7 as built.

- Add `tests/test_snapshot.py`: contents equal the direct metric outputs, league file, sentinel-id scan, forbidden keys, negative test for `check_snapshot`, strict JSON, size and determinism, stale-file replacement, CLI end to end.
- Run `pytest` and `bash scripts/check_no_data.sh` and report both.
- Update `ARCHITECTURE.md` (snapshot built, layout and privacy rule), the `.junie/AGENTS.md` layout line, and mark B7 done in `BACKLOG.md` and `TASKS.md`.
- Suggest two `BUILD_LOG.md` lines and name the next task, C1 (app skeleton).