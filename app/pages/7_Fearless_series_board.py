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
    empty_state(f"{error}. Pick another window in the sidebar or rebuild the snapshot.")
    st.stop()

if fearless_block and fearless_block.get("n_games") == 0:
    empty_state(f"{name} has no games in the window '{label}'. Pick another team or window in the sidebar.")
    st.stop()
if not d.has_fearless(fearless_block):
    empty_state("This snapshot has no Fearless data. Rebuild it with: python -m fearless_playbook.snapshot")
    st.stop()

usual_picks = fearless_block.get("usual_picks") or []
if not usual_picks:
    empty_state(f"{name} has too few games in '{label}' to name usual picks. Pick a longer window in the sidebar.")
    st.stop()

st.caption(
    f"{name}: {d.games_text(fearless_block['n_games'])} in this window. "
    "Under hard Fearless Draft, any champion picked by either team in an earlier game is locked "
    "for the rest of the series. Enter picks from completed games (up to 10 per game: 5 per team)."
)
st.caption(d.filter_note(name, label, selection.league, selection.patch))

options = champion_options(draft_block, fearless_block)
st.subheader("Champions picked in earlier games")
st.caption("Select champions played by either team in Games 1 to 4. Leave later games blank for an earlier game.")
columns = st.columns(len(PRIOR_GAMES))
picks_by_game: list[list[str]] = []
for column, game_number in zip(columns, PRIOR_GAMES):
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
n_games = board["n_games"]
thin_window = d.is_thin(n_games)

st.subheader("Series pool status")
c1, c2, c3 = st.columns(3)
with c1:
    _html(f'<div class="fp-card"><div class="fp-card-title">Locked champions</div>'
          f'<div class="fp-value">{board["locked_count"]}</div>'
          f'<div class="fp-n">from {len(PRIOR_GAMES)} game slots</div></div>')
with c2:
    thin_cls = " fp-thin" if thin_window else ""
    _html(f'<div class="fp-card{thin_cls}"><div class="fp-card-title">Usual picks locked</div>'
          f'<div class="fp-value">{board["locked_usual_count"]} / {board["usual_count"]}</div>'
          f'<div class="fp-n">{_e(d.n_text(n_games))}</div></div>')
with c3:
    thin_cls = " fp-thin" if thin_window else ""
    _html(f'<div class="fp-card{thin_cls}"><div class="fp-card-title">Usual picks remaining</div>'
          f'<div class="fp-value">{board["remaining_count"]} / {board["usual_count"]}</div>'
          f'<div class="fp-n">{_e(d.n_text(n_games))}</div></div>')

if board["locked"]:
    st.markdown("**Locked set:** " + ", ".join(board["locked"]))
else:
    st.caption("No champions locked yet — this is the Game 1 state, so all usual picks are still open.")

if board["locked_usual"]:
    st.caption("Usual picks already locked: " + ", ".join(row["champion"] for row in board["locked_usual"]))

st.subheader("Suggested bans (unlocked usual picks)")
st.caption("The opponent's remaining usual picks, ranked by pick rate (ties broken by count, then name). "
           "Banning these pushes them further out of their comfort pool.")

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

st.caption("Association, not cause: suggested bans reflect historical pick rates in this window only.")
