import streamlit as st

import display as d
import snapshot_loader as loader
from components import WINDOW_LABELS, draft_table, empty_state, league, player_pool_table, start_page, team

selection = start_page("What do they repeat?", "Draft tendencies")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    draft = loader.window_block(data, selection.window, selection.slice_key)["draft"]
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()
if draft and draft.get("n_games") == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()
if not d.has_draft_tables(draft):
    empty_state("This snapshot has no draft tables. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()

league_draft = (league(selection.slice_key) or {}).get("draft")


def _baseline(key: str) -> float | None:
    if not isinstance(league_draft, dict):
        return None
    value = league_draft.get(key)
    return float(value) if isinstance(value, (int, float)) else None


st.caption(f"{name}: {d.games_text(draft['n_games'])} ({draft['n_games_blue']} blue, {draft['n_games_red']} red) · "
           f"{d.filter_note(name, label, selection.league, selection.patch)}")

draft_table(d.draft_rows(draft["bans_phase1"]), f"Bans made by {name}, round 1", d.phase_help(1),
            baseline_rate=_baseline("bans_phase1_mean_rate"))
draft_table(d.draft_rows(draft["bans_phase2"]), f"Bans made by {name}, round 2", d.phase_help(2),
            baseline_rate=_baseline("bans_phase2_mean_rate"))

side = st.radio("Side", d.SIDES, horizontal=True, key="draft_side")
side_baseline_key = {"All": "picks_all_mean_rate", "Blue": "picks_blue_mean_rate",
                     "Red": "picks_red_mean_rate"}[side]
draft_table(d.side_rows(draft, side), f"Picks, {side.lower()} side" if side != "All" else "Picks, all games",
            baseline_rate=_baseline(side_baseline_key))
draft_table(d.draft_rows(draft["first_picks"]), "First picks",
            baseline_rate=_baseline("first_picks_mean_rate"))
player_pool_table(draft.get("players"))
