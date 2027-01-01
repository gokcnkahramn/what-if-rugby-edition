"""Endpoints of a season: everything a country or a club plays in a year. `season_run.py` plays
it, `api_market.py` has the windows in which a club buys and sells.
"""

from __future__ import annotations

from typing import Optional

from flask import Blueprint, jsonify, request

from .api_team_builder import lineup_from
from .career.seasons import SUMMER, begins, call_ups, first_season, next_season
from .career_json import career_json
from .competition_json import competition_json, so_far
from .data.sources.club_registry import CLUBS_BY_CODE
from .data.sources.union_registry import ALL_TEAM_IDS
from .fixture_pause import finish_user_fixture, user_fixture_json
from .open_games import OpenGames
from .saves import delete_match
from .season_home_json import board_json, calendar_json, inbox_json
from .season_run import SeasonRun
from .season_saves import continue_season, save_season
from .squad_json import squad_json
from .tournament.editions import SEASONS
from .tournament.report import TournamentReport
from .tournament.season import SeasonPart, SeasonSession
from .tournament.season_plan import SeasonFixtureBlock, plan_for_a_club, plan_for_a_nation
from .tournament.team_sheet import TeamSheet
from .tournament.tournament_stats import attach_tournament_awards
from .webapp_state import _player_json, _players_by_id, _register, app

bp = Blueprint("season", __name__)

SEASONS_OPEN = OpenGames("season", lambda save_id: continue_season(save_id, SeasonRun))


# -- for the browser ---------------------------------------------------------

def _state_json(session_id: str, session: SeasonSession) -> dict:
    """Where the season stands. `now` is the competition of the next match, after the last one
    the whole season, and None before the first. `index` says which of `competitions` it is."""
    index = None if session.finished or session.part is None else session.parts.index(session.part)
    competitions = [{**_listed(part.block, session.my_team), "winner": part.winner, "when": _when(part, session)} for part in session.parts]
    return {
        "id": session_id, "status": session.status, "error": session.error, "my_team": session.my_team,
        "year": session.year, "team_kind": session.team_kind, "code": session.nation_code,
        "competitions": competitions or [{**_listed(block, session.my_team), "winner": None, "when": "later"} for block in session.blocks],
        "index": index, "now": _competition_of(session, index) if session.parts else None,
        "fixture": user_fixture_json(session), "transfers": session.transfer_log,
        "calendar": calendar_json(session), "inbox": inbox_json(session), "board": board_json(session), "career": career_json(session),
        "squad": squad_json(session.my_team, session.squad, session.availability, session.all_results,
                            session.tournament and session.tournament.current_date),
    }


def _listed(block: SeasonFixtureBlock, my_team: Optional[str]) -> dict:
    return {
        "name": block.display_name, "code": block.code, "mine": my_team in block.team_names,
    }


def _when(part: SeasonPart, session: SeasonSession) -> str:
    return "over" if part.report else "now" if part.results or part is session.part else "later"


def _competition_of(session: SeasonSession, index: Optional[int]) -> Optional[dict]:
    """One competition of the season as far as it has got, or everything (None)."""
    if index is None:
        name, stage = f"Season {session.year}", None
        report = attach_tournament_awards(TournamentReport(name=name, results=session.all_results))
    else:
        part = session.parts[index]
        if _when(part, session) == "later":
            return None
        name, stage = part.block.display_name, None if part.report else part.tournament.current_stage
        report = part.report or so_far(part.tournament, part.results)
    unions = {name for block in session.blocks for name in block.team_names}
    return competition_json(
        name, report, session.availability, session.rankings, stage=stage,
        ranked=() if session.team_kind == "club" else unions, absences_from=session.all_results,
    )


@bp.get("/api/season/years")
def api_season_years():
    """`?kind=nation|club&code=`: the years this team has a season in, the latest first, each
    with its competitions in the order of the calendar."""
    code, is_club = request.args["code"], request.args.get("kind") == "club"
    if code not in (CLUBS_BY_CODE if is_club else ALL_TEAM_IDS):
        return jsonify({"error": f"unknown team {code}"}), 400
    plan, name = (plan_for_a_club, CLUBS_BY_CODE[code].name) if is_club else (plan_for_a_nation, ALL_TEAM_IDS[code][2])
    years = [{"year": year, "competitions": [_listed(block, name) for block in plan(code, int(year))]} for year in reversed(SEASONS)]
    return jsonify([one for one in years if any(competition["mine"] for competition in one["competitions"])])


