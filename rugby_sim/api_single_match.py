"""Blueprint for the single/live match engine: a one-off friendly, the
"Legends vs. Dream Team" experimental matchup, Monte Carlo previews, and the
pausable "live" match (mid-match substitutions/tactics/penalty decisions).

Pulled out of the monolithic `webapp.py` - see `webapp_state.py`'s own
module docstring for the general reasoning behind this split. `_LIVE_MATCHES`
(the pausable-match session registry) lives here, not in `webapp_state.py`,
because this module is the only OWNER of that registry - Tournament/Season
mode only ever read an existing session via `_start_live_match`/
`_live_match_state_json`, they never create `_LIVE_MATCHES` entries
themselves.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from flask import Blueprint, jsonify, request

from .data.dream_team import DREAM_TEAM_DEFAULT_NAME, available_dream_team_years, get_dream_team_pool
from .data.legends import get_all_legends
from .engine import MatchEngine
from .engine.match_engine import MAX_SUBSTITUTIONS, PENALTY_CHOICES
from .models import Player, Position, Team
from .tournament.monte_carlo import (
    DEFAULT_MONTE_CARLO_RUNS, MAX_MONTE_CARLO_RUNS, aggregate_monte_carlo, run_monte_carlo_matches,
)
from .tournament.spatial_monte_carlo import (
    DEFAULT_SPATIAL_MONTE_CARLO_RUNS, MAX_SPATIAL_MONTE_CARLO_RUNS, run_spatial_monte_carlo_matches,
)
from .webapp_json import _live_match_state_json, _match_json
from .webapp_state import _PLAYER_BY_ID, _TEAMS, _dedupe_players_by_name, _register

bp = Blueprint("single_match", __name__)


# -- API: run a single match --------------------------------------------
@bp.post("/api/match")
def api_match():
    body = request.get_json(force=True)
    home = _TEAMS.get(body["home_team_id"])
    away = _TEAMS.get(body["away_team_id"])
    if home is None or away is None:
        return jsonify({"error": "unknown team_id - build both teams first"}), 400
    seed = body.get("seed")
    tactics = body.get("tactics")
    favored_players = body.get("favored_players")

    try:
        result = MatchEngine(home, away, seed=seed, tactics=tactics, favored_players=favored_players).run()
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_match_json(result))


@bp.post("/api/experimental/legends_vs_dreamteam")
def api_experimental_legends_vs_dreamteam():
    """Experimental pitch-visualization test (user's own explicit request:
    a no-team-building, instantly-running fixed matchup to try a new
    continuously-animated player-movement pitch diagram against, without
    touching or risking the existing, proven live-match rendering system
    at all - see `app.js`'s own `renderExperimentalMatch`/
    `computeExperimentalPlayerPositions`, a completely separate code path
    from `renderLiveMatchState`/`computePlayerPositions`).

    A fixed matchup - the full Hall of Fame roster (`get_all_legends()`,
    already 100+ players, plenty for a real bench) vs. EVERY available
    World Rugby Dream Team of the Year edition merged into one pool
    (`available_dream_team_years()` + `get_dream_team_pool(year)` for each,
    deduped by real-person name via the existing `_dedupe_players_by_name`
    - the exact same "mix in dream team years" convention draft mode's own
    `/api/draft/start` already uses above, reused as-is, not reinvented -
    the same real player picked in multiple years, e.g. 2025 and 2026,
    collapses to one `Player` record, keeping whichever year's version was
    encountered first). A single year (2026) only ever has exactly 15
    eligible players, so auto-drafting it alone leaves zero bench - merging
    every year gives a real surplus, so `auto_draft_team`'s own bench-
    filling logic (same as every other auto-drafted team) naturally
    produces a genuine bench and a real substitution becomes testable -
    auto-drafted the same greedy way every other auto-drafted team in this
    app is (`auto_draft_team`, same helper `/api/team/auto` already uses),
    run to completion server-side (`MatchEngine.run()`, same as the plain
    `/api/match` endpoint above - no live/pausable session needed for a
    pure visualization smoke test), and returned via the EXISTING
    `_match_json` shape - already carries everything the new experimental
    renderer needs (`events` with their real `zone`/`side`/`team`, plus
    `home_lineup`/`away_lineup` position/name lists), no new response shape
    invented."""
    home, away = _build_legends_vs_dreamteam_teams()
    seed = request.get_json(force=True, silent=True) or {}

    try:
        result = MatchEngine(home, away, seed=seed.get("seed")).run()
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_match_json(result))


def _build_legends_vs_dreamteam_teams() -> tuple:
    """Same fixed-matchup team-building `api_experimental_legends_vs_dreamteam`
    above already used (Legends vs. every merged Dream Team year), pulled out
    so the live/pausable variant below can reuse it verbatim instead of
    duplicating the pool-building/registration logic."""
    from .data.sources.auto_draft import auto_draft_team

    legends_pool = get_all_legends()
    dreamteam_pool: List[Player] = []
    for year in available_dream_team_years():
        dreamteam_pool.extend(get_dream_team_pool(year))
    dreamteam_pool = _dedupe_players_by_name(dreamteam_pool)
    _register(legends_pool)
    _register(dreamteam_pool)
    home = auto_draft_team("Hall of Fame Legends", legends_pool, short_code="LEG")
    away = auto_draft_team(DREAM_TEAM_DEFAULT_NAME, dreamteam_pool, short_code="WRD")
    return home, away


@bp.post("/api/experimental/legends_vs_dreamteam/live/start")
def api_experimental_legends_vs_dreamteam_live_start():
    """Same fixed Legends vs. Dream Team matchup as the endpoint above, but
    started as a real pausable session through the SAME shared
    `_start_live_match` pipeline every other mode's live match already uses -
    so this experimental screen can offer the real manager controls
    (tactics/favored-player picker, substitutions, position swaps, pending-
    penalty decisions, Monte Carlo preview, pause/resume) via the same
    `renderLiveMatchState` frontend function those modes already render
    with, without altering `_start_live_match`'s own signature or behavior
    for any existing caller. Deliberately separate from (and not a
    replacement for) the plain endpoint above, which still powers the
    original continuous-motion dot pitch unchanged - this is an additional
    panel on the same screen, not a rework of the first one. `pre_match`
    (same convention as `/api/match/live/start`): defaults to True here so
    the tactics/favored-player picker shows before kickoff, same as every
    other mode's live match."""
    home, away = _build_legends_vs_dreamteam_teams()
    body = request.get_json(force=True, silent=True) or {}
    seed = body.get("seed")
    pre_match = bool(body.get("pre_match", True))

    try:
        session_id = _start_live_match(
            home, away, seed, auto_advance_to_first_checkpoint=not pre_match,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_live_match_state_json(session_id, _LIVE_MATCHES[session_id]))


