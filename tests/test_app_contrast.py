"""Every text/background colour pair in style.css reads at 4.5:1 or better (WCAG), computed not eyeballed."""
from pathlib import Path

import pytest

from charts import ACCENT, BACKGROUND, GREY, TEXT
from components import BRIDGE_CARDS_PER_ROW
from display import MACRO_ROWS

CSS = (Path(__file__).resolve().parents[1] / "app" / "style.css").read_text(encoding="utf-8").upper()
CARD, MUTED = "#17110A", "#B3A384"
MIN_RATIO = 4.5

PAIRS = [  # (text, background, where it is used)
    (TEXT, BACKGROUND, "page text, table cells, tags"),
    (TEXT, CARD, "card values and titles"),
    (MUTED, BACKGROUND, "captions, footers on the page"),
    (MUTED, CARD, "captions, n lines, line labels"),
    (GREY, BACKGROUND, "thin rows, footers on the page"),
    (GREY, CARD, "thin values, notes, baseline, footers"),
    (BACKGROUND, ACCENT, "strong accent"),
    ("#F6E3B0", "#3A2B14", "strong badge (neutral antique gold)"),
    (BACKGROUND, "#F2C14E", "suggestive badge"),
    (TEXT, "#4A3A1C", "no clear difference badge"),
    ("#0E1A33", "#F0E6D2", "parchment game plan text"),
    ("#566683", "#F0E6D2", "parchment game plan muted text"),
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
    for text, background, _ in PAIRS[:12]:
        assert text.upper() in CSS or text.upper() == TEXT.upper()
        assert background.upper() in CSS or background.upper() == BACKGROUND.upper()