@bp.get("/api/season/<session_id>/competition/<which>")
def api_season_competition(session_id: str, which: str):
    """One competition of a season by its place in the calendar, or "all" of them."""
    session = SEASONS_OPEN.find(session_id)
    found = _competition_of(session, None if which == "all" else int(which))
    return jsonify(found) if found else (jsonify({"error": "this competition hasn't begun yet"}), 404)


# -- seasons -------------------------------------------------------------------

@bp.get("/api/season/<session_id>")
def api_season_state(session_id: str):
    """Where a season stands, once it has reached its next stop."""
    session = SEASONS_OPEN.find(session_id)
    session.wait_while_running()
    return jsonify(_state_json(session_id, session))


@bp.post("/api/season/open")
def api_season_open():
    """A new game, in the summer before its first season. body: {kind: "nation"|"club", code,
    year, engine?, seed?, tactics?, favored_player?, others?}. `others` "random" deals the
    players of the club's league out anew. It is saved with its first deal, or when the season
    begins."""
    body = request.get_json(force=True) or {}
    kind, year = "club" if body.get("kind") == "club" else "nation", int(body["year"])
    try:
        session = first_season(body.get("code"), kind, year, body.get("seed"), dealt_out_anew=body.get("others") == "random")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    session.engine = "spatial" if body.get("engine") == "spatial" else "old"
    session.tactics, session.favored_player = body.get("tactics"), body.get("favored_player")
    session.save_id = SEASONS_OPEN.add(session)
    return jsonify(_state_json(session.save_id, session))


@bp.get("/api/season/<session_id>/call_ups")
def api_season_call_ups(session_id: str):
    """Everybody a country can pick for this season, its squad as it is now first."""
    pool = call_ups(SEASONS_OPEN.find(session_id))
    _register(pool)
    return jsonify({"pool": [_player_json(p) for p in pool]})


@bp.post("/api/season/<session_id>/start")
def api_season_start(session_id: str):
    """The summer is over. body: {lineup?, squad_ids?}. Without a `lineup` (see `lineup_from`)
    it is the one of the season before, or the best one. `squad_ids`: who a country takes. The
    answer comes at the season's first stop."""
    session, body = SEASONS_OPEN.find(session_id), request.get_json(force=True) or {}
    if session.status != SUMMER:
        return jsonify({"error": "This season has begun already."}), 400
    try:
        begins(session, _players_by_id(body.get("squad_ids")))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if body.get("lineup"):
        session.sheet = TeamSheet(lineup_from(body["lineup"]))
    session.start(SeasonRun(session))
    return jsonify(_state_json(session_id, session))


@bp.post("/api/season/<session_id>/next")
def api_season_next(session_id: str):
    """The summer after a season that is over. The game keeps its id."""
    session = SEASONS_OPEN.find(session_id)
    if not session.finished:
        return jsonify({"error": "This season isn't over yet."}), 400
    try:
        following = next_season(session)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    SEASONS_OPEN.games[session_id] = following
    delete_match(session_id)
    save_season(following)
    return jsonify(_state_json(session_id, following))


@bp.post("/api/season/<session_id>/resume")
def api_season_resume(session_id: str):
    """The user's match is over: its result counts, and the season goes on to its next stop,
    or to the end."""
    session = SEASONS_OPEN.find(session_id)
    problem = finish_user_fixture(session)
    if problem:
        return jsonify({"error": problem}), 400
    return jsonify(_state_json(session_id, session))


@bp.post("/api/season/<session_id>/close_window")
def api_season_close_window(session_id: str):
    """The window in the middle of a club's season is over, the season goes on."""
    session = SEASONS_OPEN.find(session_id)
    if session.status != "transfer_window":
        return jsonify({"error": f"no transfer window is open (status: {session.status})"}), 400
    session.continue_to_next_stop()
    return jsonify(_state_json(session_id, session))


app.register_blueprint(bp)
