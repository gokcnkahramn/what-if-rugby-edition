"""A season on the server: which ones there are, how its competitions take turns, and the
transfer window in the middle of a club's."""

import pytest

from rugby_sim.api_season import SEASONS_OPEN
from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.saves import list_saves
from tests.app_client import get, play_my_fixture, play_through, post
from tests.small_season import CLUBS, LEAGUE, MY_CLUB, MY_TEAM, small_world


# -- which seasons there are ------------------------------------------------------------

@pytest.mark.parametrize("kind, code, name", [("nation", "IRE", "Ireland"), ("club", "BAT", "Bath")])
def test_a_team_has_a_season_in_every_year_it_really_played(kind, code, name):
    years = get("/api/season/years", kind=kind, code=code)
    assert [one["year"] for one in years] == ["2026", "2025", "2024", "2023", "2022"]
    for one in years:
        assert any(competition["mine"] for competition in one["competitions"])
        assert all(competition["name"] and competition["code"] for competition in one["competitions"])
    assert "unknown team" in get("/api/season/years", status=400, kind=kind, code="XYZ")["error"]


def test_a_world_cup_has_the_logo_of_every_other_one():
    [year] = [one for one in get("/api/season/years", kind="nation", code="FRA") if one["year"] == "2023"]
    assert "world_cup" in [competition["code"] for competition in year["competitions"]]


# -- a country ----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def scotland():
    """2025: three competitions with Scotland and three without. Every stop of it."""
    state = post("/api/season/open", kind="nation", code="SCO", year=2025, seed=7)
    return play_through("season", post(f"/api/season/{state['id']}/start"))


def test_it_only_stops_at_matches_of_mine(scotland):
    *stops, end = scotland
    for state in stops:
        assert "Scotland" in (state["fixture"]["home"], state["fixture"]["away"])
        assert state["competitions"][state["index"]]["mine"]
        assert state["now"]["name"] == state["competitions"][state["index"]]["name"]
    assert len({state["index"] for state in stops}) == 3
    assert (end["status"], end["fixture"], end["index"], end["now"]["name"]) == ("finished", None, None, "Season 2025")


def test_every_competition_of_the_year_has_a_winner_but_not_the_test_matches(scotland):
    for state in scotland:
        for index, competition in enumerate(state["competitions"]):
            can_be_won = competition["code"] != "international_test_matches"
            assert bool(competition["winner"]) == (competition["when"] == "over" and can_be_won), competition
        assert state["index"] is None or state["competitions"][state["index"]]["when"] == "now"
    assert [competition["when"] for competition in scotland[-1]["competitions"]] == ["over"] * 6


def test_the_ranking_also_moves_for_teams_i_never_play(scotland):
    changes = {row["team"]: row["change"] for row in scotland[-1]["now"]["ranking"]}
    assert sum(changes[team] != 0 for team in ("New Zealand", "South Africa", "Australia", "Argentina")) >= 3


def test_a_competition_that_is_over_can_be_looked_at_again(scotland):
    end = scotland[-1]
    address = f"/api/season/{end['id']}/competition"
    ones = [get(f"{address}/{index}") for index in range(len(end["competitions"]))]
    assert [one["name"] for one in ones] == [competition["name"] for competition in end["competitions"]]
    everything = get(f"{address}/all")
    assert sum(len(one["results"]) for one in ones) == len(everything["results"])
    assert everything == end["now"]


# -- a club ----------------------------------------------------------------------------------

@pytest.fixture
def _small_world(monkeypatch):
    small_world(monkeypatch)


def _summer(**more) -> dict:
    return post("/api/season/open", kind="club", code=MY_CLUB, year=2025, seed=3, **more)


def _market(state: dict) -> dict:
    return get(f"/api/season/{state['id']}/market")


def _deal(state: dict, deal: str, status: int = 200, **body) -> dict:
    return post(f"/api/season/{state['id']}/market/{deal}", status=status, **body)


def _start(state: dict, **body) -> dict:
    return post(f"/api/season/{state['id']}/start", **body)


