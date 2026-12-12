---
sessionId: session-261210-195057-9tfp
---

# Requirements

### Overview & Goals
Roster order equals role order (top, jungle, mid, bot, support) only in "ordered" game-teams (Check 10 definition). In other events the order is arbitrary but identical for all games of a series. A new module `src/fearless_playbook/roles.py` infers the role of every player in the non-ordered game-teams from champion evidence plus each player's own history. It writes `role`, `role_method` and `role_confidence` to the `roles` table in the cache build. A new Check 11 validates it, and Check 9 is switched from `slot` to `role`.

### In Scope
- `roles.py`: reference counts, Laplace-smoothed log P(champion | role), player priors, 5x5 score matrix, best of 120 permutations, margin, confidence level, self-training, and the function that produces the final `roles` columns. Pure DataFrame functions.
- Wiring into `build_cache` in `extract.py`, plus a short aggregate report at the end of the build (method x confidence counts and the margin distribution).
- Check 11 (5-fold validation by series) in `checks.py`; Check 9 on `roles.role` with the per-event off-role share.
- Tests on invented data, and an `ARCHITECTURE.md` update for the `roles` row and the roles paragraph.

### Out of Scope
- Changing metric definitions, or the Check 8 and Check 10 definitions. Gating any metric on `role_confidence` (a downstream decision).
- Hardcoded champion lists. New dependencies (numpy comes with pandas; `itertools` is standard library).
- Running on real data: `STL_DATA_DIR` is unset here, so you rebuild the cache and run the checks.

### Definitions used
- **Ordered game-team:** unchanged Check 10 definition. Reference slots come from events under 15% of game-teams with 2+ off-slot players. A game-team is ordered when at least 4 of its players have a reference champion and at most 1 of them is off their reference slot.
- **Inferred game-team:** every game-team that is not ordered (unordered, or too few reference champions). See ambiguity 1.

### Functional Requirements
- **Roles table columns:** `game_id, team_id, player_id, slot, champion, role, role_method` (`slot_order`, `inferred_series`, `inferred_game`) and `role_confidence` (`high`, `medium`, `low`, null for `slot_order`). Ordered game-teams keep slot order as the role.
- **Inference unit:** per (series_id, team_id) when the team has exactly 5 distinct player_ids in the series; per game-team when it has more than 5.
- **Scoring:** score[player][role] = sum over the player's games of log P(champion | role), plus a player prior log((count_role + 1) / (n + 5)) from the player's own ordered game-teams when n >= 3, else 0. Best of the 120 permutations; margin = best minus second-best score.
- **Self-training:** after pass 1 add the high-confidence inferred game-teams to the reference counts and rerun the remaining ones, two rounds.
- **Build report:** counts by method and confidence, and the margin distribution (aggregates only), printed at the end of `build_cache`.
- **Check 11:** 5-fold split by series over ordered game-teams, fixed seed. Per fold the reference counts and player priors come from the other four folds only. A random fixed slot permutation is applied per held-out series-team. It reports player-level and team-level (all five correct) accuracy overall, by number of games in the series (1, 2, 3+), by confidence level, and for jungle alone. It also prints the margin distribution and suggested thresholds.
- **Check 9:** uses `roles.role` instead of `slot`. 9c prints per event the share of game-teams with 2+ off-role players. A missing `role` column or `roles` table gives a one-line rebuild message.

