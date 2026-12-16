"""Plotly charts for the draft tables and the Fearless collapse. No Streamlit import.

Takes rows from `display.draft_rows` and points from `display.collapse_points`.
"""
from __future__ import annotations

import plotly.graph_objects as go

from display import thin_note

CHART_ROWS = 10  # the table shows up to TABLE_ROWS; the chart shows the top of it
ACCENT = "#22D3EE"
GREY = "#9AA6B8"
TEXT = "#E6EDF7"
GRID = "#26324A"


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
    figure.update_layout(
        title={"text": collapse_title(title, points), "font": {"size": 15}}, showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font={"color": TEXT, "size": 13},
        height=340, margin={"l": 10, "r": 20, "t": 50, "b": 60},
        xaxis={"title": "Game number in the series", "gridcolor": GRID, "tickmode": "array",
               "tickvals": [point["label"] for point in points],
               "ticktext": [f"{point['label']}<br>{point['n_label']}" for point in points]},
        yaxis={"title": "Usual picks locked (%)", "range": [0, 115], "tickvals": [0, 25, 50, 75, 100],
               "ticksuffix": "%", "gridcolor": GRID})
    return figure


def bar_figure(rows: list[dict], title: str, limit: int = CHART_ROWS) -> go.Figure:
    """Horizontal bars of the top `limit` rows, largest first. Thin rows are grey and hatched."""
    shown = rows[:limit]
    figure = go.Figure(go.Bar(
        x=[row["rate"] * 100 for row in shown], y=[row["champion"] for row in shown], orientation="h",
        marker={"color": [GREY if row["thin"] else ACCENT for row in shown],
                "pattern": {"shape": ["/" if row["thin"] else "" for row in shown]}},
        text=[f"{row['rate_text']} ({row['count_text']})" for row in shown], textposition="outside",
        cliponaxis=False, hoverinfo="skip"))
    figure.update_layout(
        title={"text": chart_title(title, rows), "font": {"size": 15}}, showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font={"color": TEXT, "size": 13},
        height=max(160, 60 + 34 * len(shown)), margin={"l": 10, "r": 90, "t": 50, "b": 40},
        xaxis={"title": "Share of games (%)", "range": [0, 100], "ticksuffix": "%", "gridcolor": GRID},
        yaxis={"title": "Champion", "autorange": "reversed"})
    return figure
