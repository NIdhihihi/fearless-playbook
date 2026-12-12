"""Roles: roster order is role order only in "ordered" game-teams (Check 10). This module holds
the role constants and the helpers that classify game-teams as ordered, and infers the roles of
all other game-teams from champions and player history.

It is the lower layer: `extract.py` and `checks.py` import it, it imports neither of them.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

# Roster slot -> role label.
ROLES = ("top", "jungle", "mid", "bot", "support")
ROLE_BY_SLOT = dict(enumerate(ROLES))
ROLE_INDEX = {r: i for i, r in enumerate(ROLES)}

# Check 9 parameters (not metric definitions): champions below MIN_PICKS are not judged.
MIN_PICKS = 20
SLOT_COLUMNS = [f"slot_{s}" for s in range(5)]
MIN_GAMES = 8  # below this many game-teams an event is flagged low_n (AGENTS.md: grey out under 8)

# Check 10 parameters (not metric definitions): reference events have fewer than REF_MAX_SHARE %
# of game-teams with 2+ off-slot players; reference champions need REF_MIN_PICKS picks there.
REF_MAX_SHARE = 15.0
REF_MIN_PICKS = 10
ORDERED_MIN_REF = 4  # ordered: at least this many players with a reference champion
ORDERED_MAX_OFF = 1  # ... and at most this many of them outside the reference slot

# Inference parameters (not metric definitions). The margins are in natural-log units.
ALPHA = 0.5  # Laplace smoothing of P(champion | role)
PRIOR_MIN_GAMES = 3  # a player prior needs this many own ordered game-teams
SELF_TRAIN_ROUNDS = 2
SEED = 0
HIGH_MARGIN = 3.0  # provisional, to be confirmed: likelihood ratio about 20 to 1
MEDIUM_MARGIN = 1.0  # provisional, to be confirmed: likelihood ratio about 2.7 to 1
PERMUTATIONS = np.array(list(itertools.permutations(range(5))))  # 120 x 5, role per player
INFERRED_COLUMNS = ["game_id", "team_id", "player_id", "role_idx", "margin", "role_method"]

# role_usable gate (A1). Inferred high-confidence roles are usable only while the held-out check
# (Check 11, 5-fold by series) reaches MIN_TEAM_ACC % team accuracy (all 5 roles right) and
# MIN_JUNGLE_ACC % jungle accuracy. Check 11 is too slow to run in the cache build, so its result
# is recorded in INFERRED_ROLES_USABLE: team 97.4%, jungle 98.9% -> True. If Check 11 is re-run and
# fails, set it to False and rebuild: only slot_order rows stay usable.
MIN_TEAM_ACC = 90.0
MIN_JUNGLE_ACC = 95.0
INFERRED_ROLES_USABLE = True


def champion_slots(roles: pd.DataFrame, min_picks: int = MIN_PICKS) -> pd.DataFrame:
    """Champions with at least min_picks picks: picks, modal_slot, role_share, slot_0 to slot_4.

    A pick is a roles row with a champion. On a tie the lowest slot is the modal slot.
    """
    columns = ["champion", "picks", "modal_slot", "role_share"] + SLOT_COLUMNS
    picked = roles.dropna(subset=["champion"]) if "champion" in roles else roles.iloc[0:0]
    if picked.empty:
        return pd.DataFrame(columns=columns)
    grid = pd.crosstab(picked["champion"], picked["slot"]).reindex(columns=range(5), fill_value=0)
    picks = grid.sum(axis=1)
    out = pd.DataFrame({"champion": grid.index, "picks": picks.to_numpy(),
                        "modal_slot": grid.idxmax(axis=1).to_numpy(),
                        "role_share": (grid.max(axis=1) / picks).to_numpy()})
    for slot in range(5):
        out[f"slot_{slot}"] = grid[slot].to_numpy()
    return out[out["picks"] >= min_picks].reset_index(drop=True)


def off_slot_per_team(roles: pd.DataFrame, slots: pd.DataFrame) -> pd.DataFrame:
    """Per game-team: off_slot (players on a qualifying champion outside its modal slot),
    ref_players (players on a qualifying champion) and full_coverage (all 5 players qualify).
    Other players are not counted."""
    if roles.empty:
        return pd.DataFrame(columns=["game_id", "team_id", "off_slot", "ref_players",
                                     "full_coverage"])
    merged = roles.merge(slots[["champion", "modal_slot"]], on="champion", how="left")
    merged["qualifies"] = merged["modal_slot"].notna()
    merged["off"] = merged["qualifies"] & (merged["slot"] != merged["modal_slot"])
    out = merged.groupby(["game_id", "team_id"]).agg(
        off_slot=("off", "sum"), ref_players=("qualifies", "sum")).reset_index()
    out["off_slot"] = out["off_slot"].astype(int)
    out["ref_players"] = out["ref_players"].astype(int)
    out["full_coverage"] = out["ref_players"] == 5
    return out


def off_slot_by_event(teams: pd.DataFrame, game_events: pd.DataFrame) -> pd.DataFrame:
    """9c: per event the game-teams, share_2plus (% with 2 or more off-slot players) and low_n,
    sorted by share_2plus descending. Games without an event are grouped as 'unknown'."""
    columns = ["event", "game_teams", "share_2plus", "low_n"]
    if teams.empty:
        return pd.DataFrame(columns=columns)
    events = game_events.drop_duplicates("game_id")[["game_id", "event"]]
    merged = teams.merge(events, on="game_id", how="left")
    merged["event"] = merged["event"].fillna("unknown")
    merged["two_plus"] = merged["off_slot"] >= 2
    out = merged.groupby("event").agg(game_teams=("two_plus", "size"),
                                      share_2plus=("two_plus", "mean")).reset_index()
    out["share_2plus"] = (out["share_2plus"] * 100).round(1)
    out["low_n"] = out["game_teams"] < MIN_GAMES
    out = out.sort_values(["share_2plus", "game_teams", "event"], ascending=[False, False, True])
    return out[columns].reset_index(drop=True)


def _rows_in_events(roles: pd.DataFrame, game_events: pd.DataFrame, events: list[str]) -> pd.DataFrame:
    ids = game_events.loc[game_events["event"].isin(events), "game_id"]
    return roles[roles["game_id"].isin(ids)]


def select_events(roles: pd.DataFrame, slots: pd.DataFrame, game_events: pd.DataFrame,
                  max_share: float = REF_MAX_SHARE) -> list[str]:
    """Events (never 'unknown') whose share of game-teams with 2+ off-slot players under `slots`
    is below max_share percent, as in 9c."""
    by_event = off_slot_by_event(off_slot_per_team(roles, slots), game_events)
    keep = by_event[(by_event["share_2plus"] < max_share) & (by_event["event"] != "unknown")]
    return sorted(keep["event"].tolist())


def reference_slots(roles: pd.DataFrame, game_events: pd.DataFrame, min_picks0: int = MIN_PICKS,
                    min_picks: int = REF_MIN_PICKS, max_share: float = REF_MAX_SHARE
                    ) -> tuple[list[str], list[str], pd.DataFrame]:
    """Two rounds. Round 0: Check 9 slots (min_picks0 picks, all events) select events0.
    Round 1: slots from events0 rows only (min_picks picks) select events1. Round 2: slots from
    events1 rows only. Returns (events0, events1, final reference slots)."""
    slots0 = champion_slots(roles, min_picks0)
    events0 = select_events(roles, slots0, game_events, max_share)
    slots1 = champion_slots(_rows_in_events(roles, game_events, events0), min_picks)
    events1 = select_events(roles, slots1, game_events, max_share) if events0 else []
    slots2 = champion_slots(_rows_in_events(roles, game_events, events1), min_picks)
    return events0, events1, slots2


def order_status(roles: pd.DataFrame, ref_slots: pd.DataFrame) -> pd.DataFrame:
    """Per game-team: game_id, team_id, off_slot, ref_players and the flags ordered, too_few and
    unordered (at least ORDERED_MIN_REF reference players and more than ORDERED_MAX_OFF off slot)."""
    out = off_slot_per_team(roles, ref_slots).drop(columns="full_coverage")
    enough = out["ref_players"] >= ORDERED_MIN_REF
    few_off = out["off_slot"] <= ORDERED_MAX_OFF
    out["ordered"] = enough & few_off
    out["too_few"] = ~enough
    out["unordered"] = enough & ~few_off
    return out


def _with_event(frame: pd.DataFrame, game_events: pd.DataFrame) -> pd.DataFrame:
    events = game_events.drop_duplicates("game_id")[["game_id", "event"]]
    merged = frame.merge(events, on="game_id", how="left")
    merged["event"] = merged["event"].fillna("unknown")
    return merged


# Role inference. `ordered` and `non_ordered` are roles rows (game_id, team_id, player_id, slot,
# champion) plus series_id. Inference works by player_id, never by slot.

def _slot_table(rows: pd.DataFrame, key: str) -> pd.DataFrame:
    """Picks per `key` (champion or player_id) and role 0 to 4, from rows with a value for key."""
    picked = rows.dropna(subset=[key]) if key in rows else rows.iloc[0:0]
    if picked.empty:
        return pd.DataFrame(columns=range(5), dtype=int)
    return pd.crosstab(picked[key], picked["slot"]).reindex(columns=range(5), fill_value=0)


def reference_counts(ordered: pd.DataFrame) -> pd.DataFrame:
    """Picks per champion (index) and role 0 to 4 (columns); the role of an ordered game-team is
    its slot. Rows without a champion are not counted."""
    return _slot_table(ordered, "champion")


def log_probs(counts: pd.DataFrame, alpha: float = ALPHA) -> pd.DataFrame:
    """log P(champion | role) with Laplace smoothing over the V champions in `counts`:
    (count + alpha) / (picks of the role + alpha * V). A champion that is not in `counts` is
    absent from the result and so contributes nothing (neutral)."""
    v = len(counts)
    return np.log((counts + alpha) / (counts.sum(axis=0) + alpha * v))


def player_priors(ordered: pd.DataFrame, min_games: int = PRIOR_MIN_GAMES) -> pd.DataFrame:
    """log((count_role + 1) / (n + 5)) per player (index) and role 0 to 4 (columns), where n is the
    player's own number of ordered game-teams. Only players with n >= min_games are included."""
    grid = _slot_table(ordered, "player_id")
    n = grid.sum(axis=1)
    return np.log((grid[n >= min_games].add(1)).div(n[n >= min_games] + 5, axis=0))


