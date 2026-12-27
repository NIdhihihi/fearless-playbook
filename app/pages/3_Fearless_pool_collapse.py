import streamlit as st

import display as d
import snapshot_loader as loader
from components import (WINDOW_LABELS, collapse_chart, empty_state, fallback_table, start_page, team,
                        usual_picks_table)

selection = start_page("What happens by Game 3?", "Fearless pool collapse")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    block = loader.window_block(data, selection.window, selection.slice_key)["fearless"]
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()
if block and block.get("n_games") == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()
if not d.has_fearless(block):
    empty_state("This snapshot has no Fearless data. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()
points = d.collapse_points(block["by_game"])
if not block["usual_picks"]:
    empty_state(f"{name} has too few games in '{label}' to name usual picks, so nothing is measured. "
                "Pick a longer window in the sidebar.")
    st.stop()
if all(point["hidden"] for point in points):
    empty_state(f"No game number was reached by enough series in '{label}'. {d.hidden_note()} "
                "Pick a longer window in the sidebar.")
    st.stop()

st.caption(f"{name}: {d.games_text(block['n_games'])} in this window, {block['usual_picks_n']} usual picks. "
           "In a Fearless series a champion picked by either team is locked for the rest of the series. "
           + d.excluded_text(block))
st.caption(d.filter_note(name, label, selection.league, selection.patch))

collapse_chart(points)
usual_picks_table(d.usual_pick_rows(block))
fallback_table(d.fallback_sections(block["by_game"]))
st.caption("Association, not cause: a rising locked share describes the series, it does not explain results.")
