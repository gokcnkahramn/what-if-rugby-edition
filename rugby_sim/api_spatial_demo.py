"""Blueprint for the Phase 6 spatial-engine tech demo - a standalone,
experimental route group proving the Phase 1-5 spatial simulation
(`rugby_sim/engine/spatial/`) can be driven and visualized through the real
Flask app, via plain polling (no websockets).

Deliberately isolated from every real game mode: its own in-memory session
registry (`_SPATIAL_DEMO_SESSIONS`, separate from `api_single_match.py`'s
`_LIVE_MATCHES`), and no interaction with `match_engine.py` itself.

Phase 7.9b: mirrors the real "Animation test" screen's (`#screen-experimental-3d`,
`api_single_match.py`) own fixed-matchup convention exactly - both the plain
highlight-reel demo and the tactics-enabled flow default to the SAME fixed
Hall of Fame Legends vs. 2026 World Rugby Dream Team matchup
(`_build_legends_vs_dreamteam_teams`, reused directly, not reimplemented), no
team-building step. `home_team_id`/`away_team_id` are still accepted (and
still looked up in the shared `_TEAMS` registry) purely so a caller COULD
override either side, but the current frontend never sends them any more -
this is dead-but-harmless flexibility, not a live code path.
"""

from __future__ import annotations

import threading
import uuid
from typing import Dict

from flask import Blueprint, jsonify, request

from .api_single_match import _build_legends_vs_dreamteam_teams
from .engine.spatial.constants import FULL_MATCH_SECONDS, SIM_DT
from .engine.spatial.result_adapter import build_spatial_player_stats
from .engine.spatial.simulation import SpatialSimulation
from .engine.spatial.snapshots import match_state_to_json
from .models import Position
from .webapp_state import _ID_BY_PLAYER, _PLAYER_BY_ID, _TEAMS

bp = Blueprint("spatial_demo", __name__)

_SPATIAL_DEMO_SESSIONS: Dict[str, SpatialSimulation] = {}

# "Simulate rest of match" (user-reported request: the 1x/2x/4x/8x speed
# control still takes several real minutes to finish an 80-minute match via
# 150ms polling, far slower than the Old Engine's own instant "skip to end").
# A full match's remaining ticks take real CPU seconds to compute (see
# `_run_highlights_job`'s own measurement: ~40s for a full 72000-tick match),
# too slow to run inline in one request/response - so this runs in a
# background thread against the session's EXISTING `sim` object (continuing
# the user's actual in-progress match, substitutions/tactics included, unlike
# the separate highlights feature below which always starts a fresh one).
# Tracks which sessions currently have a fast-forward thread running, so
# `/state`'s own per-poll `sim.step()` calls skip themselves while the
# background thread owns stepping - two threads calling `sim.step()`
# concurrently would race on the same mutable simulation state.
_FAST_FORWARDING: Dict[str, bool] = {}


def _run_skip_to_end_job(session_id: str, sim: SpatialSimulation) -> None:
    try:
        while sim.state.clock_seconds < FULL_MATCH_SECONDS:
            # A pending penalty decision pauses `sim.step()` into a no-op
            # (see `SpatialSimulation.step`'s own pause gate) - auto-resolve
            # it the same way the Old Engine's own "Skip to end" button does
            # (`choice: "auto"`, `app_live_match.js`), or this loop would
            # spin forever doing nothing.
            if sim.pending_penalty is not None:
                sim.resolve_pending_decision("auto")
            # The user explicitly asked to fast-forward, so an existing
            # manual pause (e.g. mid-decision) shouldn't block it either.
            sim.paused = False
            sim.step()
    finally:
        _FAST_FORWARDING.pop(session_id, None)

