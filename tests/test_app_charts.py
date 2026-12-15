"""Draft bar charts: one bar per row, thin rows grey and hatched, unit and n in the title (invented rows)."""
from charts import ACCENT, CHART_ROWS, GREY, bar_figure, chart_title
from display import draft_rows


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


def test_an_empty_table_gives_an_empty_chart_with_axis_labels():
    figure = bar_figure([], "Bans")
    assert len(figure.data[0].y) == 0
    assert "n = 0" in figure.layout.title.text
    assert figure.layout.xaxis.title.text == "Share of games (%)"
    assert figure.layout.yaxis.title.text == "Champion"