def _until_the_window(state: dict) -> dict:
    while state["status"] == "paused":
        state = play_my_fixture("season", state)
    assert state["status"] == "transfer_window", state["error"]
    return state


@pytest.mark.usefixtures("_small_world")
def test_before_a_season_begins_there_is_a_summer():
    state = _summer(engine="spatial")
    assert (state["status"], state["now"], state["fixture"], state["index"]) == ("summer", None, None, None)
    assert [one["when"] for one in state["competitions"]] == ["later"]
    assert len(state["squad"]) == 30 and state["board"]["confidence"] == 60 and state["career"]["budget"] > 0
    assert [(match["home"], match["away"], match["score"]) for match in state["calendar"]] == [
        (CLUBS[0], CLUBS[1], None), (CLUBS[2], CLUBS[0], None), (CLUBS[0], CLUBS[3], None)]
    assert state["inbox"][-1]["title"] == state["board"]["goal"]
    assert list_saves("season") == []  # nobody has decided anything yet


@pytest.mark.usefixtures("_small_world")
def test_a_club_goes_from_the_market_through_its_season():
    state = _summer()
    market = _market(state)
    goes, comes = market["squad"][0], next(one for one in market["targets"] if not one["club"])
    _deal(state, "let_go", key=goes["key"])
    after = _deal(state, "offer", key=comes["key"], salary=comes["asks"], years=2)
    assert after["answer"] == {"accepted": True, "asks": None, "is_over": False}
    names = [player["name"] for player in after["squad"]]
    assert comes["name"] in names and goes["name"] not in names
    assert [save["stage"] for save in list_saves("season")] == ["Before the season"]

    *stops, end = play_through("season", _start(state))
    assert [state["status"] for state in stops].count("transfer_window") == 1
    assert (end["my_team"], end["team_kind"], end["code"], end["year"]) == (MY_TEAM, "club", MY_CLUB, 2025)
    assert end["competitions"] == [
        {"name": "Premiership Rugby 2025", "code": LEAGUE, "mine": True, "winner": end["competitions"][0]["winner"], "when": "over"}]
    assert end["competitions"][0]["winner"] in CLUBS
    assert len(end["now"]["results"]) == 6 and end["now"]["ranking"] == []
    assert sorted(player["name"] for player in end["squad"]) == sorted(names)


@pytest.mark.usefixtures("_small_world")
def test_the_calendar_and_the_messages_tell_what_has_happened():
    state = _start(_summer())
    first = play_my_fixture("season", state)
    [played, *to_come] = first["calendar"]
    assert played["score"] and played["match"] and played["code"] == LEAGUE
    assert [match["match"] for match in to_come] == [None, None]
    assert [match["date"] for match in first["calendar"]] == sorted(match["date"] for match in first["calendar"])
    about_it = next(message for message in first["inbox"] if message["kind"] == "match")
    assert about_it["match"] == played["match"] and about_it["team"] == CLUBS[1]
    assert about_it["title"].split()[0] in ("Win", "Draw", "Defeat")
    ours, theirs = played["score"]
    assert about_it["title"].endswith(f"against {CLUBS[1]}, {ours}–{theirs}")
    assert first["board"]["now"].endswith(" now")
    days = [message["day"] for message in first["inbox"]]
    assert days == sorted(days, reverse=True)
    out = {player["name"] for player in first["squad"] if player["out"]}
    assert {message["title"].split(" misses ")[0] for message in first["inbox"] if message["kind"] == "out"} == out