### Ambiguities and defaults (the plan uses these)
1. **Which game-teams are inferred.** The spec says "unordered", but Check 10 has three states (ordered, unordered, too few reference champions). Default: infer every game-team that is not ordered, so too-few game-teams are inferred too. Their unknown champions are neutral, so the player prior decides and the confidence will usually be low. Alternative: keep slot order for too-few game-teams in reference events. A series-team that mixes ordered and non-ordered games keeps slot order on its ordered games, and only its non-ordered games are scored.
2. **"Exactly 5 distinct players in the series"** is counted over the games being inferred for that team. A game-team with fewer than 5 roster rows cannot be assigned: `role`, `role_method` and `role_confidence` stay null and the build report counts them. The same applies when there are no ordered game-teams at all (no reference), with a printed warning. The spec lists no method for this case.
3. **Reference counts** come from all ordered game-teams, including ordered ones in non-reference events. V in the smoothing is the number of distinct champions in the counts: P(c | r) = (count(c, r) + 0.5) / (N_r + 0.5 * V). A champion not in the counts, or a missing champion, adds 0 to every role of that player (neutral). A known champion with a zero count in a role still gets a small, role-specific probability.
4. **Player prior** is added once per (player, role) cell of the series-team score (not per game). It comes from the player's ordered game-teams only, never from self-trained rows.
5. **Self-training reading.** Pass 1 infers everything non-ordered. Then two rounds: add the high-confidence game-teams to the reference counts and rerun the ones that are not yet high. A game-team that became high is fixed and not rerun, and the rest keep the result of the last round. That is pass 1 plus two reruns, three inference passes. Priors are not updated.
6. **Confidence thresholds (you confirm).** I cannot compute real margins here. The margin is in natural-log units. Provisional constants: high >= 3.0 (likelihood ratio about 20 to 1), medium >= 1.0 (about 2.7 to 1), low below. Check 11 prints the margin quantiles and, from the held-out results, the smallest margin above which team-level accuracy is at least 95% (high) and 80% (medium). These accuracy targets are my invention. Margins grow with the number of games, so one pair of thresholds may favour long series. I will only change the constants after you confirm.
7. **Ties.** Equal permutation scores give margin 0, which is `low`. The first permutation in `itertools` order wins, so the output is deterministic.
8. **Columns kept.** The spec's column list leaves out `role_by_slot` and `jungle_verified`. Default: keep both as additive columns at the end, because Check 8 and its tests use them. `role` holds names (`top`, `jungle`, `mid`, `bot`, `support`); Check 9 maps them to 0 to 4.
9. **Code placement.** The "ordered" definition lives in `checks.py` today, and `checks.py` imports `extract.py`, so `extract.py` cannot import it from there (circular). Default: move the Check 9 and 10 helpers it needs, and `ROLE_BY_SLOT`, to `roles.py` unchanged, and import them back in `checks.py` and `extract.py`. This is a refactor of code I would otherwise not touch, but the spec requires it. The existing tests must pass unchanged.
10. **Event source** for reference events is as in Checks 9 and 10: `games.series_id` joined to `series.event`. Games without an event are `unknown` and never reference events.
11. **Check 9 becomes partly circular.** Inferred roles are built from the same champion statistics, so after inference 9c will look consistent by construction. The real test is Check 11. Check 9 skips rows with a null role and prints how many game-teams that is. Check 10 keeps using `slot`, because it defines "ordered".
12. **Check 11 biases (printed as a note).** The slot permutation cannot change the result, because inference works by `player_id`, not slot. It is applied anyway as a leak guard, and the truth is mapped back through it. Folds hold only ordered game-teams, which have at least 4 known champions, and the ordered classification used all series. Held-out players are more likely to have 3+ prior games than players in scrambled events. So accuracy is optimistic. Two additions of mine, easy to drop: accuracy split by players with and without a prior, and pass 1 only versus the full pipeline with self-training.
13. **Validation details.** Folds: sorted unique series ids, shuffled with `numpy.random.default_rng(SEED)`, fold = position modulo 5, `SEED = 0`. "Games in the series" means the ordered game-teams of that team in that series (1, 2, 3 or more). A held-out team with more than 5 distinct players is inferred per game.
14. **ARCHITECTURE.md.** The current paragraph says roster order is role order, confirmed by Check 8. After this change that is only true for ordered game-teams. Proposed wording: "Roster order is role order only in ordered game-teams (Check 10). In other game-teams roles are inferred in `roles.py` from champions and player history; `role_method` and `role_confidence` say how. The scuttler test (`jungle_verified`) is informational only. Check 11 validates the inference." I will also add the new columns to the `roles` row. The data findings numbers stay until a real rebuild. Since you did not give this wording, please confirm or correct it.
15. **Not run on real data.** You run `python -m fearless_playbook.extract` and `python -m fearless_playbook.checks`. I only run tests on invented data.

# Technical Design

