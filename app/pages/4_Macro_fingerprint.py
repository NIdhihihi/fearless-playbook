import streamlit as st

import display as d
import snapshot_loader as loader
from components import WINDOW_LABELS, empty_state, league, macro_rows, start_page, team

selection = start_page("How do their games start?", "Macro fingerprint")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    block = loader.window_block(data, selection.window, selection.slice_key)["macro"]
    games = loader.window_counts(data, selection.window, selection.slice_key)["n_games"]
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()
if games == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()
if not d.has_macro(block):
    empty_state("This snapshot has no macro data. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()
try:
    baseline = league(selection.slice_key).get("macro") or None
except loader.SnapshotError:
    baseline = None

st.caption(f"{name}: {d.games_text(games)} in this window. "
           "How often and how early the team takes the first objectives of a game.")
st.caption(d.filter_note(name, label, selection.league, selection.patch))
st.caption(d.baseline_note(selection.league, selection.patch) if baseline else d.no_baseline_note())
st.caption(d.median_note())

macro_rows(d.macro_cards(block, baseline))
st.caption("Association, not cause: these numbers describe how the team's games usually start.")
