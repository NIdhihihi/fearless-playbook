import streamlit as st

import display as d
import snapshot_loader as loader
from components import WINDOW_LABELS, _e, _html, _table, empty_state, league, start_page, team
from fearless_playbook.metrics.anti_strat import FIRST_PICK_WEIGHT, rank_anti_strat_bans
from fearless_playbook.metrics.series_board import champion_options
from fearless_playbook.metrics.win_estimate import estimate_win_rate

selection = start_page("What drives wins and bans?", "Win estimate & anti-strat (exploratory)")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    window = loader.window_block(data, selection.window, selection.slice_key)
    macro_block = window.get("macro")
    draft_block = window.get("draft")
    fearless_block = window.get("fearless")
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()

if draft_block and draft_block.get("n_games") == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()

league_macro = (league(selection.slice_key) or {}).get("macro")
st.caption(d.filter_note(name, label, selection.league, selection.patch))

st.subheader("Explainable win estimate (heuristic logistic model)")
st.caption(
    "Uses explicit, fixed log-odds weights comparing this team's macro numbers to the league baseline "
    "(base rate 50%). Not a fitted black-box model, and not a causal prediction. Features under 8 games "
    "are excluded."
)
estimate = estimate_win_rate(macro_block, league_macro)
if estimate["thin"]:
    empty_state("Not enough macro data (at least 8 games per feature plus a league baseline) "
                "to compute an estimate for this window.")
else:
    prob_pct = f"{estimate['probability'] * 100:.1f}%"
    _html(
        f'<div class="fp-card"><div class="fp-card-title">Estimated win rate (vs average team)</div>'
        f'<div class="fp-value">{_e(prob_pct)}</div>'
        f'<div class="fp-n">min feature sample: in {estimate["n_min_feature"]} games '
        f'({len(estimate["contributions"])} features)</div></div>'
    )
    body = [
        (
            False,
            [
                row["label"],
                d.format_value(row["team_value"], row["unit"]),
                d.format_value(row["baseline_value"], row["unit"]),
                f"{row['weight']:.2f} / {row['scale']:g}",
                f"{row['contribution']:+.2f}",
                d.n_text(row["n"]),
            ],
        )
        for row in estimate["contributions"]
    ]
    _html(_table(
        ["Feature", "Team", "League", "Weight / scale", "Log-odds shift", "Sample"],
        body,
    ))
    if estimate["skipped"]:
        notes = ", ".join(f"{s['label']} ({s['reason']})" for s in estimate["skipped"])
        st.caption("Excluded features: " + notes)

st.subheader("Anti-strat ban ranking")
st.caption(
    f"Ranks unlocked usual picks by: pick rate + {FIRST_PICK_WEIGHT:.1f} × first-pick share. "
    "Higher score means a champion the opponent both picks often and prioritizes early in draft."
)
usual_picks = (fearless_block or {}).get("usual_picks") or []
first_picks = (draft_block or {}).get("first_picks") or []
if not usual_picks:
    st.caption("No usual picks available in this window to rank anti-strat bans.")
else:
    options = champion_options(draft_block, fearless_block)
    locked = st.multiselect(
        "Already locked in this series (optional)",
        options=options,
        key="anti_strat_locked",
        placeholder="Select champions already played...",
    )
    ranked = rank_anti_strat_bans(usual_picks, first_picks, locked=locked)
    if not ranked:
        empty_state("All usual picks are marked as locked. Clear a selection above to see ban suggestions.")
    else:
        ban_body = [
            (
                d.is_thin(row["n_games"]),
                [
                    str(rank),
                    row["champion"],
                    d.format_value(row["pick_rate"], "rate"),
                    d.format_value(row["first_pick_share"], "rate"),
                    f"{row['score']:.2f}",
                    d.n_text(row["n_games"]),
                ],
            )
            for rank, row in enumerate(ranked, start=1)
        ]
        _html(_table(
            ["Rank", "Champion", "Pick rate", "First-pick share", "Score", "Sample"],
            ban_body,
        ))
        if any(thin for thin, _ in ban_body):
            _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')

st.subheader("Approximate jungle route heatmap")
st.caption(
    "Not shown in this snapshot-only app: per-game map coordinates and timestamps are intentionally "
    "excluded from the committed snapshot to satisfy data-licensing and privacy rules (RULES.md). "
    "Adding a heatmap would require a local cache rebuild exporting aggregated grid bins."
)
st.caption("Association, not cause.")
