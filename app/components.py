"""Streamlit layer: shared components and the sidebar. Formatting and wording live in display.py."""
from __future__ import annotations

import html
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import streamlit as st

import charts
import display as d
import snapshot_loader as loader
from fearless_playbook.config import snapshot_dir
from fearless_playbook.windows import WINDOWS

CSS_PATH = Path(__file__).with_name("style.css")
TEAM_KEY, WINDOW_KEY = "selected_team", "selected_window"
LEAGUE_KEY, PATCH_KEY = "selected_league", "selected_patch"
SELF_SCOUT_KEY = "self_scout"
WINDOW_LABELS = {"all": "All games", "last_20": "Last 20 games", "last_10": "Last 10 games"}


@dataclass(frozen=True)
class Selection:
    team_id: str
    window: str  # 'all' | 'last_20' | 'last_10'
    league: str = "all"
    patch: str = "all"
    is_self_scout: bool = False

    @property
    def slice_key(self) -> str:
        return loader.make_slice_key(self.league, self.patch)


# Snapshot access. The folder is an argument so the cache is per folder; each file loads once per session.
@st.cache_data(show_spinner=False)
def _manifest(root: str) -> dict:
    return loader.load_manifest(root)


@st.cache_data(show_spinner=False)
def _league(root: str) -> dict:
    return loader.load_league(root)


@st.cache_data(show_spinner=False)
def _team(root: str, team_id: str) -> dict:
    return loader.load_team(root, team_id)


def manifest() -> dict:
    return _manifest(str(snapshot_dir()))


def league(slice_name: str = "all") -> dict:
    return loader.league_slice(_league(str(snapshot_dir())), slice_name)


def team(team_id: str) -> dict:
    return _team(str(snapshot_dir()), team_id)


def snapshot_problem() -> str | None:
    """Why the app has nothing to show (missing folder or no teams), or None when it is usable."""
    try:
        if not manifest().get("teams"):
            return "The snapshot has no teams. Rebuild it with: python -m fearless_playbook.snapshot"
    except loader.SnapshotError as error:
        return (f"{error}. Build the snapshot with: python -m fearless_playbook.snapshot "
                "(or set FP_SNAPSHOT to its folder).")
    return None


@lru_cache(maxsize=1)
def _css() -> str:
    return CSS_PATH.read_text(encoding="utf-8")


def inject_css() -> None:
    st.markdown(f"<style>{_css()}</style>", unsafe_allow_html=True)


def _html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)  # markup is one block with no blank lines


def _e(text: str) -> str:
    return html.escape(text, quote=True)


def empty_state(message: str) -> None:
    """Says that there is nothing to show and what to change (the message names the filter)."""
    _html(f'<div class="fp-empty"><strong>Nothing to show</strong><br>{_e(message)}</div>')


def thin_sample(value: str, n: int) -> None:
    """A grey value with a note. A thin sample is never highlighted and never a recommendation."""
    _html(f'<div class="fp-card fp-thin"><div class="fp-value">{_e(value)}</div>'
          f'<div class="fp-n">{_e(d.n_text(n))}</div>'
          f'<div class="fp-note">{_e(d.thin_note())}</div></div>')


def overview_header(team_name: str | None, window_label: str, n_games: int, n_series: int | None) -> None:
    """Header card of the overview page: team, games, series and window. Grey and dashed when thin."""
    head = d.overview_header(team_name, window_label, n_games, n_series)
    note = f'<div class="fp-note">{_e(d.thin_note())}</div>' if head["thin"] else ""
    _html(f'<div class="fp-card{" fp-thin" if head["thin"] else ""}"><div class="fp-title">{_e(head["title"])}</div>'
          f'<div class="fp-caption">{_e(head["facts"])}</div>{note}</div>')


def metric_card(value: float | None, unit: str, n: int, baseline: float | None = None) -> None:
    """Big value, its unit, the game count and the league baseline marker.

    `unit` is a display kind: rate, seconds, kills, towers or gold (see display.format_value).
    """
    shown = d.format_value(value, unit)
    if value is not None and d.is_thin(n):
        thin_sample(shown, n)
        return
    thin = ' fp-thin' if value is None else ""
    caption = "" if value is None else f'<div class="fp-caption">{_e(d.CAPTIONS.get(unit, unit))}</div>'
    base = ("" if baseline is None
            else f'<div class="fp-baseline">League: {_e(d.format_value(baseline, unit))}</div>')
    _html(f'<div class="fp-card{thin}"><div class="fp-value">{_e(shown)}</div>{caption}'
          f'<div class="fp-n">{_e(d.n_text(n))}</div>{base}</div>')


