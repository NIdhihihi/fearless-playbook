"""Plotly charts for the draft tables and the Fearless collapse. No Streamlit import.

Takes rows from `display.draft_rows` and points from `display.collapse_points`.
"""
from __future__ import annotations

import plotly.graph_objects as go

from display import thin_note

CHART_ROWS = 10  # the table shows up to TABLE_ROWS; the chart shows the top of it
ACCENT = "#22D3EE"  # the palette lives here; style.css and .streamlit/config.toml use the same hex values
GREY = "#9AA6B8"
TEXT = "#E6EDF7"
GRID = "#26324A"
BACKGROUND = "#0B1426"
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
    figure = go.Figure(go.Scatter(
        x=[point["label"] for point in points],
        y=[None if point["hidden"] else point["share"] * 100 for point in points],
        mode="lines+markers+text", text=[point["share_text"] for point in points],
        textposition="top center", connectgaps=False, line={"color": ACCENT, "shape": "linear"},
        marker={"color": ACCENT, "size": 10}, cliponaxis=False, hoverinfo="skip"))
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
    return apply_style(
        figure, chart_title(title, rows), max(160, 60 + 34 * len(shown)), {"l": 10, "r": 90, "t": 50, "b": 40},
        {"title": "Share of games (%)", "range": [0, 100], "ticksuffix": "%"},
        {"title": "Champion", "autorange": "reversed"})
