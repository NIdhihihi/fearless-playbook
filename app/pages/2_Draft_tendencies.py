import streamlit as st

import display as d
import snapshot_loader as loader
from components import WINDOW_LABELS, draft_table, empty_state, player_pool_table, start_page, team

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

st.caption(f"{name}: {d.games_text(draft['n_games'])} in this window "
           f"({draft['n_games_blue']} on blue side, {draft['n_games_red']} on red side). "
           "Shares are the part of those games in which the team did it.")
st.caption(d.filter_note(name, label, selection.league, selection.patch))

draft_table(d.draft_rows(draft["bans_phase1"]), "Bans, round 1", d.phase_help(1))
draft_table(d.draft_rows(draft["bans_phase2"]), "Bans, round 2", d.phase_help(2))

side = st.radio("Side", d.SIDES, horizontal=True, key="draft_side",
                help="Blue and red are the two sides of the map. The side changes the pick order.")
draft_table(d.side_rows(draft, side), f"Picks, {side.lower()} side" if side != "All" else "Picks, all games",
            f"Rates divide by the {d.games_text(d.side_games(draft, side))} the team played"
            + ("." if side == "All" else f" on {side.lower()} side."))
draft_table(d.draft_rows(draft["first_picks"]), "First picks",
            "The first champion the team locked in. It shows what they value most.")
player_pool_table(draft.get("players"))
