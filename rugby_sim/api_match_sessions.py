"""Endpoints of a match that somebody watches and manages, on either engine and for
every mode. `match_sessions/` keeps the matches and moves their clocks.

Every command answers with the whole state of the match (`match_sessions/as_json.py`),
or with `{"error": ...}` if it isn't possible.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple, Union

from flask import Blueprint, jsonify, request

from . import single_matches
from .kept_match import find_match
from .match_sessions import MatchSession, Refused
from .match_sessions.as_json import session_json
from .match_sessions.scouting import scouting_json
from .match_sessions.sheet import SIDES
from .models import Player, Position
from .open_games import GameIsGone
from .report_json import report_json
from .tournament.monte_carlo import Fixture, in_percent, play_many
from .webapp_state import _MATCH_RESULTS, _PLAYER_BY_ID, _TEAMS, app

bp = Blueprint("match_sessions", __name__, url_prefix="/api/match_session")


@bp.errorhandler(Refused)
def _refused(reason: Refused) -> Tuple:
    return jsonify({"error": str(reason)}), 409


# -- what the browser names -------------------------------------------------------------

def _side(body: dict) -> str:
    if body.get("side") not in SIDES:
        raise Refused(f"unknown side {body.get('side')!r}")
    return body["side"]


def _position(body: dict, field: str = "position") -> Position:
    try:
        return Position(body.get(field))
    except ValueError:
        raise Refused(f"unknown position {body.get(field)!r}") from None


def _player(body: dict, field: str = "player_id") -> Player:
    player = _PLAYER_BY_ID.get(body.get(field))
    if player is None:
        raise Refused("unknown player")
    return player


def _changes(body: dict) -> Optional[List[Tuple[Player, Position, int]]]:
    """`[{player_id, position, minute}, ...]`, or "assistant" to leave it to him."""
    changes = body.get("changes") or []
    return None if changes == "assistant" else [(_player(one), _position(one), int(one.get("minute") or 0)) for one in changes]


# -- the match ----------------------------------------------------------------------------

@bp.post("")
def start():
    """`home_team_id`, `away_team_id`, and all optional: `engine`, `seed`,
    `managed_sides`, `tactics` by side, `home_advantage_for`, `decide_winner`, `weather`, and
    `page`, which the browser gets back with the list of saves."""
    body = request.get_json(silent=True) or {}
    home, away = _TEAMS.get(body.get("home_team_id")), _TEAMS.get(body.get("away_team_id"))
    if home is None or away is None:
        return jsonify({"error": "unknown team, build both first"}), 400
    match = single_matches.begin(
        body.get("page") or {}, body.get("engine") or "old", body.get("seed"), home, away,
        managed_sides=body.get("managed_sides") or (), tactics=body.get("tactics"), home_advantage_for=body.get("home_advantage_for"),
        decide_winner=bool(body.get("decide_winner")), weather=body.get("weather") or "dry",
    )
    return jsonify(session_json(match))


@bp.get("/<match_id>")
def look(match_id: str):
    """`told`: how many lines of the commentary the browser has already."""
    match = find_match(match_id)
    match.look()
    return jsonify(session_json(match, request.args.get("told", 0, type=int)))


@bp.get("/<match_id>/report")
def report(match_id: str):
    match = find_match(match_id)
    answer = jsonify(report_json(match.result()))
    single_matches.has_been_read(match)
    return answer


@bp.get("/<match_id>/scouting")
def scouting(match_id: str):
    """`?side=`: what its manager should know about the other one."""
    return jsonify(scouting_json(find_match(match_id), _side(request.args)))


@app.get("/api/match/<match_id>/report")
def report_of_a_fixture(match_id: str):
    """Of any match of a competition, whoever has played it."""
    result = _MATCH_RESULTS.get(match_id)
    if result is None:
        raise GameIsGone("This match is gone.")
    return jsonify(report_json(result))


@bp.post("/<match_id>/forecast")
def forecast(match_id: str):
    """How a match between these two teams ends, out of `n` of them on the same engine.
    That says nothing about this one, whatever has happened in it."""
    match = find_match(match_id)
    setup, runs = match.setup, (request.get_json(silent=True) or {}).get("n")
    tired = {player.key: setup.initial_condition[id(player)] for team in (setup.home, setup.away)
             for player in team.lineup.matchday_squad() if id(player) in setup.initial_condition}
    fixture = Fixture(setup.home, setup.away, match.engine, setup.tactics, setup.weather, setup.home_advantage_for, tired, setup.plans)
    return jsonify(in_percent(play_many(fixture, runs), setup.home.name, setup.away.name))


# What somebody can do during a match, by the last part of the address.
COMMANDS: Dict[str, Callable[[MatchSession, dict], Union[None, object]]] = {
    "engine": lambda match, body: match.choose_engine(body.get("engine")),
    "kick_off": lambda match, body: match.kick_off(),
    "pause": lambda match, body: match.pause(),
    "resume": lambda match, body: match.resume(),
    "next_moment": lambda match, body: match.go_to_next_moment(),
    "full_time": lambda match, body: match.simulate_to_the_end(),
    "speed": lambda match, body: match.set_speed(body.get("speed")),
    "view": lambda match, body: match.set_view(body.get("view")),
    "substitute": lambda match, body: match.substitute(_side(body), _position(body), _player(body)),
    "swap": lambda match, body: match.swap(_side(body), _position(body), _position(body, "other")),
    "call_up": lambda match, body: match.call_up(_side(body), _player(body, "instead_of"), _player(body)),
    "pick": lambda match, body: match.pick(_side(body)),
    "plan": lambda match, body: match.plan_changes(_side(body), _changes(body)),
    "tactics": lambda match, body: match.set_tactics(_side(body), body.get("tactics") or {}),
    "penalty": lambda match, body: match.decide_penalty(body.get("choice")),
}


@bp.post("/<match_id>/<command>")
def do(match_id: str, command: str):
    match = find_match(match_id)
    if command not in COMMANDS:
        return jsonify({"error": f"unknown command {command!r}"}), 404
    body = request.get_json(silent=True) or {}
    with match.lock:
        COMMANDS[command](match, body)
        match.save()
    match.look()
    return jsonify(session_json(match, int(body.get("told") or 0)))


app.register_blueprint(bp)
