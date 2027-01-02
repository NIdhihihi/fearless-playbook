"""Streamlit layer: shared components and the sidebar. Formatting and wording live in display.py."""
from __future__ import annotations

import html
import math
from dataclasses import dataclass
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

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


def team_monogram(name: str | None) -> str:
    """Two-letter emblem built from the team name (no team logos or Riot assets)."""
    words = [w for w in (name or "").split() if w]
    if not words:
        return "FP"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def overview_header(team_name: str | None, window_label: str, n_games: int, n_series: int | None,
                    eyebrow: str = "Scouting lobby") -> None:
    """Header card: monogram emblem, eyebrow, team, games, series and window. Grey and dashed when thin."""
    head = d.overview_header(team_name, window_label, n_games, n_series)
    note = f'<div class="fp-note">{_e(d.thin_note())}</div>' if head["thin"] else ""
    mono = team_monogram(head["title"])
    _html(f'<div class="fp-card{" fp-thin" if head["thin"] else ""}">'
          f'<div class="fp-lobby"><div class="fp-monogram" aria-hidden="true"><span>{_e(mono)}</span></div>'
          f'<div><div class="fp-eyebrow">{_e(eyebrow)}</div>'
          f'<div class="fp-title">{_e(head["title"])}</div>'
          f'<div class="fp-caption">{_e(head["facts"])}</div>{note}</div></div></div>')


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


def _arc_gauge_svg(value: float, baseline: float | None = None) -> str:
    """Compact inline SVG ring gauge for a 0..1 rate with optional league baseline tick."""
    pct = max(0.0, min(1.0, float(value)))
    r = 22.0
    circ = 2.0 * math.pi * r
    dash = circ * pct
    tick = ""
    if baseline is not None and 0.0 <= float(baseline) <= 1.0:
        ang = (float(baseline) * 2.0 * math.pi) - (math.pi / 2.0)
        x1, y1 = 29.0 + (r - 4.5) * math.cos(ang), 29.0 + (r - 4.5) * math.sin(ang)
        x2, y2 = 29.0 + (r + 4.5) * math.cos(ang), 29.0 + (r + 4.5) * math.sin(ang)
        tick = f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#F5EAD2" stroke-width="2.2"/>'
    return (
        f'<svg class="fp-gauge-svg" viewBox="0 0 58 58" aria-hidden="true">'
        f'<circle cx="29" cy="29" r="{r:.1f}" fill="none" stroke="#4A3A1C" stroke-width="5"/>'
        f'<circle cx="29" cy="29" r="{r:.1f}" fill="none" stroke="#E8873A" stroke-width="5" '
        f'stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 29 29)"/>'
        f'{tick}</svg>'
    )