@bp.post("/api/match/monte_carlo")
def api_match_monte_carlo():
    """Runs the SAME two lineups many times (`run_monte_carlo_matches`) and
    returns real percentage distributions (`aggregate_monte_carlo`) instead
    of one single simulated result - the match outcome, each side's real
    scoreline spread, who was Player of the Match and how often, and every
    real per-team stat's own distribution. `n` (optional, default
    `DEFAULT_MONTE_CARLO_RUNS`) is clamped to `MAX_MONTE_CARLO_RUNS`
    server-side regardless of what's requested.

    `engine: "spatial"` (optional, default "old") runs the SAME comparison
    on `SpatialSimulation` instead - a real but much smaller-sample feature
    (see `spatial_monte_carlo.py`'s module docstring for why), so `n` is
    clamped to `MAX_SPATIAL_MONTE_CARLO_RUNS` on that path instead."""
    body = request.get_json(force=True)
    home = _TEAMS.get(body["home_team_id"])
    away = _TEAMS.get(body["away_team_id"])
    if home is None or away is None:
        return jsonify({"error": "unknown team_id - build both teams first"}), 400
    tactics = body.get("tactics")
    seed_start = int(body.get("seed_start", 0))

    try:
        if body.get("engine") == "spatial":
            n = int(body.get("n", DEFAULT_SPATIAL_MONTE_CARLO_RUNS))
            n = max(1, min(n, MAX_SPATIAL_MONTE_CARLO_RUNS))
            results = run_spatial_monte_carlo_matches(home, away, n, seed_start=seed_start, tactics=tactics)
        else:
            n = int(body.get("n", DEFAULT_MONTE_CARLO_RUNS))
            n = max(1, min(n, MAX_MONTE_CARLO_RUNS))
            results = run_monte_carlo_matches(home, away, n, seed_start=seed_start, tactics=tactics)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(aggregate_monte_carlo(results, home.name, away.name))