def score_matrix(games: pd.DataFrame, logp: pd.DataFrame, priors: pd.DataFrame
                 ) -> tuple[list[str], np.ndarray]:
    """Players (sorted) and their 5x5 score: score[player][role] is the sum over the player's rows
    of log P(champion | role) plus the player prior (once per cell). Unknown or missing champions
    and players without a prior add 0."""
    players = sorted(games["player_id"].unique())
    contrib = pd.DataFrame(logp.reindex(games["champion"].to_numpy()).to_numpy(),
                           columns=range(5)).fillna(0.0)
    contrib["player_id"] = games["player_id"].to_numpy()
    score = contrib.groupby("player_id").sum().reindex(players)
    score = score + priors.reindex(players).fillna(0.0).to_numpy()
    return players, score.to_numpy()


def best_assignment(score: np.ndarray) -> tuple[np.ndarray, float]:
    """The role index of each player under the best of the 120 permutations, and the margin
    (best total minus second-best total). Ties give margin 0; the first permutation wins."""
    totals = score[np.arange(5)[None, :], PERMUTATIONS].sum(axis=1)
    best = int(np.argmax(totals))
    return PERMUTATIONS[best], float(totals[best] - np.delete(totals, best).max())


def confidence_level(margin: float) -> str:
    if margin >= HIGH_MARGIN:
        return "high"
    return "medium" if margin >= MEDIUM_MARGIN else "low"