# How many sim ticks to advance per `/state` poll - at 15Hz (SIM_DT), 2 ticks
# is ~0.133s of sim time per poll. Paired with the client's 100ms poll
# interval (app_spatial_demo.js), this keeps the same ~1.33x sim-time-per-
# wall-clock-second ratio as the old 6-ticks/300ms pairing (0.4s/0.3s =
# 0.133s/0.1s = 1.333x), just refreshed 3x as often for smoother motion.
TICKS_PER_POLL = 2

# A full match in this engine is a fixed 80 real-world minutes (4800s) at the
# simulation's own 15Hz tick rate - see tests/test_spatial_engine.py's own
# `_run(..., total_s=4800)` convention, which this mirrors exactly. Phase 1
# of the global engine switch (Friendly match) needs a real "this match is
# over" signal to hand off to that mode's normal finish screen - unlike the
# fixed-tick-count highlights job below, a live-controlled/polled session
# has no other natural stopping point, so `/state` (and every other
# manager-control endpoint, via `_session_state_json`) now reports
# `finished: true` once the clock reaches this point, and stops advancing
# the clock any further. `FULL_MATCH_SECONDS` itself now lives in
# `constants.py` (single source of truth - `SpatialSimulation.step()` needs
# the same value to know when half-time is due, see `HALF_TIME_SECONDS`).
FULL_MATCH_TICKS = int(round(FULL_MATCH_SECONDS / SIM_DT))


@bp.post("/api/spatial_demo/start")
def api_spatial_demo_start():
    """Phase 7.9b: defaults to the fixed Hall of Fame Legends vs. 2026 World
    Rugby Dream Team matchup (same as the real "Animation test" screen),
    same as `/api/spatial_demo/highlights/start` below. Still optionally
    accepts real `home_team_id`/`away_team_id` (looked up in the shared
    `_TEAMS` registry) for a caller that wants to override either side, but
    the frontend no longer exposes any team-picking UI for this screen.

    Also optionally accepts `home_tactics`/`away_tactics` (the same
    `{"attack_shape": "forward_heavy", ...}` shape `team_tactics.build_stance`
    already parses, see Phase 7) - defaults to a balanced stance for either
    side if omitted, same as every verification script's own default.

    Phase 7.9c: also optionally accepts `manual_control` (list of "home"/
    "away", or omitted/empty) - whichever side(s) are named there get a real
    pending-penalty pause (`sim.manual_penalty_sides`, see
    `simulation.py`'s `_award_penalty`/`resolve_pending_decision`) instead of
    the AI auto-pick every other caller (e.g. the Phase 7.8 highlight-reel
    background job, which never passes this) still gets unchanged. This is
    the one flag that distinguishes a genuine "Live-controlled match" session
    from the fire-and-forget highlight-reel one - both still share this same
    `/start` endpoint and `SpatialSimulation` class.
    """
    body = request.get_json(silent=True) or {}
    # Same convention as `MatchEngine`/`api_single_match.py`: an explicit
    # seed is honored (tests rely on this for determinism), but when none is
    # given, `random.Random(None)` below seeds itself from OS entropy -
    # previously this defaulted to a hardcoded `1`, so every single match run
    # was identical. Caught 2026-12 when the user reported the exact same
    # "LEG 3-72 WRD" scoreline across multiple separate runs.
    seed = body.get("seed")

    home_team_id = body.get("home_team_id")
    away_team_id = body.get("away_team_id")
    home = _TEAMS.get(home_team_id) if home_team_id else None
    away = _TEAMS.get(away_team_id) if away_team_id else None
    if home is None or away is None:
        fallback_home, fallback_away = _build_legends_vs_dreamteam_teams()
        if home is None:
            home = fallback_home
        if away is None:
            away = fallback_away

    home_tactics = body.get("home_tactics")
    away_tactics = body.get("away_tactics")

    sim = SpatialSimulation(home, away, seed=seed, home_tactics=home_tactics, away_tactics=away_tactics)
    manual_control = body.get("manual_control") or []
    sim.manual_penalty_sides = {s for s in manual_control if s in ("home", "away")}

    session_id = uuid.uuid4().hex
    _SPATIAL_DEMO_SESSIONS[session_id] = sim

    return jsonify(dict(_session_state_json(sim, session_id), session_id=session_id))


