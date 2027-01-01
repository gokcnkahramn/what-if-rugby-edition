"""A tournament on the server: what can be played, who takes part, and how it goes on from
one of the user's matches to the next."""

import random

import pytest

from rugby_sim.match_sessions import SESSIONS
from rugby_sim.models.position import Position
from rugby_sim.tournament.world_cup_2027 import POOLS_2027
from rugby_sim.webapp_state import _player_json, _register, _register_team
from tests.app_client import delete, get, ids, play_my_fixture, play_through, post
from tests.squads import make_player, make_squad

SIX_NATIONS = {"type": "real", "key": "six_nations", "season": "2026"}
WORLD_CUP = {"type": "world_cup_2027"}
KNOCKOUT = ("Round of 16", "Quarter-final", "Semi-final", "Final")


def _squad(name: str, level: float) -> list:
    """The ids of thirty made-up players."""
    rng = random.Random(name)
    players = [make_player(f"{name} {position.value} {number}", position, rng, level) for number in range(2) for position in Position]
    _register(players)
    return [_player_json(player)["id"] for player in players]


def _start(teams, my_team=None, strong=None, **setup) -> dict:
    return post("/api/tournament/start", my_team=my_team, seed=4, **setup,
                squad_player_ids={name: _squad(name, 88 if name == strong else 55) for name in teams})


def _names(pools: dict) -> list:
    return [name for pool in pools.values() for name in pool]


# -- what can be played ----------------------------------------------------------------

def test_every_edition_knows_who_takes_part():
    competitions = get("/api/tournament/competitions")
    assert {competition["kind"] for competition in competitions} == {"nation", "club"}
    for competition in competitions:
        years = [edition["year"] for edition in competition["editions"]]
        assert years == sorted(set(years), reverse=True) and years, competition["code"]
        for edition in competition["editions"]:
            teams = _names(get("/api/tournament/entrants", **edition["setup"])["pools"])
            assert len(teams) == len(set(teams)) >= 3, edition


@pytest.mark.parametrize("setup, team, somebody", [
    (SIX_NATIONS, "Ireland", "Caelan Doris"),
    ({"type": "historical_world_cup", "year": 2003}, "England", "Jonny Wilkinson"),
    ({"type": "historical_six_nations", "year": 2003}, "France", "Fabien Galthié"),
    ({"type": "real_club", "league": "top14", "season": "2025"}, "Stade Toulousain", "Antoine Dupont"),
])
def test_a_team_picks_from_the_players_of_that_year(setup, team, somebody):
    assert team in _names(get("/api/tournament/entrants", **setup)["pools"])
    assert somebody in [player["name"] for player in get("/api/tournament/squad", team=team, **setup)]


# -- one with a table --------------------------------------------------------------------

@pytest.fixture(scope="module")
def six_nations():
    """Where it stands at each of Ireland's matches, and at the end."""
    teams = _names(get("/api/tournament/entrants", **SIX_NATIONS)["pools"])
    return play_through("tournament", _start(teams, "Ireland", **SIX_NATIONS))


def test_it_stops_at_each_of_my_matches(six_nations):
    *stops, end = six_nations
    assert [state["now"]["stage"] for state in stops] == [f"Round {number} of 5" for number in range(1, 6)]
    for state in stops:
        fixture = state["fixture"]
        mine = [side for side in ("home", "away") if fixture[side] == "Ireland"]
        assert len(mine) == 1 and list(SESSIONS[fixture["match"]].setup.managed_sides) == mine
        assert fixture["at_home"] == fixture["home"]
        assert (state["status"], state["title"], state["code"], state["year"]) == ("paused", "Six Nations 2026", "six_nations", "2026")
    assert end["status"] == "finished" and end["fixture"] is None


def test_the_table_is_right_at_every_stop(six_nations):
    for state in six_nations:
        table, results = state["now"]["standings"], state["now"]["results"]
        assert sum(row["played"] for row in table) == 2 * len(results)
        assert sum(row["points_diff"] for row in table) == 0
        assert [row["table_points"] for row in table] == sorted((row["table_points"] for row in table), reverse=True)
    assert len(results) == 15 and [row["played"] for row in table] == [5] * 6


def test_every_result_leads_to_its_report(six_nations):
    for result in six_nations[-1]["now"]["results"][:4]:
        report = get(f"/api/match/{result['match']}/report")
        assert [report["home"]["name"], report["away"]["name"]] == [result["home"], result["away"]]
        assert [report["score"]["home"], report["score"]["away"]] == result["score"]
    assert "gone" in get("/api/match/m0/report", status=404)["error"]


def test_the_best_players_are_listed(six_nations):
    now = six_nations[-1]["now"]
    assert [row["points"] for row in now["scorers"]] == sorted((row["points"] for row in now["scorers"]), reverse=True)
    assert [row["rating"] for row in now["rated"]] == sorted((row["rating"] for row in now["rated"]), reverse=True)
    assert [row["position"] for row in now["best_team"]] == [position.value for position in Position]
    assert now["best_player"]["name"] in [row["name"] for row in now["best_team"]]
    assert {row["team"] for row in now["teams"]} == {row["team"] for row in now["standings"]}


