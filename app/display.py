"""Display helpers: number formatting, badge names and plain-language bridge text. No Streamlit import.

Nothing here computes a metric. It only formats what the snapshot holds. The one transformation is
direction: the snapshot compares group `a` minus group `b`; the app tells the story from the
reference group to the situation in the "When ..." clause (see `bridge_view`).
"""
from __future__ import annotations

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from fearless_playbook.constants import MIN_N, MIN_SERIES, OUTCOMES, STRONG_N
from fearless_playbook.metrics.bridge import LOW_DENIAL_MAX

NO_DATA = "Not enough data"
MINUS = "\u2212"

# How each outcome is shown: a rate (share of games), seconds, or a lead at 15:00.
OUTCOME_KIND = {"first_drake": "rate", "first_drake_time": "seconds", "first_tower": "rate",
                "first_tower_time": "seconds", "kills_lead_15": "kills", "towers_lead_15": "towers",
                "gold_lead_15": "gold", "game_length": "seconds", "win_rate": "rate"}
OUTCOME_TEXT = {"first_drake": "how often they take the first drake",
                "first_drake_time": "the median time to their first drake",
                "first_tower": "how often they take the first tower",
                "first_tower_time": "the median time to their first tower",
                "kills_lead_15": "their median kill lead at 15:00",
                "towers_lead_15": "their median tower lead at 15:00",
                "gold_lead_15": "their median gold lead at the first recorded state at or after 15:00",
                "game_length": "the median game length",
                "win_rate": "their win rate"}
CAPTIONS = {"rate": "of games", "seconds": "min:sec", "kills": "kill lead at 15:00",
            "towers": "tower lead at 15:00", "gold": "gold lead at 15:00", "grubs": "per game"}
BADGES = {"strong": "Strong", "suggestive": "Suggestive", "no_clear_difference": "No clear difference",
          "not_enough_data": NO_DATA}

assert set(OUTCOME_KIND) == set(OUTCOMES) == set(OUTCOME_TEXT), "outcome maps must cover OUTCOMES"

BRIDGE_KEYS = ("denial", "game_number", "side")
# One section per condition: key, title, intro (what the condition is, which group is the reference),
# the two group-size fields of the snapshot and the two group names (reference group first).
BRIDGE_SECTIONS = (
    ("denial", "Denial: usual picks already locked",
     "A usual pick is one of the team's 10 most-picked champions in this window. In a Fearless series a "
     "champion played in an earlier game is locked for both teams. Low denial means 0 or 1 usual picks are "
     f"locked; high denial means {LOW_DENIAL_MAX + 1} or more. Game 1 is left out (nothing is locked yet). "
     "Low denial is the reference group.",
     ("low_n", "high_n"), ("Low denial", "High denial")),
    ("game_number", "Game 1 vs later games",
     "Compares the first game of a series with Game 2 and later, when the Fearless locks start to bite. "
     "Game 1 is the reference group.",
     ("game1_n", "later_n"), ("Game 1", "Game 2 or later")),
    ("side", "Blue side vs red side",
     "Blue side picks first in the draft; red side picks last. Blue side is the reference group.",
     ("blue_n", "red_n"), ("Blue side", "Red side")))
DENIAL_COUNT_KEYS = ("0", "1", "2", "3", "4+")
DRAFT_KEYS = ("bans_phase1", "bans_phase2", "picks_all", "picks_blue", "picks_red", "first_picks")
SIDES = ("All", "Blue", "Red")  # the pick table toggle
SIDE_KEYS = {"All": ("picks_all", "n_games"), "Blue": ("picks_blue", "n_games_blue"),
             "Red": ("picks_red", "n_games_red")}
PHASE_HELP = {1: "Ban round 1: the first bans, made before the sixth champion is picked.",
              2: "Ban round 2: the bans made after the first six champions are picked."}
PLAYER_CHAMPIONS = 5  # champions shown per player
FEARLESS_KEYS = ("usual_picks", "by_game")
MACRO_KEYS = ("first_drake", "first_herald", "first_tower", "first_kill", "grubs", "baron_first",
              "objective_priority", "game_length", "gold_lead_15", "kills_lead_15")