# -- API: a pausable "live" match, for mid-match substitutions -----------
# Checkpoints a live match pauses at - same convention as the interactive
# CLI's SUB_CHECKPOINTS (rugby_sim/interactive_cli.py).
LIVE_MATCH_CHECKPOINTS = [20, 40, 60, 70]

_LIVE_MATCHES: Dict[str, MatchEngine] = {}
_next_live_match_id = 1

# Sentinel distinguishing "no explicit cheer-eligibility override given" (use
# the engine's own `home_advantage_for` - correct for every normal real-fixture
# case) from an explicit override, including an explicit `None` (force
# neutral) - see `_start_live_match`'s `cheer_for` param.
_CHEER_FOR_UNSET = object()


def _start_live_match(home: Team, away: Team, seed: Optional[int], initial_condition: Optional[Dict[int, float]] = None,
                       decide_winner: bool = False, weather: str = "dry",
                       tactics: Optional[Dict[str, Dict[str, str]]] = None,
                       decision_teams: Optional[list] = None,
                       favored_players: Optional[Dict[str, str]] = None,
                       auto_advance_to_first_checkpoint: bool = True,
                       home_advantage: bool = False, cheer_for=_CHEER_FOR_UNSET) -> str:
    """Starts a pausable match (engine advanced to its first checkpoint) and
    registers it in `_LIVE_MATCHES`, returning its session id. Shared by the
    single-friendly `/api/match/live/start` endpoint and the interactive
    tournament's pause hook, which needs the exact same pausable flow for
    whichever fixture involves the user's own team. `initial_condition`:
    see `MatchEngine.__init__` - carries a squads-mode team's short-rest
    stamina penalty (if any) into their own interactively-played match too,
    same as an auto-simmed one (`Tournament._play`). `decide_winner`: see
    `MatchEngine.__init__` - set True for a Classic Match whose catalog
    entry is `must_have_winner` (a real knockout fixture), so a tie at full
    time goes to extra time/sudden death/a kicking competition here too,
    through this SAME pausable checkpoint loop (the engine's own
    `is_finished`/`_advance_one_drive` primitives already handle it - no
    separate wiring needed for the live flow). `weather`: defaults to the
    engine's own "dry" default for every caller except the Classic Matches
    flow, which passes the REAL historical weather for that match's real
    venue+date (see `data/sources/historical_weather.py` and
    `api_classic_matches_start` below) - the first real caller of this
    param anywhere in the app (see `MATCH_ENGINE_MODEL.md` item 9).

    `cheer_for`: decouples "who gets the crowd-cheer sfx" from `home_advantage`
    (which only ever boosts `self.home`'s own in-match stats - see
    `MatchEngine.__init__`'s docstring for why). Needed for a World Cup
    fixture: the host nation should ALWAYS be the only side that cheers,
    regardless of which slot (home/away) THIS particular fixture happens to
    put them in - something a single home/away-relative boolean can't
    express. Left at the `_CHEER_FOR_UNSET` sentinel (default) for every
    ordinary caller, which falls back to the engine's own
    `result.home_advantage_for` (see `_live_match_state_json`) - exactly the
    pre-existing behavior. Pass an explicit team name (or `None`, to force a
    neutral venue) to override that for this one match."""
    global _next_live_match_id
    engine = MatchEngine(
        home, away, seed=seed, initial_condition=initial_condition,
        decide_winner=decide_winner, weather=weather, tactics=tactics,
        decision_teams=decision_teams, favored_players=favored_players,
        home_advantage=home_advantage,
    )
    if cheer_for is not _CHEER_FOR_UNSET:
        engine._cheer_for_override = cheer_for
    engine.start()
    # Pre-match screen (manager controls pass follow-up): a manager should
    # get to set tactics BEFORE a single minute is simulated, not only once
    # the match is already live - so `auto_advance_to_first_checkpoint=False`
    # (every tournament/season/classic-match fixture, and an opted-in
    # friendly/draft one) leaves the engine sitting at a real, genuine
    # kickoff (`minute == 0`, zero events) instead of immediately jumping to
    # the first checkpoint. The frontend reads that exact state (minute 0,
    # no events) as "not kicked off yet" and shows a pre-match screen
    # (tactics picker + "Start match"/"Simulate match") before ever calling
    # `/continue` for the first time.
    if auto_advance_to_first_checkpoint:
        if LIVE_MATCH_CHECKPOINTS:
            engine.advance_to(LIVE_MATCH_CHECKPOINTS[0])
        else:
            engine.finish()
    session_id = f"live{_next_live_match_id}"
    _next_live_match_id += 1
    _LIVE_MATCHES[session_id] = engine
    return session_id