def test_the_world_ranking_moves_with_the_results(six_nations):
    first, last = six_nations[0]["now"]["ranking"], six_nations[-1]["now"]["ranking"]
    changed = {row["team"] for row in last if row["change"]}
    assert "Ireland" in changed and "New Zealand" not in changed
    assert {row["team"] for row in first} == {row["team"] for row in last} >= {"Ireland", "New Zealand", "Japan"}
    assert not six_nations[-1]["now"]["ranking_starts_level"]


def test_the_page_can_ask_again_where_it_stands(six_nations):
    end = six_nations[-1]
    assert get(f"/api/tournament/{end['id']}") == end


# -- one with a knockout -----------------------------------------------------------------

@pytest.fixture(scope="module")
def world_cup():
    """The strongest team by far is mine, so there is a stop in every round."""
    return play_through("tournament", _start(_names(POOLS_2027), "Fiji", strong="Fiji", **WORLD_CUP))


def test_the_stage_is_always_that_of_the_match_to_come(world_cup):
    *stops, end = world_cup
    stages = [state["now"]["stage"] for state in stops]
    assert stages == [*(f"Matchday {number} of 3" for number in range(1, 4)), *KNOCKOUT]
    assert end["now"]["champion"] == "Fiji" and {state["now"]["champion"] for state in stops} == {None}


def test_only_the_hosts_of_a_world_cup_are_at_home(world_cup):
    for state in world_cup[:-1]:
        fixture = state["fixture"]
        assert fixture["at_home"] == ("Australia" if "Australia" in (fixture["home"], fixture["away"]) else None)


def test_a_round_is_in_the_bracket_before_it_is_played(world_cup):
    for state, name in zip(world_cup[3:], KNOCKOUT):
        now, fixture = state["now"]["bracket"][-1], state["fixture"]
        assert now["stage"] == name and len(now["matches"]) == 2 ** (3 - KNOCKOUT.index(name))
        [mine] = [match for match in now["matches"] if (match["home"], match["away"]) == (fixture["home"], fixture["away"])]
        assert mine["match"] is mine["score"] is mine["winner"] is None
    for round_ in world_cup[-1]["now"]["bracket"]:
        assert all(match["match"] and match["winner"] for match in round_["matches"])


def test_the_pools_stay_apart(world_cup):
    for state in world_cup:
        assert {name: {row["team"] for row in table} for name, table in state["now"]["pools"].items()} == {
            f"Pool {letter}": set(teams) for letter, teams in POOLS_2027.items()}


# -- one of my own ---------------------------------------------------------------------------

def _saved_teams(*names) -> dict:
    return {name: _register_team(make_squad(name, number)) for number, name in enumerate(names)}


def test_a_tournament_of_saved_teams_without_one_of_mine_runs_to_its_end():
    names = ("Red", "Green", "Blue", "White")
    state = post("/api/tournament/start", type="custom", format="round_robin", title="Garden cup", seed=2,
                 team_ids=_saved_teams(*names), codes=dict(zip(names, ("WAL", "IRE", "SCO", "ENG"))))
    assert (state["status"], state["title"], state["code"], state["my_team"]) == ("finished", "Garden cup", "custom", None)
    assert state["setup"]["codes"]["Red"] == "WAL"
    assert len(state["now"]["results"]) == 6 and {row["team"] for row in state["now"]["standings"]} == set(names)
    assert state["now"]["ranking"] == []  # nobody's place in the world is at stake
    assert state["id"] not in [saved["id"] for saved in get("/api/saves")["saves"]]  # there is nothing to go on with


def test_a_running_tournament_is_listed_until_it_is_deleted():
    state = post("/api/tournament/start", type="custom", format="round_robin", title="Garden cup", my_team="Red", engine="spatial",
                 seed=2, team_ids=_saved_teams("Red", "Green", "Blue"))
    [saved] = [saved for saved in get("/api/saves")["saves"] if saved["id"] == state["id"]]
    assert (saved["title"], saved["mode"], saved["my_team"], saved["finished"]) == ("Red, Garden cup", "tournament", "Red", False)
    assert {saved["fixture"][side]["name"] for side in ("home", "away")} == {state["fixture"][side] for side in ("home", "away")}
    assert SESSIONS[state["fixture"]["match"]].engine == "spatial"

    left = delete(f"/api/saves/{state['id']}")["saves"]
    assert state["id"] not in [saved["id"] for saved in left]
    assert "is gone" in get(f"/api/tournament/{state['id']}", status=404)["error"]


def test_it_only_goes_on_after_my_match_is_over():
    state = post("/api/tournament/start", type="custom", format="round_robin", my_team="Red", seed=2,
                 team_ids=_saved_teams("Red", "Green"))
    address = f"/api/tournament/{state['id']}/resume"
    assert "hasn't finished yet" in post(address, status=400)["error"]
    assert play_my_fixture("tournament", state)["status"] == "finished"
    assert "no match waiting" in post(address, status=400)["error"]
    assert "is gone" in post("/api/tournament/ts0/resume", status=404)["error"]


@pytest.mark.parametrize("body, problem", [
    ({"type": "tiddlywinks"}, "unknown tournament type"),
    ({"type": "custom", "team_ids": {"Red": "t0"}}, "unknown team_id for Red"),
    ({"type": "custom", "squad_player_ids": {"Red": []}}, "no known players in the squad pool for Red"),
])
def test_what_it_cannot_start_with(body, problem):
    assert problem in post("/api/tournament/start", status=400, **body)["error"]
