"""Endpoints of a tournament, a real one of any year or one the user has made up.

If one of the teams is the user's, the tournament stops at each of its matches until the
user has played it (see `fixture_pause.py`). Every request answers once the tournament
has reached its next stop or its end. `tournament_run.py` is what happens in between.
"""

from __future__ import annotations

import random
from typing import Dict

from flask import Blueprint, jsonify, request

from .api_team_builder import lineup_from
from .competition_json import competition_json, so_far
from .fixture_pause import finish_user_fixture, user_fixture_json
from .models import Team
from .open_games import OpenGames
from .squad_json import squad_json
from .tournament.competitions import COMPETITIONS, year_of
from .tournament.editions import editions
from .tournament.team_sheet import TeamSheet
from .tournament_run import TournamentSession, continue_tournament
from .webapp_state import _TEAMS, _player_json, _players_by_id, _register, app

bp = Blueprint("tournament", __name__)


# -- what can be played ------------------------------------------------------
# Every edition has a `setup` (see `tournament/competitions.py`). The browser
# sends it back as the query of an address or in the body of `/start`.

@bp.get("/api/tournament/competitions")
def api_tournament_competitions():
    return jsonify(editions())


@bp.get("/api/tournament/entrants")
def api_tournament_entrants():
    """`?` and a setup: `{pools: {name: [teams]}}`, one pool without a name if
    everybody plays in the same table."""
    setup = request.args.to_dict()
    return jsonify({"pools": COMPETITIONS[setup["type"]].entrants(setup)})


@bp.get("/api/tournament/squad")
def api_tournament_squad():
    """`?team=` and a setup: every player this team can pick from."""
    setup = request.args.to_dict()
    squad = COMPETITIONS[setup["type"]].squad(setup, setup["team"])
    _register(squad)
    return jsonify([_player_json(player) for player in squad])


# -- the tournament itself ----------------------------------------------------

class _SetupError(ValueError):
    """The request names a tournament, team or player that doesn't exist."""


def _entrants_from_request(body: dict) -> Dict[str, dict]:
    """The two ways a team can take part. `team_ids`: name -> a team
    that plays every match with the same line-up. `squad_player_ids`:
    name -> the players a new line-up is picked from before every match. A
    team is in one of the two, never in both. Whoever is in neither comes with
    his real squad."""
    kind = body["type"]
    if kind not in COMPETITIONS:
        raise _SetupError(f"unknown tournament type {kind}")
    teams = {name: _TEAMS.get(tid) for name, tid in body.get("team_ids", {}).items()}
    squads = {name: _players_by_id(ids) for name, ids in body.get("squad_player_ids", {}).items()}
    no_team = [name for name, team in teams.items() if team is None]
    if no_team:
        raise _SetupError(f"unknown team_id for {', '.join(no_team)}")
    entrants = [name for pool in COMPETITIONS[kind].entrants(body).values() for name in pool]
    for name in entrants:
        if name not in teams and name not in squads:
            squads[name] = COMPETITIONS[kind].squad(body, name)
            _register(squads[name])
    no_players = [name for name, squad in squads.items() if not squad]
    if no_players:
        raise _SetupError(f"no known players in the squad pool for {', '.join(no_players)}")
    return {"teams": teams, "squads": squads}


def _first_team_sheet(body: dict, teams: Dict[str, Team]) -> TeamSheet:
    """How the user's team lines up in its first match."""
    mine = teams.get(body.get("my_team"))
    return TeamSheet(mine.lineup if mine else lineup_from(body.get("lineup") or {}))


TOURNAMENTS = OpenGames("tournament", continue_tournament)


def _state_json(session_id: str, session: TournamentSession) -> dict:
    """Where it stands. `now` is None if it couldn't even begin."""
    competition, setup, tournament = session.competition, session.setup, session.tournament
    title = competition.title(setup)
    state = {
        "id": session_id, "status": session.status, "error": session.error, "my_team": session.my_team,
        "setup": setup, "code": competition.code(setup), "year": year_of(setup), "title": title, "now": None,
        "fixture": user_fixture_json(session), "squad": [],
    }
    if tournament is not None:
        state["now"] = competition_json(
            title, session.report or so_far(tournament, session.all_results), tournament.availability, tournament.rankings,
            stage=tournament.current_stage, ranked=session.ranked,
        )
        if session.my_team:
            state["squad"] = squad_json(session.my_team, tournament.squad(session.my_team), tournament.availability,
                                        session.all_results, tournament.current_date)
    return state


@bp.post("/api/tournament/start")
def api_tournament_start():
    """body: `type`, that type's settings (see `tournament/competitions.py`), the teams (see
    `_entrants_from_request`), and all optional `my_team`, the name of one of them, its
    `lineup` for the first match, `engine`, `seed`, `tactics` and `favored_player`."""
    body = request.get_json(force=True) or {}
    try:
        entrants = _entrants_from_request(body)
    except _SetupError as e:
        return jsonify({"error": str(e)}), 400
    setup = {k: v for k, v in body.items() if k not in ("team_ids", "squad_player_ids", "lineup")}
    if setup.get("seed") is None:  # whoever goes on with it has the same draw again
        setup["seed"] = random.randrange(2**31)
    session = TournamentSession(
        setup=setup, **entrants, my_team=body.get("my_team") or None,
        engine="spatial" if body.get("engine") == "spatial" else "old",
        tactics=body.get("tactics"), favored_player=body.get("favored_player"),
        sheet=_first_team_sheet(body, entrants["teams"]),
    )
    session_id = TOURNAMENTS.add(session)
    session.save_id = session_id if session.my_team else None
    session.start(session.play)
    return jsonify(_state_json(session_id, session))


@bp.post("/api/tournament/<session_id>/resume")
def api_tournament_resume(session_id: str):
    """The user's match is over: its result counts, and the tournament goes on."""
    session = TOURNAMENTS.find(session_id)
    problem = finish_user_fixture(session)
    if problem:
        return jsonify({"error": problem}), 400
    return jsonify(_state_json(session_id, session))


@bp.get("/api/tournament/<session_id>")
def api_tournament_status(session_id: str):
    """Where the tournament stands, once it has reached its next stop."""
    session = TOURNAMENTS.find(session_id)
    session.wait_while_running()
    return jsonify(_state_json(session_id, session))


app.register_blueprint(bp)