### Current Implementation
- `extract.py`: `build_cache` cleans games, rosters and events, then `build_roles(rosters, events, champions)` makes the `roles` table (`game_id, team_id, player_id, slot, role_by_slot, jungle_verified, champion`), and `write_cache` writes every DataFrame in the `tables` dict. `ROLE_BY_SLOT`, `GAME_TEAM` and the jungle constants are defined there.
- `checks.py` imports `ROLE_BY_SLOT` from `extract`. Check 9 helpers: `champion_slots`, `in_slot_share`, `flex_champions`, `off_slot_per_team`, `off_slot_distribution`, `off_slot_by_event`. Check 10 helpers: `select_events`, `reference_slots`, `order_status` (ordered, too_few, unordered), `_with_event`, `_rows_in_events`. Constants: `MIN_PICKS`, `REF_MAX_SHARE`, `REF_MIN_PICKS`, `ORDERED_MIN_REF`, `ORDERED_MAX_OFF`, `MIN_GAMES`. `check_role_consistency` (Check 9) loads `roles` and the game-to-event frame and prints. `main()` calls Checks 1 to 10.
- `roles` has no series id; it comes from `games.series_id`, and the event from `series.event`, as in Checks 9 and 10.
- `tests/test_checks.py` has `_lineups(...)` (invented game-teams, slot = list position) and `_db(...)` (in-memory DuckDB). `tests/test_extract.py` and `tests/synth.py` cover the build with an invented feed.

### Key Decisions
- **`roles.py` is the lower layer; `extract.py` and `checks.py` both import it.** It imports neither, which avoids an `extract` <-> `checks` import cycle. The shared helpers listed above and `ROLE_BY_SLOT` move into it unchanged and are re-imported by name, so existing tests and the output of Checks 9 and 10 do not change.
- **Inference is pure and works by `player_id`, never by `slot`.** The only slot-based input is the set of ordered game-teams, where slot is the truth.
- **One pipeline function serves both the build and Check 11:** `infer_roles(ordered, non_ordered, rounds)`. Validation then tests exactly what the cache uses, and `rounds=0` gives pass 1 only.
- **Scoring is vectorised with numpy:** a 120 x 5 permutation index array and one fancy-indexed sum per team. Otherwise plain pandas, no new dependency.
- **Confidence comes from named constants** (`HIGH_MARGIN`, `MEDIUM_MARGIN`), provisional until you confirm them.

### Architecture Diagram
``` mermaid
graph LR
  E[extract.build_cache] --> A[roles.assign_roles]
  A --> O[ordered classification]
  A --> I[roles.infer_roles]
  O --> I
  I --> T[(roles table)]
  C9[Check 9] --> T
  C10[Check 10] --> O
  C11[Check 11] --> I
```

### Data Models / Contracts
```python

# roles.py (constants are inference parameters, not metric definitions)

ROLES = ("top", "jungle", "mid", "bot", "support")
ROLE_BY_SLOT = dict(enumerate(ROLES))      # moved from extract.py, re-imported there
ROLE_INDEX = {r: i for i, r in enumerate(ROLES)}
ALPHA = 0.5; PRIOR_MIN_GAMES = 3; SELF_TRAIN_ROUNDS = 2; SEED = 0
HIGH_MARGIN = 3.0; MEDIUM_MARGIN = 1.0     # provisional, you confirm

# counts: index champion, columns 0..4 (picks per role); priors: index player_id, columns 0..4

def reference_counts(ordered: pd.DataFrame) -> pd.DataFrame: ...
def log_probs(counts: pd.DataFrame, alpha: float = ALPHA) -> pd.DataFrame: ...   # log P(champion | role)
def player_priors(ordered: pd.DataFrame) -> pd.DataFrame: ...                    # only players with n >= 3
def score_matrix(games: pd.DataFrame, logp, priors) -> tuple[list[str], np.ndarray]: ...  # 5 players, 5x5
def best_assignment(score: np.ndarray) -> tuple[np.ndarray, float]: ...   # role index per player, margin
def confidence_level(margin: float) -> str: ...                            # high, medium or low

# game_id, team_id, player_id, role_idx, margin, role_method

def infer_pass(non_ordered: pd.DataFrame, logp, priors) -> pd.DataFrame: ...
def infer_roles(ordered, non_ordered, rounds: int = SELF_TRAIN_ROUNDS) -> pd.DataFrame: ...  # adds role_confidence
def assign_roles(roles, games, series) -> tuple[pd.DataFrame, pd.DataFrame]: ...  # (roles table, margins)
def role_report(roles: pd.DataFrame, margins: pd.DataFrame) -> str: ...
```
`ordered` and `non_ordered` are `roles` rows (`game_id, team_id, player_id, slot, champion`) plus `series_id`. The output `roles` table has `game_id, team_id, player_id, slot, champion, role, role_method, role_confidence, role_by_slot, jungle_verified`.

