"""The Draft Cup on the server: 23 places, five candidates for each, and four opponents one
after the other."""

import pytest

from rugby_sim import draft_cup
from rugby_sim.data.sources.venues import VENUES
from rugby_sim.draft_cup import AT_LEAST_AT_HOME, CUPS, MATCHES, OPTIONS_PER_PLACE, PLACES, strength
from rugby_sim.match_sessions import SESSIONS
from rugby_sim.models.position import Position
from rugby_sim.open_games import close_all
from tests.app_client import get, ids, play_out, play_to, post
from tests.small_season import make_pool

CRESTS = ["IRE", "TOU", "ENG", "BAT", "NZL"]


@pytest.fixture(scope="module", autouse=True)
def _small_catalog():
    """Everybody the app knows would be thousands of people."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(draft_cup, "get_master_catalog", lambda players=make_pool("Catalog", 20): players)
        yield


def _draft(seed=1) -> list:
    """Always the first of the five. Returns every state on the way."""
    states = [post("/api/draft_cup/start", seed=seed)]
    while not states[-1]["done"]:
        last = states[-1]
        states.append(post(f"/api/draft_cup/{last['id']}/pick", player_id=last["options"][0]["id"]))
    return states


def _cup(seed: int) -> str:
    """The address of one whose first match can begin."""
    address = f"/api/draft_cup/{_draft(seed)[-1]['id']}"
    post(f"{address}/rivals", crests=CRESTS)
    return address


@pytest.fixture(scope="module")
def drafted():
    return _draft()


# -- the draft ---------------------------------------------------------------------------

def test_every_place_offers_five_and_most_of_them_play_there(drafted):
    assert [state["slot_index"] for state in drafted] == list(range(len(PLACES) + 1))
    for state in drafted[:-1]:
        assert len(set(ids(state["options"]))) == OPTIONS_PER_PLACE
    for position, state in zip(Position, drafted):
        there = [player for player in state["options"] if position.value in player["positions"]]
        assert len(there) >= AT_LEAST_AT_HOME


def test_nobody_is_offered_again_once_picked(drafted):
    picked = [state["options"][0]["name"] for state in drafted[:-1]]
    assert len(set(picked)) == 23
    assert [player["name"] for player in drafted[-1]["roster_so_far"]] == picked
    for number, state in enumerate(drafted[:-1]):
        assert not {player["name"] for player in state["options"]} & set(picked[:number])


def test_only_one_of_the_five_can_be_picked(drafted):
    address = f"/api/draft_cup/{post('/api/draft_cup/start', seed=3)['id']}"
    assert "isn't one of the five" in post(f"{address}/pick", status=400, player_id=-1)["error"]
    assert "isn't complete" in post(f"{address}/rivals", status=400, crests=CRESTS)["error"]
    assert "no match to play" in post(f"{address}/match", status=400)["error"]
    assert "complete already" in post(f"/api/draft_cup/{drafted[-1]['id']}/pick", status=400)["error"]
    assert "is gone" in get("/api/draft_cup/dc0", status=404)["error"]


# -- the series ----------------------------------------------------------------------------

def test_four_opponents_the_weakest_first_each_with_its_own_crest():
    address = _cup(seed=5)
    state = get(address)
    teams = state["cup"]["teams"]
    assert [team["code"] for team in teams] == CRESTS
    assert [team["name"] for team in teams] == ["Your draft XV", *(f"Rivals {number}" for number in range(1, 5))]
    assert all(len(set(ids(team["players"]))) == 23 and team["captain"] for team in teams)
    assert ids(teams[0]["players"]) == ids(state["roster_so_far"])

    cup = CUPS.games[state["id"]]
    assert all(team.lineup.validate() == [] for team in (cup.team, *cup.rivals))
    assert [strength(team) for team in cup.rivals] == sorted(strength(team) for team in cup.rivals)
    assert state["cup"]["venue"]["name"] == VENUES[state["cup"]["venue"]["slug"]].name

    # Asked twice, by a double click or after a reload, it is still the same cup.
    assert post(f"{address}/rivals", crests=CRESTS[::-1]) == state


def _win(address: str, points=(30, 10)) -> dict:
    """The match that is on, with this result whatever really happened."""
    match = SESSIONS[post(f"{address}/match")["id"]]
    play_out(match)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(type(match), "score", points)
        return post(f"{address}/full_time")


def test_it_goes_on_after_a_victory_and_is_over_after_a_defeat():
    address = _cup(seed=6)
    opponents = []
    for played in range(3):
        opponents.append(SESSIONS[post(f"{address}/match")["id"]].setup.away.name)
        assert "hasn't finished" in post(f"{address}/full_time", status=400)["error"]
        state = _win(address, (30, 10) if played < 2 else (9, 9))
        assert (len(state["cup"]["results"]), state["cup"]["match"]) == (played + 1, None)
    assert opponents == ["Rivals 1", "Rivals 2", "Rivals 3"]
    assert "no match to play" in post(f"{address}/match", status=400)["error"]


def test_four_victories_are_the_cup():
    address = _cup(seed=7)
    for _ in range(MATCHES):
        state = _win(address)
    assert state["cup"]["results"] == [[30, 10]] * MATCHES
    assert "no match to play" in post(f"{address}/match", status=400)["error"]
    [saved] = [saved for saved in get("/api/saves")["saves"] if saved["id"] == state["id"]]
    assert (saved["won"], saved["finished"]) == (MATCHES, True)


# -- coming back to it ----------------------------------------------------------------------

def test_a_draft_goes_on_with_the_same_five_players():
    before = _draft(seed=8)[11]  # the state is as it was then, the draft itself is complete
    state = post("/api/draft_cup/start", seed=8)
    address = f"/api/draft_cup/{state['id']}"
    while state["slot_index"] < 11:
        state = post(f"{address}/pick", player_id=state["options"][0]["id"])
    close_all()
    again = get(address)
    names = [[player["name"] for player in one[part]] for one in (state, again, before) for part in ("options", "roster_so_far")]
    assert names[:2] == names[2:4] == names[4:]
    after = post(f"{address}/pick", player_id=again["options"][2]["id"])
    assert after["slot_index"] == 12 and after["roster_so_far"][-1]["name"] == again["options"][2]["name"]


@pytest.mark.parametrize("engine", ["old", "spatial"])
def test_a_match_goes_on_where_it_was_and_the_team_as_it_was_left(engine):
    address = _cup(seed=9)
    match = SESSIONS[post(f"{address}/match", engine=engine)["id"]]
    on_the_bench = match.setup.home.lineup.bench[0]
    match.substitute("home", Position.HOOKER, on_the_bench)
    match.set_tactics("home", {"defensive_style": "blitz"})
    match.kick_off()
    play_to(match, 12)
    match.save()
    score, minute = match.score, match.minute

    close_all()
    again = post(f"{address}/match")
    assert (again["id"], again["engine"], again["score"]) == (match.id, engine, {"home": score[0], "away": score[1]})
    assert abs(again["minute"] - minute) < 1 and not again["begins_again"]

    _win(address)
    close_all()
    following = SESSIONS[post(f"{address}/match")["id"]]
    assert following.setup.away.name == "Rivals 2" and following.engine == engine
    assert following.setup.home.lineup.starters[Position.HOOKER].player.name == on_the_bench.name
    assert following.tactics["home"]["defensive_style"] == "blitz"
