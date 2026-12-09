from fearless_playbook.extract import current_game, parse_feed
from synth import GAME, write_feed


def test_current_game_picks_highest_sequence():
    state = {"games": [
        {"id": "a", "sequenceNumber": 1, "clock": {"currentSeconds": 1800}},
        {"id": "b", "sequenceNumber": 2, "clock": {"currentSeconds": 95}}]}
    assert current_game(state) == ("b", 95)
    assert current_game(None) == (None, None)


def test_parse_feed(tmp_path):
    f = tmp_path / "feed.jsonl.zst"
    write_feed(f)
    drafts, events, lengths = parse_feed(f, "S1")

    assert len(drafts) == 2  # duplicate ban collapsed
    assert {d["champion"] for d in drafts} == {"Tristana", "Yone"}

    dragons = [e for e in events if e["kind"] == "dragon"]
    assert len(dragons) == 1  # generic + typed event merged
    assert dragons[0]["subtype"] == "OceanDrake"
    assert dragons[0]["clock_s"] == 713 and dragons[0]["team_id"] == "T1"

    kinds = sorted(e["kind"] for e in events)
    assert kinds == ["dragon", "kill", "tower"]
    assert lengths == {GAME: 1886}