def _macro_line_html(line: dict) -> str:
    """One number on a macro card: label, value, n and the league baseline (never next to a thin value)."""
    base = ("" if line["baseline_text"] is None
            else f'<div class="fp-baseline">League: {_e(line["baseline_text"])}</div>')
    return (f'<div class="fp-line{" fp-line-thin" if line["thin"] else ""}">'
            f'<div class="fp-line-label">{_e(line["label"])}</div>'
            f'<div class="fp-value">{_e(line["value_text"])}</div>'
            f'<div class="fp-n">{_e(line["n_text"])}</div>{base}</div>')


def macro_card(card: dict) -> None:
    """One macro card (from display.macro_cards): title, plain-language help and one or two numbers.

    Each number is judged on its own n: a thin number is grey. The card gets the dashed thin style only
    when every number on it is thin, and the standard thin note appears once when any number is.
    """
    lines = card["lines"]
    note = f'<div class="fp-note">{_e(d.thin_note())}</div>' if any(line["thin"] for line in lines) else ""
    thin = " fp-thin" if all(line["thin"] for line in lines) else ""
    _html(f'<div class="fp-card{thin}"><div class="fp-card-title">{_e(card["title"])}</div>'
          f'<div class="fp-caption">{_e(card["help"])}</div>'
          + "".join(_macro_line_html(line) for line in lines) + f'{note}</div>')


def macro_rows(rows: list[list[dict]]) -> None:
    """Lay out each row of macro cards side by side (at most four per row)."""
    for row in rows:
        for column, card in zip(st.columns(len(row)), row):
            with column:
                macro_card(card)


def _table(headers: list[str], body: list[tuple[bool, list[str]]]) -> str:
    """An HTML table with real headers. Each body item is (thin, cells); thin rows are grey."""
    head = "".join(f'<th scope="col">{_e(text)}</th>' for text in headers)
    rows = "".join(("<tr class='fp-row-thin'>" if thin else "<tr>")
                   + "".join(f"<td>{_e(cell)}</td>" for cell in cells) + "</tr>" for thin, cells in body)
    return f'<table class="fp-table"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'


def draft_table(rows: list[dict], title: str, help_text: str | None = None,
                baseline_rate: float | None = None) -> None:
    """A bar chart and a table of draft rows (champion, count, share, games). Thin rows are grey.

    `rows` come from display.draft_rows. An empty table says so instead of drawing nothing.
    """
    st.subheader(title)
    if help_text:
        st.caption(help_text)
    if not rows:
        empty_state(f"No {title.lower()} in this window. Pick another window in the sidebar.")
        return
    st.plotly_chart(charts.bar_figure(rows, title, baseline_rate=baseline_rate), use_container_width=True,
                    config={"displayModeBar": False})
    body = [(row["thin"], [row["champion"], row["count_text"], row["rate_text"], row["n_text"]]) for row in rows]
    _html(_table(["Champion", "Count", "Share of games", "Sample"], body))
    if any(row["thin"] for row in rows):
        _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')


def collapse_chart(points: list[dict]) -> None:
    """The locked-share line over game numbers, with a note for each game number that is hidden."""
    st.subheader("Usual picks locked, by game")
    st.caption("Average share of the team's usual picks that are locked at each game of a series. "
               "The count under each game is series (not games). Association, not cause.")
    st.plotly_chart(charts.collapse_figure(points, "Locked share of usual picks"),
                    use_container_width=True, config={"displayModeBar": False})
    hidden = [point["label"] for point in points if point["hidden"]]
    if hidden:
        _html(f'<div class="fp-note">{_e(", ".join(hidden))}: {_e(d.hidden_note())}</div>')


def usual_picks_table(rows: list[dict]) -> None:
    """The usual picks the locked share is measured against. Thin rows are grey."""
    st.subheader("Usual picks")
    st.caption("The 10 champions the team picked most in this window. The locked share above is "
               "measured against this list, so a shorter window gives a smaller, noisier list.")
    body = [(row["thin"], [row["champion"], row["count_text"], row["rate_text"], row["n_text"]]) for row in rows]
    _html(_table(["Champion", "Count", "Share of games", "Sample"], body))
    if any(row["thin"] for row in rows):
        _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')


