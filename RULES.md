# Rules for working in this repo

These apply to every contributor, including AI coding agents (Junie, Air, Claude).

## 1. GRID data

- Never commit, publish, upload or mirror GRID data **or anything derived from it**:
  `.zst`, `.jsonl`, `.parquet`, `.sqlite`, `.duckdb` files, the `cache/` folder, event
  extracts, per-game tables.
- Player in-game names (public pro handles) may appear in the snapshot's draft player pools. Raw
  `player_id`, game and series ids and dates stay forbidden there (`check_snapshot` enforces it).
- Keep the data clone outside this repo and reference it through `STL_DATA_DIR`.
- Public output is limited to code, charts, screenshots and **aggregate results**
  (counts, rates, medians, intervals, sample sizes). Nothing that could rebuild a feed.
- If an AI tool offers an opt-out of training or retention on inputs, it must be on.
- Data use ends with the hackathon.
- Run `bash scripts/check_no_data.sh` before every commit and before submitting. It
  also scans git history.

## 2. Evidence standards

- Every displayed statistic shows its sample size (`n`).
- Below the minimum sample (8 games), a number is greyed out and never called an insight.
- Report **associations, not causes**. Bridge cards state `n`, an interval and the
  league baseline.
- No black-box models in the MVP. Use counts, rates, medians and simple intervals.
- No chatbot or free-text AI output in the product.

## 3. Honesty

- Describe this as a hackathon project.
- Do not claim Cloud9 uses or has adopted it, or that it has real users.
- Original art only; do not copy Riot game assets. This project is not endorsed by Riot Games.

## 4. Code

- Python 3.10+, typed where it helps, small pure functions for metrics.
- Metrics are defined once, in code and in `ARCHITECTURE.md`; the app never recomputes them.
- Tests use the invented feed in `tests/synth.py`, never real data.
- Commit the `.idea` and `.junie` folders (after checking for secrets); they are submission evidence.

## 5. Scope

MVP is fixed in `PRD.md`. Stretch items (win estimate, anti-strat suggestions, jungle
route heatmap) are added only after the deployed MVP is done.
