"""Landing page: War Room overview and real snapshot coverage. Run with: streamlit run app/Home.py"""
import streamlit as st

import charts
from components import _html, manifest, start_page

is_self = bool(st.session_state.get("self_scout", False))
start_page("Fearless Playbook", "Self-scouting playbook for our team" if is_self else "Opponent playbook for coaches",
           active_home=True)

data = manifest()
counts = data.get("counts", {})
team_count = counts.get("teams", len(data.get("teams", [])))
game_count = counts.get("games", "n/a")
built_on = data.get("built_on", "unknown")

_html(
    '<div class="fp-card fp-hero">'
    '<div>'
    '<div class="fp-eyebrow">Matchday Scouting &amp; Hard Fearless Draft</div>'
    '<div class="fp-hero-title">Link what they <span class="fp-hero-accent">draft</span> '
    'to how their games <span class="fp-hero-accent">play out</span>.</div>'
    '<div class="fp-caption">Pick an opponent and window above, then move down the sidebar on the left. '
    'Every number carries its game count; anything under 8 games stays grey. '
    'Associations, not causes — no black-box advice.</div>'
    '</div>'
    '<div class="hx-core-wrap" aria-hidden="true">'
    '<div class="hx-ring r1"></div><div class="hx-ring r2"></div>'
    '<div class="hx-prism">'
    '<div class="hx-face f1"></div><div class="hx-face f2"></div><div class="hx-face f3"></div>'
    '<div class="hx-face f4"></div><div class="hx-face f5"></div><div class="hx-face f6"></div>'
    '</div></div></div>'
)

left, right, last = st.columns(3)
left.metric("Teams in the snapshot", team_count)
right.metric("Games in the snapshot", game_count)
last.metric("Snapshot built", built_on)
st.caption("Selection above applies to all scouting pages. Below: global snapshot totals.")

# Primary action (single CTA, not 8 duplicate nav boxes)
st.page_link("pages/1_Opponent_overview.py", label="Open Dashboard  →")

# Real dataset coverage from manifest.json (zero invented data)
leagues = data.get("leagues") or []
teams = data.get("teams") or []
top_teams = sorted(
    ((str(t.get("team_name") or t.get("team_id")), int(t.get("n_games") or 0)) for t in teams),
    key=lambda item: (-item[1], item[0].casefold()),
)[:10]

if leagues or top_teams:
    col_left, col_right = st.columns(2)
    with col_left:
        if leagues:
            league_rows = sorted(
                ((str(item.get("name")), int(item.get("n_games") or 0)) for item in leagues),
                key=lambda item: (-item[1], item[0].casefold()),
            )[:10]
            st.plotly_chart(
                charts.coverage_bar_figure(league_rows, "Games by league"),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with col_right:
        if top_teams:
            st.plotly_chart(
                charts.coverage_bar_figure(top_teams, "Most-scouted teams"),
                use_container_width=True,
                config={"displayModeBar": False},
            )

st.caption("Use the dossier sidebar on the left to jump between pages. Not endorsed by Riot Games.")