Algorithm in `infer_pass`: group the non-ordered rows by `(series_id, team_id)`. With exactly 5 distinct players, build one 5x5 matrix over all its games (method `inferred_series`). With more than 5, build one matrix per game-team (`inferred_game`). A game-team with fewer than 5 rows stays null. `score[p][r]` is the sum of `logp.loc[champion, r]` over known champions plus the prior. The total of a permutation is `score[arange(5), perm].sum()`; the margin is the best total minus the second-best of the 120.

```python

# checks.py (Check 11, called from main() after Check 10)

def make_folds(series_ids, k: int = 5, seed: int = SEED) -> dict[str, int]: ...
def scramble_slots(held_out, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]: ...  # shuffled-slot frame, truth
def validate_fold(ordered_train, held_out, rounds: int) -> pd.DataFrame: ...   # per player: true, inferred, margin, confidence, games
def accuracy_table(results, by: str | None) -> pd.DataFrame: ...              # player_acc, team_acc, n players, n teams
def suggest_thresholds(results) -> dict: ...                                   # printed only
def check_role_inference(con) -> None: ...
```

### File Structure
- Added: `src/fearless_playbook/roles.py`, `tests/test_roles.py`.
- Modified: `src/fearless_playbook/extract.py` (import `ROLE_BY_SLOT` from `roles`, call `assign_roles` in `build_cache`, print the role report).
- Modified: `src/fearless_playbook/checks.py` (import the moved helpers and constants from `roles`, Check 9 on `role`, Check 11, call in `main`).
- Modified: `tests/test_checks.py` (Check 9 on `role`, Check 11 tests), `tests/test_extract.py` (build wiring), `ARCHITECTURE.md`.

### Risks
- **Circular logic.** Reference counts, self-training and Check 9 all use the same champion statistics. Check 9 is no longer independent evidence; Check 11 is.
- **Optimistic validation** (ambiguity 12). Real accuracy on scrambled events is probably lower, especially for players without a prior.
- **Self-training drift.** A wrong high-confidence game-team feeds wrong counts back. Only `high` is fed back, and Check 11 compares pass 1 with the full pipeline.
- **Unknown champions.** New picks (for example after a patch) are neutral, so such teams fall back to the prior or to low margins.
- **Thresholds are provisional**, so `role_confidence` is not safe to gate on until you confirm them.
- **Refactor risk.** Moving the Check 9 and 10 helpers must keep their behaviour. The existing 64 tests are the guard.

# Testing

### Validation Approach
Pure-function tests on invented DataFrames (no real data) with small champion pools, so the numbers can be checked by hand. One in-memory DuckDB test per check. Then `pytest -v` with the project's `.venv` interpreter and `bash scripts/check_no_data.sh`, with the output shown to you.

### Key Scenarios
- **Ordered team unchanged:** an ordered game-team gets `role` equal to its slot role, `role_method = slot_order` and null `role_confidence`, even when other evidence would disagree.
- **Shuffled series recovered:** a 3-game series whose roster order is a fixed permutation, with champions that are typical for one role each in the reference counts, is assigned the true roles (`inferred_series`), with `high` confidence for a large margin.
- **Unknown champion is neutral:** a player's score with an unknown or null champion equals the score without that game. With only unknown champions and no prior, the margin is 0 and the confidence is `low`.
- **Per-game inference:** a team with 6 distinct players in a series is inferred per game (`inferred_game`).
- **Player prior:** with 3 ordered game-teams it breaks an otherwise tied assignment; with 2 it is ignored.
- **Smoothing:** `log_probs` matches a hand calculation with alpha 0.5, and an unseen champion-role pair is finite.
- **Self-training:** a high-confidence game-team adds its champions to the counts and lets a second, previously neutral game-team be resolved; with `rounds=0` it stays low.
- **Confidence boundaries:** margins exactly at `HIGH_MARGIN` and `MEDIUM_MARGIN`.
- **Build wiring:** `build_cache` on the invented feed writes the new columns and prints the role report.
- **Check 11:** folds are by series (no series in two folds) and reproducible with the seed. A held-out series-team scrambled by a fixed permutation is scored against the true roles. Accuracy by games, confidence and jungle on a tiny example with known answers. The permutation does not change the result.
- **Check 9:** same results as before when `role` equals the slot role; a swapped inferred role changes the per-event off-role share.

