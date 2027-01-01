"""The draft on the server: a pool, 23 picks each in turn, and three rounds of protecting
and poaching."""

import pytest

from rugby_sim.api_draft import DRAFT_ROSTER_TARGET, PROTECT_ROUNDS
from rugby_sim.models.position import Position
from rugby_sim.webapp_state import _TEAMS, _player_json, _register
from tests.app_client import get, ids, post
from tests.small_season import make_pool


@pytest.fixture
def pool():
    """Sixty people."""
    players = make_pool("Pool", 4)
    _register(players)
    return [_player_json(player) for player in players]


def _start(pool, seed=1) -> dict:
    return post("/api/draft/start", player_ids=ids(pool), seed=seed)


def _best(players, protected=()) -> dict:
    return max((p for p in players if p["id"] not in protected), key=lambda p: p["natural_fit"])


def _draft(pool, seed=1, choose=lambda players: players[0]) -> dict:
    state = _start(pool, seed)
    while state["phase"] == "drafting":
        mine = {"player_id": choose(state["remaining_pool"])["id"]} if state["turn"] == "human" else {}
        state = post(f"/api/draft/{state['id']}/pick", **mine)
    return state


def test_everybody_is_drafted_by_one_side_only(pool):
    state = _draft(pool)
    mine, theirs, left = ids(state["human_roster"]), ids(state["ai_roster"]), ids(state["remaining_pool"])
    assert len(mine) == len(theirs) == DRAFT_ROSTER_TARGET
    assert sorted(mine + theirs + left) == sorted(ids(pool))
    assert get(f"/api/draft/{state['id']}") == state


def test_the_coin_says_who_begins(pool):
    states = [_start(pool, seed) for seed in (*range(8), 0)]
    assert {state["first_picker"] for state in states} == {"human", "ai"}
    assert states[0]["first_picker"] == states[-1]["first_picker"]  # the same seed
    for state in states:
        assert state["turn"] == state["first_picker"]


def test_the_computer_takes_the_best_who_is_left(pool):
    state = next(state for state in map(lambda seed: _start(pool, seed), range(20)) if state["turn"] == "ai")
    best = _best(state["remaining_pool"])
    state = post(f"/api/draft/{state['id']}/pick")
    assert ids(state["ai_roster"]) == [best["id"]] and state["turn"] == "human"


def test_somebody_who_is_gone_cannot_be_picked(pool):
    state = _draft(pool)
    gone = state["ai_roster"][0]["id"]
    other = next(state for state in map(lambda seed: _start(pool, seed), range(20)) if state["turn"] == "human")
    after = post(f"/api/draft/{other['id']}/pick", player_id=gone)
    assert "isn't in the remaining" in post(f"/api/draft/{after['id']}/pick", status=400, player_id=gone)["error"]


def test_the_same_person_of_two_seasons_counts_once(pool):
    again = make_pool("Pool", 4)
    _register(again)
    state = post("/api/draft/start", player_ids=ids(pool) + [_player_json(player)["id"] for player in again])
    assert len(state["remaining_pool"]) == len(pool)


def test_two_squads_need_forty_six_people(pool):
    assert post("/api/draft/start", status=400, player_ids=ids(pool)[:45])["error"].startswith("only 45 different players")
    assert post("/api/draft/start", player_ids=ids(pool)[:46])["phase"] == "drafting"


def test_nobody_who_is_protected_changes_sides(pool):
    state = _draft(pool, choose=_best)
    address = f"/api/draft/{state['id']}/protect_round"
    for round_ in range(1, PROTECT_ROUNDS + 1):
        mine = _best(state["human_roster"], state["protected_human"])
        wanted = _best(state["ai_roster"], state["protected_ai"])  # the computer protects exactly this one
        state = post(address, protect_id=mine["id"], poach_id=wanted["id"])
        assert state["protect_round"] == round_
        assert mine["id"] in ids(state["human_roster"]) and wanted["id"] in ids(state["ai_roster"])
        assert f"{wanted['name']} is protected, you can't take him." in state["log"]
    assert set(state["protected_human"]) <= set(ids(state["human_roster"]))
    assert state["phase"] == "done"
    assert "not in the protect phase" in post(address, status=400)["error"]


def test_a_round_of_poaching_is_told_in_words(pool):
    state = _draft(pool, choose=_best)
    protect, take = state["human_roster"][-1], min(state["ai_roster"], key=lambda p: p["natural_fit"])
    loses = _best(state["human_roster"], [protect["id"]])
    keeps = _best(state["ai_roster"])
    state = post(f"/api/draft/{state['id']}/protect_round", protect_id=protect["id"], poach_id=take["id"])
    assert state["log"] == [
        f"You protect {protect['name']}.", f"The computer protects {keeps['name']}.",
        f"You take {take['name']} from the computer.", f"The computer takes {loses['name']} from you.",
    ]
    assert take["id"] in ids(state["human_roster"]) and loses["id"] in ids(state["ai_roster"])


def test_the_computer_names_a_complete_team_at_the_end(pool):
    state = _draft(pool)
    address = f"/api/draft/{state['id']}"
    post(f"{address}/finalize_ai", status=400)
    for _ in range(PROTECT_ROUNDS):
        state = post(f"{address}/protect_round")
    team = _TEAMS[post(f"{address}/finalize_ai")["team_id"]]
    assert set(team.lineup.starters) == set(Position) and team.lineup.validate() == []
    assert {player.name for player in team.lineup.matchday_squad()} <= {p["name"] for p in state["ai_roster"]}


def test_a_draft_nobody_knows():
    assert "is gone" in get("/api/draft/d0", status=404)["error"]
