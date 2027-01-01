import streamlit as st

import charts
import display as d
import plan_text
import snapshot_loader as loader
from components import (
    WINDOW_LABELS,
    _badge_html,
    _ci_bar_html,
    _direction_badge_html,
    _e,
    _html,
    empty_state,
    league,
    manifest,
    overview_header,
    start_page,
    team,
    team_monogram,
)
from fearless_playbook.metrics.win_estimate import estimate_win_rate

selection = start_page("Who are we preparing for?",
                       f"Hard Fearless · {WINDOW_LABELS[st.session_state.get('selected_window', 'all')]}")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    block = loader.window_block(data, selection.window, selection.slice_key)
    counts = loader.window_counts(data, selection.window, selection.slice_key)
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the top bar or rebuild the snapshot.")
    st.stop()

if counts["n_games"] == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the top bar.")
    st.stop()

eyebrow = "Our team · Self-scout" if selection.is_self_scout else "Scouting lobby"
thin_team = d.is_thin(counts["n_games"])

# Matchup Strip when scouting an opponent (and Cloud9 Kia exists in manifest)
our_id = loader.find_team_id(manifest())
if our_id and not selection.is_self_scout and selection.team_id != our_id:
    opp_mono = team_monogram(name)
    series_txt = "series: rebuild the snapshot" if counts["n_series"] is None else f"{counts['n_series']} series"
    _html(
        f'<div class="fp-matchup">'
        f'<div class="fp-matchup-side"><div class="fp-monogram" aria-hidden="true"><span>CK</span></div>'
        f'<div><div class="fp-eyebrow">Your team</div><strong>{_e(loader.OUR_TEAM_NAME)}</strong></div></div>'
        f'<div class="fp-matchup-center"><div class="fp-eyebrow">Hard Fearless Series</div>'
        f'<div class="fp-matchup-vs">VS &middot; {_e(d.games_text(counts["n_games"]))} &middot; {_e(series_txt)}</div></div>'
        f'<div class="fp-matchup-side"><div><div class="fp-eyebrow">Opponent</div><strong>{_e(name)}</strong></div>'
        f'<div class="fp-monogram" aria-hidden="true"><span>{_e(opp_mono)}</span></div></div></div>'
    )
else:
    overview_header(name, label, counts["n_games"], counts["n_series"], eyebrow=eyebrow)

try:
    baseline = league(selection.slice_key).get("macro") or None
except loader.SnapshotError:
    baseline = None

macro = block.get("macro")
bridge = block.get("bridge")
draft = block.get("draft")
fearless = block.get("fearless")

# Compact factual Fearless context line (real Game 3 lock share when series_n >= 5)
if d.has_fearless(fearless):
    g3 = next((p for p in d.collapse_points(fearless.get("by_game")) if p["game_number"] == 3), None)
    if g3 and not g3["hidden"]:
        st.caption(f"Fearless context: by Game 3, {g3['share_text']} of {name}'s top-10 usual picks "
                   f"are already locked ({g3['n_label']}).")

# 2-column Game Plan Overview: Win Estimate Donut + Top 2 Bridge CI Range Tracks
left, right = st.columns([1, 1.35])
with left:
    est = estimate_win_rate(macro, baseline) if d.has_macro(macro) else {"thin": True}
    if not est["thin"] and not thin_team:
        st.plotly_chart(charts.win_donut_figure(est["probability"], est["n_min_feature"], team_name=name),
                        use_container_width=True, config={"displayModeBar": False})
        st.caption("Heuristic 7-metric blend (fixed weights, see Win Estimate & Bans).")
    else:
        _html(f'<div class="fp-card fp-thin"><div class="fp-eyebrow">Heuristic Win Estimate</div>'
              f'<div class="fp-caption">{_e(d.thin_note() if thin_team else "Not enough macro data for an estimate.")}</div></div>')

