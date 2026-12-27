"""Landing page: what the app is and which snapshot it reads. Run with: streamlit run app/Home.py"""
import streamlit as st

from components import manifest, start_page

selection = start_page("Fearless Playbook", "Opponent playbook for coaches")

data = manifest()
counts = data.get("counts", {})
st.write("Pick an opponent and a window in the sidebar. Every page follows that choice. "
         "Each number sits next to its game count, and numbers from fewer than 8 games are grey: "
         "read them as a hint at most.")
st.write("All results are associations, not causes. The app only shows numbers computed from "
         "official match data; it writes no free-text advice.")
left, right, last = st.columns(3)
left.metric("Teams in the snapshot", counts.get("teams", len(data.get("teams", []))))
right.metric("Games in the snapshot", counts.get("games", "n/a"))
last.metric("Snapshot built", data.get("built_on", "unknown"))
st.markdown("**Pages:** Opponent overview, Draft tendencies, Fearless pool collapse, "
            "Macro fingerprint, The bridge, Game plan, Fearless series board, "
            "Win estimate & anti-strat (use the page list in the sidebar).")