# One line is (label, value field, n field, kind). A first-objective card has a rate and a median time.
FIRST_LINES = ("Took it first", "value", "n", "rate"), ("Median time", "median_s", "n_median", "seconds")
MACRO_ROWS = (
    ("first_drake", "First drake", "Drake: a neutral monster; killing it gives the whole team lasting bonuses.",
     FIRST_LINES),
    ("first_herald", "First herald", "Herald: a neutral monster that helps the team smash towers early.",
     FIRST_LINES),
    ("first_tower", "First tower", "The first enemy tower the team destroyed in a game.", FIRST_LINES),
    ("first_kill", "First kill", "The first champion kill of a game.", FIRST_LINES)), (
    ("grubs", "Void grubs", "Small neutral monsters killed early; they help the team's attack on towers.",
     (("Average", "value", "n", "grubs"),)),
    ("baron_first", "Baron first",
     "Baron: the biggest neutral monster, taken late; a large power boost for the team that kills it.",
     (("Took it first", "value", "n", "rate"),)),
    ("objective_priority", "Objective priority",
     "By 15:00, compare who takes the first dragon, Rift Herald, Void Grubs and first tower. "
     "For each game, divide races this team wins by all decided races, then average the game shares. "
     "Ties and objectives not taken by then are excluded; n counts games with at least one decided race.",
     (("Average share", "value", "n", "rate"),)),
    ("game_length", "Game length", "How long a game lasts from start to finish.",
     (("Median", "median_s", "n", "seconds"),))), (
    ("gold_lead_15", "Gold lead at 15:00",
     "Team net worth minus the opponent's at the first recorded game state at or after 15:00; "
     "positive means the team has more gold.",
     (("Median lead", "median", "n", "gold"),)),
    ("kills_lead_15", "Kills lead at 15:00",
     "Extra champion kills at the 15-minute mark; positive means the team is ahead.",
     (("Median lead", "median", "n", "kills"),)))
FALLBACK_FIRST_GAME = 3  # the fallbacks table starts at Game 3
NO_NAME = "Name unknown"
NO_ROLE = "Role unclear"


def is_thin(n: int | None) -> bool:
    """True when the sample is too small to read as an insight (fewer than MIN_N games)."""
    return n is None or n < MIN_N


def thin_note() -> str:
    return f"Under {MIN_N} games: shown for reference, not as an insight."


def n_text(n: int) -> str:
    return f"in {n} game" + ("" if n == 1 else "s")


def games_text(n: int) -> str:
    return f"{n} game" + ("" if n == 1 else "s")


def series_text(n: int | None) -> str:
    """'9 series' ('1 series'); None means the snapshot was built before series counts existed."""
    return "series: rebuild the snapshot" if n is None else f"{n} series"


def overview_header(team_name: str | None, window_label: str, n_games: int, n_series: int | None) -> dict:
    """The overview header: team name, a facts line (games, series, window) and a thin-sample flag."""
    return {"title": team_name or "Unknown team",
            "facts": f"{games_text(n_games)} \u00b7 {series_text(n_series)} \u00b7 {window_label}",
            "thin": is_thin(n_games)}


def filter_note(team_name: str | None, window_label: str,
                league: str = "all", patch: str = "all") -> str:
    """Which filters are in force."""
    scope = "All leagues and patches."
    if league != "all":
        scope = f"League: {league} (all patches)."
    elif patch != "all":
        scope = f"Patch: {patch} (all leagues)."
    return f"Filters: team {team_name or 'Unknown team'}, {window_label.lower()}. {scope}"


def has_draft_tables(draft: dict | None) -> bool:
    """False for a snapshot built before the draft tables existed (the page then asks for a rebuild)."""
    return bool(draft) and all(key in draft for key in DRAFT_KEYS)


def draft_rows(rows: list[dict] | None) -> list[dict]:
    """Snapshot draft rows ({champion, count, n_games, rate}) with display text and a thin flag.

    A row is thin when its own n_games is under MIN_N, so it is greyed and never emphasised.
    """
    return [{"champion": row["champion"], "count": row["count"], "n_games": row["n_games"],
             "rate": row["rate"], "rate_text": format_value(row["rate"], "rate"),
             "count_text": f"{row['count']} of {row['n_games']}", "n_text": games_text(row["n_games"]),
             "thin": is_thin(row["n_games"])} for row in rows or []]


def has_fearless(block: dict | None) -> bool:
    """False for a snapshot built before the Fearless block existed (the page then asks for a rebuild)."""
    return bool(block) and all(key in block for key in FEARLESS_KEYS)


def hidden_note() -> str:
    return f"Fewer than {MIN_SERIES} series reached this game, so no value is shown."


