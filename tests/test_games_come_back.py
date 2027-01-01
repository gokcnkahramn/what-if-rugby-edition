"""Closing the program in any mode and going on with it: the match somebody was in the middle
of, on either engine, and the list of everything that waits."""

import pytest

from rugby_sim import open_games, webapp_state
from rugby_sim.match_sessions import ENGINES, SESSIONS
from rugby_sim.models.position import Position
from rugby_sim.open_games import close_all
from rugby_sim.webapp_state import _player_json, _register, _register_team
from tests.app_client import delete, get, play_my_fixture, play_out, play_to, post
from tests.small_season import make_pool, new_season, small_world, start
from tests.squads import make_squad

BLITZ = {"defensive_style": "blitz"}


IDS = [ids for kept in (webapp_state._players, webapp_state._teams, webapp_state._matches) for ids in (kept.by_id, kept.id_of)]


@pytest.fixture(autouse=True)
def _the_ids_of_others():
    """Other test modules have teams of their own from the beginning to the end."""
    before = [dict(ids) for ids in IDS]
    yield
    for ids, known in zip(IDS, before):
        ids.clear()
        ids.update(known)


def _restart_game() -> None:
    """Everything the server only keeps in memory is gone."""
    for ids in IDS:
        ids.clear()
    close_all()


def _team(name: str, number: int) -> str:
    team = make_squad(name, number)
    _register(team.lineup.matchday_squad())
    return _register_team(team)


def _single_match(engine: str) -> tuple:
    """The address of the game it belongs to, and the match."""
    teams = {f"{side}_team_id": _team(side, number) for number, side in enumerate(("home", "away"))}
    state = post("/api/match_session", engine=engine, seed=4, managed_sides=["home"], page={"mode": "friendly"}, **teams)
    return f"/api/match_session/{state['id']}", SESSIONS[state["id"]]


def _tournament(engine: str) -> tuple:
    teams = {name: _team(name, number) for number, name in enumerate(("Red", "Green", "Blue"))}
    state = post("/api/tournament/start", type="custom", format="round_robin", title="Garden cup", my_team="Red", engine=engine, team_ids=teams)
    return f"/api/tournament/{state['id']}", SESSIONS[state["fixture"]["match"]]


def _season(engine: str) -> tuple:
    session = new_season(engine=engine)
    return f"/api/season/{start(session)}", session.match


@pytest.fixture(params=[_single_match, _tournament, _season], ids=["a single match", "a tournament", "a season"])
def game(request, monkeypatch):
    small_world(monkeypatch)
    return request.param


def _a_bit_of(match, minutes: int) -> None:
    side = match.setup.managed_sides[0]
    match.substitute(side, Position.HOOKER, match.setup.team(side).lineup.bench[0])
    match.set_tactics(side, BLITZ)
    match.kick_off()
    play_to(match, minutes)
    match.save()


@pytest.mark.parametrize("engine", ENGINES)
def test_a_match_goes_on_at_its_minute_in_every_mode(game, engine):
    address, match = game(engine)
    _a_bit_of(match, minutes=14)
    side = match.setup.managed_sides[0]
    names = [man.player.name for man in match.sheet(side).lineup]
    told = [(line.minute, line.text) for line in match.events]

    [saved] = get("/api/saves")["saves"]
    assert (saved["match"]["id"], saved["match"]["score"], saved["match"]["minute"]) == (match.id, list(match.score), match.minute)
    _restart_game()

    # The page still has the match on the screen and asks for nothing else.
    state = get(f"/api/match_session/{match.id}")
    again = SESSIONS[match.id]
    assert again is not match and not state["begins_again"] and state["engine"] == engine
    assert again.score == match.score and [man.player.name for man in again.sheet(side).lineup] == names
    assert [(line.minute, line.text) for line in again.events] == told
    assert again.tactics[side]["defensive_style"] == "blitz"

    # And so it does for the game itself.
    if "match_session" not in address:
        mode = address.split("/")[2]
        where = get(address)
        assert where["fixture"]["match"] == match.id and where["fixture"]["kicked_off"]
        after = play_my_fixture(mode, where)
        assert after["fixture"] is None or after["fixture"]["match"] != match.id
        assert all(saved["match"] is None or saved["match"]["id"] != match.id for saved in get("/api/saves")["saves"])


def test_a_single_match_is_a_save_until_its_report_is_read():
    address, match = _single_match("old")
    assert get("/api/saves")["saves"] == []  # nothing has been decided yet
    _a_bit_of(match, minutes=5)
    [saved] = get("/api/saves")["saves"]
    assert (saved["mode"], saved["title"], saved["page"]) == ("match", "home v away", {"mode": "friendly"})
    play_out(match)
    match.save()
    _restart_game()
    report = get(f"{address}/report")
    assert [report["score"]["home"], report["score"]["away"]] == list(match.score)
    assert get("/api/saves")["saves"] == []
    assert get(f"{address}/report") == report  # the page can ask again, of course


def test_a_deleted_game_stays_deleted_while_its_match_goes_on():
    address, match = _single_match("old")
    _a_bit_of(match, minutes=5)
    assert delete(f"/api/saves/{match.id}")["saves"] == []
    match.save()  # its clock goes on for a few seconds
    assert get("/api/saves")["saves"] == []
    _restart_game()
    assert "is gone" in get(address, status=404)["error"]
    assert "is gone" in get("/api/draft/no.such", status=404)["error"]


def test_a_draft_goes_on_after_any_pick():
    pool = make_pool("Pool", 4)
    _register(pool)
    state = post("/api/draft/start", player_ids=[_player_json(player)["id"] for player in pool], seed=2)
    for _ in range(5):
        mine = {"player_id": state["remaining_pool"][0]["id"]} if state["turn"] == "human" else {}
        state = post(f"/api/draft/{state['id']}/pick", **mine)
    _restart_game()
    [saved] = get("/api/saves")["saves"]
    assert (saved["mode"], saved["id"], saved["picked"]) == ("draft", state["id"], len(state["human_roster"]))
    again = get(f"/api/draft/{state['id']}")
    for part in ("human_roster", "ai_roster", "remaining_pool"):
        assert [player["name"] for player in again[part]] == [player["name"] for player in state[part]]
    after = post(f"/api/draft/{state['id']}/pick", player_id=again["remaining_pool"][0]["id"])
    assert len(after["human_roster"]) == len(state["human_roster"]) + 1


def test_every_mode_can_be_opened_from_the_list():
    assert set(open_games._MODES) == {"match", "draft", "cup", "tournament", "season"}