@pytest.mark.usefixtures("_small_world")
def test_somebody_signed_in_the_middle_of_a_season_is_in_the_squad_from_then_on():
    state = _summer()
    gone = _market(state)["squad"][0]["key"]
    _deal(state, "let_go", key=gone)
    state = _until_the_window(_start(state))
    market = _market(state)
    assert market["kind"] == "joker" and not any(one["club"] for one in market["targets"])
    assert market["deals"] == []  # those of the summer aren't of this window
    joker = next(one for one in market["targets"] if one["key"] != gone)
    after = _deal(state, "offer", key=joker["key"], salary=joker["asks"], years=1)
    assert after["signed"] == [joker["key"]] and [deal["player_name"] for deal in after["deals"]] == [joker["name"]]
    assert [save["stage"] for save in list_saves("season")] == ["The transfer window is open"]
    assert "one player without a club" in _deal(state, "let_go", key=market["squad"][0]["key"], status=400)["error"]

    address = f"/api/season/{state['id']}/close_window"
    state = post(address)
    assert state["status"] == "paused"
    [move] = [move for move in state["transfers"] if move["player_name"] == joker["name"]]
    assert move["to_club"] == MY_TEAM
    assert joker["name"] in [player["name"] for player in state["squad"]]
    assert "no transfer window is open" in post(address, status=400)["error"]
    assert "No transfer window is open" in get(f"/api/season/{state['id']}/market", status=400)["error"]


@pytest.mark.usefixtures("_small_world")
def test_a_window_can_pass_without_a_signing():
    before = _until_the_window(_start(_summer()))
    after = post(f"/api/season/{before['id']}/close_window")
    assert after["status"] == "paused" and after["transfers"] == before["transfers"]


@pytest.mark.usefixtures("_small_world")
def test_a_squad_over_the_salary_cap_cannot_start():
    state = _summer()
    SEASONS_OPEN.games[state["id"]].squad[0].salary = 10 ** 7
    assert "than the salary cap" in _market(state)["problem"]
    assert "than the salary cap" in post(f"/api/season/{state['id']}/start", status=400)["error"]
    SEASONS_OPEN.games[state["id"]].squad[0].salary = 10 ** 4
    _start(state)
    assert "has begun already" in post(f"/api/season/{state['id']}/start", status=400)["error"]


@pytest.mark.usefixtures("_small_world")
def test_all_about_somebody_on_the_market():
    state = _summer()
    somebody = _market(state)["targets"][0]
    more = get(f"/api/season/{state['id']}/market/{somebody['key']}")
    assert get(f"/api/player/{more['id']}")["name"] == somebody["name"]
    assert len(more["asks"]) == 3 and more["asks"][0] == somebody["asks"]
    assert "isn't on the market" in get(f"/api/season/{state['id']}/market/nobody", status=400)["error"]


@pytest.mark.usefixtures("_small_world")
def test_who_is_sent_away_is_on_the_market_at_once():
    state = _summer()
    key = _market(state)["squad"][0]["key"]
    after = _deal(state, "let_go", key=key)
    assert after["left"]["key"] == key and (after["left"]["club"], after["left"]["fee"]) == ("", 0)
    assert after["left"] in _market(state)["targets"]
    assert _deal(state, "find_buyer", key=after["squad"][0]["key"])["left"] is None


@pytest.mark.usefixtures("_small_world")
def test_dealt_out_anew_the_others_have_other_players_from_the_first_summer_on():
    really, anew = ({one["key"]: one["club"] for one in _market(_summer(**more))["targets"]} for more in ({}, {"others": "random"}))
    assert really.keys() == anew.keys() and sum(really[key] != anew[key] for key in really) > 30


@pytest.mark.parametrize("body, problem", [
    ({"kind": "nation", "code": "XYZ", "year": 2025}, "unknown country XYZ"),
    ({"kind": "club", "code": "XYZ", "year": 2025}, "unknown club XYZ"),
    ({"kind": "club", "code": "BAT", "year": 1950}, f"no competition {CLUBS_BY_CODE['BAT'].name} played in 1950"),
])
def test_what_a_season_cannot_start_with(body, problem):
    assert problem in post("/api/season/open", status=400, **body)["error"]


def test_a_season_nobody_knows():
    for what in ("resume", "start", "next", "close_window"):
        assert "is gone" in post(f"/api/season/nosuch/{what}", status=404)["error"]
    assert "is gone" in get("/api/season/nosuch/competition/0", status=404)["error"]