def fallback_table(sections: list[dict]) -> None:
    """What the team picks most once 2 or more usual picks are locked, for Game 3 onwards.

    `sections` come from display.fallback_sections. The numbers are games (not series); rows with fewer
    than MIN_N games behind them are grey. A hidden game number or an empty list is explained, not drawn.
    """
    st.subheader("Fallbacks from Game 3")
    st.caption("What the team picks most often in games where 2 or more of its usual picks were already "
               "locked. Only those games count, so the games behind each row (not series) can be few.")
    body = [(row["thin"], [f"Game {section['game_number']}", row["champion"], str(row["count"]),
                           row["n_text"], row["rate_text"]])
            for section in sections for row in section["rows"]]
    if body:
        _html(_table(["Game", "Champion", "Count", "Games behind it", "Share"], body))
        if any(thin for thin, _ in body):
            _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')
    for section in sections:
        if section["hidden"]:
            _html(f'<div class="fp-note">Game {section["game_number"]}: {_e(d.hidden_note())}</div>')
        elif not section["rows"]:
            _html(f'<div class="fp-note">Game {section["game_number"]}: no game had 2 or more '
                  'usual picks locked.</div>')


def player_pool_table(players: list[dict] | None) -> None:
    """One row per player: name, role, games and the top champions with counts. Thin players are grey.

    A snapshot without `players` (built before names) gets a rebuild note instead of a table.
    """
    st.subheader("Player pools")
    if players is None:
        empty_state("This snapshot has no player pools. Rebuild it with: python -m fearless_playbook.snapshot")
        return
    rows = d.player_rows(players)
    if not rows:
        empty_state("No player pools in this window. Pick another window in the sidebar.")
        return
    st.caption("The champions each player was seen on, with games played on each. "
               "A role is shown only when it is reliable; otherwise it reads 'Role unclear'.")
    body = [(row["thin"], [row["name"], row["role"], row["n_text"], row["champions"]]) for row in rows]
    _html(_table(["Player", "Role", "Sample", "Champions (games)"], body))
    if any(row["thin"] for row in rows):
        _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')


def _badge_html(key: str) -> str:
    return (f'<span class="fp-badge fp-badge-{key}" title="{_e(d.badge_tooltip(key))}" '
            f'aria-label="{_e(d.badge_text(key) + ": " + d.badge_tooltip(key))}">{_e(d.badge_text(key))}</span>')


def confidence_badge(label: str, n_a: int | None = None, n_b: int | None = None,
                     ci_low: float | None = None, ci_high: float | None = None) -> None:
    """Strong, Suggestive, No clear difference or Not enough data, with the rule as a tooltip.

    The counts and interval are only used to show `No clear difference`.
    """
    _html(_badge_html(d.badge_key(label, n_a, n_b, ci_low, ci_high)))


def bridge_card(result: dict) -> None:
    """One bridge result: the sentence, interval, league baseline, badge and the association footer.

    A not_enough_data result shows only the sentence with its counts and the badge: no claim.
    """
    key = d.badge_key(result["label"], result["n_a"], result["n_b"], result["ci_low"], result["ci_high"])
    tags = _badge_html(key) + ('<span class="fp-badge fp-tag">Exploratory</span>' if result.get("exploratory") else "")
    parts = [f'<div class="fp-card">{tags}<div class="fp-sentence">{_e(d.bridge_sentence(result))}</div>']
    if key != "not_enough_data":
        view, kind = d.bridge_view(result), d.OUTCOME_KIND[result["outcome"]]
        parts.append(f'<div class="fp-line">Change: {_e(d.format_change(view["change"], kind))} '
                     f'({_e(d.format_interval(view["ci_low"], view["ci_high"], kind))})</div>')
        if result.get("interval_degenerate"):
            parts.append('<div class="fp-line">The interval is a single value, so it says little.</div>')
        if view["league_change"] is not None:
            parts.append('<div class="fp-baseline">League change for the same split: '
                         f'{_e(d.format_change(view["league_change"], kind))}</div>')
        if result.get("exploratory") and result.get("n_comparisons"):
            parts.append(f'<div class="fp-line">One of {int(result["n_comparisons"])} comparisons made for '
                         'this team, so some differences appear by chance.</div>')
        parts.append('<div class="fp-footer">Association, not cause. '
                     f'Compared in {view["n_from"]} and {view["n_to"]} games.</div>')
    _html("".join(parts) + "</div>")


BRIDGE_CARDS_PER_ROW = 3  # DESIGN.md allows at most four cards per row


def _card_grid(results: list[dict]) -> None:
    """Bridge cards in rows of up to BRIDGE_CARDS_PER_ROW; a short last row keeps the same column width."""
    for start in range(0, len(results), BRIDGE_CARDS_PER_ROW):
        row = results[start:start + BRIDGE_CARDS_PER_ROW]
        for column, result in zip(st.columns(BRIDGE_CARDS_PER_ROW), row):
            with column:
                bridge_card(result)