def _complete_game_teams(rows: pd.DataFrame) -> pd.DataFrame:
    """Rows of game-teams with exactly 5 rows and 5 distinct players; the rest cannot be assigned."""
    players = rows.groupby(["game_id", "team_id"])["player_id"]
    return rows[(players.transform("size") == 5) & (players.transform("nunique") == 5)]


def _assign_unit(unit: pd.DataFrame, logp: pd.DataFrame, priors: pd.DataFrame,
                 method: str) -> pd.DataFrame:
    players, score = score_matrix(unit, logp, priors)
    roles, margin = best_assignment(score)
    out = unit[["game_id", "team_id", "player_id"]].copy()
    out["role_idx"] = out["player_id"].map(dict(zip(players, roles))).astype(int)
    out["margin"] = margin
    out["role_method"] = method
    return out


def infer_pass(non_ordered: pd.DataFrame, logp: pd.DataFrame, priors: pd.DataFrame) -> pd.DataFrame:
    """One inference pass: game_id, team_id, player_id, role_idx, margin, role_method.

    Per (series_id, team_id) with exactly 5 distinct players in the games being inferred, one 5x5
    matrix over all its games (inferred_series). With more than 5, one matrix per game-team
    (inferred_game). Game-teams that are not complete (5 rows, 5 distinct players) are left out."""
    rows = _complete_game_teams(non_ordered) if len(non_ordered) else non_ordered
    if rows.empty:
        return pd.DataFrame(columns=INFERRED_COLUMNS)
    parts = []
    for _, team in rows.groupby(["series_id", "team_id"], dropna=False):
        if team["player_id"].nunique() == 5:
            parts.append(_assign_unit(team, logp, priors, "inferred_series"))
            continue
        for _, game_team in team.groupby(["game_id", "team_id"]):
            parts.append(_assign_unit(game_team, logp, priors, "inferred_game"))
    return pd.concat(parts, ignore_index=True)[INFERRED_COLUMNS]