def collapse_points(by_game: list[dict] | None) -> list[dict]:
    """One chart point per game number. A game number with no stored share is hidden (share None).

    The metric already hides a game number reached by fewer than MIN_SERIES series; this only reads it.
    """
    return [{"game_number": row["game_number"], "series_n": row["series_n"],
             "share": row["locked_share_of_usual"],
             "share_text": "" if row["locked_share_of_usual"] is None
             else format_value(row["locked_share_of_usual"], "rate"),
             "label": f"Game {row['game_number']}", "n_label": f"n = {series_text(row['series_n'])}",
             "hidden": row["locked_share_of_usual"] is None,
             "note": hidden_note() if row["locked_share_of_usual"] is None else ""}
            for row in by_game or []]


def fallback_sections(by_game: list[dict] | None, first_game: int = FALLBACK_FIRST_GAME) -> list[dict]:
    """Fallback rows per game number from `first_game` on. A hidden game number has no rows.

    An empty `rows` on a shown game number means no game had 2 or more usual picks locked.
    """
    return [{"game_number": row["game_number"], "series_n": row["series_n"],
             "hidden": row["top_fallbacks"] is None, "rows": draft_rows(row["top_fallbacks"])}
            for row in by_game or [] if row["game_number"] >= first_game]


def has_macro(block: dict | None) -> bool:
    """False for a snapshot missing a required macro metric (the page then asks for a rebuild)."""
    return bool(block) and all(key in block for key in MACRO_KEYS)


def baseline_note(league: str = "all", patch: str = "all") -> str:
    if league != "all":
        return (f"League baseline: all teams in {league} (all patches). "
                "It does not change with the window.")
    if patch != "all":
        return (f"League baseline: all teams on patch {patch} (all leagues). "
                "It does not change with the window.")
    return ("League: all teams and all games in the snapshot. It does not change with the window, "
            "so a short window is compared with the full league record.")


def no_baseline_note() -> str:
    return "This snapshot has no league baseline, so the team's numbers are shown on their own."


def median_note() -> str:
    return (f"A median time needs {MIN_N} games where the team was first, so short windows often show "
            f"'{NO_DATA}' for the time.")


def _macro_line(label: str, field: str, n_field: str, kind: str, team: dict, league: dict) -> dict:
    """One number on a card. Thin when its own n is under MIN_N or the snapshot stored no value (a null
    median). A thin value shows no league baseline; a missing league value shows none either."""
    value, n = team.get(field), int(team.get(n_field) or 0)
    thin = value is None or is_thin(n)
    baseline = league.get(field)
    return {"label": label, "kind": kind, "value": value, "n": n, "baseline": baseline,
            "value_text": format_value(value, kind), "n_text": n_text(n),
            "baseline_text": None if thin or baseline is None else format_value(baseline, kind),
            "thin": thin}


def macro_cards(team: dict, league: dict | None) -> list[list[dict]]:
    """Three rows of macro cards (4, 4 and 2 cards) from team and league macro blocks.

    A card is {title, help, lines}; see `_macro_line`. `league` may be None or empty: no baselines.
    """
    league = league or {}
    return [[{"title": title, "help": help_text,
              "lines": [_macro_line(*line, team[key], league.get(key) or {}) for line in lines]}
             for key, title, help_text, lines in row] for row in MACRO_ROWS]


def has_bridge(block: dict | None) -> bool:
    """False for a snapshot built before the bridge block existed (the page then asks for a rebuild)."""
    return bool(block) and all(isinstance(block.get(key), dict) and "results" in block[key]
                               for key in BRIDGE_KEYS)


def bridge_sections(bridge: dict) -> list[dict]:
    """The three condition sections in page order (denial first). `all_thin` is true when every result
    is `not_enough_data`; `group_text` states both group sizes either way."""
    sections = []
    for key, title, intro, (size_a, size_b), (name_a, name_b) in BRIDGE_SECTIONS:
        block = bridge[key]
        results = block["results"]
        sections.append({
            "key": key, "title": title, "intro": intro, "results": results,
            "group_text": f"{name_a}: {games_text(block.get(size_a) or 0)}; "
                          f"{name_b}: {games_text(block.get(size_b) or 0)}.",
            "all_thin": all(r["label"] == "not_enough_data" for r in results)})
    return sections


def all_thin_note(section: dict) -> str:
    """The one notice that replaces nine identical cards when no result in a section can be read."""
    return f"{NO_DATA} to compare: each group needs at least {MIN_N} games. {section['group_text']}"