@bp.post("/api/match/live/start")
def api_match_live_start():
    """Starts a pausable match - advances straight to the first checkpoint
    (not minute 0) so the very first response already has something to
    react to. The frontend keeps calling .../continue to reach each
    further checkpoint, optionally calling .../substitute in between.
    `decide_winner` (optional, default False): the frontend's Classic
    Matches flow passes `match.must_have_winner` here for a real knockout
    classic match, so a tie goes to extra time/sudden death/a kicking
    competition instead of just ending level - see
    `MatchEngine.__init__`. `weather` (optional, default "dry"): the
    Classic Matches flow passes the real historical weather category for
    that match's real venue+date here (see `_classic_match_json`'s
    `real_conditions` field) - every other caller leaves it at the
    engine's own default."""
    body = request.get_json(force=True)
    home = _TEAMS.get(body["home_team_id"])
    away = _TEAMS.get(body["away_team_id"])
    if home is None or away is None:
        return jsonify({"error": "unknown team_id - build both teams first"}), 400
    seed = body.get("seed")
    decide_winner = bool(body.get("decide_winner", False))
    weather = str(body.get("weather", "dry"))
    tactics = body.get("tactics")
    decision_teams = body.get("decision_teams")
    favored_players = body.get("favored_players")
    # `pre_match: true` (the web UI's default for every mode - see
    # `renderPreMatchScreen` in app.js) leaves the engine at a genuine
    # kickoff instead of jumping straight to the first checkpoint - see
    # `_start_live_match`'s own docstring/comment above.
    pre_match = bool(body.get("pre_match", False))
    # `home_advantage` (optional, default False - every caller except
    # Classic Matches leaves this unset): the Classic Matches flow passes
    # True when its own `cheer_for` (below) names the team in the HOME
    # slot - real stat boost, scoped to `self.home` same as everywhere
    # else. `cheer_for` (optional, default: no override - falls back to
    # whatever `home_advantage` implies): the real team NAME that should
    # get the crowd-cheer sfx, regardless of home/away slot - needed for a
    # Classic Match whose real World Cup host happens to be in the AWAY
    # slot of this specific catalog entry (see `_classic_match_cheer_for`/
    # `_start_live_match`'s own docstring). `None`/absent for a plain
    # Friendly/Draft match (no real fixture at all).
    home_advantage = bool(body.get("home_advantage", False))
    cheer_for = body.get("cheer_for", _CHEER_FOR_UNSET)

    try:
        session_id = _start_live_match(
            home, away, seed, decide_winner=decide_winner, weather=weather, tactics=tactics,
            decision_teams=decision_teams, favored_players=favored_players,
            auto_advance_to_first_checkpoint=not pre_match, home_advantage=home_advantage,
            cheer_for=cheer_for,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_live_match_state_json(session_id, _LIVE_MATCHES[session_id]))


