"""Making a team on the server: who is picked, what stays as it was, and a team in a file."""

import pytest

from rugby_sim.models.position import Position
from rugby_sim.webapp_state import _PLAYER_BY_ID, _TEAMS, _player_json, _register
from tests.app_client import get, ids, post
from tests.small_season import make_pool


@pytest.fixture
def pool():
    """Forty-five people."""
    players = make_pool("Pool", 3)
    _register(players)
    return [_player_json(player) for player in players]


def _pick(pool, **kept) -> dict:
    return post("/api/team/pick", player_ids=ids(pool), **kept)


def _everybody(picked) -> list:
    return [*picked["slots"].values(), *picked["bench"]]


def test_a_matchday_squad_is_picked(pool):
    picked = _pick(pool)
    assert set(picked["slots"]) == {position.value for position in Position} and len(picked["bench"]) == 8
    assert len(set(_everybody(picked))) == 23 and picked["captain"] in picked["slots"].values()


def test_whoever_has_been_chosen_already_stays(pool):
    worst = {position: min((p for p in pool if p["natural_position"] == position), key=lambda p: p["natural_fit"])["id"]
             for position in ("Hooker", "Fly-half", "Fullback")}
    kept = {position: worst[position] for position in ("Hooker", "Fly-half")}
    picked = _pick(pool, slots=kept, bench=[worst["Fullback"]], captain=worst["Hooker"])
    assert kept.items() <= picked["slots"].items()
    assert worst["Fullback"] in picked["bench"] and picked["captain"] == worst["Hooker"]
    assert len(set(_everybody(picked))) == 23


def test_for_a_competition_there_is_a_second_man_for_every_shirt(pool):
    chosen = [min((p for p in pool if p["natural_position"] == position), key=lambda p: p["natural_fit"])["id"] for position in ("Hooker", "Fly-half")]
    picked = _pick(pool, reserves=chosen)
    assert picked["reserves"][:2] == chosen and len(picked["reserves"]) == 15
    assert len({*_everybody(picked), *picked["reserves"]}) == 38
    assert _pick(pool)["reserves"] == []  # nobody has asked for them


def test_a_team_goes_by_its_code(pool):
    team = post("/api/team", name="My side", code="IRE", **_pick(pool))
    assert team["problems"] == []
    assert (_TEAMS[team["team_id"]].name, _TEAMS[team["team_id"]].short_code) == ("My side", "IRE")


def test_it_is_said_why_a_team_cannot_play(pool):
    picked = _pick(pool)
    del picked["slots"]["Hooker"]
    problems = post("/api/team", name="My side", **picked)["problems"]
    assert problems and any("Hooker" in problem for problem in problems)


def test_the_same_person_of_two_seasons_is_not_picked_twice(pool):
    again = make_pool("Pool", 3)
    _register(again)
    picked = _pick(pool)
    hooker = _PLAYER_BY_ID[picked["slots"]["Hooker"]]
    double = next(player for player in again if player.name == hooker.name)
    picked["bench"][0] = _player_json(double)["id"]
    assert f"more than once in this squad: {hooker.name}" in post("/api/team", status=400, name="My side", **picked)["error"]


def test_somebody_the_running_game_does_not_know_is_left_out(pool):
    picked = _pick(pool)
    picked["bench"][0] = -1
    team = post("/api/team", name="My side", **picked)
    assert len(_TEAMS[team["team_id"]].lineup.bench) == 7


@pytest.mark.parametrize("name", ["", "   ", "<b>bold</b>", "x" * 200])
def test_a_name_has_to_be_plain_text(pool, name):
    assert "name" in post("/api/team", status=400, name=name, **_pick(pool))["error"]


def test_how_good_somebody_is_everywhere_in_the_order_of_the_shirts(pool):
    player = _PLAYER_BY_ID[pool[0]["id"]]
    fits = post("/api/fits", player_ids=[pool[0]["id"], pool[1]["id"], -1])
    assert set(fits) == {str(pool[0]["id"]), str(pool[1]["id"])}
    assert fits[str(pool[0]["id"])] == [round(player.rating_at(position), 1) for position in Position]


def test_a_team_in_a_file_comes_back_as_it_was(pool):
    picked = _pick(pool)
    team = post("/api/team", name="My side", **picked)["team_id"]
    back = post("/api/team/import", **get(f"/api/team/{team}/export"))
    names = {player["id"]: player["name"] for player in pool}
    names_back = {player["id"]: player["name"] for player in back["pool"]}
    assert back["name"] == "My side"
    assert {position: names_back[one] for position, one in back["slots"].items()} == {
        position: names[one] for position, one in picked["slots"].items()}
    assert [names_back[one] for one in back["bench"]] == [names[one] for one in picked["bench"]]
    assert names_back[back["captain"]] == names[picked["captain"]]
    assert "unknown team_id" in get("/api/team/t0/export", status=404)["error"]


def test_a_file_that_is_no_team_is_refused():
    assert post("/api/team/import", status=400, name="Nothing")["error"]
