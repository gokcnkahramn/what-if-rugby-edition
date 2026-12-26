"""Blueprint for Classic Matches mode: replaying a real historical fixture
and scoring the user's performance against it (Rugby 08-style objectives).

Pulled out of the monolithic `webapp.py` - see `webapp_state.py`'s own
module docstring for the general reasoning behind this split.
"""

from __future__ import annotations

import json
from pathlib import Path

from flask import Blueprint, jsonify, request

from .data.classic_matches import get_classic_match, group_by_tournament, resolve_pools
from .data.sources.auto_draft import auto_draft_team
from .data.sources.historical_weather import classify_weather, fetch_historical_weather
from .data.sources.venues import VENUES
from .tournament.world_cup_2027 import HOST_NATION
from .webapp_json import _match_json
from .webapp_state import _player_json, _register, _register_team

bp = Blueprint("classic_matches", __name__)

# Small persistence helper mirroring `rugby_data_client.py`'s `_cache_path`
# idiom (NOT the general rugbydata cache itself) - writes to
# rugby_sim/data/cache/classic_match_progress.json, already gitignored
# (per-machine, local, never committed). Shape:
# {"mode": "3"|"5", "completed": {match_id: {"stars": int, "objectives_passed": [...]}}}
_CLASSIC_PROGRESS_PATH = Path(__file__).resolve().parent / "data" / "cache" / "classic_match_progress.json"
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


def _classic_match_cheer_for(match):
    """Which team name's score should trigger the crowd-cheer sfx for this
    classic match - `None` means a genuinely neutral venue (both sides may
    cheer). A real Six Nations/Rugby Championship round always has a real
    home side (`match.home_name`). A Rugby World Cup match is neutral
    UNLESS that edition's real host nation (`HOST_NATION` - well-known
    rugby history, not a guess, same dict `run_historical_world_cup`
    already uses) is one of the two actual finalists here - the host
    cheers for itself regardless of which of the two catalog slots
    (`home_name`/`away_name`) it happens to be listed in."""
    if match.tournament == "rwc":
        host = HOST_NATION.get(match.year)
        return host if host in (match.home_name, match.away_name) else None
    if match.tournament in ("six_nations", "rugby_championship"):
        return match.home_name
    return None