### Edge Cases
- Empty `roles`, no ordered game-teams, or no reference champions: no crash, null roles and a printed warning.
- A team with fewer than 5 roster rows gets null role fields.
- Old cache without `role`, or a missing `roles` table: Checks 9 and 11 print a rebuild message.

### Test Changes
- New `tests/test_roles.py`; additions to `tests/test_checks.py` and `tests/test_extract.py`. The existing 64 tests must keep passing, with Check 9 tests updated only where they now read `role`.

# Delivery Steps

### ✓ Step 1: Create roles.py and move the shared helpers into it
`roles.py` exists with the role constants and the Check 9 and 10 helpers, and the existing 64 tests pass unchanged.

- Move `champion_slots`, `off_slot_per_team`, `off_slot_by_event`, `select_events`, `reference_slots`, `order_status`, `_with_event`, `_rows_in_events` and their constants from `checks.py` to `roles.py` without changing behaviour.
- Move `ROLE_BY_SLOT` there and add `ROLES` and `ROLE_INDEX`. `extract.py` and `checks.py` import them back by name.
- Run the existing tests to prove nothing changed.

### ✓ Step 2: Score and infer roles for non-ordered game-teams
The pure inference functions return a role per player and a margin on invented data, including the shuffled-series and unknown-champion cases.

- Add `reference_counts`, `log_probs` (alpha 0.5 over the champions seen), `player_priors` (n >= 3), `score_matrix`, `best_assignment` (120 permutations, margin) and `confidence_level` (provisional constants).
- Add `infer_pass`: per (series, team) for exactly 5 distinct players, per game-team for more, null for incomplete teams.
- Tests in `tests/test_roles.py`: shuffled series recovered, unknown champion neutral, per-game inference, prior threshold, smoothing values, confidence boundaries.

### ✓ Step 3: Self-training pipeline and cache wiring
`build_cache` writes `role`, `role_method` and `role_confidence`, and prints a role report.

- Add `infer_roles` (pass 1 plus two self-training rounds, high-confidence fixed) and `assign_roles` (Check 10 classification; ordered game-teams keep slot order, method `slot_order`, confidence null).
- Call it from `build_cache` after `build_roles`, keep `role_by_slot` and `jungle_verified`, and print counts by method and confidence plus the margin distribution.
- Tests: ordered team unchanged, self-training resolves a neutral game-team, no-reference case gives null roles with a warning, build wiring on the invented feed.

### ✓ Step 4: Check 11 validation
Check 11 prints player-level and team-level accuracy overall and by number of games, confidence and jungle, with the margin distribution and suggested thresholds.

- Add `make_folds`, `scramble_slots`, `validate_fold`, `accuracy_table`, `suggest_thresholds` and `check_role_inference`, and call it from `main()` after Check 10.
- Per fold, reference counts and priors come only from the other four folds. The seed is fixed, and all games of a held-out series-team get the same permutation.
- Print the accuracy split by players with and without a prior, pass 1 versus the full pipeline (my additions), and the note on optimistic bias.
- Tests: folds by series and reproducible, a small example with exact known accuracies, the permutation does not change the result, missing-table message.

### ✓ Step 5: Check 9 on roles.role, documentation and final checks
Check 9 uses `role`, `ARCHITECTURE.md` matches the code, and pytest and the data-safety script have been run.

- Switch `check_role_consistency` to `roles.role` (mapped to 0 to 4) and relabel off-slot to off-role. Print per event the share with 2+ off-role players and the number of game-teams skipped for a null role. Update its tests.
- Update the `roles` row and paragraph in `ARCHITECTURE.md` with the wording in ambiguity 14.
- Run `pytest -v` with the `.venv` interpreter and `bash scripts/check_no_data.sh`, and show both outputs.
- Report the defaults chosen for the ambiguities, that the thresholds are provisional, and that nothing was run on real data (`python -m fearless_playbook.extract`, then `python -m fearless_playbook.checks`).