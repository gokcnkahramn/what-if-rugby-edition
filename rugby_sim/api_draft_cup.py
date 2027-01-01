"""Endpoints of the Draft Cup, see `draft_cup.py`. Each of them answers with the state of the
cup, and only the one that opens a match with that."""

from __future__ import annotations

import random
from typing import List, Optional

from flask import Blueprint, jsonify, request

from .data.sources.club_registry import CLUB_REGISTRY
from .data.sources.master_catalog import is_master_catalog_ready
from .data.sources.union_registry import NATION_TO_CODE
from .data.sources.venues import VENUES
from .draft_cup import CUPS, MATCHES, PLACES, DraftCup
from .match_sessions.as_json import session_json
from .models import Player, Position, Team
from .webapp_state import _PLAYER_BY_ID, _player_json, app

bp = Blueprint("draft_cup", __name__, url_prefix="/api/draft_cup")

_CODE_BY_NAME = {**{name.lower(): code for name, code in NATION_TO_CODE.items()}, **{club.name.lower(): club.code for club in CLUB_REGISTRY}}


def _crest_code(player: Player) -> Optional[str]:
    """Of his club, or else of his country. None if we have neither."""
    codes = (_CODE_BY_NAME.get((name or "").strip().lower()) for name in (player.club, player.nation))
    return next(filter(None, codes), None)


def _json(cup: DraftCup) -> dict:
    return {
        "id": cup.save_id, "done": cup.is_complete, "slot_index": len(cup.picked), "total_slots": len(PLACES),
        # Without a crest: that would say who he is good for before he is picked.
        "options": [_player_json(player) for player in cup.options],
        "roster_so_far": [{**_player_json(player), "crest_code": _crest_code(player)} for player in cup.picked],
        "cup": _series_json(cup) if cup.team else None,
    }


def _series_json(cup: DraftCup) -> dict:
    venue = VENUES[cup.venue]
    return {
        "teams": [_team_json(team) for team in (cup.team, *cup.rivals)], "matches": MATCHES,
        "venue": {"slug": cup.venue, "name": venue.name, "city": venue.city, "country": venue.country},
        "results": cup.results, "match": cup.match and cup.match.id,
    }


def _team_json(team: Team) -> dict:
    """`players`: fifteen in the order of their shirts, then the bench."""
    lineup = team.lineup
    players = [lineup.starters[position].player for position in Position] + lineup.bench
    return {"name": team.name, "code": team.short_code, "captain": lineup.captain and lineup.captain.name, "players": _players(players)}


def _players(players: List[Player]) -> List[dict]:
    return [_player_json(player) for player in players]


def _saved(cup: DraftCup):
    cup.save()
    return jsonify(_json(cup))


@bp.get("/warm_status")
def warm_status():
    """Is every player there, or does the start of a Draft Cup have to wait
    for them? The page says so then."""
    return jsonify({"ready": is_master_catalog_ready()})


@bp.post("/start")
def start():
    """body: {seed?}."""
    cup = DraftCup(random.Random((request.get_json(silent=True) or {}).get("seed")))
    cup.offer()
    cup.save_id = CUPS.add(cup)
    return _saved(cup)


@bp.get("/<cup_id>")
def state(cup_id: str):
    return jsonify(_json(CUPS.find(cup_id)))


@bp.post("/<cup_id>/pick")
def pick(cup_id: str):
    """body: {player_id}, one of the five for this place."""
    cup, player = CUPS.find(cup_id), _PLAYER_BY_ID.get((request.get_json(silent=True) or {}).get("player_id"))
    if cup.is_complete:
        return jsonify({"error": "your squad is complete already"}), 400
    if player not in cup.options:
        return jsonify({"error": "that player isn't one of the five for this place"}), 400
    cup.pick(player)
    return _saved(cup)


@bp.post("/<cup_id>/rivals")
def rivals(cup_id: str):
    """Once the squad is complete the four rivals pick theirs. body: {crests}, the codes of all
    five teams, the user's first. A team wears the shirts of its crest too."""
    cup, crests = CUPS.find(cup_id), (request.get_json(silent=True) or {}).get("crests") or []
    if not cup.is_complete:
        return jsonify({"error": "your squad isn't complete yet"}), 400
    if len(crests) != MATCHES + 1:
        return jsonify({"error": f"{MATCHES + 1} teams need a crest each"}), 400
    if cup.team is None:
        cup.meet_the_rivals(crests)
    return _saved(cup)


@bp.post("/<cup_id>/match")
def match(cup_id: str):
    """The match that is on, or the next one. body: {engine?}."""
    cup = CUPS.find(cup_id)
    if cup.team is None or (cup.match is None and cup.is_over):
        return jsonify({"error": "there is no match to play in this cup"}), 400
    return jsonify(session_json(cup.open_match((request.get_json(silent=True) or {}).get("engine"))))


@bp.post("/<cup_id>/full_time")
def full_time(cup_id: str):
    """The match is over, and its result counts."""
    cup = CUPS.find(cup_id)
    if cup.match is None or not cup.match.finished:
        return jsonify({"error": "your match hasn't finished yet"}), 400
    cup.take_the_result()
    return _saved(cup)


app.register_blueprint(bp)
