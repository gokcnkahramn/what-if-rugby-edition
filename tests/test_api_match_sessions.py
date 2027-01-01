"""What the browser asks for during a match that somebody watches, on both engines."""

import time

import pytest

from rugby_sim import webapp
from rugby_sim.match_sessions import ENGINES, SESSIONS
from rugby_sim.webapp_state import _register, _register_team
from tests.squads import make_squad

HOME, AWAY = make_squad("Harbour", 1), make_squad("Valley", 2)
_register(HOME.lineup.matchday_squad() + AWAY.lineup.matchday_squad())
HOME_ID, AWAY_ID = _register_team(HOME), _register_team(AWAY)


@pytest.fixture(params=ENGINES)
def engine(request):
    return request.param


class Browser:
    """One match, as the browser sees it."""

    def __init__(self, **body):
        self._http = webapp.app.test_client()
        self.state = self._http.post("/api/match_session", json={
            "home_team_id": HOME_ID, "away_team_id": AWAY_ID, "seed": 5, "managed_sides": ["home"], **body}).get_json()

    def _url(self, rest=""):
        return f"/api/match_session/{self.state['id']}{rest}"

    def look(self, told=0):
        self.state = self._http.get(self._url(), query_string={"told": told}).get_json()
        return self.state

    def asks(self, command, status=200, **body):
        answer = self._http.post(self._url(f"/{command}"), json=body)
        assert answer.status_code == status, answer.get_json()
        if status == 200:
            self.state = answer.get_json()
        return answer.get_json()

    def report(self, status=200):
        answer = self._http.get(self._url("/report"))
        assert answer.status_code == status
        return answer.get_json()

    def scouting(self, side="home"):
        return self._http.get(self._url("/scouting"), query_string={"side": side}).get_json()

    def waits_until(self, reached, seconds=30):
        until = time.monotonic() + seconds
        while not reached(self.look()):
            assert time.monotonic() < until, "that took too long"
            time.sleep(0.02)
        return self.state


def test_from_the_line_up_to_the_report(engine):
    match = Browser(engine=engine)
    lineup, bench = match.state["home"]["lineup"], match.state["home"]["bench"]
    hooker = next(p for p in lineup if p["position"] == "Hooker")
    match.asks("substitute", side="home", position="Hooker", player_id=bench[0]["id"])
    fly_half, full_back = "Fly-half", "Fullback"
    match.asks("swap", side="home", position=fly_half, other=full_back)
    match.asks("tactics", side="home", tactics={"defensive_style": "blitz"})
    now = {p["position"]: p["id"] for p in match.state["home"]["lineup"]}
    was = {p["position"]: p["id"] for p in lineup}
    assert (now["Hooker"], now[fly_half], now[full_back]) == (bench[0]["id"], was[full_back], was[fly_half])
    assert hooker["id"] in [p["id"] for p in match.state["home"]["bench"]]
    assert match.state["home"]["tactics"] == {"defensive_style": "blitz"}

    match.asks("kick_off")
    match.report(status=409)
    match.asks("full_time")
    end = match.waits_until(lambda state: state["finished"])
    report = match.report()
    assert report["score"] == end["score"] and len(report["events"]) == end["told"]
    for side in ("home", "away"):
        players = report[side]["players"]
        assert len(players) >= 15 and all(1 <= p["rating"] <= 10 for p in players)
        assert report["stats"][side]["tries"] == sum(p["tries"] for p in players)
    # Who came in before the match has played, and nobody counts him as a replacement.
    assert bench[0]["id"] in [p["id"] for p in report["home"]["players"]]


def test_the_clock_is_the_servers(engine):
    match = Browser(engine=engine, managed_sides=[])
    match.asks("speed", speed=8)
    match.asks("kick_off")
    match.waits_until(lambda state: state["clock_seconds"] > 0)
    paused = match.asks("pause")
    time.sleep(0.3)
    assert match.look()["clock_seconds"] == paused["clock_seconds"]
    match.asks("resume")
    match.waits_until(lambda state: state["clock_seconds"] > paused["clock_seconds"])


def test_only_the_new_lines_are_sent(engine):
    match = Browser(engine=engine)
    match.asks("full_time")
    everything = match.waits_until(lambda state: state["finished"])
    told = everything["told"]
    assert len(everything["events"]) == told
    assert match.look(told=told - 3)["events"] == everything["events"][-3:]


@pytest.mark.parametrize("command, body", [
    ("speed", {"speed": 3}), ("view", {"view": "upside down"}), ("penalty", {"choice": "posts"}),
    ("substitute", {"side": "home", "position": "Hooker", "player_id": "nobody"}),
    ("substitute", {"side": "home", "position": "Goalkeeper"}), ("swap", {"side": "referee"}),
    ("tactics", {"side": "home", "tactics": {"attack_shape": "tiki-taka"}}), ("engine", {"engine": "steam"}),
])
def test_what_is_not_possible_is_refused_with_a_reason(engine, command, body):
    assert Browser(engine=engine).asks(command, status=409, **body)["error"]


def test_a_match_that_is_gone():
    http = webapp.app.test_client()
    assert http.get("/api/match_session/nothing").status_code == 404
    assert http.post("/api/match_session/nothing/kick_off").status_code == 404
    assert http.post("/api/match_session", json={"home_team_id": "t0"}).status_code == 400
    match = Browser(engine="old")
    assert http.post(f"/api/match_session/{match.state['id']}/dance").status_code == 404
    del SESSIONS[match.state["id"]]
    assert http.get(f"/api/match_session/{match.state['id']}").status_code == 404


def test_only_the_old_engine_knows_rain_and_wind():
    match = Browser(engine="old", weather="wet")
    assert match.state["weather"] == "wet"
    match.asks("engine", engine="spatial")
    assert match.state["weather"] == "dry"


def test_a_manager_is_told_about_the_other_side():
    match = Browser()
    mine, theirs = match.scouting("home"), match.scouting("away")
    assert mine["strengths"] == {name: both[::-1] for name, both in theirs["strengths"].items()}
    assert {"power", "scrum", "lineout"} <= mine["strengths"].keys()
    assert mine["they_play"] == match.state["away"]["by_itself"]
    assert mine["kicker"]["name"] in [man["name"] for man in match.state["away"]["lineup"]]
    assert set(mine["favourites"]) == {man["name"] for man in match.state["home"]["lineup"]}
    # What the opposite ends of an axis pay is the opposite, and what pays here costs there.
    pays, over_there = (one["tactics"]["defensive_style"]["pays"] for one in (mine, theirs))
    assert pays["blitz"] == pytest.approx(-pays["drift"]) == pytest.approx(-over_there["blitz"])
    # The two abilities that speak for the first end of the axis come first.
    assert [name for name, _by in mine["tactics"]["defensive_style"]["ahead"]] == ["technique", "hands", "reading", "running"]
    # It goes by who is on the field.
    match.asks("substitute", side="home", position="Hooker", player_id=match.state["home"]["bench"][5]["id"])
    assert match.scouting("home")["strengths"] != mine["strengths"]


def test_the_forecast_adds_up(engine):
    runs = {"old": 20, "spatial": 2}[engine]  # a Spatial match takes some seconds
    forecast = Browser(engine=engine).asks("forecast", n=runs)
    assert forecast["runs"] == runs
    assert sum(forecast["outcome_pct"].values()) == pytest.approx(100, abs=0.5)
