import streamlit as st

import display as d
import snapshot_loader as loader
from components import WINDOW_LABELS, empty_state, overview_header, start_page, team

selection = start_page("Who are we preparing for?", "Opponent overview")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    counts = loader.window_counts(data, selection.window, selection.slice_key)
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()
if counts["n_games"] == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
else:
    overview_header(name, label, counts["n_games"], counts["n_series"])
    st.caption(d.filter_note(name, label, selection.league, selection.patch))