GAME_TEAM = ["game_id", "team_id"]
ROW_KEY = GAME_TEAM + ["player_id"]
TRAIN_COLUMNS = ROW_KEY + ["slot", "champion"]


def _with_confidence(result: pd.DataFrame) -> pd.DataFrame:
    out = result.copy()
    out["role_confidence"] = out["margin"].map(confidence_level).astype(object)
    return out


def _high_as_reference(non_ordered: pd.DataFrame, result: pd.DataFrame) -> pd.DataFrame:
    """Rows of the high-confidence inferred game-teams with the inferred role as slot."""
    high = result.loc[result["role_confidence"] == "high", ROW_KEY + ["role_idx"]]
    rows = non_ordered.drop(columns="slot").merge(high, on=ROW_KEY)
    return rows.rename(columns={"role_idx": "slot"})[TRAIN_COLUMNS]


def infer_roles(ordered: pd.DataFrame, non_ordered: pd.DataFrame,
                rounds: int = SELF_TRAIN_ROUNDS) -> pd.DataFrame:
    """Pass 1 on the reference counts of the ordered game-teams, then `rounds` self-training
    rounds: the high-confidence game-teams are added to the reference counts and only the
    game-teams that are not yet high are rerun. A game-team that became high is fixed; the
    others keep the result of the last round. Player priors come from `ordered` only.
    Output: infer_pass columns plus role_confidence. rounds=0 is pass 1 only."""
    priors = player_priors(ordered)
    result = _with_confidence(infer_pass(non_ordered, log_probs(reference_counts(ordered)), priors))
    for _ in range(rounds):
        pending = result[result["role_confidence"] != "high"]
        if pending.empty:
            break
        trained = pd.concat([ordered[TRAIN_COLUMNS], _high_as_reference(non_ordered, result)])
        rest = non_ordered.merge(pending[GAME_TEAM].drop_duplicates(), on=GAME_TEAM)
        rerun = _with_confidence(infer_pass(rest, log_probs(reference_counts(trained)), priors))
        result = pd.concat([result[result["role_confidence"] == "high"], rerun], ignore_index=True)
    return result


def _game_events(games: pd.DataFrame, series: pd.DataFrame) -> pd.DataFrame:
    """game_id and event, from games.series_id and series.event; no event is 'unknown'."""
    events = games[["game_id", "series_id"]].merge(
        series[["series_id", "event"]].drop_duplicates("series_id"), on="series_id", how="left")
    events["event"] = events["event"].fillna("unknown")
    return events[["game_id", "event"]]


