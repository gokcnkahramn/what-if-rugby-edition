"""Blueprint for Tournament mode: running a whole real/custom tournament in
one shot, or interactively with the user's own team pausing on its own
fixtures.

Pulled out of the monolithic `webapp.py` - see `webapp_state.py`'s own
module docstring for the general reasoning behind this split, and
`api_single_match.py`'s own docstring for why `_LIVE_MATCHES` lives there
rather than here even though this module's `pause_hook` creates entries in
it.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from flask import Blueprint, jsonify, request

from .data.sources.club_registry import CLUBS_BY_CODE
from .data.sources.pool_builder import DEFAULT_SEASON, NATION_TO_CODE
from .engine.match_engine import MatchResult
from .models import Player, Team
from .tournament import (
    ALL_TEAMS_2027, CODE_BY_NATION, CustomTournament, POOLS_2027, Tournament, TournamentReport, list_tournaments,
)
from .tournament.real_fixtures import TOURNAMENTS, load_real_fixtures
from .webapp_json import _report_json, _tournament_progress_json, _tournament_session_state_json
from .webapp_state import STRONG_UNIONS_FILL_ORDER, _PLAYER_BY_ID, _TEAMS

bp = Blueprint("tournament", __name__)


# -- API: tournament modes ------------------------------------------------
@bp.get("/api/tournament/options")
def api_tournament_options():
    from .data.sources.club_registry import LEAGUE_DISPLAY_NAMES
    from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON

    return jsonify({
        "real_keys": list_tournaments(),
        "real_key_names": {key: TOURNAMENTS[key].name for key in list_tournaments()},
        "club_league_keys": list(LEAGUE_DISPLAY_NAMES.keys()),
        "club_league_names": LEAGUE_DISPLAY_NAMES,
        "club_default_season": CLUB_DEFAULT_SEASON,
        "world_cup_2027": {"teams": ALL_TEAMS_2027, "pools": POOLS_2027, "code_by_nation": CODE_BY_NATION},
        "strong_unions_fill_order": STRONG_UNIONS_FILL_ORDER,
        "default_season": DEFAULT_SEASON,
    })


@bp.get("/api/tournament/real/teams")
def api_tournament_real_teams():
    key = request.args.get("key")
    season = request.args.get("season", "2026")
    fixtures = load_real_fixtures(key, season)
    if not fixtures:
        return jsonify({"error": "no fixtures found for that competition/season"}), 404
    team_names = sorted({f.home for f in fixtures} | {f.away for f in fixtures})
    code_by_nation = {name: NATION_TO_CODE[name] for name in team_names if name in NATION_TO_CODE}
    return jsonify({"teams": team_names, "code_by_nation": code_by_nation})


#: Same flat candidate list as the frontend's own `SEASON_YEARS`
#: (`app_core.js`) - real rugbydata coverage is 2022-2026 (see README).
#: Neither `TournamentTemplate` (`real_fixtures.py`) nor `ClubEntry`
#: (`club_registry.py`) carries a static "valid seasons" field for a whole
#: COMPETITION (only `ClubEntry` carries one per CLUB) - a season's real
#: coverage for a given competition is only knowable by actually trying to
#: load its fixtures, so the two endpoints below do exactly that against
#: this same candidate list, rather than hand-maintaining a second table
#: that could silently drift out of sync with the real data.
_TOURNAMENT_SEASON_CANDIDATES = ["2022", "2023", "2024", "2025", "2026"]


@bp.get("/api/tournament/real/seasons")
def api_tournament_real_seasons():
    """Which of `_TOURNAMENT_SEASON_CANDIDATES` this specific national
    competition `key` actually has real fixture data for - lets the
    frontend's per-competition season picker (Tournament mode's "real"
    screen) never offer a season that would just 404 against
    `/api/tournament/real/teams` for this key."""
    key = request.args.get("key")
    # 2027 Six Nations: the real fixture list is already announced (see
    # `six_nations_2027.py`) even though no match has been played yet - a
    # one-off exception, same as the frontend's own merge-picker comment
    # already documents for this exact competition/year.
    candidates = _TOURNAMENT_SEASON_CANDIDATES + (["2027"] if key == "six_nations" else [])
    years = [y for y in candidates if load_real_fixtures(key, y)]
    return jsonify({"years": years})


@bp.get("/api/tournament/real_club/teams")
def api_tournament_real_club_teams():
    from .tournament.real_fixtures import load_real_club_fixtures

    league = request.args.get("league")
    season = request.args.get("season", "2025")
    fixtures = load_real_club_fixtures(league, season)
    if not fixtures:
        return jsonify({"error": "no fixtures found for that league/season"}), 404
    team_names = sorted({f.home for f in fixtures} | {f.away for f in fixtures})
    # The whole registry, not just `CLUBS_BY_LEAGUE[league]` - a European cup
    # (champions_cup/challenge_cup) has real participants from several
    # different domestic leagues at once, not just one.
    code_by_name = {e.name: e.code for e in CLUBS_BY_CODE.values()}
    return jsonify({"teams": team_names, "code_by_name": code_by_name})


@bp.get("/api/tournament/real_club/seasons")
def api_tournament_real_club_seasons():
    """Club-league twin of `api_tournament_real_seasons` above - which of
    `_TOURNAMENT_SEASON_CANDIDATES` this specific domestic `league` key
    actually has a real fixture list for (Pro D2/Currie Cup/Japan Rugby
    League One in particular only have real coverage from a specific season
    onward, not the full flat candidate range)."""
    from .tournament.real_fixtures import load_real_club_fixtures

    league = request.args.get("league")
    years = [y for y in _TOURNAMENT_SEASON_CANDIDATES if load_real_club_fixtures(league, y)]
    return jsonify({"years": years})


@bp.post("/api/tournament/run")
def api_tournament_run():
    """`team_ids`: display name -> a pre-built team's `team_id` (the
    original, fixed-lineup-for-the-whole-tournament mode). `squad_player_ids`,
    for the same tournament, lets a different subset of teams use the
    "fresh squad every match" mode instead - display name -> a list of
    player ids forming that team's full pool; `Tournament`/`CustomTournament`
    auto-draft a new lineup for that team before every single match, and an
    in-match injury/red card sidelines that player for their team's next
    match (see `tournament/availability.py`). A name must be in exactly one
    of the two maps, never both."""
    body = request.get_json(force=True)
    kind = body["type"]  # "real" | "real_club" | "world_cup_2027" | "historical_world_cup" | "historical_six_nations" | "custom"
    team_ids: Dict[str, str] = body.get("team_ids", {})
    squad_player_ids: Dict[str, List[int]] = body.get("squad_player_ids", {})
    seed = body.get("seed")

    teams: Dict[str, Team] = {}
    for name, tid in team_ids.items():
        team = _TEAMS.get(tid)
        if team is None:
            return jsonify({"error": f"unknown team_id for {name}"}), 400
        teams[name] = team

    squads: Dict[str, List[Player]] = {}
    for name, pids in squad_player_ids.items():
        pool = [_PLAYER_BY_ID[pid] for pid in pids if pid in _PLAYER_BY_ID]
        if not pool:
            return jsonify({"error": f"no known players in the squad pool for {name}"}), 400
        squads[name] = pool

    try:
        if kind == "real":
            t = Tournament(teams=teams, squads=squads)
            if body["key"] == "nations_championship":
                report = t.run_nations_championship(int(body.get("season", "2026")), seed=seed)
            elif body["key"] == "rugby_europe_championship":
                report = t.run_rugby_europe_championship(body.get("season", "2026"), seed=seed)
            elif body["key"] == "pacific_nations_cup":
                report = t.run_pacific_nations_cup(body.get("season", "2025"), seed=seed)
            else:
                report = t.run_real(body["key"], season=body.get("season", "2026"), seed=seed)
        elif kind == "real_club":
            from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON

            t = Tournament(teams=teams, squads=squads)
            report = t.run_real_club(body["league"], season=body.get("season", CLUB_DEFAULT_SEASON), seed=seed)
        elif kind == "world_cup_2027":
            t = Tournament(teams=teams, squads=squads)
            report = t.run_world_cup_2027(fixture_mode=body.get("fixture_mode", "specific"), seed=seed)
        elif kind == "historical_world_cup":
            t = Tournament(teams=teams, squads=squads, historical=True)
            report = t.run_historical_world_cup(int(body["year"]), seed=seed)
        elif kind == "historical_six_nations":
            t = Tournament(teams=teams, squads=squads, historical=True)
            report = t.run_historical_six_nations(int(body["year"]), seed=seed)
        elif kind == "historical_rugby_championship":
            t = Tournament(teams=teams, squads=squads, historical=True)
            report = t.run_historical_rugby_championship(int(body["year"]), seed=seed)
        elif kind == "custom":
            fmt = body.get("format", "round_robin")
            pool_count = int(body.get("pool_count", 2))
            t = CustomTournament(teams=teams, format=fmt, squads=squads)
            report = t.run(pool_count=pool_count, seed=seed)
        else:
            return jsonify({"error": f"unknown tournament type {kind}"}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_report_json(
        report, availability=t.availability, rankings=t.rankings,
        team_kind="club" if kind == "real_club" else "nation",
    ))


# -- API: interactive ("my team") tournaments ----------------------------
# Same tournament modes as `/api/tournament/run`, but the user picks which
# team is theirs: every fixture NOT involving that team is auto-simmed
# exactly as before, but a fixture that DOES involve it pauses, mid-
# tournament, on the same pausable "live match" flow the single-friendly
# live match uses (`_LIVE_MATCHES`, `/api/match/live/.../continue` +
# `.../substitute`) - so the user can actually play their own matches out
# while the rest of the draw simulates itself around them.
#
# Implementation: `Tournament`/`CustomTournament` still run start-to-finish,
# synchronously, in their own existing `run_*` methods - no rewrite of the
# bracket/pool logic into a generator. Instead each session's tournament
# runs on a background thread; its `pause_hook` (passed to `Tournament`)
# blocks that thread on a `threading.Event` the moment it hits a `my_team`
# fixture, after registering a live match the same way a single friendly
# would. The Flask request thread that kicked things off (or that later
# resumes it) waits on a separate "state changed" event and returns as soon
# as the tournament thread either pauses or finishes - so each HTTP call
# still gets a normal, bounded response, never streaming or polling.
@dataclass
class TournamentSession:
    state_changed: threading.Event
    resume_event: threading.Event
    status: str = "running"  # "running" | "paused" | "finished" | "error"
    live_session_id: Optional[str] = None
    home_name: Optional[str] = None
    away_name: Optional[str] = None
    # Only used by the spatial-engine branch of `pause_hook`/the resume
    # endpoint - the old-engine `LiveMatch` already carries this on its own
    # `result.home_advantage_for`, built at `/resume` time from this instead.
    pending_home_advantage_for: Optional[str] = None
    pending_decide_winner: bool = False
    pending_result: Optional[MatchResult] = None
    report: Optional[TournamentReport] = None
    error: Optional[str] = None
    thread: Optional[threading.Thread] = None
    # Every fixture's result, in play order, as soon as it's resolved -
    # auto-simmed ones and my_team's own - so the web UI can show a running
    # "results so far" feed instead of only the single final report.
    completed: List[MatchResult] = field(default_factory=list)
    # Current stage name + live standings/pools/bracket, refreshed after
    # every match (see `_tournament_progress_json`) - lets the web UI show
    # "what stage am I in, what's the table like right now" mid-tournament.
    progress: Optional[dict] = None
    # The running `Tournament`/`CustomTournament` instance's own
    # `TournamentAvailability`, once it exists - lets `_injury_report_json`
    # compute a LIVE "matches remaining" for each injury (see
    # `_tournament_session_state_json`).
    availability: Optional[object] = None
    # The running instance's own `TeamRankingTracker` (12b), once it
    # exists - same convention/timing as `availability` above, lets
    # `_team_form_json` compute a live "Team form / rankings" section.
    rankings: Optional[object] = None
    # "nation" | "club" - `rankings`/`TeamRankingTracker` is a real
    # reimplementation of World Rugby's own NATIONAL ranking formula (see
    # its own module docstring); it has no real meaning for a domestic
    # club (no such official ranking exists), so "Team form" is suppressed
    # entirely for a `kind == "real_club"` tournament rather than show a
    # club a national-team-formula number that isn't real.
    team_kind: str = "nation"
    # Phase 2 of the global engine switch (index.html's header toggle,
    # app_engine_choice.js): "old" | "spatial" - set once at
    # `/api/tournament/start` from the request body's `engine` field, read
    # by `pause_hook`/`_tournament_session_state_json`/the resume endpoint
    # to know which session registry (`_LIVE_MATCHES` vs
    # `api_spatial_demo._SPATIAL_DEMO_SESSIONS`) `live_session_id` lives in.
    # Auto-simmed fixtures are completely unaffected either way - only the
    # one fixture `my_team` actually plays goes through this.
    engine: str = "old"


_TOURNAMENT_SESSIONS: Dict[str, TournamentSession] = {}
_next_tournament_session_id = 1


def _build_tournament(kind: str, body: dict, teams: Dict[str, Team], squads: Dict[str, List[Player]],
                       my_team: Optional[str], pause_hook, on_match_played, holder: dict) -> TournamentReport:
    """`holder['instance']` is set to the `Tournament`/`CustomTournament`
    right after construction, before its `run_*` is called - this is how
    `_run_tournament_session` gets a live reference to read
    `current_stage`/`current_standings`/`current_pools`/`current_bracket`
    off of while the tournament is still running (they're the only thing
    the caller has *during* the run; the return value is just the final
    report)."""
    seed = body.get("seed")
    if kind == "real":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played)
        holder["instance"] = t
        if body["key"] == "nations_championship":
            return t.run_nations_championship(int(body.get("season", "2026")), seed=seed)
        if body["key"] == "rugby_europe_championship":
            return t.run_rugby_europe_championship(body.get("season", "2026"), seed=seed)
        if body["key"] == "pacific_nations_cup":
            return t.run_pacific_nations_cup(body.get("season", "2025"), seed=seed)
        return t.run_real(body["key"], season=body.get("season", "2026"), seed=seed)
    if kind == "real_club":
        from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played)
        holder["instance"] = t
        return t.run_real_club(body["league"], season=body.get("season", CLUB_DEFAULT_SEASON), seed=seed)
    if kind == "world_cup_2027":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played)
        holder["instance"] = t
        return t.run_world_cup_2027(fixture_mode=body.get("fixture_mode", "specific"), seed=seed)
    if kind == "historical_world_cup":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played, historical=True)
        holder["instance"] = t
        return t.run_historical_world_cup(int(body["year"]), seed=seed)
    if kind == "historical_six_nations":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played, historical=True)
        holder["instance"] = t
        return t.run_historical_six_nations(int(body["year"]), seed=seed)
    if kind == "historical_rugby_championship":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played, historical=True)
        holder["instance"] = t
        return t.run_historical_rugby_championship(int(body["year"]), seed=seed)
    if kind == "custom":
        fmt = body.get("format", "round_robin")
        pool_count = int(body.get("pool_count", 2))
        t = CustomTournament(
            teams=teams, format=fmt, squads=squads, my_team=my_team, pause_hook=pause_hook,
            on_match_played=on_match_played,
        )
        holder["instance"] = t
        return t.run(pool_count=pool_count, seed=seed)
    raise ValueError(f"unknown tournament type {kind}")


def _run_tournament_session(session: TournamentSession, kind: str, body: dict,
                             teams: Dict[str, Team], squads: Dict[str, List[Player]], my_team: Optional[str]):
    # Manager-controls pass applied to EVERY match mode, not just a single
    # friendly: the user's own team gets the exact same selectable tactics
    # (`tactics`, a one-time choice applied to every one of their fixtures
    # across the whole tournament - real coaches don't re-pick a gameplan
    # before every single match either) and in-match penalty decisions
    # (`decision_teams=[my_team]`) here that Friendly/Draft mode already
    # has - the opponent, whoever it is that match, keeps auto-deciding
    # both exactly as before.
    from .api_single_match import _start_live_match

    tactics = {my_team: body["tactics"]} if my_team and body.get("tactics") else None
    favored_players = {my_team: body["favored_player"]} if my_team and body.get("favored_player") else None
    # Phase 2 of the global engine switch: set once, read by `pause_hook`
    # below (and `_tournament_session_state_json`) - every OTHER fixture in
    # this tournament is auto-simmed with `MatchEngine` regardless, same as
    # before this round, only `my_team`'s own paused fixture is affected.
    session.engine = "spatial" if body.get("engine") == "spatial" else "old"

    holder: dict = {}

    def pause_hook(home_name, away_name, home_team, away_team, seed, initial_condition=None, decide_winner=False,
                   home_advantage_for=None):
        if session.engine == "spatial":
            from .api_spatial_demo import _SPATIAL_DEMO_SESSIONS
            from .engine.spatial.simulation import SpatialSimulation

            sim = SpatialSimulation(home_team, away_team, seed=seed)
            my_side = "home" if my_team == home_name else "away" if my_team == away_name else None
            sim.manual_penalty_sides = {my_side} if my_side else set()
            live_session_id = uuid.uuid4().hex
            _SPATIAL_DEMO_SESSIONS[live_session_id] = sim
            session.live_session_id = live_session_id
            session.home_name, session.away_name = home_name, away_name
            session.pending_home_advantage_for = home_advantage_for
            session.pending_decide_winner = decide_winner
            session.status = "paused"
            instance = holder.get("instance")
            if instance is not None:
                session.progress = _tournament_progress_json(instance)
            session.resume_event.clear()
            session.state_changed.set()
            session.resume_event.wait()
            return session.pending_result
        live_session_id = _start_live_match(
            home_team, away_team, seed, initial_condition, decide_winner=decide_winner,
            tactics=tactics, decision_teams=[my_team] if my_team else None,
            favored_players=favored_players,
            # Real fixture home advantage (e.g. a genuine Six Nations home
            # game) was previously dropped entirely for any human-played,
            # pausable fixture - `_play`'s own auto-simmed branch below has
            # always had it, only this interactive path didn't. Without it,
            # `result.home_advantage_for` stayed `None` for every such
            # match, which the frontend's `shouldPlayCheer` reads as
            # "neutral venue" - so the away side's scores wrongly played
            # the crowd-cheer sfx too (user-reported: a Six Nations away
            # team's try shouldn't cheer at all, only the true home side's).
            # Known remaining gap: when the advantaged side sits in the
            # AWAY slot of this specific fixture (e.g. a World Cup host
            # drawn away in a pool match - see `Tournament._play`'s own
            # swap branch for the auto-simmed case), this live engine has
            # no way to give IT the real in-match STAT advantage without
            # reassigning which Team object is "home" mid-session, which
            # would desync `session.home_name`/`away_name` from the live
            # engine's own labels - left without the stat boost in that
            # case (no regression from before this fix, just not yet
            # handling that rarer case either).
            home_advantage=(home_advantage_for == home_name),
            # The CHEER sfx, unlike the stat boost above, isn't scoped to
            # "self.home" at all (see `_start_live_match`'s `cheer_for`
            # docstring) - so it can (and should) always correctly follow
            # `home_advantage_for` regardless of which slot the advantaged
            # side is in. A World Cup host playing THIS fixture away still
            # only cheers for itself, never the true away/visiting side.
            cheer_for=home_advantage_for,
            # Every tournament/season fixture gets the same real kickoff
            # (minute 0, no auto-advance) a Friendly/Draft pre-match live
            # match now does - see `_start_live_match`'s own comment. The
            # frontend shows a pre-match screen (adjust tactics for this
            # specific match / "Start match" / "Simulate match") before
            # ever calling `/continue` for the first time.
            auto_advance_to_first_checkpoint=False,
        )
        session.live_session_id = live_session_id
        session.home_name, session.away_name = home_name, away_name
        session.status = "paused"
        # Real bug fix: `session.progress` (read by the frontend as
        # `progress.stage`, shown next to "Now playing: ...") was only ever
        # refreshed by `on_match_played`, i.e. once the PREVIOUS fixture
        # finished - so a paused fixture's own stage label was always one
        # match stale (e.g. a tournament's actual Final paused showing
        # "semi-final", since that was the last fully-played round at the
        # time of this pause). `instance.current_stage` is already updated
        # to THIS fixture's real stage (set at the top of each `run_*`
        # knockout round, before any match in that round is played), so
        # refresh `session.progress` here too, right before blocking -
        # this is what made a real single-elimination tournament's final
        # stretch LOOK like the same round was being replayed twice, the
        # user's exact report, even though the actual bracket/results were
        # always correct underneath.
        instance = holder.get("instance")
        if instance is not None:
            session.progress = _tournament_progress_json(instance)
        session.resume_event.clear()
        session.state_changed.set()
        session.resume_event.wait()
        return session.pending_result

    def on_match_played(home_name, away_name, result):
        session.completed.append(result)
        instance = holder.get("instance")
        if instance is not None:
            session.progress = _tournament_progress_json(instance)
            session.availability = instance.availability
            session.rankings = instance.rankings

    try:
        report = _build_tournament(kind, body, teams, squads, my_team, pause_hook, on_match_played, holder)
        session.report = report
        session.status = "finished"
    except ValueError as e:
        session.error = str(e)
        session.status = "error"
    except Exception as e:  # pragma: no cover - defensive, surfaces instead of hanging the request
        session.error = f"unexpected error: {e}"
        session.status = "error"
    finally:
        session.state_changed.set()


@bp.post("/api/tournament/start")
def api_tournament_start():
    """Same body as `/api/tournament/run`, plus `my_team` (a display name
    already present in `team_ids`/`squad_player_ids`). Starts the
    tournament on a background thread and blocks until it either pauses on
    the user's own first fixture or (if `my_team` is absent, not in this
    tournament, or the tournament finishes without the thread ever
    reaching a `my_team` fixture) runs straight through to completion -
    either way the response is the resulting state, same shape
    `/api/tournament/<id>/resume` returns."""
    global _next_tournament_session_id
    body = request.get_json(force=True)
    kind = body["type"]
    team_ids: Dict[str, str] = body.get("team_ids", {})
    squad_player_ids: Dict[str, List[int]] = body.get("squad_player_ids", {})
    my_team: Optional[str] = body.get("my_team") or None

    teams: Dict[str, Team] = {}
    for name, tid in team_ids.items():
        team = _TEAMS.get(tid)
        if team is None:
            return jsonify({"error": f"unknown team_id for {name}"}), 400
        teams[name] = team

    squads: Dict[str, List[Player]] = {}
    for name, pids in squad_player_ids.items():
        pool = [_PLAYER_BY_ID[pid] for pid in pids if pid in _PLAYER_BY_ID]
        if not pool:
            return jsonify({"error": f"no known players in the squad pool for {name}"}), 400
        squads[name] = pool

    session_id = f"ts{_next_tournament_session_id}"
    _next_tournament_session_id += 1
    session = TournamentSession(
        state_changed=threading.Event(), resume_event=threading.Event(),
        team_kind="club" if kind == "real_club" else "nation",
    )
    _TOURNAMENT_SESSIONS[session_id] = session

    thread = threading.Thread(
        target=_run_tournament_session, args=(session, kind, body, teams, squads, my_team), daemon=True,
    )
    session.thread = thread
    thread.start()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_tournament_session_state_json(session_id, session))


@bp.post("/api/tournament/<session_id>/resume")
def api_tournament_resume(session_id: str):
    """Call once the user's own live match (started by the pause above,
    under `live_match.session_id`) is finished - its result is handed back
    into the tournament's ongoing standings/bracket, and the tournament
    auto-advances again until either the next `my_team` fixture pauses it
    or the tournament ends."""
    from .api_single_match import _LIVE_MATCHES

    session = _TOURNAMENT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown tournament session {session_id}"}), 404
    if session.status != "paused":
        return jsonify({"error": f"tournament session {session_id} is not paused (status: {session.status})"}), 400

    if session.engine == "spatial":
        from .api_spatial_demo import FULL_MATCH_SECONDS, _SPATIAL_DEMO_SESSIONS
        from .engine.spatial.result_adapter import resolve_spatial_knockout_tie, spatial_result_to_match_result

        sim = _SPATIAL_DEMO_SESSIONS.get(session.live_session_id)
        if sim is None or sim.state.clock_seconds < FULL_MATCH_SECONDS:
            return jsonify({"error": "the live match for this pause point hasn't finished yet - "
                                      "keep polling /api/spatial_demo/.../state until it reports finished"}), 400
        result = spatial_result_to_match_result(sim, home_advantage_for=session.pending_home_advantage_for)
        if session.pending_decide_winner:
            resolve_spatial_knockout_tie(result)
        session.pending_result = result
        del _SPATIAL_DEMO_SESSIONS[session.live_session_id]
    else:
        live = _LIVE_MATCHES.get(session.live_session_id)
        if live is None or not live.is_finished():
            return jsonify({"error": "the live match for this pause point hasn't finished yet - "
                                      "use /api/match/live/.../continue (and .../substitute) to finish it first"}), 400
        session.pending_result = live.result
    session.state_changed.clear()
    session.resume_event.set()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_tournament_session_state_json(session_id, session))


@bp.get("/api/tournament/<session_id>/status")
def api_tournament_status(session_id: str):
    session = _TOURNAMENT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown tournament session {session_id}"}), 404
    return jsonify(_tournament_session_state_json(session_id, session))


from .webapp_state import app as _app
_app.register_blueprint(bp)
