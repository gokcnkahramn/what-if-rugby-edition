"""Endpoints of the Classic Matches: a real match of the past once more, and stars for
doing what the real team did, or didn't.
"""

from __future__ import annotations

import json
import re

from flask import Blueprint, jsonify, request

from .data.classics import get_classic_match, group_by_tournament
from .data.classics.squads import resolve_pools
from .data.sources.auto_draft import auto_draft_team
from .data.sources.historical_weather import classify_weather, fetch_historical_weather
from .data.sources.venues import VENUES
from .kept_match import find_match
from .match_sessions.sheet import SIDES
from .paths import save_root
from .tournament.world_cup_2027 import HOST_NATION
from .webapp_state import _player_json, _register, _register_team, app

bp = Blueprint("classic_matches", __name__)

# Small persistence helper mirroring `rugby_data_client.py`'s `_cache_path`
# idiom (NOT the general rugbydata cache itself) - writes to
# rugby_sim/data/cache/classic_match_progress.json, already gitignored
# (per-machine, local, never committed). Shape:
# {"mode": "3"|"5", "completed": {match_id: {"stars": int, "objectives_passed": [...]}}}
_CLASSIC_PROGRESS_PATH = save_root() / "classic_match_progress.json"
_CLASSIC_PROGRESS_DEFAULT = {"mode": "3", "completed": {}}


