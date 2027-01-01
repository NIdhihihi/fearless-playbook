import streamlit as st

import display as d
import snapshot_loader as loader
from components import (WINDOW_LABELS, _arc_gauge_svg, _e, _html, collapse_chart, empty_state, fallback_table,
                        start_page, team, usual_picks_table)

selection = start_page("What happens by Game 3?", "Fearless pool collapse")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    block = loader.window_block(data, selection.window, selection.slice_key)["fearless"]
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the top bar or rebuild the snapshot.")
    st.stop()
if block and block.get("n_games") == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the top bar.")
    st.stop()
if not d.has_fearless(block):
    empty_state("This snapshot has no Fearless data. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()
points = d.collapse_points(block["by_game"])
if not block["usual_picks"]:
    empty_state(f"{name} has too few games in '{label}' to name usual picks, so nothing is measured. "
                "Pick a longer window in the top bar.")
    st.stop()
if all(point["hidden"] for point in points):
    empty_state(f"No game number was reached by enough series in '{label}'. {d.hidden_note()} "
                "Pick a longer window in the top bar.")
    st.stop()

g3 = next((p for p in points if p["game_number"] == 3), None)
if g3 and not g3["hidden"]:
    thin_cls = " fp-thin" if d.is_thin(g3["series_n"]) else ""
    gauge = _arc_gauge_svg(g3["share"])
    _html(f'<div class="fp-card{thin_cls}"><div class="fp-eyebrow">Game 3 Lock Snapshot</div>'
          f'<div class="fp-gauge-row"><div class="fp-value">{_e(g3["share_text"])}</div>{gauge}</div>'
          f'<div class="fp-caption">of usual picks already locked before Game 3 starts</div>'
          f'<div class="fp-n">{_e(g3["n_label"])}</div></div>')

st.caption(f"{name}: {d.games_text(block['n_games'])} · {block['usual_picks_n']} usual picks · "
           f"{d.excluded_text(block)} {d.filter_note(name, label, selection.league, selection.patch)}")

collapse_chart(points)
usual_picks_table(d.usual_pick_rows(block))
fallback_table(d.fallback_sections(block["by_game"]))
st.caption("Association, not cause.")
