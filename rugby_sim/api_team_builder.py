"""Endpoints that make a team out of players the browser already knows, and that write one
to a file or read it back.
"""

from __future__ import annotations

from typing import List

from flask import Blueprint, jsonify, request

from .data.sources.auto_draft import auto_draft_lineup
from .data.squad_repository import plain_name, team_from_dict, team_to_dict
from .models import Lineup, Player, Position, Team
from .webapp_state import (
    _ID_BY_PLAYER, _PLAYER_BY_ID, _TEAMS, _player_json, _players_by_id, _register, _register_team, app,
)

bp = Blueprint("team_builder", __name__)


def _lineup_json(lineup: Lineup) -> dict:
    return {
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in lineup.bench],
        "captain": _ID_BY_PLAYER[id(lineup.captain)] if lineup.captain else None,
    }


def lineup_from(body: dict) -> Lineup:
    """`slots` (position -> player id), `bench` and `captain`; ids nobody knows are left out."""
    lineup = Lineup(captain=_PLAYER_BY_ID.get(body.get("captain")))
    for position, player_id in (body.get("slots") or {}).items():
        if player_id in _PLAYER_BY_ID:
            lineup.set_starter(Position(position), _PLAYER_BY_ID[player_id])
    lineup.bench = _players_by_id(body.get("bench"))[:8]
    return lineup


def _everybody(lineup: Lineup) -> List[Player]:
    return [slot.player for slot in lineup.starters.values()] + lineup.bench


@bp.post("/api/team/pick")
def api_team_pick():
    """The best matchday squad out of `player_ids`. Whoever is in `slots`, on
    the `bench` or `captain` already stays that. For a whole competition also
    `reserves`, with the ids of those who are chosen already."""
    body = request.get_json(force=True) or {}
    pool, reserves = _players_by_id(body.get("player_ids")), _players_by_id(body.get("reserves"))
    lineup = auto_draft_lineup(_without(pool, reserves), keep=lineup_from(body))
    others = [_ID_BY_PLAYER[id(p)] for p in _second_men(pool, lineup, reserves)] if "reserves" in body else []
    return jsonify({**_lineup_json(lineup), "reserves": others})


def _without(pool: List[Player], players: List[Player]) -> List[Player]:
    """The same person comes as several players from several seasons."""
    gone = {player.key for player in players}
    return [player for player in pool if player.key not in gone]


def _second_men(pool: List[Player], lineup: Lineup, chosen: List[Player]) -> List[Player]:
    """`chosen`, and so many others that there is a second man for every shirt."""
    second = auto_draft_lineup(_without(pool, lineup.matchday_squad() + chosen), bench_size=0).starters
    covered = {player.natural_position for player in chosen}
    others = sorted(second, key=lambda position: position in covered)
    return (chosen + [second[position].player for position in others])[:len(Position)]


@bp.post("/api/team")
def api_build_team():
    """body: {name, slots, bench?, captain?, code?}. `code`: the union or club whose crest and
    shirts it goes by. `problems`: why it can't play, empty if it can."""
    body = request.get_json(force=True) or {}
    try:
        name = plain_name(body["name"], "the team's")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    lineup = lineup_from(body)
    # A pool of several seasons has one person under several ids, so names decide.
    names = [player.name for player in _everybody(lineup)]
    twice = sorted({one for one in names if names.count(one) > 1})
    if twice:
        return jsonify({"error": f"same player picked more than once in this squad: {', '.join(twice)}"}), 400
    team = Team(name=name, short_code=body.get("code") or name[:3].upper(), lineup=lineup)
    return jsonify({"team_id": _register_team(team), "problems": lineup.validate()})


# -- a team in a file ----------------------------------------------------------

@bp.get("/api/team/<team_id>/export")
def api_team_export(team_id: str):
    team = _TEAMS.get(team_id)
    if team is None:
        return jsonify({"error": f"unknown team_id {team_id}"}), 404
    return jsonify(team_to_dict(team))


@bp.post("/api/team/import")
def api_team_import():
    """What `/export` has written. The answer knows the players too, as `pool`."""
    try:
        team = team_from_dict(request.get_json(force=True) or {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    players = _everybody(team.lineup)
    _register(players)
    return jsonify({"name": team.name, **_lineup_json(team.lineup), "pool": [_player_json(p) for p in players]})


app.register_blueprint(bp)
