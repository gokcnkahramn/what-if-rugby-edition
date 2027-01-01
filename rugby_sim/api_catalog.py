"""Endpoints that say which players there are to choose from: countries, clubs, squads of
tournaments of the past, legends and the teams of the year.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Tuple

from flask import Blueprint, jsonify, request

from .data.clubs import CLUB_POOLS
from .data.dream_team import available_dream_team_years, get_dream_team_pool
from .data.legends import get_all_legends
from .data.national_teams import POOLS
from .data.sources.club_pool_builder import DEFAULT_SEASON as LATEST_CLUB_SEASON
from .data.sources.club_registry import CLUBS_BY_LEAGUE, LEAGUE_DISPLAY_NAMES
from .data.sources.historical_rugby_championship import AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS, get_rugby_championship_year_data
from .data.sources.historical_rwc import AVAILABLE_RWC_YEARS, get_rwc_year_data
from .data.sources.historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS, get_six_nations_year_data
from .data.sources.match_history import players_in_season
from .data.sources.pool_builder import DEFAULT_SEASON as LATEST_SEASON
from .data.sources.union_registry import ALL_TEAM_IDS, NATION_DISPLAY
from .models import Player, Position
from .webapp_state import _ID_BY_PLAYER, _player_json, _players_by_id, _register, app

bp = Blueprint("catalog", __name__)

SEASONS = ["2022", "2023", "2024", "2025", "2026"]  # the ones with real figures


def _pool_json(players: List[Player]) -> List[dict]:
    _register(players)
    return [_player_json(player) for player in players]


# -- countries and clubs ----------------------------------------------------------

@bp.get("/api/unions")
def api_unions():
    return jsonify([{"code": code, "name": NATION_DISPLAY.get(code, code)} for code in sorted(POOLS)])


@bp.get("/api/union/<code>/seasons")
def api_union_seasons(code: str):
    """The seasons a country has figures of its own for. One we know only by its present
    squad has that squad in every season."""
    team_id = ALL_TEAM_IDS[code][0] if code in ALL_TEAM_IDS else None
    return jsonify({"years": [year for year in SEASONS if team_id and players_in_season(team_id, year)] or SEASONS})


@bp.get("/api/pool/<code>")
def api_pool(code: str):
    return _pool_of(POOLS, code, LATEST_SEASON)


@bp.get("/api/clubs")
def api_clubs():
    """By league. `first_season`, `last_season` and `excluded_seasons`: when we know its players."""
    fields = ("code", "name", "first_season", "last_season", "excluded_seasons")
    return jsonify({"leagues": [
        {"key": league, "name": LEAGUE_DISPLAY_NAMES.get(league, league),
         "clubs": [{field: getattr(club, field) for field in fields} for club in sorted(clubs, key=lambda club: club.name)]}
        for league, clubs in CLUBS_BY_LEAGUE.items()
    ]})


@bp.get("/api/club_pool/<code>")
def api_club_pool(code: str):
    return _pool_of(CLUB_POOLS, code, LATEST_CLUB_SEASON)


def _pool_of(pools: Dict[str, Callable], code: str, latest: str):
    if code not in pools:
        return jsonify({"error": f"unknown code {code}"}), 404
    return jsonify(_pool_json(pools[code](season=request.args.get("season", latest))))


# -- the great ones ------------------------------------------------------------------

@bp.get("/api/legends")
def api_legends():
    return jsonify(_pool_json(get_all_legends()))


@bp.get("/api/dream_team/years")
def api_dream_team_years():
    return jsonify({"years": available_dream_team_years()})


@bp.get("/api/dream_team/<int:year>")
def api_dream_team(year: int):
    """World Rugby's fifteen of that year, an honour and no team that ever played."""
    try:
        return jsonify(_pool_json(get_dream_team_pool(year)))
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


# -- tournaments of the past -----------------------------------------------------------
# The years we have, and the squads of one of them by the name of the team.

PAST: Dict[str, Tuple[List[int], Callable[[int], Dict[str, List[Player]]]]] = {
    "rwc": (AVAILABLE_RWC_YEARS, lambda year: get_rwc_year_data(year)[1]),
    "six_nations": (AVAILABLE_SIX_NATIONS_YEARS, get_six_nations_year_data),
    "rugby_championship": (AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS, lambda year: get_rugby_championship_year_data(year)[0]),
}
ONE_OF_THEM = f"/api/past/<any({', '.join(PAST)}):tournament>"


@bp.get(f"{ONE_OF_THEM}/years")
def api_past_years(tournament: str):
    return jsonify({"years": PAST[tournament][0]})


@bp.get(f"{ONE_OF_THEM}/<int:year>")
def api_past_squads(tournament: str, year: int):
    years, squads_of = PAST[tournament]
    if year not in years:
        return jsonify({"error": f"we don't have the squads of {year}"}), 404
    try:
        squads = squads_of(year)
    except Exception as e:  # a page that couldn't be read; the next try often works
        return jsonify({"error": f"failed to load the squads of {year}: {e}"}), 502
    return jsonify({"squads": {name: _pool_json(squad) for name, squad in squads.items()}})


# -- how good somebody is ----------------------------------------------------------------

@bp.get("/api/player/<int:player_id>")
def api_player(player_id: int):
    """All there is to know about somebody."""
    [player] = _players_by_id([player_id]) or [None]
    if player is None:
        return jsonify({"error": "unknown player"}), 404
    return jsonify({**_player_json(player), "fits": _fits(player), "abilities": player.attributes.as_dict(), "caps": player.caps})


@bp.post("/api/fits")
def api_fits():
    """How good each of `player_ids` is in every position, in the order of the shirts."""
    players = _players_by_id((request.get_json(force=True) or {}).get("player_ids"))
    return jsonify({_ID_BY_PLAYER[id(player)]: _fits(player) for player in players})


def _fits(player: Player) -> List[float]:
    return [round(player.rating_at(position), 1) for position in Position]


app.register_blueprint(bp)