def _attach_live_ratings(state_json: dict, sim: SpatialSimulation) -> None:
    """Phase 3 (rating formula work): mutates `state_json["agents"]` in
    place, adding `live_rating` on the same 1-100 wire convention the Old
    Engine's own `_lineup_json` uses (`PlayerMatchStats.rating10 * 10` - the
    frontend's `matchRating10` already divides back down to 1-10 for
    display). Built fresh from `sim.events` on every call (pure/read-only,
    see `build_spatial_player_stats`'s own docstring) - no caching, since a
    poll-driven live view needs this to reflect whatever just happened.
    Agents with no recorded stat yet default to the same 6.0 neutral
    baseline `PlayerMatchStats.rating10` itself starts from, same as the Old
    Engine's `match_rating_for`."""
    if sim.state.clock_seconds <= 0:
        return  # pre-kickoff: no events yet, nothing to rate (same "hide
        # until kickoff" convention the Old Engine's own live pitch marker
        # already follows for its rating badge).
    ratings = {
        (ps.team, ps.player.name): round(ps.rating10 * 10, 1)
        for ps in build_spatial_player_stats(sim)
    }
    home_name, away_name = sim.home.name, sim.away.name
    for agent in state_json.get("agents", []):
        team_name = home_name if agent.get("team_side") == "home" else away_name
        agent["live_rating"] = ratings.get((team_name, agent.get("player_name")), 60.0)


def _session_state_json(sim: SpatialSimulation, session_id: str | None = None) -> dict:
    """Phase 7.9c: the response payload shape every live-controlled-session
    endpoint below returns - the existing `{"state": match_state_to_json(...)}`
    shape every caller (including `/start`, unchanged from before this
    round) already expects, plus the manager-controls state that lives on
    the `SpatialSimulation` object itself rather than `SpatialMatchState`."""
    state_json = match_state_to_json(sim.state)
    _attach_live_ratings(state_json, sim)
    return {
        "state": state_json,
        "paused": sim.paused,
        "pending_penalty": sim.pending_penalty,
        "subs_used": dict(sim._subs_used),
        "bench": {
            side: [{
                "id": _ID_BY_PLAYER.get(id(p)),
                "name": p.name,
                "natural_position": p.natural_position.value,
                "form_level": sim._player_form.get(id(p), 0),
                # Momentum (see MOMENTUM_* in `match_engine.py`): a bench
                # player here is a raw `Player`, not a `PlayerAgent`, but DOES
                # have its own rolled starting momentum in `sim._player_momentum`
                # (same dict/roll as `form_level` above) - combined with the
                # team's shared momentum and bounded, mirroring
                # `SpatialMatchState.momentum_level_for`'s own+team sum exactly,
                # just read from the pre-roll dict instead of a live `PlayerAgent`
                # since this player hasn't been subbed on yet.
                "momentum_level": max(-2, min(2,
                    sim._player_momentum.get(id(p), 0) + sim.state.team_momentum_level(side),
                )),
                # UI parity with the Old Engine's own bench chip (`_bench_json`
                # in webapp_json.py) - a benched player hasn't played yet, so
                # condition is always a full 100, same convention the Old
                # Engine uses pre-match/before being subbed on.
                "natural_fit": round(p.rating_at(p.natural_position), 1),
                "condition": 100.0,
                # Phase: "effect at the position they'd occupy" - the
                # Bring-on dropdown needs to show a bench player's rating at
                # whichever specific position they'd be filling (which
                # depends on which on-field player the user is bringing
                # off), not just their own natural position above.
                "ratings_by_position": {
                    pos.value: round(p.rating_at(pos), 1) for pos in Position
                },
            } for p in sim._bench[side]]
            for side in ("home", "away")
        },
        "finished": sim.state.clock_seconds >= FULL_MATCH_SECONDS,
        # Half-time end-swap (see `SpatialSimulation._swap_ends`) - `None`
        # until it actually fires (a quiet-tick condition, so not exactly at
        # `HALF_TIME_SECONDS`), then the real clock second it happened at, so
        # the frontend can show a one-time "teams have swapped ends" banner
        # instead of silently repositioning everyone with no explanation.
        "half_time_at": next((e["t"] for e in sim.events if e["type"] == "half_time"), None),
        # "Simulate rest of match" in progress on a background thread (see
        # `_run_skip_to_end_job`) - lets the frontend show a "simulating..."
        # indicator while its own poll loop keeps running unchanged, instead
        # of looking frozen for the ~10s+ the fast-forward takes.
        "fast_forwarding": _FAST_FORWARDING.get(session_id, False),
    }