with right:
    top_bridge = plan_text.strongest_bridge(bridge, k=2) if (d.has_bridge(bridge) and not thin_team) else []
    if top_bridge:
        tracks_html = ""
        for item in top_bridge:
            raw_res = next(
                (r for k in d.BRIDGE_KEYS for r in (bridge.get(k) or {}).get("results", [])
                 if r.get("condition") == item["condition"] and r.get("outcome") == item["outcome"]),
                None,
            )
            ci_html = ""
            dir_html = ""
            if raw_res:
                v = d.bridge_view(raw_res)
                kind = d.OUTCOME_KIND[raw_res["outcome"]]
                dir_html = _direction_badge_html(v["change"], kind)
                ci_html = _ci_bar_html(v["change"], v["ci_low"], v["ci_high"], item["badge"], kind)
            tracks_html += (
                f'<div style="margin-bottom:0.75rem;">{_badge_html(item["badge"])}{dir_html}'
                f'<div class="fp-sentence">{_e(item["sentence"])}</div>{ci_html}</div>'
            )
        _html(f'<div class="fp-card"><div class="fp-eyebrow">Side &amp; Fearless Splits</div>{tracks_html}</div>')
    else:
        msg = d.thin_note() if thin_team else "No strong or suggestive split finding in this window."
        _html(f'<div class="fp-card fp-thin"><div class="fp-eyebrow">Side &amp; Fearless Splits</div>'
              f'<div class="fp-caption">{_e(msg)}</div></div>')

# Grouped Vertical Bar Chart: Key Team Metrics vs League Baseline
if d.has_macro(macro):
    st.plotly_chart(charts.macro_grouped_bar_figure(macro, baseline),
                    use_container_width=True, config={"displayModeBar": False})

# Rule-based Strengths & Watch Areas (zero AI prose — pure real delta vs league baseline, n >= 8)
if d.has_macro(macro) and baseline and not thin_team:
    rate_items = (
        ("first_drake", "First drake rate"),
        ("first_herald", "First herald rate"),
        ("first_tower", "First tower rate"),
        ("first_kill", "First kill rate"),
        ("baron_first", "Baron first rate"),
        ("objective_priority", "Objective priority"),
    )
    strengths, watches, all_deltas = [], [], []
    for key, label_txt in rate_items:
        tr, lr = macro.get(key) or {}, baseline.get(key) or {}
        tv, lv, tn = tr.get("value"), lr.get("value"), int(tr.get("n") or 0)
        if tv is None or lv is None or d.is_thin(tn):
            continue
        diff_pts = (float(tv) - float(lv)) * 100.0
        line = f"<strong>{_e(label_txt)}</strong>: {float(tv)*100:.0f}% vs {float(lv)*100:.0f}% league (n = {tn})"
        all_deltas.append((diff_pts, line))
        if diff_pts >= 2.0:
            strengths.append((diff_pts, line))
        elif diff_pts <= -2.0:
            watches.append((diff_pts, line))
    strengths.sort(key=lambda x: -x[0])
    watches.sort(key=lambda x: x[0])
    all_deltas.sort(key=lambda x: x[0])
    sc, wc = st.columns(2)
    with sc:
        items_html = ("".join(f"<li>{line}</li>" for _, line in strengths)
                      if strengths else "<li>No rate 2+ pts above league baseline.</li>")
        _html(f'<div class="fp-card fp-sw-card"><div class="fp-card-title"><span class="fp-dot-good"></span>'
              f'Strengths (Above League Avg)</div><ul class="fp-sw-list">{items_html}</ul></div>')
    with wc:
        if watches:
            items_html = "".join(f"<li>{line}</li>" for _, line in watches)
        elif all_deltas:
            items_html = f"<li>No rate 2+ pts below league. Closest: {all_deltas[0][1]}</li>"
        else:
            items_html = "<li>No rate 2+ pts below league baseline.</li>"
        _html(f'<div class="fp-card fp-sw-card"><div class="fp-card-title"><span class="fp-dot-watch"></span>'
              f'Watch Areas (Below League Avg)</div><ul class="fp-sw-list">{items_html}</ul></div>')
    st.caption("Strengths and watch areas list rates at least 2 percentage points above or below the league average.")

st.caption(d.filter_note(name, label, selection.league, selection.patch) + " Association, not cause.")