def denial_count_rows(counts: dict | None) -> list[dict]:
    """Games per denial count (0, 1, 2, 3, 4+). A count under MIN_N games is thin (greyed); a missing key
    counts as 0 games. The table shows how large the low and high groups are."""
    counts = counts or {}
    return [{"count": key, "n_games": int(counts.get(key) or 0), "n_text": games_text(int(counts.get(key) or 0)),
             "thin": is_thin(int(counts.get(key) or 0))} for key in DENIAL_COUNT_KEYS]


def exploratory_cards(champions: list[dict] | None) -> dict:
    """Champion cards that can be read (label is not `not_enough_data`), sorted by champion then OUTCOMES
    order, and how many were hidden for thin data."""
    cards = champions or []
    shown = [card for card in cards if card["label"] != "not_enough_data"]
    shown.sort(key=lambda card: (card["champion"], OUTCOMES.index(card["outcome"])))
    return {"shown": shown, "hidden_count": len(cards) - len(shown)}


def comparisons_note(n_comparisons: int | None) -> str:
    """Plain-language chance warning: with many comparisons some differences appear by chance."""
    count = f"{n_comparisons} comparisons" if n_comparisons else "many comparisons"
    return (f"This page makes {count} for this team and window. With that many, some differences will "
            "appear by chance alone, so treat single results with care.")


def direction_note() -> str:
    return ("Each card reads from the reference group to the other group (low to high denial, Game 1 to "
            "Game 2 or later, blue to red). The league change is the same split over all teams.")


def exploratory_note(hidden_count: int) -> str:
    hidden = f" Hidden for thin data (a side has under {MIN_N} games): {hidden_count}." if hidden_count else ""
    return (f"Exploratory: single-champion splits are many small comparisons, so some will be chance.{hidden} "
            "There is no league comparison for single-champion splits.")


def usual_pick_rows(block: dict) -> list[dict]:
    return draft_rows(block.get("usual_picks"))


def excluded_text(block: dict) -> str:
    """Games and series dropped by the gap rule, or an empty string when none were."""
    games = int(block.get("excluded_games") or 0)
    if not games:
        return ""
    series = int(block.get("excluded_series") or 0)
    return (f"{games_text(games)} in {series} series left out: games after a missing game number "
            "are excluded.")


def side_rows(draft: dict, side: str) -> list[dict]:
    """The pick rows of one side toggle value ('All', 'Blue' or 'Red'); empty when the table is missing."""
    return draft_rows(draft.get(SIDE_KEYS[side][0]))


def side_games(draft: dict, side: str) -> int:
    """Games behind the side's pick rates: all games, or the games played on that side."""
    return int(draft.get(SIDE_KEYS[side][1]) or 0)


def phase_help(phase: int) -> str:
    return PHASE_HELP[phase]


def role_text(role: str | None) -> str:
    """'Top', 'Jungle', ...; a player without a usable role is shown as 'Role unclear'."""
    return role.capitalize() if role else NO_ROLE


def player_rows(players: list[dict] | None) -> list[dict]:
    """One display row per player: name, role text, games, thin flag and the top champions with counts."""
    return [{"name": player.get("player_name") or NO_NAME, "role": role_text(player.get("role")),
             "n_games": player["n_games"], "n_text": games_text(player["n_games"]),
             "thin": is_thin(player["n_games"]),
             "champions": ", ".join(f"{row['champion']} ({row['count']})"
                                    for row in player["champions"][:PLAYER_CHAMPIONS]) or "no champion data"}
            for player in players or []]


def _signed(text: str, value: float) -> str:
    if value > 0:
        return "+" + text
    return MINUS + text if value < 0 else text


def _clock(seconds: float) -> str:
    total = int(round(abs(seconds)))
    return f"{total // 60}:{total % 60:02d}"


def _plain(value: float) -> str:
    return f"{abs(value):.1f}".removesuffix(".0")


def format_value(value: float | None, kind: str) -> str:
    """A value as the coach reads it: 62%, 7:30, +2 kills, +1,250 gold. None gives 'Not enough data'.

    A kind that is not one of rate, seconds, kills, towers, gold, grubs is shown as a plain number plus
    the kind. Grubs show one decimal (2.1 grubs).
    """
    if value is None:
        return NO_DATA
    if kind == "rate":
        return f"{value * 100:.0f}%"
    if kind == "grubs":
        return f"{value:.1f} grubs"
    if kind == "seconds":
        return _signed(_clock(value), value) if value < 0 else _clock(value)
    if kind in ("kills", "towers"):
        return _signed(_plain(value), round(value, 1)) + f" {kind}"
    if kind == "gold":
        return _signed(f"{abs(value):,.0f}", round(value)) + " gold"
    return f"{value:g} {kind}".strip()