#  Phase 7.19: the live-controlled screen's own speed-multiplier control
# (1x/2x/4x/8x per the user's request) - rather than touching `SIM_DT` or
# `sim.step()` itself (which would also rescale every duration constant the
# engine measures in wall-clock seconds, e.g. `SUBSTITUTION_ANIM_DURATION_S`),
# a multiplier simply runs more ticks per poll. The client's own 150ms poll
# interval is unchanged, so "4x" genuinely means 4x as much sim time advances
# per real second, not just a faster poll cadence.
ALLOWED_SPEED_MULTIPLIERS = (1, 2, 4, 8)


@bp.get("/api/spatial_demo/<session_id>/state")
def api_spatial_demo_state(session_id: str):
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404

    speed = request.args.get("speed", default=1, type=int)
    if speed not in ALLOWED_SPEED_MULTIPLIERS:
        speed = 1

    # While a "skip to end" background thread owns this session (see
    # `_run_skip_to_end_job`), this poll must NOT also call `sim.step()` -
    # two threads stepping the same simulation concurrently would race on its
    # mutable state. Just return a read-only snapshot of wherever the
    # background thread currently is.
    if not _FAST_FORWARDING.get(session_id):
        for _ in range(TICKS_PER_POLL * speed):
            if sim.state.clock_seconds >= FULL_MATCH_SECONDS:
                break
            sim.step()

    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/skip_to_end")
def api_spatial_demo_skip_to_end(session_id: str):
    """User-reported request: "simulate match" / fast-forward to the end,
    like the Old Engine's own "Skip to end" button - unlike the speed
    multiplier (still capped at 8x, several real minutes for a full match via
    150ms polling), this runs the REST of this session's existing match to
    completion on a background thread (continuing the user's own in-progress
    substitutions/tactics, not a fresh match), auto-resolving any pending
    penalty decision along the way. Returns immediately; the frontend's
    existing 150ms `/state` poll loop picks up progress/completion on its
    own (see `fast_forwarding` in `_session_state_json`)."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if sim.state.clock_seconds >= FULL_MATCH_SECONDS:
        return jsonify(_session_state_json(sim, session_id))
    if not _FAST_FORWARDING.get(session_id):
        _FAST_FORWARDING[session_id] = True
        threading.Thread(target=_run_skip_to_end_job, args=(session_id, sim), daemon=True).start()
    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/pause")
def api_spatial_demo_pause(session_id: str):
    """Phase 7.9c manager control: pauses an in-progress live-controlled
    session - `/state` keeps returning the same frozen snapshot (its own
    `sim.step()` calls become no-ops, see `SpatialSimulation.step`) until
    `/resume` is called."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if _FAST_FORWARDING.get(session_id):
        return jsonify({"error": "match is being simulated to the end, manager controls are disabled meanwhile"}), 409
    sim.paused = True
    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/resume")
