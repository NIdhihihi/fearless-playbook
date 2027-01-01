"""Plotly charts for the draft tables and the Fearless collapse. No Streamlit import.

Takes rows from `display.draft_rows` and points from `display.collapse_points`.
"""
from __future__ import annotations

import plotly.graph_objects as go

from display import thin_note

CHART_ROWS = 10  # the table shows up to TABLE_ROWS; the chart shows the top of it
ACCENT = "#E8873A"  # Shurima sun-orange; matches style.css and .streamlit/config.toml
GREY = "#B3A384"
TEXT = "#F5EAD2"
GRID = "#4A3A1C"
BACKGROUND = "#0B0805"
FONT_SIZE = 13  # chart text: ticks, axis titles, bar and point labels (never under 12)
TITLE_SIZE = 15


def _axis(title: str, **options) -> dict:
    return {"title": {"text": title, "font": {"size": FONT_SIZE}}, "gridcolor": GRID,
            "tickfont": {"size": FONT_SIZE}, **options}


def apply_style(figure: go.Figure, title: str, height: int, margin: dict, xaxis: dict, yaxis: dict) -> go.Figure:
    """The one chart style: transparent background, light text, grid colour, readable font sizes.

    Each axis dict holds its `title` (required) and any other Plotly axis options.
    """
    figure.update_layout(
        title={"text": title, "font": {"size": TITLE_SIZE}}, showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"color": TEXT, "size": FONT_SIZE}, height=height, margin=margin,
        xaxis=_axis(**xaxis), yaxis=_axis(**yaxis))
    figure.update_traces(textfont={"color": TEXT, "size": FONT_SIZE})
    return figure


def chart_title(title: str, rows: list[dict]) -> str:
    """Title with the unit and the sample size; a table whose rows are all thin says so."""
    n = max((row["n_games"] for row in rows), default=0)
    thin = f", {thin_note().lower().rstrip('.')}" if rows and all(row["thin"] for row in rows) else ""
    return f"{title} (share of games, n = {n}{thin})"


def collapse_title(title: str, points: list[dict]) -> str:
    """Title with the unit and n: the most series that reached any game number (Game 1 when all do)."""
    n = max((point["series_n"] for point in points), default=0)
    return f"{title} (average share of usual picks locked, n = {n} series)"


def collapse_figure(points: list[dict], title: str) -> go.Figure:
    """A line with markers over game numbers. A hidden game is a gap in the line, not a zero."""
    marker_colors = [GREY if point["series_n"] < 8 else ACCENT for point in points]
    figure = go.Figure(go.Scatter(
        x=[point["label"] for point in points],
        y=[None if point["hidden"] else point["share"] * 100 for point in points],
        mode="lines+markers+text", text=[point["share_text"] for point in points],
        textposition="top center", connectgaps=False, line={"color": ACCENT, "shape": "linear"},
        marker={"color": marker_colors, "size": 10}, cliponaxis=False, hoverinfo="skip"))
    return apply_style(
        figure, collapse_title(title, points), 340, {"l": 10, "r": 20, "t": 50, "b": 60},
        {"title": "Game number in the series", "tickmode": "array",
         "tickvals": [point["label"] for point in points],
         "ticktext": [f"{point['label']}<br>{point['n_label']}" for point in points]},
        {"title": "Usual picks locked (%)", "range": [0, 115], "tickvals": [0, 25, 50, 75, 100],
         "ticksuffix": "%"})


def bar_figure(rows: list[dict], title: str, limit: int = CHART_ROWS,
               baseline_rate: float | None = None, baseline_label: str = "League") -> go.Figure:
    """Horizontal bars of the top `limit` rows, largest first. Thin rows are grey and hatched.

    When `baseline_rate` (0..1) is provided, draws a dashed vertical reference line.
    """
    shown = rows[:limit]
    figure = go.Figure(go.Bar(
        x=[row["rate"] * 100 for row in shown], y=[row["champion"] for row in shown], orientation="h",
        marker={"color": [GREY if row["thin"] else ACCENT for row in shown],
                "pattern": {"shape": ["/" if row["thin"] else "" for row in shown]}},
        text=[f"{row['rate_text']} ({row['count_text']})" for row in shown], textposition="outside",
        cliponaxis=False, hoverinfo="skip"))
    if baseline_rate is not None:
        pct = baseline_rate * 100
        figure.add_vline(
            x=pct,
            line_dash="dash",
            line_color=GREY,
            line_width=2,
            annotation_text=f"{baseline_label}: {pct:.0f}%",
            annotation_position="top",
            annotation_font={"color": GREY, "size": FONT_SIZE},
        )
    max_pct = max((row["rate"] * 100 for row in shown), default=0.0)
    if baseline_rate is not None:
        max_pct = max(max_pct, baseline_rate * 100)
    x_max = 100 if max_pct == 0 else min(100, max(20, max_pct * 1.32))
    return apply_style(
        figure, chart_title(title, rows), max(160, 60 + 34 * len(shown)), {"l": 10, "r": 90, "t": 50, "b": 40},
        {"title": "Share of games (%)", "range": [0, x_max], "ticksuffix": "%"},
        {"title": "Champion", "autorange": "reversed"})


