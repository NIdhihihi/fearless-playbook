"""D4 Anti-strat ban ranking: explicit priority score for unlocked opponent comfort picks.

Combines how often the opponent picks a champion (`pick_rate`) with how often they prioritize
it as their very first pick (`first_pick_share`), excluding champions already locked under
hard Fearless Draft. Pure function; zero extra dependencies.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

FIRST_PICK_WEIGHT = 0.5  # explicit, coach-readable weight on first-pick priority


def _clean_name(value: object) -> str:
    return str(value).strip() if value is not None else ""


def rank_anti_strat_bans(
    usual_picks: Sequence[Mapping[str, Any]],
    first_picks: Sequence[Mapping[str, Any]] | None = None,
    locked: Iterable[str] = (),
    first_pick_weight: float = FIRST_PICK_WEIGHT,
) -> list[dict[str, Any]]:
    """Rank unlocked usual picks by `pick_rate + first_pick_weight * first_pick_share`.

    Returns rows sorted by score descending, then count descending, then champion name.
    Each row carries `n_games` and `first_pick_n_games` so thin samples stay flagged.
    """
    locked_set = {_clean_name(name) for name in locked if _clean_name(name)}
    fp_map: dict[str, Mapping[str, Any]] = {}
    for row in first_picks or ():
        name = _clean_name(row.get("champion"))
        if name:
            fp_map[name] = row

    ranked: list[dict[str, Any]] = []
    for row in usual_picks:
        name = _clean_name(row.get("champion"))
        if not name or name in locked_set:
            continue
        pick_rate = float(row.get("rate") or 0.0)
        count = int(row.get("count") or 0)
        n_games = int(row.get("n_games") or 0)
        fp_row = fp_map.get(name)
        fp_share = float(fp_row.get("rate") or 0.0) if fp_row else 0.0
        fp_n = int(fp_row.get("n_games") or 0) if fp_row else n_games
        score = pick_rate + first_pick_weight * fp_share
        ranked.append({
            "champion": name,
            "count": count,
            "n_games": n_games,
            "pick_rate": pick_rate,
            "first_pick_share": fp_share,
            "first_pick_n_games": fp_n,
            "first_pick_weight": first_pick_weight,
            "score": score,
        })

    ranked.sort(key=lambda r: (-r["score"], -r["count"], r["champion"]))
    return ranked