def bridge_section(section: dict) -> None:
    """One condition (from display.bridge_sections): title, intro, both group sizes, then the cards.

    When every result is not_enough_data, one notice with both group counts replaces the identical cards.
    """
    st.subheader(section["title"])
    st.caption(section["intro"])
    if section["all_thin"]:
        _html(f'<div class="fp-card fp-thin"><div class="fp-sentence">{_e(d.all_thin_note(section))}</div></div>')
        return
    st.caption(section["group_text"])
    _card_grid(section["results"])


def denial_count_table(rows: list[dict]) -> None:
    """Games at each denial count (0, 1, 2, 3, 4+), so the low and high groups can be checked. Thin rows are grey."""
    st.markdown("**Games per denial count**")
    st.caption("How many usual picks were already locked at the start of each game (Game 1 is left out). "
               "Low denial is the 0 and 1 rows; high denial is the 2, 3 and 4+ rows.")
    body = [(row["thin"], [row["count"], row["n_text"]]) for row in rows]
    _html(_table(["Usual picks locked", "Sample"], body))
    if any(row["thin"] for row in rows):
        _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')


def _plan_flow_html(line: dict) -> str:
    return (f'<div class="fp-plan-line{" fp-line-thin" if line["thin"] else ""}">'
            f'<strong>{_e(line["title"])}:</strong> {_e(line["text"])}</div>')


def _plan_bridge_html(item: dict) -> str:
    return (f'<div class="fp-plan-item">{_badge_html(item["badge"])}'
            f'<div class="fp-sentence">{_e(item["sentence"])}</div>'
            f'<div class="fp-line">{_e(item["change_text"])}</div>'
            '<div class="fp-footer">Association, not cause.</div></div>')


def plan_page(plan: dict) -> None:
    """The game plan (from plan_text.build_plan) as one HTML block inside the `fp-plan` print wrapper.

    No logic: it only lays out what the plan holds. Thin values are grey; notes are shown as they are.
    """
    note = (lambda text: f'<div class="fp-note">{_e(text)}</div>' if text else "")
    bans = _table(["Champion", "Banned", "Share of games", "Sample"],
                  [(row["thin"], [row["champion"], row["count_text"], row["rate_text"], row["n_text"]])
                   for row in plan["bans"]]) if plan["bans"] else note("No ban data in this window.")
    bridge = "".join(_plan_bridge_html(item) for item in plan["bridge"]) \
        + "".join(note(text) for text in plan["bridge_notes"])
    _html(f'<div class="fp-plan{" fp-thin" if plan["thin"] else ""}">'
          f'<div class="fp-title">Game plan: {_e(plan["title"])}</div>'
          f'<div class="fp-caption">{_e(plan["facts"])}</div>{note(plan["thin_note"])}'
          f'<div class="fp-caption">{_e(plan["filters"])}</div>'
          '<div class="fp-plan-section"><div class="fp-plan-h">Top bans</div>'
          f'<div class="fp-caption">{_e(d.phase_help(1))}</div>{bans}</div>'
          '<div class="fp-plan-section"><div class="fp-plan-h">Expected game flow</div>'
          + "".join(_plan_flow_html(line) for line in plan["flow"]) + note(plan["flow_note"]) + '</div>'
          '<div class="fp-plan-section"><div class="fp-plan-h">What changes the picture</div>'
          f'{bridge}</div>'
          f'<div class="fp-footer">{_e(plan["footer"])}</div></div>')


def exploratory_section(champions: list[dict] | None) -> None:
    """Collapsed single-champion splits (from the snapshot `champions` list).

    Only cards with enough games on each side are drawn; the note says how many were hidden, that there is
    no league comparison, and that some differences are chance.
    """
    cards = d.exploratory_cards(champions)
    with st.expander("Exploratory champion splits", expanded=False):
        st.caption(d.exploratory_note(cards["hidden_count"]))
        if cards["shown"]:
            _card_grid(cards["shown"])
        else:
            empty_state("No champion split has enough games on both sides in this window. "
                        "Pick a longer window in the sidebar.")


def _on_league_change() -> None:
    if st.session_state.get(LEAGUE_KEY, "all") != "all":
        st.session_state[PATCH_KEY] = "all"


def _on_patch_change() -> None:
    if st.session_state.get(PATCH_KEY, "all") != "all":
        st.session_state[LEAGUE_KEY] = "all"


def _on_self_scout_change() -> None:
    if st.session_state.get(SELF_SCOUT_KEY, False):
        st.session_state[LEAGUE_KEY] = "all"
        st.session_state[PATCH_KEY] = "all"


