"""Draft bar charts (thin rows grey, unit and n in the title) and the collapse line (invented rows)."""
from pathlib import Path

from charts import (ACCENT, BACKGROUND, CHART_ROWS, GREY, GRID, TEXT, bar_figure, chart_title, collapse_figure,
                    collapse_title, macro_grouped_bar_figure, win_donut_figure, win_estimate_figure)
from display import collapse_points, draft_rows

ROOT = Path(__file__).resolve().parents[1]


def _rows(n_games: int, count: int = 14) -> list[dict]:
    return draft_rows([{"champion": f"c{i:02d}", "count": count - i, "n_games": n_games,
                        "rate": (count - i) / n_games} for i in range(15)])


def test_one_bar_per_row_largest_first_and_percent_values():
    bar = bar_figure(_rows(20)[:3], "Bans").data[0]
    assert list(bar.y) == ["c00", "c01", "c02"] and bar.orientation == "h"
    assert list(bar.x) == [70.0, 65.0, 60.0]
    assert bar.text[0] == "70% (14 of 20)"


def test_the_chart_shows_the_top_rows_only():
    assert len(bar_figure(_rows(20), "Bans").data[0].y) == CHART_ROWS
    assert len(bar_figure(_rows(20), "Bans", limit=15).data[0].y) == 15


def test_thin_rows_are_grey_and_hatched_normal_rows_are_not():
    rows = _rows(20)[:2] + _rows(7, 5)[:1]
    marker = bar_figure(rows, "Picks").data[0].marker
    assert list(marker.color) == [ACCENT, ACCENT, GREY]
    assert list(marker.pattern.shape) == ["", "", "/"]


def test_title_has_unit_and_n_and_flags_an_all_thin_table():
    assert chart_title("Bans", _rows(20)) == "Bans (share of games, n = 20)"
    thin = chart_title("Bans", _rows(5, 4))
    assert "n = 5" in thin and "under 8 games" in thin
    assert bar_figure(_rows(20), "Bans").layout.title.text == "Bans (share of games, n = 20)"


def _points(shares: list[float | None], series: list[int]) -> list[dict]:
    return collapse_points([{"game_number": i + 1, "series_n": n, "locked_share_of_usual": share,
                             "top_fallbacks": None} for i, (share, n) in enumerate(zip(shares, series))])


def test_collapse_line_has_percent_values_labels_and_gaps_for_hidden_games():
    line = collapse_figure(_points([0.0, 0.25, 0.5, None, None], [12, 10, 6, 4, 0]), "Collapse").data[0]
    assert list(line.x) == ["Game 1", "Game 2", "Game 3", "Game 4", "Game 5"]
    assert list(line.y) == [0.0, 25.0, 50.0, None, None]
    assert list(line.text) == ["0%", "25%", "50%", "", ""]
    assert line.connectgaps is False and "markers" in line.mode and line.line.shape == "linear"
    assert list(line.marker.color) == [ACCENT, ACCENT, GREY, GREY, GREY]


def test_collapse_ticks_carry_the_series_count_and_the_axis_is_0_to_100_percent():
    layout = collapse_figure(_points([0.0, 0.25], [12, 10]), "Collapse").layout
    assert list(layout.xaxis.ticktext) == ["Game 1<br>n = 12 series", "Game 2<br>n = 10 series"]
    assert layout.yaxis.ticksuffix == "%" and 100 in layout.yaxis.tickvals and layout.yaxis.range[0] == 0


def test_collapse_title_has_unit_and_n():
    points = _points([0.0, 0.25, None], [12, 10, 3])
    assert collapse_title("Collapse", points) == (
        "Collapse (average share of usual picks locked, n = 12 series)")
    assert collapse_figure(points, "Collapse").layout.title.text == collapse_title("Collapse", points)
    assert "n = 0 series" in collapse_title("Collapse", [])


def test_an_empty_table_gives_an_empty_chart_with_axis_labels():
    figure = bar_figure([], "Bans")
    assert len(figure.data[0].y) == 0
    assert "n = 0" in figure.layout.title.text
    assert figure.layout.xaxis.title.text == "Share of games (%)"
    assert figure.layout.yaxis.title.text == "Champion"


def _all_figures():
    return [bar_figure(_rows(20), "Bans"), bar_figure(_rows(5, 4), "Picks"), bar_figure([], "Bans"),
            collapse_figure(_points([0.0, 0.25, None], [12, 10, 3]), "Collapse"), collapse_figure([], "Collapse")]


def test_every_figure_shares_one_style_with_readable_text():
    for figure in _all_figures():
        layout = figure.layout
        assert layout.paper_bgcolor == "rgba(0,0,0,0)" and layout.font.color == TEXT
        assert layout.font.size >= 12 and layout.title.font.size >= 12
        for axis in (layout.xaxis, layout.yaxis):
            assert axis.title.text and axis.title.font.size >= 12 and axis.tickfont.size >= 12
            assert axis.gridcolor == GRID
        assert figure.data[0].textfont.size >= 12 and figure.data[0].textfont.color == TEXT


def test_every_figure_title_has_a_unit_and_n():
    for figure in _all_figures():
        title = figure.layout.title.text
        assert "n = " in title and "(" in title and "share" in title


def test_palette_matches_the_stylesheet_and_the_theme_config():
    css = (ROOT / "app" / "style.css").read_text(encoding="utf-8").upper()
    config = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8").upper()
    for colour in (ACCENT, GREY, TEXT, GRID):
        assert colour.upper() in css
    for colour in (ACCENT, TEXT, BACKGROUND):
        assert colour.upper() in config


def test_bar_figure_draws_baseline_vline_when_provided():
    fig = bar_figure(_rows(20)[:3], "Bans", baseline_rate=0.25)
    assert len(fig.layout.shapes) == 1
    assert fig.layout.shapes[0].x0 == 25.0
    assert fig.layout.shapes[0].line.dash == "dash"
    assert fig.layout.shapes[0].line.color == GREY
    assert any("League: 25%" in a.text for a in fig.layout.annotations)


def test_win_donut_and_grouped_macro_and_win_estimate_figures():
    donut = win_donut_figure(0.62, 30)
    assert donut.data[0].hole == 0.72
    assert "62.0%" in donut.layout.annotations[0].text
    assert "min n = 30" in donut.layout.title.text

    macro = {"first_drake": {"value": 0.6, "n": 30}, "first_tower": {"value": 0.45, "n": 30}}
    league = {"first_drake": {"value": 0.5, "n": 400}, "first_tower": {"value": 0.5, "n": 400}}
    grouped = macro_grouped_bar_figure(macro, league)
    assert grouped.layout.barmode == "group"
    assert len(grouped.data) == 2
    assert list(grouped.data[0].x) == ["1st Drake", "1st Tower"]

    contrib = [{"label": "Gold lead", "contribution": 0.35, "n": 30},
               {"label": "Baron first", "contribution": -0.2, "n": 30}]
    wf = win_estimate_figure(contrib)
    assert list(wf.data[0].x) == [0.35, -0.2]
    assert "min n = 30" in wf.layout.title.text