def _macro_line_html(line: dict) -> str:
    """One number on a macro card: label, value, single bullet track (◆ league avg), n and baseline."""
    track = ""
    if (line.get("kind") == "rate" and not line["thin"]
            and line.get("value") is not None and 0.0 <= float(line["value"]) <= 1.0):
        pct = max(0.0, min(100.0, float(line["value"]) * 100.0))
        mark = ""
        base_val = line.get("baseline")
        if base_val is not None and 0.0 <= float(base_val) <= 1.0:
            mark = f'<div class="fp-track-mark" style="left:{float(base_val) * 100.0:.1f}%"></div>'
        track = f'<div class="fp-track" aria-hidden="true"><div class="fp-track-fill" style="width:{pct:.1f}%"></div>{mark}</div>'
    base = ("" if line["baseline_text"] is None
            else f'<div class="fp-baseline">League: {_e(line["baseline_text"])}</div>')
    return (f'<div class="fp-line{" fp-line-thin" if line["thin"] else ""}">'
            f'<div class="fp-line-label">{_e(line["label"])}</div>'
            f'<div class="fp-value">{_e(line["value_text"])}</div>{track}'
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
        empty_state(f"No {title.lower()} in this window. Pick another window in the top bar.")
        return
    st.plotly_chart(charts.bar_figure(rows, title, baseline_rate=baseline_rate), use_container_width=True,
                    config={"displayModeBar": False})
    body = [(row["thin"], [row["champion"], row["count_text"], row["rate_text"], row["n_text"]]) for row in rows]
    with st.expander("Show raw table", expanded=False):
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
    """The usual picks the locked share is measured against, tucked inside an expander to reduce clutter."""
    with st.expander("Usual picks (top 10 in this window)", expanded=False):
        st.caption("The locked share above is measured against these champions.")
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
        _html(_table(["Game", "Champion", "Count", "Qualifying games", "Share"], body))
        if any(thin for thin, _ in body):
            _html(f'<div class="fp-note">{_e(d.thin_note())} Grey rows have fewer than {d.MIN_N} games.</div>')
    for section in sections:
        if section["hidden"]:
            _html(f'<div class="fp-note">Game {section["game_number"]}: {_e(d.hidden_note())}</div>')
        elif not section["rows"]:
            _html(f'<div class="fp-note">Game {section["game_number"]}: no game had 2 or more '
                  'usual picks locked.</div>')


def player_pool_table(players: list[dict] | None) -> None:
    """Two-column Key Player cards (handle or role fallback, verified role pill, GP, champion chips) + raw table."""
    st.subheader("Player pools")
    if players is None:
        empty_state("This snapshot has no player pools. Rebuild it with: python -m fearless_playbook.snapshot")
        return
    rows = d.player_rows(players)
    if not rows:
        empty_state("No player pools in this window. Pick another window in the top bar.")
        return
    missing_names = any(row["name"] == d.NO_NAME for row in rows)
    if missing_names:
        st.caption("Player handles aren't included in this snapshot; entries are grouped by role and games played.")
    # Count duplicate roles so two Mid cards clearly show e.g. Mid (89 games) vs Mid (71 games)
    cards = []
    for row in rows:
        thin_cls = " fp-thin" if row["thin"] else ""
        if row["name"] == d.NO_NAME:
            title_html = f'<strong>{_e(row["role"])}</strong>'
        else:
            title_html = (f'<strong>{_e(row["name"])}</strong>'
                          f'<span class="fp-role-pill">{_e(row["role"])}</span>')
        chips = "".join(
            f'<span class="fp-chip">{_e(part.strip())}</span>'
            for part in row["champions"].split(",") if part.strip()
        )
        cards.append(
            f'<div class="fp-player-card{thin_cls}">'
            f'<div class="fp-player-head">'
            f'<div>{title_html}</div>'
            f'<span class="fp-caption">{_e(row["n_text"])}</span></div>'
            f'<div class="fp-chip-row">{chips}</div></div>'
        )
    _html(f'<div class="fp-player-grid">{"".join(cards)}</div>')
    body = [
        (row["thin"], [row["role"] if row["name"] == d.NO_NAME else row["name"],
                       row["role"], row["n_text"], row["champions"]])
        for row in rows
    ]
    with st.expander("Show player table", expanded=False):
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


def _direction_badge_html(change: float | None, kind: str) -> str:
    """Compact directional tag (▲/▼) so STRONG drops never read as positive outcomes."""
    if change is None or change == 0:
        return ""
    cls = "fp-dir-up" if change > 0 else "fp-dir-down"
    arrow = "\u25B2" if change > 0 else "\u25BC"
    return f'<span class="fp-badge {cls}">{arrow} {_e(d.format_change(change, kind))}</span>'


def _ci_bar_html(change: float | None, ci_low: float | None, ci_high: float | None,
                 key: str, kind: str = "") -> str:
    """Visual 95% CI track centered at zero (colored by direction: green positive, orange negative)."""
    if change is None or ci_low is None or ci_high is None:
        return ""
    scale = max(abs(ci_low), abs(ci_high), abs(change), 1e-6) * 1.25
    pos = lambda x: max(2.0, min(98.0, 50.0 + (x / scale) * 50.0))
    left = pos(min(ci_low, ci_high))
    right = pos(max(ci_low, ci_high))
    width = max(1.5, right - left)
    dot = pos(change)
    if key == "not_enough_data" or change == 0:
        color = "#B3A384"
    elif change < 0:
        color = "#E8873A"
    else:
        color = "#8FD16F"
    lo_lbl = d.format_change(-scale, kind) if kind else "lower"
    hi_lbl = d.format_change(scale, kind) if kind else "higher"
    return (f'<div class="fp-ci" aria-hidden="true">'
            f'<div class="fp-ci-zero"></div>'
            f'<div class="fp-ci-band" style="left:{left:.1f}%;width:{width:.1f}%;background:{color};"></div>'
            f'<div class="fp-ci-dot" style="left:{dot:.1f}%;background:{color};"></div></div>'
            f'<div class="fp-ci-axis"><span>{_e(lo_lbl)}</span><span>0</span><span>{_e(hi_lbl)}</span></div>')


def bridge_card(result: dict) -> None:
    """One bridge result: badge, directional tag, headline sentence, 95% CI bar, league change and footer.

    A not_enough_data result shows only the sentence with its counts and the badge: no claim.
    """
    key = d.badge_key(result["label"], result["n_a"], result["n_b"], result["ci_low"], result["ci_high"])
    tags = _badge_html(key)
    if key != "not_enough_data":
        view, kind = d.bridge_view(result), d.OUTCOME_KIND[result["outcome"]]
        tags += _direction_badge_html(view["change"], kind)
    if result.get("exploratory"):
        tags += '<span class="fp-badge fp-tag">Exploratory</span>'
    parts = [f'<div class="fp-card">{tags}<div class="fp-sentence">{_e(d.bridge_sentence(result))}</div>']
    if key != "not_enough_data":
        parts.append(_ci_bar_html(view["change"], view["ci_low"], view["ci_high"], key, kind))
        parts.append(f'<div class="fp-line">Change: {_e(d.format_change(view["change"], kind))} '
                     f'({_e(d.format_interval(view["ci_low"], view["ci_high"], kind))})</div>')
        if result.get("interval_degenerate"):
            parts.append('<div class="fp-line">Single-value interval (limited spread).</div>')
        if view["league_change"] is not None:
            parts.append('<div class="fp-baseline">League: '
                         f'{_e(d.format_change(view["league_change"], kind))}</div>')
        if result.get("exploratory") and result.get("n_comparisons"):
            parts.append(f'<div class="fp-line">1 of {int(result["n_comparisons"])} comparisons (chance risk).</div>')
        parts.append('<div class="fp-footer">Association, not cause.</div>')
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
    st.caption("Usual picks already locked at the start of each game (Game 1 is left out). "
               "Low denial is 0–1; high denial is 2+.")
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
            f'<div class="fp-line">{_e(item["change_text"])}</div></div>')