def format_change(value: float | None, kind: str) -> str:
    """A signed difference: +12 pts (rates), +0:25 (times), +1 kills. None gives 'Not enough data'."""
    if value is None:
        return NO_DATA
    if kind == "rate":
        return _signed(f"{abs(value) * 100:.0f}", round(value * 100)) + " pts"
    if kind == "seconds":
        return _signed(_clock(value), round(value))
    return format_value(value, kind)


def format_interval(low: float | None, high: float | None, kind: str) -> str:
    if low is None or high is None:
        return "no interval"
    return f"95% interval {format_change(low, kind)} to {format_change(high, kind)}"


def badge_key(label: str, n_a: int | None = None, n_b: int | None = None,
              ci_low: float | None = None, ci_high: float | None = None) -> str:
    """strong, suggestive, no_clear_difference or not_enough_data. The label is never recomputed.

    A `suggestive` label with at least STRONG_N games on each side and an interval that includes
    zero is shown as `no_clear_difference` (ARCHITECTURE.md label rule). A missing interval does not.
    """
    if label == "suggestive" and n_a is not None and n_b is not None \
            and n_a >= STRONG_N and n_b >= STRONG_N \
            and ci_low is not None and ci_high is not None and ci_low <= 0 <= ci_high:
        return "no_clear_difference"
    return label if label in BADGES else "not_enough_data"


def badge_text(key: str) -> str:
    return BADGES[key]


def badge_tooltip(key: str) -> str:
    return {"strong": f"At least {STRONG_N} games on each side and the 95% interval excludes zero. "
                      "An association, not a cause.",
            "suggestive": f"At least {MIN_N} games on each side, but not enough to call it strong: "
                          f"fewer than {STRONG_N} games on a side, or an interval that includes zero.",
            "no_clear_difference": f"At least {STRONG_N} games on each side, and the interval includes zero: "
                                   "the data show no clear difference.",
            "not_enough_data": f"Fewer than {MIN_N} games on a side, so no claim is made."}[key]


def outcome_text(outcome: str) -> str:
    return OUTCOME_TEXT[outcome]


def condition_text(condition: str, champion: str | None = None) -> str:
    """The "When ..." clause: the situation that group `b` is in (group `a` for a champion card)."""
    texts = {"denial": f"{LOW_DENIAL_MAX + 1} or more of their usual picks are locked",
             "game_number": "the series reaches Game 2 or later",
             "side": "they play red side",
             "champion": f"they pick {champion}"}
    return texts[condition]


def bridge_view(result: dict) -> dict:
    """A bridge result told from the reference group to the "When ..." group.

    The snapshot stores a minus b. Denial: low minus high; Game 1 minus Game 2+; blue minus red, so the
    story runs a to b and the change is b minus a (the signs are flipped). A champion card is with minus
    without, so it runs b to a and the signs are kept. `league_change` is the same for the league.
    """
    forward = result["condition"] != "champion"
    sign = -1 if forward else 1
    flip = (lambda x: None if x is None else sign * x)
    low, high = flip(result["ci_low"]), flip(result["ci_high"])
    if forward:
        low, high = high, low  # negating swaps which bound is the lower one
    start, end = ("a", "b") if forward else ("b", "a")
    return {"from_value": result[f"value_{start}"], "to_value": result[f"value_{end}"],
            "n_from": result[f"n_{start}"], "n_to": result[f"n_{end}"],
            "change": flip(result["diff"]), "ci_low": low, "ci_high": high,
            "league_change": flip(result.get("league_diff")),
            "condition": condition_text(result["condition"], result.get("champion"))}


def bridge_sentence(result: dict) -> str:
    """'When [condition], [outcome] moves from X to Y (n = a vs b)'; counts only when a side is thin.

    n is shown in the order of the sentence (from-group first). With fewer than MIN_N games on a side
    the result has no values, so only the counts are given and no claim.
    """
    view = bridge_view(result)
    counts = f"n = {view['n_from']} vs {view['n_to']}"
    if result["label"] == "not_enough_data" or view["from_value"] is None or view["to_value"] is None:
        return (f"When {view['condition']}: {NO_DATA.lower()} to compare {outcome_text(result['outcome'])} "
                f"({counts}; each side needs at least {MIN_N} games).")
    kind = OUTCOME_KIND[result["outcome"]]
    return (f"When {view['condition']}, {outcome_text(result['outcome'])} moves from "
            f"{format_value(view['from_value'], kind)} to {format_value(view['to_value'], kind)} ({counts}).")