def _classic_match_json(match, progress: dict) -> dict:
    entry = progress["completed"].get(match.id)
    return {
        "id": match.id, "tournament": match.tournament, "year": match.year,
        "display_name": match.display_name, "date": match.date,
        "home_code": match.home_code, "home_name": match.home_name,
        "away_code": match.away_code, "away_name": match.away_name,
        "blurb": match.blurb, "real_score": match.real_score,
        "focus_team": match.focus_team,
        "must_have_winner": match.must_have_winner,
        "cheer_for": _classic_match_cheer_for(match),
        "base_objectives": [o.description for o in match.objectives if o.tier == "base"],
        "bonus_objectives": [o.description for o in match.objectives if o.tier == "bonus"],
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
    body = request.get_json(force=True)
    mode = str(body.get("mode", "3"))
    if mode not in ("3", "5"):
        return jsonify({"error": "mode must be '3' or '5'"}), 400
    progress = _load_classic_progress()
    progress["mode"] = mode
    _save_classic_progress(progress)
    return jsonify({"mode": mode})


@bp.post("/api/classic_matches/<match_id>/start")
def api_classic_matches_start(match_id: str):
    """Resolves both real pools for this classic match. Like Rugby 08's
    "Classic Rugby" mode, the user only drafts the lineup for the FOCUS
    team (`match.focus_team`) - the objectives are all about what that side
    achieves. That pool is returned for the frontend's existing
    `TeamBuilder` (`fixedPool`) flow, same as before. The OTHER side is
    auto-drafted here, server-side, via the EXISTING greedy
    `auto_draft_team`/`_register_team` flow (same helper
    `/api/draft/<id>/finalize_ai` and `/api/team/auto_from_ids` already use
    for AI-controlled sides everywhere else in this codebase) and
    registered as a normal team, ready for `_start_live_match` - the
    frontend shows it read-only (not another `TeamBuilder`)."""
    match = get_classic_match(match_id)
    if match is None:
        return jsonify({"error": f"unknown classic match {match_id}"}), 404

    try:
        home_pool, away_pool = resolve_pools(match)
    except Exception as e:  # network/data issues resolving a real pool
        return jsonify({"error": f"could not resolve real player pools: {e}"}), 502
    if not home_pool or not away_pool:
        return jsonify({"error": "one of this match's real pools came back empty"}), 502

    _register(home_pool)
    _register(away_pool)

    if match.focus_team == "home":
        focus_name, focus_code, focus_pool = match.home_name, match.home_code, home_pool
        auto_name, auto_code, auto_pool = match.away_name, match.away_code, away_pool
    else:
        focus_name, focus_code, focus_pool = match.away_name, match.away_code, away_pool
        auto_name, auto_code, auto_pool = match.home_name, match.home_code, home_pool

    auto_team = auto_draft_team(auto_name, auto_pool, short_code=auto_code)
    auto_team_id = _register_team(auto_team)
    auto_lineup = [
        {"position": pos.value, "name": slot.player.name}
        for pos, slot in auto_team.lineup.starters.items()
    ]
    auto_bench = [p.name for p in auto_team.lineup.bench]

    return jsonify({
        "match": _classic_match_json(match, _load_classic_progress()),
        "weather": _classic_match_weather(match),
        "focus_team": match.focus_team,
        "focus": {
            "name": focus_name, "code": focus_code,
            "pool": [_player_json(p) for p in focus_pool],
        },
        "auto": {
            "name": auto_name, "code": auto_code, "team_id": auto_team_id,
            "problems": auto_team.lineup.validate(),
            "lineup": auto_lineup, "bench": auto_bench,
        },
        # Kept for backwards compatibility with anything still reading the
        # old shape (both full pools) - the frontend now uses "focus"/"auto".
        "home": {
            "name": match.home_name, "code": match.home_code,
            "pool": [_player_json(p) for p in home_pool],
        },
        "away": {
            "name": match.away_name, "code": match.away_code,
            "pool": [_player_json(p) for p in away_pool],
        },
    })


@bp.post("/api/classic_matches/<match_id>/complete")
def api_classic_matches_complete(match_id: str):
    """Evaluates this match's objectives against an already-finished live
    match's real `MatchResult` (same `_LIVE_MATCHES` session the existing
    `/api/match/live/...` endpoints already ran to completion - nothing new
    simulated here), returns which base/bonus objectives passed and the
    resulting star count (capped at 3 or 5 per the current mode setting),
    and persists the best-ever star count for this match id."""
    from .api_single_match import _LIVE_MATCHES

    match = get_classic_match(match_id)
    if match is None:
        return jsonify({"error": f"unknown classic match {match_id}"}), 404

    body = request.get_json(force=True)
    # Phase 2 of the global engine switch: a spatial-engine replay sends
    # `spatial_session_id` instead of `session_id` (see
    # `api_spatial_demo._SPATIAL_DEMO_SESSIONS` - a separate registry from
    # the old engine's own `_LIVE_MATCHES`) - converted through the same
    # `MatchResult` adapter Tournament/Season mode use, so every objective
    # below runs unchanged against either engine's result. Objectives that
    # read a stat the spatial engine doesn't track yet (e.g. per-player
    # `PlayerMatchStats`, several `TeamMatchStats` fields) simply can't be
    # satisfied - `result.player_stats` stays empty and `result.stats[team]`
    # only has the fields the adapter actually populates (tries/cards/
    # injuries) - same honest "didn't happen" failure as any other unmet
    # objective, not a crash.
    spatial_session_id = body.get("spatial_session_id")
    if spatial_session_id is not None:
        from .api_spatial_demo import FULL_MATCH_SECONDS, _SPATIAL_DEMO_SESSIONS
        from .engine.spatial.result_adapter import spatial_result_to_match_result

        sim = _SPATIAL_DEMO_SESSIONS.get(spatial_session_id)
        if sim is None:
            return jsonify({"error": f"unknown spatial match session {spatial_session_id}"}), 404
        if sim.state.clock_seconds < FULL_MATCH_SECONDS:
            return jsonify({"error": "this live match hasn't finished yet"}), 400
        result = spatial_result_to_match_result(sim)
    else:
        session_id = body.get("session_id")
        engine = _LIVE_MATCHES.get(session_id)
        if engine is None:
            return jsonify({"error": f"unknown live match session {session_id}"}), 404
        if not engine.is_finished():
            return jsonify({"error": "this live match hasn't finished yet"}), 400
        result = engine.result

    progress = _load_classic_progress()
    mode = progress["mode"]
    star_cap = 3 if mode == "3" else 5

    objectives_to_check = [o for o in match.objectives if mode == "5" or o.tier == "base"]
    passed = []
    failed = []
    for o in objectives_to_check:
        (passed if o.check(result) else failed).append({"key": o.key, "tier": o.tier, "description": o.description})

    stars = sum(1 for o in passed if True)
    stars = min(stars, star_cap)

    existing = progress["completed"].get(match.id)
    best_stars = max(stars, existing["stars"]) if existing else stars
    progress["completed"][match.id] = {
        "stars": best_stars,
        "objectives_passed": [p["key"] for p in passed],
    }
    _save_classic_progress(progress)

    return jsonify({
        "match_id": match.id,
        "real_score": match.real_score,
        "result": _match_json(result),
        "objectives_passed": passed,
        "objectives_failed": failed,
        "stars": stars,
        "best_stars": best_stars,
        "star_cap": star_cap,
        "mode": mode,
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


from .webapp_state import app as _app
_app.register_blueprint(bp)