@bp.post("/api/match/live/<session_id>/continue")
def api_match_live_continue(session_id: str):
    """Advances to the next checkpoint (or finishes the match, finalizing
    stats/Player of the Match, once checkpoints are exhausted).

    `stop_on_incident_for` (optional body field, list of team names): the
    web UI passes whichever side(s) the human actually controls here - if
    one of THEIR players gets a red card or injury before the next fixed
    checkpoint, this stops right there instead of playing on, and the
    frontend jumps straight to the team-management/tactics screen (see
    `liveTeamPitchHtml`/`renderLiveMatchState`). Omitted/empty for any
    caller that doesn't care (every non-web caller, and an AI-vs-AI
    friendly) - identical to the old always-play-to-the-next-checkpoint
    behavior."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    if engine.is_finished():
        return jsonify(_live_match_state_json(session_id, engine))

    body = request.get_json(silent=True) or {}
    stop_on_incident_for = set(body.get("stop_on_incident_for") or [])

    remaining = [m for m in LIVE_MATCH_CHECKPOINTS if m > engine.minute]
    target_checkpoint = remaining[0] if remaining else None
    if target_checkpoint is not None:
        engine.advance_to(target_checkpoint, stop_on_incident_for=stop_on_incident_for or None)
    else:
        engine.finish(stop_on_incident_for=stop_on_incident_for or None)

    state = _live_match_state_json(session_id, engine)
    if engine.is_finished():
        state["result"] = _match_json(engine.result)
    # True when this call stopped EARLY because of a red card/injury to one
    # of `stop_on_incident_for`'s teams, rather than reaching the checkpoint
    # it was actually asked for (or finishing) - the frontend uses this to
    # jump straight to the team-management/tactics screen instead of just
    # quietly landing on an odd-looking minute.
    state["stopped_for_incident"] = bool(
        stop_on_incident_for and not engine.is_finished() and engine._pending_penalty is None
        and (target_checkpoint is None or engine.minute < target_checkpoint)
    )
    return jsonify(state)


@bp.post("/api/match/live/<session_id>/monte_carlo_preview")
def api_match_live_monte_carlo_preview(session_id: str):
    """Opt-in "how would this likely end?" preview for an already-paused
    live match (Friendly/Draft/Tournament/Season all funnel through the
    same `_LIVE_MATCHES` registry - this one endpoint covers every mode
    that calls it). Runs `n` FRESH, independent simulations of the exact
    same two lineups (`engine.home`/`engine.away`) - never peeks at or
    reuses the live match's own actual seed/progress, so this is purely an
    informational side panel, not a spoiler of the specific match actually
    being played out. The caller decides whether to show this at all (not
    wired into Classic Matches' flow in the frontend, since that mode's
    whole point is playing out one specific real scenario, not previewing
    aggregate odds for it)."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(silent=True) or {}
    n = int(body.get("n", DEFAULT_MONTE_CARLO_RUNS))
    n = max(1, min(n, MAX_MONTE_CARLO_RUNS))
    results = run_monte_carlo_matches(engine.home, engine.away, n)
    return jsonify(aggregate_monte_carlo(results, engine.home.name, engine.away.name))


@bp.post("/api/match/live/<session_id>/set_tactics")
def api_match_live_set_tactics(session_id: str):
    """Sets or changes one team's tactics for an already-started live
    match - callable before the first checkpoint (a genuine "pick your
    gameplan before kickoff" case) or at any later paused checkpoint (a
    genuine mid-match tactical switch) - see
    `MatchEngine.update_tactics`."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(force=True)
    team_name = body.get("team")
    if team_name not in (engine.home.name, engine.away.name):
        return jsonify({"error": f"unknown team {team_name!r} for this match"}), 400
    engine.update_tactics(team_name, body.get("tactics") or {})
    if "favored_player" in body:
        favored_player = body.get("favored_player")
        if favored_player:
            engine._favored_players[team_name] = favored_player
        else:
            engine._favored_players.pop(team_name, None)
    return jsonify(_live_match_state_json(session_id, engine))


@bp.post("/api/match/live/<session_id>/decide_penalty")
def api_match_live_decide_penalty(session_id: str):
    """Manager-controls pass: applies a decision-team's choice for the
    currently pending penalty (`"posts"`/`"touch"`/`"quick_tap"`/`"scrum"` - see
    `MatchEngine.resolve_pending_decision`/`PENALTY_CHOICES` - or `"auto"`,
    a real 4th option letting the manager skip this one decision and let
    the AI auto-pick exactly as it would for a non-decision team -
    `resolve_pending_decision` already falls through to that same roll for
    any choice it doesn't recognize as "posts"/"touch", so "auto" needs no
    separate engine-side branch), then advances to the next checkpoint
    exactly like `.../continue` - the frontend calls THIS instead of
    `.../continue` whenever the live state it's showing has a non-null
    `pending_penalty`."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    if engine._pending_penalty is None:
        return jsonify({"error": "no penalty decision is currently pending"}), 400
    body = request.get_json(force=True)
    choice = body.get("choice")
    can_go_for_posts = engine._pending_penalty.get("can_go_for_posts", True)
    if choice not in PENALTY_CHOICES and choice != "auto":
        return jsonify({"error": f"invalid choice {choice!r} for this penalty"}), 400
    if choice == "posts" and not can_go_for_posts:
        return jsonify({"error": f"invalid choice {choice!r} for this penalty"}), 400
    engine.resolve_pending_decision(choice)

    remaining = [m for m in LIVE_MATCH_CHECKPOINTS if m > engine.minute]
    if remaining and engine._pending_penalty is None:
        engine.advance_to(remaining[0])
    elif engine._pending_penalty is None:
        engine.finish()

    state = _live_match_state_json(session_id, engine)
    if engine.is_finished():
        state["result"] = _match_json(engine.result)
    return jsonify(state)


