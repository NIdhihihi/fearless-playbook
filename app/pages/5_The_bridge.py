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

st.caption(f"{name}: {d.games_text(games)} · {d.comparisons_note(block.get('n_comparisons'))} "
           f"{d.filter_note(name, label, selection.league, selection.patch)}")

sections = d.bridge_sections(block)
tab_denial, tab_gn, tab_side, tab_champs = st.tabs(
    ["Fearless denial", "Game 1 vs 2+", "Blue vs Red", "Champion splits"]
)
with tab_denial:
    bridge_section(sections[0])
    with st.expander("Games per denial count", expanded=False):
        denial_count_table(d.denial_count_rows(block["denial"].get("denial_counts")))
    st.caption(d.direction_note())
with tab_gn:
    bridge_section(sections[1])
    st.caption(d.direction_note())
with tab_side:
    bridge_section(sections[2])
    st.caption(d.direction_note())
with tab_champs:
    exploratory_section(block.get("champions"))

st.caption("Association, not cause.")
