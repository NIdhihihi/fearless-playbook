"""The game plan page content: top bans, expected game flow and the strongest bridge results. No Streamlit import.

Nothing here computes a metric. It selects and orders values the snapshot already holds (sorting and
filtering only) and words them with the `display.py` helpers.
"""
from __future__ import annotations

from fearless_playbook.constants import OUTCOMES

import display as d

BANS_TOP = 3
BRIDGE_TOP = 2
# First-objective cards in the game flow: macro key and how the sentence names the objective.
FLOW_OBJECTIVES = (("first_drake", "the first drake"), ("first_herald", "the first herald"),
                   ("first_tower", "the first tower"))
LABEL_RANK = {"strong": 0, "suggestive": 1}  # the only labels a plan may show as an insight
NO_SECOND = "The data do not support a second insight for this window."
NO_INSIGHT = "The data do not support an insight for this window."
SOURCE = "Source: GRID League of Legends match data, aggregated."


def top_bans(draft: dict, k: int = BANS_TOP) -> list[dict]:
    """The k most-banned champions of ban round 1 (most bans first, ties by champion name).

    Round 1 only: the snapshot stores the two rounds apart and the app adds no new number. A row under
    MIN_N games is flagged thin.
    """
    rows = d.draft_rows(draft.get("bans_phase1"))
    rows.sort(key=lambda row: (-row["count"], row["champion"]))
    return [{"champion": row["champion"], "rate_text": row["rate_text"], "count_text": row["count_text"],
             "n_text": row["n_text"], "thin": row["thin"]} for row in rows[:k]]


def _detail(line: dict) -> str:
    """'(league 50%, in 20 games)': the league baseline appears only next to a readable value."""
    bits = ([f"league {line['baseline_text']}"] if line["baseline_text"] else []) + [line["n_text"]]
    return f"({', '.join(bits)})"


def _value(line: dict) -> str:
    return d.NO_DATA.lower() if line["value"] is None else line["value_text"]


def _flow_line(key: str, title: str, text: str, head: dict) -> dict:
    return {"key": key, "title": title, "text": text, "n_text": head["n_text"],
            "baseline_text": head["baseline_text"], "thin": head["thin"]}


def game_flow(macro: dict, league: dict | None) -> list[dict]:
    """Five lines: first drake, first herald, first tower, game length, gold lead at 15:00.

    Each line carries the team value, its n and the league baseline. A value under MIN_N games is
    flagged thin and shows no baseline; a median under MIN_N games reads 'not enough data'.
    """
    cards = {card["title"]: card for row in d.macro_cards(macro, league) for card in row}
    titles = {key: title for key, title, _help, _lines in (c for row in d.MACRO_ROWS for c in row)}
    lines = []
    for key, objective in FLOW_OBJECTIVES:
        rate, median = cards[titles[key]]["lines"]
        text = (f"Takes {objective} in {rate['value_text']} of games {_detail(rate)}; "
                f"median time {_value(median)} {_detail(median)}.")
        lines.append(_flow_line(key, titles[key], text, rate))
    length = cards[titles["game_length"]]["lines"][0]
    lines.append(_flow_line("game_length", titles["game_length"],
                            f"Games last a median of {_value(length)} {_detail(length)}.", length))
    gold = cards[titles["gold_lead_15"]]["lines"][0]
    lines.append(_flow_line("gold_lead_15", titles["gold_lead_15"],
                            f"Median gold lead at the first recorded state at or after 15:00 is "
                            f"{_value(gold)} {_detail(gold)}.", gold))
    return lines


def _bridge_item(result: dict, badge: str) -> dict:
    view = d.bridge_view(result)
    kind = d.OUTCOME_KIND[result["outcome"]]
    league = ("no league comparison" if view["league_change"] is None
              else f"the same split across the league: {d.format_change(view['league_change'], kind)}")
    return {"condition": result["condition"], "outcome": result["outcome"], "badge": badge,
            "badge_text": d.badge_text(badge), "sentence": d.bridge_sentence(result),
            "change_text": f"Change {d.format_change(view['change'], kind)} "
                           f"({d.format_interval(view['ci_low'], view['ci_high'], kind)}); {league}.",
            "n_a": view["n_from"], "n_b": view["n_to"]}


def strongest_bridge(bridge: dict, k: int = BRIDGE_TOP) -> list[dict]:
    """Up to k readable bridge results: label `strong` before `suggestive`, then denial before game number
    before side, then the larger smaller-side sample, then the outcome order.

    Skipped: `not_enough_data`, 'no clear difference' (shown by `badge_key`), results with no change stored
    and the exploratory single-champion cards.
    """
    ranked = []
    for order, key in enumerate(d.BRIDGE_KEYS):
        for result in bridge[key]["results"]:
            badge = d.badge_key(result["label"], result["n_a"], result["n_b"], result["ci_low"], result["ci_high"])
            if badge in LABEL_RANK and result["diff"] is not None:
                rank = (LABEL_RANK[badge], order, -min(result["n_a"], result["n_b"]),
                        OUTCOMES.index(result["outcome"]))
                ranked.append((rank, result, badge))
    ranked.sort(key=lambda row: row[0])
    return [_bridge_item(result, badge) for _rank, result, badge in ranked[:k]]


def _bridge_notes(bridge: dict, items: list[dict], thin: bool) -> list[str]:
    """Denial lacking data is said out loud; fewer than two readable results get the honest closing line."""
    denial = d.bridge_sections(bridge)[0]
    notes = [d.all_thin_note(denial)] if denial["all_thin"] and not thin else []
    if len(items) < BRIDGE_TOP:
        notes.append(NO_SECOND if items else NO_INSIGHT)
    return notes


def footer_text(built_on: str | None) -> str:
    return f"{SOURCE} Snapshot built {built_on or 'unknown'}. Association, not cause."


def build_plan(team_name: str | None, window_label: str, counts: dict, window_block: dict,
               league: dict | None, built_on: str | None,
               league_filter: str = "all", patch_filter: str = "all") -> dict:
    """The whole page as plain data: header, bans, game flow, bridge items with notes, footer.

    `counts` is `{'n_games', 'n_series'}`; `league` is the league macro baseline (or None). A team under
    MIN_N games gets the page with greyed values and no bridge claims.
    """
    head = d.overview_header(team_name, window_label, counts["n_games"], counts["n_series"])
    bridge = window_block["bridge"]
    items = [] if head["thin"] else strongest_bridge(bridge)
    return {"title": head["title"], "facts": head["facts"], "thin": head["thin"],
            "thin_note": d.thin_note() if head["thin"] else "",
            "filters": d.filter_note(team_name, window_label, league_filter, patch_filter),
            "bans": top_bans(window_block["draft"]),
            "flow": game_flow(window_block["macro"], league),
            "flow_note": "" if league else d.no_baseline_note(),
            "bridge": items, "bridge_notes": _bridge_notes(bridge, items, head["thin"]),
            "footer": footer_text(built_on)}