@bp.post("/api/match/live/<session_id>/substitute")
def api_match_live_substitute(session_id: str):
    """Manually brings on a specific bench player at a position - the
    "pause, make a substitution" control. `team` is `"home"` or `"away"`;
    `bench_player_id` picks exactly who comes on.

    `count_as_substitution` (optional body field, default True): the
    pre-match team-management screen sends `false` here (kickoff hasn't
    happened yet - this is team SELECTION, not a real replacement) so it
    doesn't cost one of the real 8-per-match substitutions or get capped by
    that limit - see `MatchEngine.apply_substitution`'s own docstring."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(force=True)
    team = engine.home if body.get("team") == "home" else engine.away
    try:
        position = Position(body["position"])
    except ValueError:
        return jsonify({"error": f"unknown position {body.get('position')}"}), 400
    bench_player = _PLAYER_BY_ID.get(body.get("bench_player_id"))
    if bench_player is None:
        return jsonify({"error": "unknown bench_player_id"}), 400
    count_as_substitution = bool(body.get("count_as_substitution", True))

    # Precise failure reason, checked in the same order `apply_substitution`
    # itself checks them - the old combined "(not on the bench, or 8-sub cap
    # reached)" message left the user unable to tell which actually
    # happened (user-reported confusion hitting this on their very first
    # substitution attempt of a match, which turned out to be the cap - a
    # real, already-used-up condition-based auto-substitution earlier in
    # the match, not a bug).
    if count_as_substitution and engine.subs_used(team) >= MAX_SUBSTITUTIONS:
        return jsonify({"error": f"{team.name} has already used all {MAX_SUBSTITUTIONS} substitutions this match"}), 400
    if bench_player not in engine.bench_for(team):
        return jsonify({"error": f"{bench_player.name} is not currently on {team.name}'s bench"}), 400

    ok = engine.apply_substitution(team, position, bench_player=bench_player, count_as_substitution=count_as_substitution)
    if not ok:
        return jsonify({"error": "could not make that substitution"}), 400
    return jsonify(_live_match_state_json(session_id, engine))


@bp.post("/api/match/live/<session_id>/swap")
def api_match_live_swap(session_id: str):
    """Swaps two of a team's own ON-FIELD players between their two
    positions (e.g. fly-half <-> fullback mid-match) - not a substitution,
    see `MatchEngine.swap_positions`. `team` is "home"/"away";
    `position_a`/`position_b` are both currently-filled positions."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(force=True)
    team = engine.home if body.get("team") == "home" else engine.away
    try:
        position_a = Position(body["position_a"])
        position_b = Position(body["position_b"])
    except ValueError:
        return jsonify({"error": "unknown position"}), 400

    ok = engine.swap_positions(team, position_a, position_b)
    if not ok:
        return jsonify({"error": "could not make that swap (both positions must be currently filled, and different)"}), 400
    return jsonify(_live_match_state_json(session_id, engine))


from .webapp_state import app as _app
_app.register_blueprint(bp)
