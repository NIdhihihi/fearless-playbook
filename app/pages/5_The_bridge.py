import streamlit as st

import display as d
import snapshot_loader as loader
from components import (WINDOW_LABELS, bridge_section, denial_count_table, empty_state, exploratory_section,
                        start_page, team)

selection = start_page("What changes when we deny X?", "The bridge")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    block = loader.window_block(data, selection.window, selection.slice_key)["bridge"]
    games = loader.window_counts(data, selection.window, selection.slice_key)["n_games"]
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()
if games == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()
if not d.has_bridge(block):
    empty_state("This snapshot has no bridge data. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()

st.caption(f"{name}: {d.games_text(games)} in this window. "
           "How the team's results differ when its usual picks are locked, by game number and by side.")
st.caption(d.filter_note(name, label, selection.league, selection.patch))
st.caption(d.direction_note())
st.caption(d.comparisons_note(block.get("n_comparisons")))

for section in d.bridge_sections(block):
    bridge_section(section)
    if section["key"] == "denial":
        denial_count_table(d.denial_count_rows(block["denial"].get("denial_counts")))
exploratory_section(block.get("champions"))
st.caption("Association, not cause: these cards compare groups of games; they do not show why results differ.")