def plan_page(plan: dict) -> None:
    """The game plan (from plan_text.build_plan) as one HTML block inside the `fp-plan` print wrapper.

    No logic: it only lays out what the plan holds. Thin values are grey; notes are shown as they are.
    """
    note = (lambda text: f'<div class="fp-note">{_e(text)}</div>' if text else "")
    if plan["bans"]:
        ban_cards = "".join(
            f'<div class="fp-ban-slot{" fp-row-thin" if row["thin"] else ""}">'
            f'<div><div class="fp-eyebrow">Ban {idx}</div>'
            f'<div class="fp-ban-name">{_e(row["champion"])}</div>'
            f'<div class="fp-ban-meta">{_e(row["count_text"])} games</div></div>'
            f'<div class="fp-ban-rate">{_e(row["rate_text"])}</div></div>'
            for idx, row in enumerate(plan["bans"], start=1)
        )
        bans = f'<div class="fp-ban-grid">{ban_cards}</div>'
    else:
        bans = note("No ban data in this window.")
    bridge = "".join(_plan_bridge_html(item) for item in plan["bridge"]) \
        + "".join(note(text) for text in plan["bridge_notes"])
    _html(f'<div class="fp-plan{" fp-thin" if plan["thin"] else ""}">'
          f'<div class="fp-eyebrow">Matchday Dossier</div>'
          f'<div class="fp-title">Game plan: {_e(plan["title"])}</div>'
          f'<div class="fp-caption">{_e(plan["facts"])}</div>{note(plan["thin_note"])}'
          f'<div class="fp-caption">{_e(plan["filters"])}</div>'
          f'<div class="fp-plan-section"><div class="fp-plan-h">Top round-1 bans made by {_e(plan["title"])}</div>'
          f'<div class="fp-caption">{_e(d.phase_help(1))}</div>{bans}</div>'
          '<div class="fp-plan-section"><div class="fp-plan-h">Expected game flow</div>'
          + "".join(_plan_flow_html(line) for line in plan["flow"]) + note(plan["flow_note"]) + '</div>'
          '<div class="fp-plan-section"><div class="fp-plan-h">What changes the picture</div>'
          f'{bridge}</div>'
          f'<div class="fp-footer">{_e(plan["footer"])}</div></div>')


