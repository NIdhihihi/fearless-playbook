import duckdb
import pandas as pd

from fearless_playbook.checks import check_roles_verified, jungle_shares, top_champions_by_slot


def _roles(verified: dict[str, object]) -> pd.DataFrame:
    """Invented roles frame: 5 rows per game-team, one game-team per key (value True/False/None)."""
    rows = [{"game_id": g, "team_id": "T1", "slot": s, "player_id": f"{g}-{s}", "jungle_verified": v}
            for g, v in verified.items() for s in range(5)]
    roles = pd.DataFrame(rows)
    roles["jungle_verified"] = roles["jungle_verified"].astype("boolean")
    return roles


def test_jungle_shares_counts_game_teams_not_rows():
    roles = _roles({"a": True, "b": True, "c": False, "d": None})
    shares = jungle_shares(roles).set_index("jungle_verified")
    assert shares["game_teams"].to_dict() == {"True": 2, "False": 1, "null": 1}
    assert shares["pct"].to_dict() == {"True": 50.0, "False": 25.0, "null": 25.0}


def test_jungle_shares_empty_frame_has_zero_rows_for_each_label():
    empty = pd.DataFrame({"game_id": [], "team_id": [], "jungle_verified": pd.array([], dtype="boolean")})
    shares = jungle_shares(empty)
    assert shares["game_teams"].tolist() == [0, 0, 0]


def test_top_champions_by_slot_limits_sorts_and_skips_missing():
    roles = pd.DataFrame({
        "slot": [1, 1, 1, 1, 1, 1, 2, 2],
        "champion": ["Vi", "Vi", "Zac", "Zac", "Elise", None, "Azir", "Ahri"]})
    top = top_champions_by_slot(roles, n=2)
    slot_1 = top[top["slot"] == 1]
    assert slot_1["champion"].tolist() == ["Vi", "Zac"]  # tie on 2 picks broken by name; Elise cut
    assert slot_1["picks"].tolist() == [2, 2]
    assert top[top["slot"] == 2]["champion"].tolist() == ["Ahri", "Azir"]  # tie on 1 pick, by name
    assert top.groupby("slot").size().max() <= 2


def test_check_8_prints_a_rebuild_message_without_roles_table(capsys):
    con = duckdb.connect(":memory:")
    check_roles_verified(con)
    assert "rebuild" in capsys.readouterr().out


def test_check_8_prints_shares_and_champions(capsys):
    roles = _roles({"a": True, "b": None})
    roles["champion"] = ["Ornn", "Vi", "Azir", "Ezreal", "Rell"] * 2
    con = duckdb.connect(":memory:")
    con.register("roles_df", roles)
    con.execute("create table roles as select * from roles_df")
    check_roles_verified(con)
    out = capsys.readouterr().out
    assert "game-teams: 2" in out and "10 of 10" in out
    assert "slot 1 (jungle)" in out and "Vi" in out
