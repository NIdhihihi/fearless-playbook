import streamlit as st

import display as d
import snapshot_loader as loader
from components import WINDOW_LABELS, _e, _html, _table, empty_state, start_page, team
from fearless_playbook.metrics.series_board import (
    MAX_PICKS_PER_GAME,
    PRIOR_GAMES,
    champion_options,
    series_board,
)

selection = start_page("What's left in this series?", "Fearless series board")
data = team(selection.team_id)
name = data.get("team_name") or selection.team_id
label = WINDOW_LABELS[selection.window]
try:
    window = loader.window_block(data, selection.window, selection.slice_key)
    fearless_block = window.get("fearless")
    draft_block = window.get("draft")
except loader.SnapshotError as error:
    empty_state(f"{error}. Pick another window in the top bar or rebuild the snapshot.")
    st.stop()

if fearless_block and fearless_block.get("n_games") == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the top bar.")
    st.stop()
if not d.has_fearless(fearless_block):
    empty_state("This snapshot has no Fearless data. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()

usual_picks = fearless_block.get("usual_picks") or []
if not usual_picks:
    empty_state(f"{name} has too few games in '{label}' to name usual picks. Pick a longer window in the top bar.")
    st.stop()

def _reset_locks() -> None:
    for g in PRIOR_GAMES:
        st.session_state[f"series_board_g{g}"] = []
    st.session_state["shared_locked_picks"] = []
    st.session_state["anti_strat_locked"] = []


options = champion_options(draft_block, fearless_block)
c_cap, c_rst = st.columns([4, 1])
with c_cap:
    st.caption("Select champions picked by either team in Games 1–4 (up to 10 per game). "
               f"{d.filter_note(name, label, selection.league, selection.patch)}")
with c_rst:
    has_any = any(st.session_state.get(f"series_board_g{g}") for g in PRIOR_GAMES)
    st.button("Reset locks", on_click=_reset_locks, disabled=not has_any, use_container_width=True)

picks_by_game: list[list[str]] = []
for row_start in range(0, len(PRIOR_GAMES), 2):
    columns = st.columns(2)
    for column, game_number in zip(columns, PRIOR_GAMES[row_start:row_start + 2]):
        with column:
            picked = st.multiselect(
                f"Game {game_number}",
                options=options,
                key=f"series_board_g{game_number}",
                max_selections=MAX_PICKS_PER_GAME,
                placeholder="Pick champions...",
            )
            picks_by_game.append(picked)

board = series_board(usual_picks, picks_by_game)
st.session_state["shared_locked_picks"] = board["locked"]
n_games = board["n_games"]
thin_window = d.is_thin(n_games)
locked_pct = (board["locked_usual_count"] / board["usual_count"] * 100.0) if board["usual_count"] else 0.0

c1, c2, c3 = st.columns(3)
with c1:
    _html(f'<div class="fp-card"><div class="fp-eyebrow">Series Locks</div>'
          f'<div class="fp-card-title">Locked champions</div>'
          f'<div class="fp-value">{board["locked_count"]}</div>'
          f'<div class="fp-n">from {len(PRIOR_GAMES)} game slots</div></div>')
with c2:
    thin_cls = " fp-thin" if thin_window else ""
    _html(f'<div class="fp-card{thin_cls}"><div class="fp-eyebrow">Pool Attrition</div>'
          f'<div class="fp-card-title">Top-10 usual picks locked</div>'
          f'<div class="fp-value">{board["locked_usual_count"]} / {board["usual_count"]}</div>'
          f'<div class="fp-meter" aria-hidden="true"><div class="fp-meter-fill" style="width:{locked_pct:.1f}%"></div></div>'
          f'<div class="fp-n">{_e(d.n_text(n_games))}</div></div>')
with c3:
    thin_cls = " fp-thin" if thin_window else ""
    _html(f'<div class="fp-card{thin_cls}"><div class="fp-eyebrow">Open Pool</div>'
          f'<div class="fp-card-title">Top-10 usual picks open</div>'
          f'<div class="fp-value">{board["remaining_count"]} / {board["usual_count"]}</div>'
          f'<div class="fp-n">{_e(d.n_text(n_games))}</div></div>')

top_ban_names = {row["champion"] for row in board["suggested_bans"][:3]}
locked_usual_names = {row["champion"] for row in board["locked_usual"]}
chip_html = []
for row in usual_picks:
    champ = row["champion"]
    if champ in locked_usual_names:
        cls, tag = "fp-chip fp-chip-locked", ""
    elif champ in top_ban_names:
        cls, tag = "fp-chip fp-chip-ban", " · BAN"
    else:
        cls, tag = "fp-chip", ""
    chip_html.append(f'<span class="{cls}">{_e(champ)} ({_e(d.format_value(row["rate"], "rate"))}{tag})</span>')
_html('<div class="fp-eyebrow">Usual Picks Status (Gold = top 3 ban, Strikethrough = locked)</div>'
      f'<div class="fp-chip-row">{"".join(chip_html)}</div>')

if not board["locked"]:
    st.caption("No champions locked yet — Game 1 state, all top-10 usual picks open.")

st.subheader("Suggested bans (unlocked usual picks)")
st.caption("Ranked by overall pick rate among unlocked usual picks "
           "(for pick + first-pick weighting, see Win Estimate & Bans).")
if not board["suggested_bans"]:
    empty_state("All of this team's usual picks are already locked. Clear a game pick above to see suggestions.")
else:
    body = [
        (
            d.is_thin(row["n_games"]),
            [
                str(rank),
                row["champion"],
                str(row["count"]),
                d.format_value(row["rate"], "rate"),
                d.n_text(row["n_games"]),
            ],
        )
        for rank, row in enumerate(board["suggested_bans"], start=1)
    ]
    _html(_table(["Rank", "Champion", "Count", "Pick rate", "Sample"], body))
    if any(thin for thin, _ in body):
        _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')

st.caption("Association, not cause.")
