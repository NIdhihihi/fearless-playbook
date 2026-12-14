"""Tiny invented feed with the same shape as the real one (no licensed data)."""
from __future__ import annotations

import json
from pathlib import Path

import zstandard

GAME = "game-uuid-1"


def _state(clock: int, game_seq: int = 1) -> dict:
    return {"id": "S1", "games": [{"id": GAME, "sequenceNumber": game_seq,
                                    "clock": {"type": "gameClock", "currentSeconds": clock}}]}


def team_state(clock: int, t1: float | None, t2: float | None, game_seq: int = 1) -> dict:
    """Invented series state with team-level netWorth (None = field absent) and a player decoy."""
    teams = [{"id": team, "players": [{"id": f"{team}-p", "netWorth": 111}],
              **({} if value is None else {"netWorth": value})}
             for team, value in (("T1", t1), ("T2", t2))]
    state = _state(clock, game_seq)
    state["games"][0]["teams"] = teams
    return state


def _player_event(t: str, clock: int, player: str, team: str, target: str = "x") -> dict:
    return {"type": t, "actor": {"type": "player", "id": player, "state": {
                "teamId": team, "side": "blue", "game": {"netWorth": 4000, "position": {"x": 1.0, "y": 2.0}}}},
            "target": {"id": target}, "seriesState": _state(clock)}


def _draft(t: str, seq: int, kind: str, team: str, champ: str) -> dict:
    return {"type": t, "seriesStateDelta": {"games": [{"id": GAME, "draftActions": [
        {"sequenceNumber": seq, "type": kind, "drafter": {"id": team},
         "draftable": {"name": champ}}]}]}}


def _player(player: str, champion: str) -> dict:
    return {"id": player, "character": {"name": champion}}


def write_feed(path: Path) -> None:
    envs = [
        {"sequenceNumber": 1, "events": [
            _draft("team-banned-character", 1, "ban", "T1", "Tristana"),
            _draft("team-picked-character", 7, "pick", "T2", "Yone")]},
        # the same dragon arrives as a generic and a typed event: must count once
        {"sequenceNumber": 2, "events": [
            _player_event("player-completed-slayDragon", 713, "p1", "T1"),
            _player_event("player-completed-slayOceanDrake", 713, "p1", "T1")]},
        {"sequenceNumber": 3, "events": [
            _player_event("player-destroyed-tower", 900, "p2", "T2", "red-turret-top-1"),
            _player_event("player-killed-player", 300, "p3", "T1")]},
        {"sequenceNumber": 4, "events": [
            {"type": "series-ended-game", "seriesState": {"games": [
                {"id": GAME, "sequenceNumber": 1, "finished": True,
                 "clock": {"currentSeconds": 1886},
                 "teams": [{"id": "T1", "players": [_player("p1", "Vi"), _player("p3", "Azir")]},
                           {"id": "T2", "players": [_player("p2", "Ornn"), {"id": "p9"}]}]}]}}]},
        # a duplicated draft action must not double count
        {"sequenceNumber": 5, "events": [
            _draft("team-banned-character", 1, "ban", "T1", "Tristana")]},
        # team gold on envelopes without events: 590 is too early, 610/905/1210 are the first at
        # or after each mark, and the repeats must be ignored
        {"sequenceNumber": 6, "seriesState": team_state(590, 5000, 4800)},
        {"sequenceNumber": 7, "seriesState": team_state(610, 6000, 5500)},
        {"sequenceNumber": 8, "seriesState": team_state(620, 6100, 5600)},
        {"sequenceNumber": 9, "seriesState": team_state(905, 9000, 10000)},
        {"sequenceNumber": 10, "seriesState": team_state(1210, 15000, 14000)},
    ]
    with zstandard.open(path, "wt", encoding="utf-8") as fh:
        for env in envs:
            fh.write(json.dumps(env) + "\n")
