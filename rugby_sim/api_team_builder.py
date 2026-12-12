"""Blueprint for team-building endpoints: constructing, auto-drafting,
exporting and importing a `Team` from already-registered players.

Pulled out of the monolithic `webapp.py` - see `webapp_state.py`'s own
module docstring for the general reasoning behind this split.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from flask import Blueprint, jsonify, request

from .data.national_teams import POOLS
from .data.sources.auto_draft import auto_draft_team
from .data.sources.pool_builder import DEFAULT_SEASON, NATION_TO_CODE
from .data.squad_repository import team_from_dict, team_to_dict
from .models import Lineup, Position, Team
from .webapp_state import (
    _ID_BY_PLAYER, _MATCH_RESULTS, _PLAYER_BY_ID, _player_json, _register, _register_team,
)
from .webapp_json import _match_json

bp = Blueprint("team_builder", __name__)


# -- API: build + validate a team ---------------------------------------
@bp.post("/api/team")
def api_build_team():
    body = request.get_json(force=True)
    name: str = body["name"]
    slots: Dict[str, int] = body["slots"]  # position value -> player id
    captain_id: Optional[int] = body.get("captain")
    bench_ids: List[int] = body.get("bench", [])

    duplicate_ids = {pid for pid in slots.values() if list(slots.values()).count(pid) > 1}
    duplicate_ids |= {pid for pid in bench_ids if bench_ids.count(pid) > 1}
    duplicate_ids |= set(slots.values()) & set(bench_ids)
    # Also catch a duplicate by NAME, not just id: a Wikipedia/historical-
    # sourced pool can contain the same real person twice under two
    # different ids, one per "twin" position (e.g. a real winger with no
    # recorded left/right split - see
    # `wikipedia_squad.with_twin_position_duplicates`) - the id-only check
    # above would miss that real person being fielded in two starting
    # slots (or a slot AND the bench) under their two different ids.
    all_ids = list(slots.values()) + bench_ids
    names_seen: Dict[str, int] = {}
    for pid in all_ids:
        player = _PLAYER_BY_ID.get(pid)
        if player is None:
            continue
        if player.name in names_seen and names_seen[player.name] != pid:
            duplicate_ids.add(pid)
            duplicate_ids.add(names_seen[player.name])
        names_seen[player.name] = pid
    if duplicate_ids:
        names = ", ".join(
            sorted({_PLAYER_BY_ID[pid].name for pid in duplicate_ids if pid in _PLAYER_BY_ID})
        )
        return jsonify({"error": f"same player picked more than once in this squad: {names}"}), 400

    lineup = Lineup()
    for pos_value, pid in slots.items():
        player = _PLAYER_BY_ID.get(pid)
        if player is None:
            return jsonify({"error": f"unknown player id {pid}"}), 400
        lineup.set_starter(Position(pos_value), player)
    for pid in bench_ids:
        player = _PLAYER_BY_ID.get(pid)
        if player is not None:
            try:
                lineup.add_bench(player)
            except ValueError:
                break
    if captain_id is not None and captain_id in _PLAYER_BY_ID:
        lineup.captain = _PLAYER_BY_ID[captain_id]

    problems = lineup.validate()
    team = Team(name=name, short_code=name[:3].upper(), lineup=lineup)
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "problems": problems,
        "fit_ratings": {
            pos.value: round(slot.player.rating_at(pos), 1)
            for pos, slot in lineup.starters.items()
        },
    })


@bp.post("/api/team/auto")
def api_team_auto():
    """Auto-drafts a full XV (greedy best-fit, see `auto_draft.py`) instead
    of making the user pick all 15 slots - for "I'll draft my own team(s),
    auto-fill the rest of the tournament" in the web UI's tournament mode."""
    body = request.get_json(force=True)
    name: str = body["name"]
    code: Optional[str] = body.get("code")
    season: str = body.get("season", DEFAULT_SEASON)

    if not code:
        code = NATION_TO_CODE.get(name)

    from .data.clubs import CLUB_POOLS

    if code and code in CLUB_POOLS:
        try:
            pool = CLUB_POOLS[code](season=season)
        except TypeError:
            pool = CLUB_POOLS[code]()
    elif code and code in POOLS:
        try:
            pool = POOLS[code](season=season)
        except TypeError:
            pool = POOLS[code]()
    else:
        return jsonify({"error": f"don't know which union/club pool to use for '{name}' - pass a code"}), 400
    if not pool:
        return jsonify({"error": f"no players found for {code} {season}"}), 404
    _register(pool)

    team = auto_draft_team(name, pool, short_code=code)
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "code": code,
        "problems": team.lineup.validate(),
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in team.lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in team.lineup.bench],
        "captain": _ID_BY_PLAYER[id(team.lineup.captain)] if team.lineup.captain else None,
        "pool": [_player_json(slot.player) for slot in team.lineup.starters.values()]
        + [_player_json(p) for p in team.lineup.bench],
    })


@bp.post("/api/team/auto_from_ids")
def api_team_auto_from_ids():
    """Auto-drafts a full XV from an explicit list of already-registered
    player ids, rather than a `POOLS` union code - used for historical
    World Cup squads, which aren't a standing national pool (a team's 1995
    squad isn't the same player list as its 2026 one)."""
    body = request.get_json(force=True)
    name: str = body["name"]
    player_ids: List[int] = body["player_ids"]
    code: Optional[str] = body.get("code")

    pool = [_PLAYER_BY_ID[pid] for pid in player_ids if pid in _PLAYER_BY_ID]
    if not pool:
        return jsonify({"error": "no known player ids given"}), 400

    team = auto_draft_team(name, pool, short_code=code or name[:3].upper())
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "problems": team.lineup.validate(),
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in team.lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in team.lineup.bench],
        "captain": _ID_BY_PLAYER[id(team.lineup.captain)] if team.lineup.captain else None,
    })


@bp.get("/api/match/<match_id>")
def api_match_detail(match_id: str):
    """Full event-by-event detail for one match already simulated as part
    of a tournament - same JSON shape `/api/match` returns for a friendly,
    so the frontend can reuse the same report renderer."""
    result = _MATCH_RESULTS.get(match_id)
    if result is None:
        return jsonify({"error": f"unknown match_id {match_id}"}), 404
    return jsonify(_match_json(result))


# -- API: save/load a team as JSON ---------------------------------------
@bp.get("/api/team/<team_id>/export")
def api_team_export(team_id: str):
    from .webapp_state import _TEAMS

    team = _TEAMS.get(team_id)
    if team is None:
        return jsonify({"error": f"unknown team_id {team_id}"}), 404
    return jsonify(team_to_dict(team))


@bp.post("/api/team/import")
def api_team_import():
    body = request.get_json(force=True)
    try:
        team = team_from_dict(body)
    except (KeyError, ValueError) as e:
        return jsonify({"error": f"invalid team file: {e}"}), 400

    for slot in team.lineup.starters.values():
        _register([slot.player])
    _register(team.lineup.bench)

    team_id = _register_team(team)
    pool_json = [_player_json(slot.player) for slot in team.lineup.starters.values()]
    pool_json += [_player_json(p) for p in team.lineup.bench]
    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "problems": team.lineup.validate(),
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in team.lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in team.lineup.bench],
        "captain": _ID_BY_PLAYER[id(team.lineup.captain)] if team.lineup.captain else None,
        "pool": pool_json,
    })


from .webapp_state import app as _app
_app.register_blueprint(bp)