def api_spatial_demo_resume(session_id: str):
    """Phase 7.9c manager control: resumes a paused session - a no-op if a
    penalty decision is still pending (that can only be cleared by
    `/decide_penalty`, exactly like `match_engine.py`'s own pending-penalty
    gate)."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if _FAST_FORWARDING.get(session_id):
        return jsonify({"error": "match is being simulated to the end, manager controls are disabled meanwhile"}), 409
    if sim.pending_penalty is None:
        sim.paused = False
    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/substitute")
def api_spatial_demo_substitute(session_id: str):
    """Phase 7.9c manager control: the "pause, make a substitution" control -
    mirrors `api_single_match.py`'s own `/substitute` endpoint shape (`team`
    "home"/"away", `position`, `bench_player_id`), delegating to
    `SpatialSimulation.manual_substitute` (reuses the exact same
    `_start_substitution_animation` walk-off/walk-on Phase 7.5 built for the
    AI's own fatigue-triggered subs)."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if _FAST_FORWARDING.get(session_id):
        return jsonify({"error": "match is being simulated to the end, manager controls are disabled meanwhile"}), 409
    body = request.get_json(force=True)
    team_side = "home" if body.get("team") == "home" else "away"
    try:
        position = Position(body["position"])
    except ValueError:
        return jsonify({"error": f"unknown position {body.get('position')}"}), 400
    bench_player = _PLAYER_BY_ID.get(body.get("bench_player_id"))
    if bench_player is None:
        return jsonify({"error": "unknown bench_player_id"}), 400
    ok = sim.manual_substitute(team_side, position, bench_player)
    if not ok:
        return jsonify({"error": "could not make that substitution (not on the bench, no matching active "
                                  "on-field player at that position, or the 8-sub cap is already used up)"}), 400
    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/swap")
def api_spatial_demo_swap(session_id: str):
    """Phase 7.9c manager control: swaps two of a team's own on-field
    players between their two positions - mirrors `api_single_match.py`'s
    own `/swap` endpoint."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if _FAST_FORWARDING.get(session_id):
        return jsonify({"error": "match is being simulated to the end, manager controls are disabled meanwhile"}), 409
    body = request.get_json(force=True)
    team_side = "home" if body.get("team") == "home" else "away"
    try:
        position_a = Position(body["position_a"])
        position_b = Position(body["position_b"])
    except ValueError:
        return jsonify({"error": "unknown position"}), 400
    ok = sim.manual_swap_positions(team_side, position_a, position_b)
    if not ok:
        return jsonify({"error": "could not make that swap (both positions must be currently filled by an "
                                  "active player, and different)"}), 400
    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/set_tactics")
def api_spatial_demo_set_tactics(session_id: str):
    """Phase 7.9c manager control: a real mid-match tactical switch (not
    just the Phase 7.9 pre-match-only choice) - mirrors
    `api_single_match.py`'s own `/set_tactics` endpoint."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if _FAST_FORWARDING.get(session_id):
        return jsonify({"error": "match is being simulated to the end, manager controls are disabled meanwhile"}), 409
    body = request.get_json(force=True)
    team_side = "home" if body.get("team") == "home" else "away"
    sim.update_tactics(team_side, body.get("tactics") or {})
    return jsonify(_session_state_json(sim, session_id))


@bp.post("/api/spatial_demo/<session_id>/decide_penalty")
def api_spatial_demo_decide_penalty(session_id: str):
    """Phase 7.9c manager control: resolves a pending penalty decision for a
    `manual_control` side - mirrors `api_single_match.py`'s own
    `/decide_penalty` endpoint (`"posts"`/`"touch"`/`"quick_tap"`/`"scrum"`,
    or `"auto"` to let the engine's own `_decide_penalty_choice` heuristic
    pick instead, same fallback shape `resolve_pending_decision` already
    gives any choice it doesn't recognize)."""
    sim = _SPATIAL_DEMO_SESSIONS.get(session_id)
    if sim is None:
        return jsonify({"error": "unknown spatial demo session_id - start a new one"}), 404
    if _FAST_FORWARDING.get(session_id):
        return jsonify({"error": "match is being simulated to the end, manager controls are disabled meanwhile"}), 409
    if sim.pending_penalty is None:
        return jsonify({"error": "no penalty decision is currently pending"}), 400
    body = request.get_json(force=True)
    choice = body.get("choice")
    can_go_for_posts = sim.pending_penalty.get("can_go_for_posts", True)
    if choice == "posts" and not can_go_for_posts:
        return jsonify({"error": f"invalid choice {choice!r} for this penalty"}), 400
    sim.resolve_pending_decision(choice)
    return jsonify(_session_state_json(sim, session_id))


# ===================== Phase 7.8: event-paced match highlights =====================
# The continuous bare-dot polling demo above (and the "Play a real match"
# real-team flow built on it) asks a user to watch a dense, literal 80-minute
# simulation unfold tick by tick - impractical to actually sit through, and
# it also puts the spatial engine's own honestly-documented statistical
# residual front and center (Phase 8's calibration work got tries/passes/
# lineouts into realistic ranges but left tackle/ruck/scrum/penalty volume
# still running higher than real rugby even after extensive work - see
# SPATIOTEMPORAL.md's Phase 8 entry). The user's own explicit request: run
# the full match fast, server-side, then let them watch just the NOTABLE
# moments, one at a time, the same way the real "Animation test" screen's
# dot-animation sandbox already presents `match_engine.py`'s drive-based
# events - except here each "moment" is a short REAL clip of the spatial
# engine's own recorded per-tick agent positions around that event, not a
# synthetic formation lerp (the spatial engine already produces real
# continuous coordinates every tick, so there is nothing to synthesize).
#
# This also naturally addresses the "hides the volume anomaly" side of the
# request: only a curated, genuinely rare/notable event vocabulary
# (NOTABLE_EVENT_TYPES below) is ever surfaced - the much more frequent
# pass/tackle/ruck events are recorded and used to reconstruct window
# clips, but never surfaced as their own highlight entries, so an inflated
# ruck/tackle COUNT is simply never shown as a number anywhere on this
# screen. This is a genuine presentation choice, not a numbers fix - the
# underlying rate is still what Phase 8 documented, this view just never
# displays a raw count of the high-volume event types.
from .engine.spatial.match_state import SpatialMatchState  # noqa: F401  (type hint clarity only)

# FULL_MATCH_SECONDS/FULL_MATCH_TICKS are defined above, near TICKS_PER_POLL
# (also used by the live-controlled `/state` endpoint's own full-time check).

# Recording a lightweight position snapshot every tick for a full 72000-tick
# match is unnecessary for a short few-second highlight clip - sampling every
# 5th tick (~0.33s between samples at 15Hz) is still smooth once the client
# lerps between consecutive samples, and cuts the recorded sample count (and
# this endpoint's own memory/CPU footprint) by 5x.
SNAPSHOT_EVERY_N_TICKS = 5

# How much real recorded match time surrounds each highlighted event - a
# short genuine clip of what actually led up to and followed the moment, not
# just a single freeze-frame.
WINDOW_BEFORE_S = 2.4
WINDOW_AFTER_S = 1.8

# The curated "worth showing" event vocabulary - deliberately excludes the
# much higher-volume pass/tackle/ruck/kick/maul_drive/scrum_formed/
# lineout_formed/penalty_choice event types (still recorded into `sim.events`
# as always, just never surfaced as a highlight of their own here).
NOTABLE_EVENT_TYPES = {
    "try", "conversion", "penalty_kick", "penalty_tap_and_go", "drop_goal",
    "card", "knock_on", "scrum_resolved", "lineout_resolved",
}


def _event_description(ev: dict, home_name: str, away_name: str) -> str:
    def team_name(side):
        return home_name if side == "home" else (away_name if side == "away" else side)

    t = ev["type"]
    if t == "try":
        return f"TRY! {ev.get('scorer', '?')} ({team_name(ev.get('team'))})"
    if t == "conversion":
        outcome = "successful" if ev.get("success") else "missed"
        return f"Conversion {outcome} - {ev.get('kicker', '?')} ({team_name(ev.get('team'))})"
    if t == "penalty_kick":
        outcome = "kicked successfully" if ev.get("success") else "kicked wide"
        return f"Penalty {outcome} - {team_name(ev.get('team'))}"
    if t == "penalty_tap_and_go":
        return f"Penalty - {team_name(ev.get('team'))} tap and go"
    if t == "drop_goal":
        outcome = "successful" if ev.get("success") else "missed"
        return f"Drop goal {outcome} - {ev.get('kicker', '?')} ({team_name(ev.get('team'))})"
    if t == "card":
        kind = "Red card" if ev.get("card_type") == "red" else "Yellow card"
        return f"{kind} - {ev.get('player', '?')} ({team_name(ev.get('team'))})"
    if t == "knock_on":
        return f"Knock-on - {ev.get('player', '?')} ({team_name(ev.get('team'))})"
    if t == "scrum_resolved":
        return f"Scrum won by {team_name(ev.get('winning_side'))}"
    if t == "lineout_resolved":
        return f"Lineout won by {team_name(ev.get('winning_side'))}"
    return t


def _run_highlights_job(job_id: str, home: Team, away: Team, seed, home_tactics, away_tactics) -> None:
    """Runs in a background thread - a full 72000-tick match takes ~40s of
    real CPU time (measured directly, not assumed: the spatial engine's own
    per-tick AI/steering/mechanic-resolution cost over a full 80-minute match
    is genuinely this heavy, there was no quick win available here without
    touching the simulation's own gameplay code, which is explicitly out of
    scope for this presentation-layer feature) - far too long to block a
    single-threaded Flask dev server's one request/response cycle, so this
    is dispatched off the request thread entirely; the client polls
    `/api/spatial_demo/highlights/<job_id>` for completion instead."""
    try:
        sim = SpatialSimulation(home, away, seed=seed, home_tactics=home_tactics, away_tactics=away_tactics)

        samples = []  # [(clock_seconds, [(name, is_home, position, x, y), ...], (ball_x, ball_y)), ...]
        for tick in range(FULL_MATCH_TICKS):
            sim.step()
            if tick % SNAPSHOT_EVERY_N_TICKS == 0:
                agents_snap = [
                    (a.player.name, a.team_side == "home", a.position.value, round(a.x, 2), round(a.y, 2))
                    for a in sim.state.agents
                ]
                ball_snap = (round(sim.state.ball.x, 2), round(sim.state.ball.y, 2))
                samples.append((sim.state.clock_seconds, agents_snap, ball_snap))

        # Full-time rating per player, attached as a static value on every
        # frame below - the spatial engine has no true live/incremental
        # rating (unlike the "controlled match" live screen's periodically
        # re-run `_attach_live_ratings`), and this highlight reel only ever
        # shows a match that has already finished in full by the time the
        # client sees any frame, so "how did this player do overall" is an
        # honest, not a fake-live, number here.
        rating_by_name = {ps.player.name: round(ps.rating10, 1) for ps in build_spatial_player_stats(sim)}

        def window_for(t: float):
            lo, hi = t - WINDOW_BEFORE_S, t + WINDOW_AFTER_S
            frames = []
            for (st, agents_snap, ball_snap) in samples:
                if st < lo:
                    continue
                if st > hi:
                    break
                frames.append({
                    "t": round(st, 2),
                    "agents": [
                        {"name": n, "isHome": is_home, "position": p, "x": x, "y": y,
                         "rating": rating_by_name.get(n)}
                        for (n, is_home, p, x, y) in agents_snap
                    ],
                    "ball": {"x": ball_snap[0], "y": ball_snap[1]},
                })
            return frames

        # One forward pass over the FULL event log (not just the notable
        # subset) to track the running score at every point in time - every
        # scoring event already carries its own post-event score_home/
        # score_away, so this is just "remember the most recent one seen so
        # far" rather than re-deriving anything.
        running_home = 0
        running_away = 0
        highlights = []
        for ev in sim.events:
            if "score_home" in ev:
                running_home = ev["score_home"]
            if "score_away" in ev:
                running_away = ev["score_away"]
            if ev["type"] not in NOTABLE_EVENT_TYPES:
                continue
            t = ev["t"]
            highlights.append({
                "type": ev["type"],
                "t": round(t, 1),
                "minute": int(t // 60) + 1,
                "team": ev.get("team") or ev.get("winning_side"),
                "card_type": ev.get("card_type"),
                "text": _event_description(ev, home.name, away.name),
                "score_home": running_home,
                "score_away": running_away,
                "frames": window_for(t),
                # Phase 7.16: lets the frontend draw a kick-spot/kicker
                # marker for kick-type highlights - `kicker` is already on
                # the underlying event for every kick type below.
                "kicker": ev.get("kicker"),
            })

        _HIGHLIGHT_JOBS[job_id] = {
            "status": "done",
            "result": {
                "home_name": home.name,
                "away_name": away.name,
                "home_short_code": home.short_code,
                "away_short_code": away.short_code,
                "final_score_home": sim.state.score_home,
                "final_score_away": sim.state.score_away,
                "referee_name": sim.state.referee.name,
                "highlights": highlights,
            },
        }
    except Exception as exc:  # pragma: no cover - surfaced to the client, not swallowed
        _HIGHLIGHT_JOBS[job_id] = {"status": "error", "error": str(exc)}


_HIGHLIGHT_JOBS: Dict[str, dict] = {}


@bp.post("/api/spatial_demo/highlights/start")
def api_spatial_demo_highlights_start():
    """Kicks off a full 80-minute spatial match in a background thread and
    returns immediately with a `job_id` to poll - see `_run_highlights_job`'s
    own docstring for why this can't just run synchronously in the request."""
    body = request.get_json(silent=True) or {}
    seed = body.get("seed")

    home_team_id = body.get("home_team_id")
    away_team_id = body.get("away_team_id")
    home = _TEAMS.get(home_team_id) if home_team_id else None
    away = _TEAMS.get(away_team_id) if away_team_id else None
    if home is None or away is None:
        fallback_home, fallback_away = _build_legends_vs_dreamteam_teams()
        if home is None:
            home = fallback_home
        if away is None:
            away = fallback_away

    home_tactics = body.get("home_tactics")
    away_tactics = body.get("away_tactics")

    job_id = uuid.uuid4().hex
    _HIGHLIGHT_JOBS[job_id] = {"status": "running"}
    thread = threading.Thread(
        target=_run_highlights_job, args=(job_id, home, away, seed, home_tactics, away_tactics), daemon=True,
    )
    thread.start()
    return jsonify({"job_id": job_id})


@bp.get("/api/spatial_demo/highlights/<job_id>")
def api_spatial_demo_highlights_status(job_id: str):
    job = _HIGHLIGHT_JOBS.get(job_id)
    if job is None:
        return jsonify({"error": "unknown highlights job_id"}), 404
    if job["status"] == "running":
        return jsonify({"status": "running"})
    if job["status"] == "error":
        return jsonify({"status": "error", "error": job["error"]}), 500
    # "done" - return the full result once, then drop it from memory (a
    # one-shot poll-until-ready job, same lifecycle as the rest of this
    # file's own in-memory session registries - nothing here is meant to be
    # re-fetched after the client has it).
    result = job["result"]
    del _HIGHLIGHT_JOBS[job_id]
    return jsonify({"status": "done", **result})


from .webapp_state import app as _app
_app.register_blueprint(bp)