def render_sidebar() -> Selection | None:
    """Team, league, patch and window selectors with fixed keys, so the choice follows the user across pages.

    Returns None when the snapshot is missing or has no teams (see snapshot_problem).
    """
    for key in (TEAM_KEY, WINDOW_KEY, LEAGUE_KEY, PATCH_KEY, SELF_SCOUT_KEY):  # preserve state across pages
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]
    st.sidebar.markdown("### Opponent")
    if snapshot_problem() is not None:
        st.sidebar.caption("No snapshot loaded.")
        return None
    data = manifest()
    our_team_id = loader.find_team_id(data)
    self_scout = False
    if our_team_id is not None:
        self_scout = st.sidebar.toggle(
            f"Self-scout: {loader.OUR_TEAM_NAME} (our team)",
            key=SELF_SCOUT_KEY,
            on_change=_on_self_scout_change,
        )
    league_opts = loader.filter_options(data, "leagues")
    league_labels = {opt["value"]: opt["label"] for opt in league_opts}
    patch_opts = loader.filter_options(data, "patches")
    patch_labels = {opt["value"]: opt["label"] for opt in patch_opts}
    selected_league = st.session_state.get(LEAGUE_KEY, "all")
    if selected_league not in league_labels:
        selected_league = "all"
    st.session_state[LEAGUE_KEY] = selected_league
    selected_patch = st.session_state.get(PATCH_KEY, "all")
    if selected_patch not in patch_labels:
        selected_patch = "all"
    st.session_state[PATCH_KEY] = selected_patch
    slice_key = loader.make_slice_key(selected_league, selected_patch)
    options = loader.team_options(data, slice_key)
    labels = {option["team_id"]: option["label"] for option in options}
    if self_scout and our_team_id in labels:
        st.session_state[TEAM_KEY] = our_team_id
    if not labels:
        st.sidebar.caption("No teams in this filter.")
        st.sidebar.selectbox("League", list(league_labels), format_func=league_labels.get,
                             key=LEAGUE_KEY, on_change=_on_league_change)
        st.sidebar.selectbox("Patch", list(patch_labels), format_func=patch_labels.get,
                             key=PATCH_KEY, on_change=_on_patch_change)
        return None
    if st.session_state.get(TEAM_KEY) not in labels:
        st.session_state[TEAM_KEY] = loader.default_team_id(data, slice_key)
    st.session_state.setdefault(WINDOW_KEY, "all")
    team_id = st.sidebar.selectbox("Team (type to search)", list(labels), format_func=labels.get,
                                   key=TEAM_KEY, disabled=self_scout and our_team_id in labels)
    selected_league = st.sidebar.selectbox("League", list(league_labels), format_func=league_labels.get,
                                           key=LEAGUE_KEY, on_change=_on_league_change)
    selected_patch = st.sidebar.selectbox("Patch", list(patch_labels), format_func=patch_labels.get,
                                          key=PATCH_KEY, on_change=_on_patch_change)
    if len(league_opts) > 1 or len(patch_opts) > 1:
        st.sidebar.caption("League and patch filters apply one at a time.")
    sliced = slice_key != "all"
    window = st.sidebar.radio("Window", list(WINDOWS), format_func=WINDOW_LABELS.get,
                              key=WINDOW_KEY, disabled=sliced)
    if sliced:
        window = "all"
        st.sidebar.caption("Showing all games in this filter.")
    st.sidebar.caption(f"Data snapshot built {data.get('built_on', 'unknown')}.")
    return Selection(team_id, window, selected_league, selected_patch,
                     is_self_scout=bool(self_scout and team_id == our_team_id))


def start_page(title: str, subtitle: str | None = None) -> Selection:
    """Common top of every page: config, CSS, sidebar and heading. Stops the page when there is no data.

    The title is the coach question of the screen; the caption names the selected team and window.
    """
    st.set_page_config(page_title=f"{title} | Fearless Playbook", layout="wide")
    inject_css()
    selection = render_sidebar()
    st.title(title)
    if selection is None:
        empty_state(snapshot_problem() or "No teams match the current filter. Reset league or patch to All.")
        st.stop()
    labels = {option["team_id"]: option["label"] for option in loader.team_options(manifest(), selection.slice_key)}
    scope = (f"League: {selection.league}" if selection.league != "all"
             else (f"Patch: {selection.patch}" if selection.patch != "all" else None))
    tag = "Our team" if selection.is_self_scout else None
    st.caption(" | ".join(part for part in (subtitle, tag, labels[selection.team_id],
                                            WINDOW_LABELS[selection.window], scope) if part))
    return selection