def exploratory_section(champions: list[dict] | None) -> None:
    """Single-champion splits shown directly inside the Champion splits tab."""
    cards = d.exploratory_cards(champions)
    st.caption(d.exploratory_note(cards["hidden_count"]))
    if cards["shown"]:
        _card_grid(cards["shown"])
    else:
        empty_state("No champion split has enough games on both sides in this window. "
                    "Pick a longer window above.")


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


DOSSIER_GROUPS = (
    ("Scouting Report", (
        ("pages/2_Draft_tendencies.py", "Draft Tendencies"),
        ("pages/3_Fearless_pool_collapse.py", "Fearless Locks"),
        ("pages/4_Macro_fingerprint.py", "Macro Profile"),
        ("pages/5_The_bridge.py", "Side & Denial Splits"),
    )),
    ("Matchday Prep", (
        ("pages/6_Game_plan.py", "Game Plan Dossier"),
        ("pages/7_Fearless_series_board.py", "Series Board"),
        ("pages/8_Win_estimate_and_anti_strat.py", "Win Estimate & Bans"),
    )),
)


def _render_nav(active_home: bool = False) -> None:
    """Official Dossier sidebar navigation (Concept B): full readable scouting labels.

    `Overview` uses an explicit root `<a href="/">` link so it always navigates back to `/`
    from any subpage instead of Streamlit's empty-href quirk.
    """
    st.sidebar.markdown('<div class="fp-dossier-group">Briefing</div>', unsafe_allow_html=True)
    active_cls = " fp-dossier-active" if active_home else ""
    st.sidebar.markdown(
        f'<a class="fp-dossier-home{active_cls}" href="/" target="_self" aria-label="Overview">'
        f'<svg class="fp-nav-ico" width="15" height="15" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="2" aria-hidden="true">'
        f'<path d="M3 10.5L12 3l9 7.5V21h-6v-6H9v6H3z"/></svg>'
        f'<span>Overview</span></a>',
        unsafe_allow_html=True,
    )
    try:
        st.sidebar.page_link("pages/1_Opponent_overview.py", label="Dashboard")
    except StreamlitPageNotFoundError:
        return
    for group_title, links in DOSSIER_GROUPS:
        st.sidebar.markdown(f'<div class="fp-dossier-group">{_e(group_title)}</div>', unsafe_allow_html=True)
        for path, label in links:
            try:
                st.sidebar.page_link(path, label=label)
            except StreamlitPageNotFoundError:
                return


