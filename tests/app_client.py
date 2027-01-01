"""The server as the pages talk to it: ask an address, make a team, play the match that waits."""

from __future__ import annotations

from typing import Iterable, List

from rugby_sim import webapp  # noqa: F401  (registers every address)
from rugby_sim.match_sessions import SESSIONS, MatchSession
from rugby_sim.webapp_state import app

_browser = app.test_client()


def _ask(method: str, address: str, status: int, **sent):
    answer = _browser.open(address, method=method, **sent)
    assert answer.status_code == status, f"{method} {address}: {answer.status_code} {answer.get_json(silent=True)}"
    return answer.get_json(silent=True)


def get(address: str, status: int = 200, **query):
    return _ask("GET", address, status, query_string=query)


def post(address: str, status: int = 200, **body):
    return _ask("POST", address, status, json=body)


def delete(address: str, status: int = 200):
    return _ask("DELETE", address, status)


def ids(players: Iterable[dict]) -> List[int]:
    return [player["id"] for player in players]


def make_team(name: str, players: Iterable[dict], **more) -> str:
    """The id of a team with the best matchday squad out of `players`."""
    team = post("/api/team", name=name, **{**post("/api/team/pick", player_ids=ids(players)), **more})
    assert team["problems"] == []
    return team["team_id"]


def play_out(match: MatchSession) -> None:
    """The rest of a match, as fast as the computer can play it."""
    match.kick_off()
    match.simulate_to_the_end()
    while not match.finished:
        match.watch_for(1000)


def play_to(match: MatchSession, minute: float, penalties: str = "auto", step: float = 8) -> None:
    """Watches a match until that minute. It stops for a penalty, for somebody who is hurt or
    sent off, and at half time, and here it always goes on."""
    while match.minute < minute and not match.finished:
        if match.pending_penalty:
            match.decide_penalty(penalties)
        if match.paused:
            match.resume()
        match.watch_for(step)


def play_my_fixture(competition: str, state: dict) -> dict:
    """`competition`: "tournament" or "season". Plays the match its `state` waits for, and
    answers with its next stop."""
    play_out(SESSIONS[state["fixture"]["match"]])
    return post(f"/api/{competition}/{state['id']}/resume")


def play_through(competition: str, state: dict) -> List[dict]:
    """Every stop until the end, the transfer window of a season with nobody signed."""
    stops = [state]
    while stops[-1]["status"] != "finished":
        assert stops[-1]["status"] in ("paused", "transfer_window"), stops[-1]["error"]
        if stops[-1]["status"] == "paused":
            stops.append(play_my_fixture(competition, stops[-1]))
        else:
            stops.append(post(f"/api/season/{state['id']}/close_window"))
    return stops