def _load_classic_progress() -> dict:
    if not _CLASSIC_PROGRESS_PATH.exists():
        return dict(_CLASSIC_PROGRESS_DEFAULT, completed={})
    try:
        with open(_CLASSIC_PROGRESS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return dict(_CLASSIC_PROGRESS_DEFAULT, completed={})
    data.setdefault("mode", "3")
    data.setdefault("completed", {})
    for entry in data["completed"].values():  # older files have the points in it: "win_margin:France:5"
        entry["objectives_passed"] = [re.sub(r"^(win_margin:.+):\d+$", r"\1", key) for key in entry["objectives_passed"]]
    return data


def _save_classic_progress(progress: dict) -> None:
    _CLASSIC_PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_CLASSIC_PROGRESS_PATH, "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2)


def _classic_match_weather(match) -> dict:
    """Real venue name/city + real historical weather for this match's real
    `date`, if its `venue` has been researched and added to `VENUES` - see
    `data/sources/venues.py`/`historical_weather.py`. Never blocks the app:
    a missing venue or a failed live fetch just means no venue/weather
    info is shown (and the live match falls back to "dry"), same "visual
    nicety, never required" convention as team crests/background photos."""
    venue = VENUES.get(match.venue) if match.venue else None
    if venue is None:
        return {"venue_name": None, "venue_city": None, "real_conditions": "dry", "real_temperature_max_c": None}
    weather_data = fetch_historical_weather(venue.latitude, venue.longitude, match.date)
    return {
        "venue_name": venue.name, "venue_city": f"{venue.city}, {venue.country}",
        "real_conditions": classify_weather(weather_data),
        "real_temperature_max_c": weather_data["temperature_2m_max"] if weather_data else None,
    }


def _home_advantage_for(match):
    """Name of the side that was really at home, None at a neutral venue. A
    World Cup match only has one if that year's host is playing."""
    if match.tournament == "rwc":
        host = HOST_NATION.get(match.year)
        return host if host in (match.home_name, match.away_name) else None
    if match.tournament in ("six_nations", "rugby_championship"):
        return match.home_name
    return None


def _objective_json(objective) -> dict:
    return {"key": objective.key, "tier": objective.tier, "description": objective.description}


def _classic_match_json(match, progress: dict) -> dict:
    entry = progress["completed"].get(match.id)
    venue = VENUES.get(match.venue)
    return {
        "id": match.id, "tournament": match.tournament, "year": match.year,
        "display_name": match.display_name, "date": match.date,
        "home_code": match.home_code, "home_name": match.home_name,
        "away_code": match.away_code, "away_name": match.away_name,
        "blurb": match.blurb, "real_score": match.real_score,
        "focus_team": match.focus_team,
        "must_have_winner": match.must_have_winner,
        "home_advantage_for": _home_advantage_for(match),
        "venue": match.venue,
        "venue_name": f"{venue.name}, {venue.city}" if venue else None,
        "objectives": [_objective_json(o) for o in match.objectives],
        "best_stars": entry["stars"] if entry else 0,
        "best_objectives_passed": entry["objectives_passed"] if entry else [],
    }


@bp.get("/api/classic_matches")
def api_classic_matches():
    progress = _load_classic_progress()
    groups = group_by_tournament()
    return jsonify({
        "mode": progress["mode"],
        "tournaments": {
            tournament: [_classic_match_json(m, progress) for m in matches]
            for tournament, matches in groups.items()
        },
    })


@bp.post("/api/classic_matches/settings")
def api_classic_matches_settings():
    body = request.get_json(force=True) or {}
    mode = str(body.get("mode", "3"))
    if mode not in ("3", "5"):
        return jsonify({"error": "mode must be '3' or '5'"}), 400
    progress = _load_classic_progress()
    progress["mode"] = mode
    _save_classic_progress(progress)
    return jsonify({"mode": mode})


@bp.post("/api/classic_matches/<match_id>/start")
def api_classic_matches_start(match_id: str):
    """The real players of both sides. The user picks a line-up for the side the match is
    about, `focus`; the other one, `auto`, is picked here and can be played against."""
    match = get_classic_match(match_id)
    if match is None:
        return jsonify({"error": f"unknown classic match {match_id}"}), 404
    try:
        pools = dict(zip(SIDES, resolve_pools(match)))
    except Exception as e:  # network/data issues resolving a real pool
        return jsonify({"error": f"could not resolve real player pools: {e}"}), 502
    if not all(pools.values()):
        return jsonify({"error": "one of this match's real pools came back empty"}), 502
    for pool in pools.values():
        _register(pool)

    focus, other = SIDES if match.focus_team == "home" else reversed(SIDES)
    about = {side: {"name": getattr(match, f"{side}_name"), "code": getattr(match, f"{side}_code")} for side in SIDES}
    opponent = auto_draft_team(about[other]["name"], pools[other], short_code=about[other]["code"])
    return jsonify({
        "match": _classic_match_json(match, _load_classic_progress()),
        "weather": _classic_match_weather(match),
        "focus": {**about[focus], "pool": [_player_json(p) for p in pools[focus]]},
        "auto": {**about[other], "team_id": _register_team(opponent)},
    })


@bp.post("/api/classic_matches/<match_id>/complete")
def api_classic_matches_complete(match_id: str):
    """body: {match_session_id}, a match that is over. A star for every objective it has
    reached, up to three or five (`/settings`). The best attempt is kept."""
    match = get_classic_match(match_id)
    if match is None:
        return jsonify({"error": f"unknown classic match {match_id}"}), 404
    played = find_match((request.get_json(force=True) or {}).get("match_session_id"))
    if not played.finished:
        return jsonify({"error": "this match hasn't finished yet"}), 400

    result, progress = played.result(), _load_classic_progress()
    most = int(progress["mode"])
    counted = [o for o in match.objectives if most == 5 or o.tier == "base"]
    passed = [o for o in counted if o.check(result)]
    stars, best = min(len(passed), most), progress["completed"].get(match.id, {}).get("stars", 0)
    if stars >= best:
        progress["completed"][match.id] = {"stars": stars, "objectives_passed": [o.key for o in passed]}
        _save_classic_progress(progress)
    return jsonify({
        "objectives_passed": [_objective_json(o) for o in passed],
        "objectives_failed": [_objective_json(o) for o in counted if o not in passed],
        "stars": stars, "best_stars": max(stars, best), "star_cap": most,
    })


@bp.post("/api/classic_matches/reset_progress")
def api_classic_matches_reset_progress():
    """Clears earned star progress from the local cache file. With a
    `match_id` in the body, resets just that one match; with none (or
    `match_id: null`), clears every match's progress."""
    body = request.get_json(silent=True) or {}
    match_id = body.get("match_id")
    progress = _load_classic_progress()
    if match_id:
        progress["completed"].pop(match_id, None)
    else:
        progress["completed"] = {}
    _save_classic_progress(progress)
    return jsonify({"completed": progress["completed"]})


app.register_blueprint(bp)