def render_sidebar(active_home: bool = False) -> Selection | None:
    """Official Dossier navigation rail in the sidebar + slim top scouting control bar."""
    for key in (TEAM_KEY, WINDOW_KEY, LEAGUE_KEY, PATCH_KEY, SELF_SCOUT_KEY):  # preserve state across pages
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]
    st.sidebar.markdown(
        '<div class="fp-brand"><span class="fp-brand-mark">&#9670;</span>'
        '<div class="fp-brand-text"><div class="fp-brand-name">FEARLESS</div>'
        '<div class="fp-brand-sub">SCOUTING HQ</div></div></div>',
        unsafe_allow_html=True,
    )
    _render_nav(active_home=active_home)
    if snapshot_problem() is not None:
        return None
    data = manifest()
    counts = data.get("counts", {})
    n_teams = int(counts.get("teams", len(data.get("teams", []))))
    n_games = int(counts.get("games") or 0)
    built_on = data.get("built_on", "unknown")
    st.sidebar.markdown(
        f'<div class="fp-dossier-footer">'
        f'<div class="fp-dossier-stat">{n_teams} teams &middot; {n_games:,} games</div>'
        f'<div class="fp-dossier-meta">Snapshot built {_e(str(built_on))}</div></div>',
        unsafe_allow_html=True,
    )
    our_team_id = loader.find_team_id(data)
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
    self_scout = bool(st.session_state.get(SELF_SCOUT_KEY, False)) and our_team_id is not None

    slice_key = loader.make_slice_key(selected_league, selected_patch)
    options = loader.team_options(data, slice_key)
    labels = {option["team_id"]: option["label"] for option in options}
    if self_scout and our_team_id in labels:
        st.session_state[TEAM_KEY] = our_team_id
    if labels and st.session_state.get(TEAM_KEY) not in labels:
        st.session_state[TEAM_KEY] = loader.default_team_id(data, slice_key)
    st.session_state.setdefault(WINDOW_KEY, "all")

    c_team, c_win, c_more = st.columns([1.75, 2.35, 0.8])
    with c_team:
        if labels:
            team_id = st.selectbox("Team", list(labels), format_func=labels.get, key=TEAM_KEY,
                                   label_visibility="collapsed",
                                   disabled=self_scout and our_team_id in labels)
        else:
            team_id = None
            st.caption("No teams in filter.")
    with c_win:
        sliced = slice_key != "all"
        window = st.radio("Window", list(WINDOWS), format_func=WINDOW_LABELS.get,
                          horizontal=True, key=WINDOW_KEY, disabled=sliced,
                          label_visibility="collapsed")
        if sliced:
            window = "all"
    with c_more:
        with st.popover("Filters", use_container_width=True):
            if our_team_id is not None:
                self_scout = st.toggle(
                    f"Self-scout: {loader.OUR_TEAM_NAME} (our team)",
                    key=SELF_SCOUT_KEY,
                    on_change=_on_self_scout_change,
                )
            selected_league = st.selectbox("League", list(league_labels), format_func=league_labels.get,
                                           key=LEAGUE_KEY, on_change=_on_league_change)
            selected_patch = st.selectbox("Patch", list(patch_labels), format_func=patch_labels.get,
                                          key=PATCH_KEY, on_change=_on_patch_change)
            st.caption("Recent-game windows (Last 20 / 10) apply only when League and Patch are set to All; "
                       "league/patch slices store All games to keep the snapshot compact.")
            st.caption(f"Snapshot built {data.get('built_on', 'unknown')}.")

    st.markdown('<div class="fp-topbar-sep"></div>', unsafe_allow_html=True)
    if not labels or team_id is None:
        return None
    return Selection(team_id, window, selected_league, selected_patch,
                     is_self_scout=bool(self_scout and team_id == our_team_id))


def start_page(title: str, subtitle: str | None = None, active_home: bool = False) -> Selection:
    """Common top of every page: config, CSS, sidebar and heading. Stops the page when there is no data.

    The title is the coach question of the screen; the caption names the selected team and window.
    """
    page_title = "Fearless Playbook" if active_home else f"{title} | Fearless Playbook"
    st.set_page_config(page_title=page_title, layout="wide",
                       initial_sidebar_state="expanded")
    inject_css()
    selection = render_sidebar(active_home=active_home)
    st.title(title)
    if selection is None:
        empty_state(snapshot_problem() or "No teams match the current filter. Reset league or patch to All.")
        st.stop()
    scope = (f"League: {selection.league}" if selection.league != "all"
             else (f"Patch: {selection.patch}" if selection.patch != "all" else None))
    tag = "Our team" if selection.is_self_scout else None
    parts = [part for part in (subtitle, tag, scope) if part]
    if parts:
        st.caption(" | ".join(parts))
    return selection