def win_estimate_figure(contributions: list[dict]) -> go.Figure:
    """Diverging horizontal bar chart of additive log-odds shifts from the 50% league baseline."""
    shown = contributions[:]
    vals = [float(row["contribution"]) for row in shown]
    max_abs = max((abs(v) for v in vals), default=0.5)
    bound = max(0.25, max_abs * 1.28)
    colors = ["#8FD16F" if v >= 0 else "#E8873A" for v in vals]
    figure = go.Figure(go.Bar(
        x=vals,
        y=[row["label"] for row in shown],
        orientation="h",
        marker={"color": colors},
        text=[f"{v:+.2f}" for v in vals],
        textposition="outside",
        cliponaxis=False,
        hoverinfo="skip",
    ))
    figure.add_vline(x=0, line_color=GREY, line_width=1.5)
    n_min = min((int(row["n"]) for row in shown), default=0)
    return apply_style(
        figure,
        f"Log-odds shift vs league baseline (min n = {n_min} games)",
        max(190, 70 + 34 * len(shown)),
        {"l": 10, "r": 50, "t": 50, "b": 40},
        {"title": "Log-odds shift (negative = lower, positive = higher)", "range": [-bound, bound]},
        {"title": "Feature", "autorange": "reversed"},
    )


def win_donut_figure(probability: float, n_min: int, team_name: str = "") -> go.Figure:
    """Clean ring chart showing heuristic estimated win rate vs league average."""
    pct = max(0.0, min(100.0, float(probability) * 100.0))
    subject = f"{team_name} vs league avg" if team_name else "Win estimate vs league avg"
    figure = go.Figure(go.Pie(
        labels=["Estimated win", "Remaining"],
        values=[pct, max(0.0, 100.0 - pct)],
        hole=0.72,
        sort=False,
        direction="clockwise",
        textinfo="none",
        marker={"colors": [ACCENT, GRID], "line": {"color": BACKGROUND, "width": 2}},
        hoverinfo="label+percent",
    ))
    figure.update_layout(
        title={"text": f"{subject} (min n = {n_min} games)", "font": {"size": TITLE_SIZE}},
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": TEXT, "size": FONT_SIZE},
        height=240,
        margin={"l": 10, "r": 10, "t": 44, "b": 10},
        annotations=[{
            "text": f"<b>{pct:.1f}%</b><br><span style='font-size:12px;color:{GREY}'>vs league avg</span>",
            "x": 0.5, "y": 0.5, "showarrow": False,
            "font": {"color": TEXT, "size": 22},
        }],
    )
    return figure


def macro_grouped_bar_figure(macro_block: dict, league_macro: dict | None) -> go.Figure:
    """Paired vertical bars comparing team vs league baseline across early-game rate metrics."""
    items = (
        ("first_drake", "1st Drake"),
        ("first_herald", "1st Herald"),
        ("first_tower", "1st Tower"),
        ("first_kill", "1st Kill"),
        ("baron_first", "Baron 1st"),
        ("objective_priority", "Obj. Prio"),
    )
    labels, team_vals, lg_vals, n_vals = [], [], [], []
    for key, label in items:
        row = macro_block.get(key) or {}
        val = row.get("value")
        n = int(row.get("n") or 0)
        if val is None:
            continue
        labels.append(label)
        team_vals.append(float(val) * 100.0)
        n_vals.append(n)
        lg_row = (league_macro or {}).get(key) or {}
        lg_val = lg_row.get("value")
        lg_vals.append(float(lg_val) * 100.0 if lg_val is not None else 0.0)

    n_min = min(n_vals, default=0)
    figure = go.Figure()
    figure.add_trace(go.Bar(
        name="Team",
        x=labels,
        y=team_vals,
        marker={"color": ACCENT},
        text=[f"{v:.0f}%" for v in team_vals],
        textposition="outside",
        textfont={"color": TEXT, "size": FONT_SIZE},
        hoverinfo="skip",
    ))
    if league_macro:
        figure.add_trace(go.Bar(
            name="League avg",
            x=labels,
            y=lg_vals,
            marker={"color": GREY},
            text=[f"{v:.0f}%" for v in lg_vals],
            textposition="outside",
            textfont={"color": GREY, "size": FONT_SIZE},
            hoverinfo="skip",
        ))
    figure.update_layout(
        barmode="group",
        title={"text": f"Key team metrics vs league baseline (min n = {n_min} games)",
               "font": {"size": TITLE_SIZE}},
        showlegend=True,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "xanchor": "right", "x": 1,
                "font": {"color": TEXT, "size": FONT_SIZE}},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": TEXT, "size": FONT_SIZE},
        height=310,
        margin={"l": 10, "r": 10, "t": 62, "b": 40},
        xaxis=_axis(title="Metric"),
        yaxis=_axis(title="Share of games (%)", range=[0, 108], ticksuffix="%"),
    )
    return figure


def coverage_bar_figure(rows: list[tuple[str, int]], title: str, x_title: str = "Games") -> go.Figure:
    """Horizontal bar chart of real snapshot counts (e.g., games by league or top teams)."""
    labels = [name for name, _ in rows]
    values = [int(count) for _, count in rows]
    max_val = max(values, default=1)
    figure = go.Figure(go.Bar(
        x=values,
        y=labels,
        orientation="h",
        marker={"color": ACCENT},
        text=[str(v) for v in values],
        textposition="outside",
        cliponaxis=False,
        hoverinfo="skip",
    ))
    return apply_style(
        figure,
        f"{title} (n = {sum(values)} games)",
        max(180, 60 + 30 * len(rows)),
        {"l": 10, "r": 54, "t": 48, "b": 40},
        {"title": x_title, "range": [0, max_val * 1.18]},
        {"title": "", "autorange": "reversed"},
    )
    return figure
