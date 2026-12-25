"""Every text/background colour pair in style.css reads at 4.5:1 or better (WCAG), computed not eyeballed."""
from pathlib import Path

import pytest

from charts import ACCENT, BACKGROUND, GREY, TEXT
from components import BRIDGE_CARDS_PER_ROW
from display import MACRO_ROWS

CSS = (Path(__file__).resolve().parents[1] / "app" / "style.css").read_text(encoding="utf-8").upper()
CARD, MUTED = "#13213B", "#C5CEDC"
MIN_RATIO = 4.5

PAIRS = [  # (text, background, where it is used)
    (TEXT, BACKGROUND, "page text, table cells, tags, empty-state title"),
    (TEXT, CARD, "card values and titles, plan"),
    (MUTED, BACKGROUND, "table headers, empty-state text"),
    (MUTED, CARD, "captions, n lines, line labels"),
    (GREY, BACKGROUND, "thin rows, footers on the page"),
    (GREY, CARD, "thin values, notes, baseline, footers"),
    ("#04121F", ACCENT, "strong badge"),
    ("#1A1203", "#FBBF24", "suggestive badge"),
    (TEXT, "#3B4A63", "no clear difference badge"),
    (MUTED, "#26324A", "not enough data badge"),
    ("#555555", "#FFFFFF", "print: thin text"),
    ("#111111", "#FFFFFF", "print: plan text"),
]


def _luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_contrast_formula_matches_known_values():
    assert contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast("#777777", "#777777") == pytest.approx(1.0)


@pytest.mark.parametrize("text, background, where", PAIRS)
def test_text_pairs_have_enough_contrast(text, background, where):
    assert contrast(text, background) >= MIN_RATIO, f"{where}: {text} on {background}"


def test_no_row_has_more_than_four_cards():
    assert BRIDGE_CARDS_PER_ROW <= 4 and all(len(row) <= 4 for row in MACRO_ROWS)


def test_the_screen_pairs_are_really_in_the_stylesheet():
    for text, background, _ in PAIRS[:10]:
        assert text.upper() in CSS or text.upper() == TEXT.upper()
        assert background.upper() in CSS or background.upper() == BACKGROUND.upper()