def _split_by_order(roles: pd.DataFrame, games: pd.DataFrame, series: pd.DataFrame
                    ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ordered and other roles rows (with series_id), using the Check 10 classification."""
    _, _, ref_slots = reference_slots(roles, _game_events(games, series))
    status = order_status(roles, ref_slots)
    rows = roles.merge(status[GAME_TEAM + ["ordered"]], on=GAME_TEAM, how="left")
    rows["ordered"] = rows["ordered"].fillna(False).astype(bool)
    rows = rows.merge(games[["game_id", "series_id"]].drop_duplicates("game_id"),
                      on="game_id", how="left")
    return rows[rows["ordered"]], rows[~rows["ordered"]]


def _margins(inferred: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """One row per inferred game-team: its unit (series-team or game-team), method, confidence and
    margin. Game-teams of one series-team share the margin and the unit."""
    columns = ["game_id", "team_id", "unit", "role_method", "role_confidence", "margin"]
    teams = inferred.drop_duplicates(GAME_TEAM).merge(
        games[["game_id", "series_id"]].drop_duplicates("game_id"), on="game_id", how="left")
    if teams.empty:
        return pd.DataFrame(columns=columns)
    by_series = teams["role_method"] == "inferred_series"
    teams["unit"] = np.where(by_series, teams["series_id"].astype(str), teams["game_id"].astype(str))
    teams["unit"] = teams["unit"] + "/" + teams["team_id"].astype(str)
    return teams[columns].reset_index(drop=True)


def role_usable(method: pd.Series, confidence: pd.Series,
                inferred_ok: bool = INFERRED_ROLES_USABLE) -> pd.Series:
    """True for slot_order rows, and for high-confidence inferred rows when inferred_ok is on.
    Never null: a missing method or confidence (no role) gives False."""
    ordered = method.astype(object).eq("slot_order")
    high = method.astype(object).notna() & confidence.astype(object).eq("high")
    return (ordered | (high & inferred_ok)).astype(bool)


def assign_roles(roles: pd.DataFrame, games: pd.DataFrame, series: pd.DataFrame,
                 inferred_roles_usable: bool = INFERRED_ROLES_USABLE
                 ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The roles table with role, role_method, role_confidence and role_usable, and the margins.

    Ordered game-teams keep slot order as the role (method slot_order, confidence null). The
    others are inferred (see infer_roles). Game-teams that cannot be assigned (fewer than 5
    roster rows, or no ordered game-team to learn from) keep null role fields.
    role_usable is True for slot_order rows and, when inferred_roles_usable is on (the Check 11
    gate), for inferred rows with high confidence; it is never null.
    `roles` is the build_roles output; `games` has game_id, series_id; `series` has series_id, event."""
    ordered, rest = _split_by_order(roles, games, series)
    if ordered.empty and len(roles):
        print("  ! no ordered game-teams: no reference to infer roles from, roles stay null")
        inferred = pd.DataFrame(columns=INFERRED_COLUMNS + ["role_confidence"])
    else:
        inferred = infer_roles(ordered, rest)
    out = pd.concat([ordered, rest]).drop(columns="series_id").merge(
        inferred[ROW_KEY + ["role_idx", "role_method", "role_confidence"]],
        on=ROW_KEY, how="left")
    out["role_idx"] = out["role_idx"].where(~out["ordered"], out["slot"])
    out["role"] = out["role_idx"].map(ROLE_BY_SLOT)
    out["role_method"] = out["role_method"].mask(out["ordered"], "slot_order")
    out["role_usable"] = role_usable(out["role_method"], out["role_confidence"],
                                     inferred_roles_usable)
    columns = ROW_KEY + ["slot", "champion", "role", "role_method", "role_confidence",
                         "role_usable", "role_by_slot", "jungle_verified"]
    out = out.sort_values(ROW_KEY).reset_index(drop=True)
    out[["role", "role_method", "role_confidence"]] = out[
        ["role", "role_method", "role_confidence"]].astype("string")
    return out[columns], _margins(inferred, games)


def role_report(roles: pd.DataFrame, margins: pd.DataFrame) -> str:
    """Aggregates only: game-teams by method and confidence, the number without a role, and the
    margin distribution over inference units (a series-team counts once). Also the usable share
    of roles rows (players) when the table has role_usable."""
    teams = roles.drop_duplicates(GAME_TEAM)
    lines = [f"roles: {len(teams)} game-teams, {int(teams['role'].isna().sum())} without a role "
             "(incomplete roster or no reference)"]
    if "role_usable" in roles and len(roles):
        usable = int(roles["role_usable"].sum())
        lines.append(f"usable role rows: {usable} of {len(roles)} "
                     f"({usable / len(roles):.1%})")
    if len(teams):
        table = pd.crosstab(teams["role_method"].astype(object).fillna("none"),
                            teams["role_confidence"].astype(object).fillna("-"))
        lines += ["game-teams by method (rows) and confidence (columns):", table.to_string()]
    units = margins.drop_duplicates("unit")
    if units.empty:
        lines.append("margin distribution: no inferred game-teams")
    else:
        q = units["margin"].quantile([0, 0.1, 0.25, 0.5, 0.75, 0.9, 1]).round(2)
        lines.append(f"margin distribution over {len(units)} units (high >= {HIGH_MARGIN}, "
                     f"medium >= {MEDIUM_MARGIN}):")
        lines.append("  " + "  ".join(f"{name} {v}" for name, v in
                                      zip(["min", "p10", "p25", "median", "p75", "p90", "max"], q)))
    return "\n".join(lines)
