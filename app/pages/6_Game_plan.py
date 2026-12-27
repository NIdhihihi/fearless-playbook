import streamlit as st

import display as d
import plan_text
import snapshot_loader as loader
from components import WINDOW_LABELS, empty_state, league, manifest, plan_page, start_page, team

selection = start_page("What do I bring to the meeting?", "Game plan")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    block = loader.window_block(data, selection.window, selection.slice_key)
    counts = loader.window_counts(data, selection.window, selection.slice_key)
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()
if counts["n_games"] == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()
if not (d.has_draft_tables(block.get("draft")) and d.has_macro(block.get("macro"))
        and d.has_bridge(block.get("bridge"))):
    empty_state("This snapshot is missing data the game plan needs. "
                "Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()
try:
    baseline = league(selection.slice_key).get("macro") or None
except loader.SnapshotError:
    baseline = None

st.caption("One page for the meeting. Use your browser's print dialog (Ctrl+P) to print it.")
plan_page(plan_text.build_plan(data.get("team_name"), label, counts, block, baseline,
                               manifest().get("built_on"), selection.league, selection.patch))
