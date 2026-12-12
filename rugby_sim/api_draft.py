"""Blueprint for Draft mode: a shared player pool built from whichever
union/Legends codes the user picks, then a PES21/eFootball-style turn-based
draft followed by a protect/poach phase.

Pulled out of the monolithic `webapp.py` - see `webapp_state.py`'s own
module docstring for the general reasoning behind this split.

Design choice (see README/task notes): the draft itself does NOT assign
positions - it's purely "whose personal roster does this player join".
That fits this project's existing "what if, any player in any slot"
philosophy far better than a position-locked draft would, and it means
the post-draft step is just the existing `TeamBuilder` UI (for the human,
seeded from their drafted roster instead of a union pool) plus the
existing `auto_draft_team` greedy best-fit (for the AI side) - no new
lineup-building logic needed at all.

State is a simple in-memory dataclass + Dict[str, ...] registry, the same
convention as `_TEAMS`/`_LIVE_MATCHES`/`_TOURNAMENT_SESSIONS` elsewhere -
single-process, single-user, local-only, reset on server restart.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from flask import Blueprint, jsonify, request

from .data.clubs import CLUB_POOLS
from .data.legends import get_all_legends
from .data.national_teams import POOLS
from .data.sources.auto_draft import auto_draft_team
from .data.sources.pool_builder import DEFAULT_SEASON
from .models import Player, Position
from .webapp_state import _ID_BY_PLAYER, _PLAYER_BY_ID, _dedupe_players_by_name, _player_json, _register, _register_team

bp = Blueprint("draft", __name__)

DRAFT_ROSTER_TARGET = 23  # a real matchday squad: 15 starters + 8 bench, each side drafts this many before the protect phase
PROTECT_ROUNDS = 3


@dataclass
class DraftSession:
    pool_ids: List[int]           # every player id in the shared pool, in draft order
    remaining_ids: List[int]      # not yet drafted by either side
    human_roster: List[int] = field(default_factory=list)
    ai_roster: List[int] = field(default_factory=list)
    first_picker: str = "human"   # who the coin flip gave first pick to
    turn: str = "human"           # whose turn it is right now ("human" | "ai")
    phase: str = "drafting"       # "drafting" | "protect" | "done"
    protect_round: int = 0        # 0..PROTECT_ROUNDS, completed rounds so far
    protected_human: List[int] = field(default_factory=list)
    protected_ai: List[int] = field(default_factory=list)
    log: List[str] = field(default_factory=list)


_DRAFT_SESSIONS: Dict[str, DraftSession] = {}
_next_draft_session_id = 1


def _ai_best_remaining(ids: List[int]) -> Optional[int]:
    """AI drafting heuristic: of the remaining pool, take whoever rates
    highest at their own natural position (a simple, documented stand-in
    for "best player available" - the same greedy "take the best remaining
    fit" idea `auto_draft.py` already uses, just picking one player instead
    of filling a whole lineup)."""
    if not ids:
        return None
    return max(ids, key=lambda pid: _PLAYER_BY_ID[pid].rating_at(_PLAYER_BY_ID[pid].natural_position))


def _draft_session_json(session_id: str, s: DraftSession) -> dict:
    return {
        "session_id": session_id,
        "phase": s.phase,
        "turn": s.turn,
        "first_picker": s.first_picker,
        "protect_round": s.protect_round,
        "protect_rounds_total": PROTECT_ROUNDS,
        "remaining_pool": [_player_json(_PLAYER_BY_ID[pid]) for pid in s.remaining_ids],
        "human_roster": [_player_json(_PLAYER_BY_ID[pid]) for pid in s.human_roster],
        "ai_roster": [_player_json(_PLAYER_BY_ID[pid]) for pid in s.ai_roster],
        "protected_human": s.protected_human,
        "protected_ai": s.protected_ai,
        "log": s.log,
        "roster_target": DRAFT_ROSTER_TARGET,
    }


@bp.post("/api/draft/start")
def api_draft_start():
    """Builds the shared pool from `codes` (union codes, all pulled at the
    one shared `season`) and/or `union_squads` (a list of
    `{code, season}` pairs - lets the SAME union be added more than once at
    DIFFERENT seasons in one draft, e.g. "Ireland 2026" and "Ireland 2025"
    together, which a single shared `codes`+`season` pair can never express),
    plus optional `legends` (bool), optional `historical` (a list of
    `{competition: "rwc"|"sn", year: int, team: str}` historical-squad
    selections), and optional `dream_team_years` (a list of real World
    Rugby Dream Team of the Year editions to mix in, see `dream_team.py`) -
    every source merges into the one shared pool, deduped by
    real-person name (see `_dedupe_players_by_name` - the same real player
    can easily appear in e.g. both a 2026 and a 2025 pull). Coin-flips who
    picks first (seedable via `seed` for tests - real randomness otherwise),
    and opens a new draft session. `codes`/`season`/`legends`-only requests
    keep working exactly as before; `union_squads`/`historical` are purely
    additive."""
    global _next_draft_session_id
    body = request.get_json(force=True)
    codes: List[str] = body.get("codes", [])
    season: str = body.get("season", DEFAULT_SEASON)
    union_squads: List[dict] = body.get("union_squads", [])
    club_squads: List[dict] = body.get("club_squads", [])
    include_legends: bool = bool(body.get("legends"))
    historical: List[dict] = body.get("historical", [])
    dream_team_years: List[int] = body.get("dream_team_years", [])
    seed = body.get("seed")

    def _pull_union(code: str, season_: str):
        code = code.upper()
        if code not in POOLS:
            return None, f"unknown union code {code}"
        try:
            return POOLS[code](season=season_), None
        except TypeError:
            return POOLS[code](), None

    pool: List[Player] = []
    for code in codes:
        players, error = _pull_union(code, season)
        if error:
            return jsonify({"error": error}), 400
        pool.extend(players)
    for sel in union_squads:
        code = sel.get("code", "")
        sel_season = sel.get("season", season)
        players, error = _pull_union(code, sel_season)
        if error:
            return jsonify({"error": error}), 400
        pool.extend(players)

    def _pull_club(code: str, season_: str):
        code = code.upper()
        if code not in CLUB_POOLS:
            return None, f"unknown club code {code}"
        try:
            return CLUB_POOLS[code](season=season_), None
        except TypeError:
            return CLUB_POOLS[code](), None

    for sel in club_squads:
        code = sel.get("code", "")
        sel_season = sel.get("season", season)
        players, error = _pull_club(code, sel_season)
        if error:
            return jsonify({"error": error}), 400
        pool.extend(players)
    if include_legends:
        pool.extend(get_all_legends())

    for sel in historical:
        competition = sel.get("competition")
        year = sel.get("year")
        team_name = sel.get("team")
        try:
            if competition == "rwc":
                from .data.sources.historical_rwc import get_rwc_year_data
                _pools, squads = get_rwc_year_data(int(year))
            elif competition == "sn":
                from .data.sources.historical_six_nations import get_six_nations_year_data
                squads = get_six_nations_year_data(int(year))
            elif competition == "rc":
                from .data.sources.historical_rugby_championship import get_rugby_championship_year_data
                squads, _fixtures = get_rugby_championship_year_data(int(year))
            else:
                return jsonify({"error": f"unknown historical competition {competition}"}), 400
        except ValueError as e:
            return jsonify({"error": str(e)}), 404
        squad = squads.get(team_name)
        if squad is None:
            return jsonify({"error": f"unknown historical team {team_name!r} for {competition} {year}"}), 404
        pool.extend(squad)

    for year in dream_team_years:
        from .data.dream_team import get_dream_team_pool
        try:
            pool.extend(get_dream_team_pool(int(year)))
        except ValueError as e:
            return jsonify({"error": str(e)}), 404

    pool = _dedupe_players_by_name(pool)

    if len(pool) < 2 * DRAFT_ROSTER_TARGET:
        return jsonify({
            "error": f"shared pool only has {len(pool)} players - need at least "
                     f"{2 * DRAFT_ROSTER_TARGET} for both sides to draft a full XV",
        }), 400

    _register(pool)
    pool_ids = [_ID_BY_PLAYER[id(p)] for p in pool]

    rng = random.Random(seed) if seed is not None else random.Random()
    first_picker = "human" if rng.random() < 0.5 else "ai"

    session_id = f"d{_next_draft_session_id}"
    _next_draft_session_id += 1
    session = DraftSession(
        pool_ids=pool_ids, remaining_ids=list(pool_ids),
        first_picker=first_picker, turn=first_picker,
        log=[f"Coin flip: {first_picker} picks first."],
    )
    _DRAFT_SESSIONS[session_id] = session
    return jsonify(_draft_session_json(session_id, session))


@bp.get("/api/draft/<session_id>/state")
def api_draft_state(session_id: str):
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    return jsonify(_draft_session_json(session_id, session))


@bp.get("/api/draft/<session_id>/depth_chart")
def api_draft_depth_chart(session_id: str):
    """A "depth chart" preview of the human's drafted roster so far: for
    every real position, the top 3 roster players ranked by their
    `rating_at(position)` (same per-position rating `/api/rank` uses
    elsewhere - no rugby logic duplicated here). Draft mode deliberately
    doesn't assign positions during the draft itself (see README), so this
    is purely "if I had to assign positions right now, here's who'd play
    where" - a ranking, not a lock-in; more than one drafted player can
    reasonably fit a slot, hence top 3 rather than just the single best."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    roster = [_PLAYER_BY_ID[pid] for pid in session.human_roster]
    chart = {}
    for pos in Position:
        ranked = sorted(roster, key=lambda p: p.rating_at(pos), reverse=True)[:3]
        chart[pos.value] = [
            {**_player_json(p), "fit": round(p.rating_at(pos), 1)}
            for p in ranked
        ]
    return jsonify({"depth_chart": chart})


def _run_ai_pick(session: DraftSession) -> None:
    pid = _ai_best_remaining(session.remaining_ids)
    if pid is None:
        return
    session.remaining_ids.remove(pid)
    session.ai_roster.append(pid)
    session.log.append(f"AI drafts {_PLAYER_BY_ID[pid].name}.")
    session.turn = "human"
    if len(session.human_roster) >= DRAFT_ROSTER_TARGET and len(session.ai_roster) >= DRAFT_ROSTER_TARGET:
        session.phase = "protect"


@bp.post("/api/draft/<session_id>/pick")
def api_draft_pick(session_id: str):
    """One human pick, immediately followed by one AI pick (if the draft
    isn't finished and it's the AI's turn next) - keeps the turn-based flow
    to a single request/response per human action instead of needing the
    frontend to poll for the AI's move."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    if session.phase != "drafting":
        return jsonify({"error": f"draft is not in its drafting phase (phase: {session.phase})"}), 400

    body = request.get_json(force=True)
    player_id = body.get("player_id")

    # If it's currently the AI's turn (e.g. AI picks first, or the draft
    # alternates back to it), let it move and return immediately - this
    # same request is then just "please let the AI take its turn", not a
    # human pick, so it never falls through to needing a `player_id`.
    if session.turn == "ai":
        _run_ai_pick(session)
        return jsonify(_draft_session_json(session_id, session))

    if session.turn != "human":
        return jsonify({"error": "not the human's turn"}), 400
    if player_id not in session.remaining_ids:
        return jsonify({"error": "that player isn't in the remaining shared pool"}), 400
    if len(session.human_roster) >= DRAFT_ROSTER_TARGET:
        return jsonify({"error": "your roster is already full"}), 400

    session.remaining_ids.remove(player_id)
    session.human_roster.append(player_id)
    session.log.append(f"You draft {_PLAYER_BY_ID[player_id].name}.")
    session.turn = "ai"

    if len(session.human_roster) >= DRAFT_ROSTER_TARGET and len(session.ai_roster) >= DRAFT_ROSTER_TARGET:
        session.phase = "protect"
    elif len(session.ai_roster) < DRAFT_ROSTER_TARGET:
        _run_ai_pick(session)

    return jsonify(_draft_session_json(session_id, session))


@bp.post("/api/draft/<session_id>/protect_round")
def api_draft_protect_round(session_id: str):
    """Resolves one of the 3 post-draft protect/poach rounds (PES21/
    eFootball-style): the human names up to one of their own already-
    drafted players to protect (`protect_id`) and, optionally, one
    unprotected AI-roster player to poach (`poach_id`); the AI auto-
    protects its own best unprotected player and attempts to poach the
    human's best unprotected player. The explicit, non-negotiable rule: a
    player already marked protected (by either side, in this or an earlier
    round) can never be poached."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    if session.phase != "protect":
        return jsonify({"error": f"not in the protect phase (phase: {session.phase})"}), 400
    if session.protect_round >= PROTECT_ROUNDS:
        return jsonify({"error": "all protect rounds are already complete"}), 400

    body = request.get_json(force=True)
    human_protect_id = body.get("protect_id")
    human_poach_id = body.get("poach_id")

    # 1) Protections are locked in first, simultaneously, before any poach
    #    is resolved - so a poach this same round can never target a
    #    player protected in this same round.
    if human_protect_id is not None:
        if human_protect_id in session.human_roster and human_protect_id not in session.protected_human:
            session.protected_human.append(human_protect_id)
            session.log.append(f"You protect {_PLAYER_BY_ID[human_protect_id].name}.")

    ai_unprotected = [pid for pid in session.ai_roster if pid not in session.protected_ai]
    ai_protect_id = _ai_best_remaining(ai_unprotected) if ai_unprotected else None
    if ai_protect_id is not None:
        session.protected_ai.append(ai_protect_id)
        session.log.append(f"AI protects {_PLAYER_BY_ID[ai_protect_id].name}.")

    # 2) Poaches - a protected player (just now, or from an earlier round)
    #    can never be taken, no matter what.
    if human_poach_id is not None:
        if human_poach_id in session.ai_roster and human_poach_id not in session.protected_ai:
            session.ai_roster.remove(human_poach_id)
            session.human_roster.append(human_poach_id)
            session.log.append(f"You poach {_PLAYER_BY_ID[human_poach_id].name} from the AI.")
        else:
            session.log.append("Your poach attempt failed (player is protected or not on the AI's roster).")

    human_unprotected = [pid for pid in session.human_roster if pid not in session.protected_human]
    ai_poach_id = _ai_best_remaining(human_unprotected) if human_unprotected else None
    if ai_poach_id is not None:
        session.human_roster.remove(ai_poach_id)
        session.ai_roster.append(ai_poach_id)
        session.log.append(f"AI poaches {_PLAYER_BY_ID[ai_poach_id].name} from you.")

    session.protect_round += 1
    if session.protect_round >= PROTECT_ROUNDS:
        session.phase = "done"
        session.log.append("Protect phase complete - build your final lineup.")

    return jsonify(_draft_session_json(session_id, session))


@bp.post("/api/draft/<session_id>/finalize_ai")
def api_draft_finalize_ai(session_id: str):
    """Auto-drafts the AI's final lineup (reusing the existing greedy
    `auto_draft_team`, same as everywhere else in this codebase) from
    whatever ended up on its roster after the protect phase. The human
    side isn't finalized here - they build their own lineup through the
    normal `TeamBuilder` UI, seeded from `human_roster` below."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    if session.phase != "done":
        return jsonify({"error": f"protect phase isn't finished yet (phase: {session.phase})"}), 400

    ai_pool = [_PLAYER_BY_ID[pid] for pid in session.ai_roster]
    team = auto_draft_team("AI Draft XV", ai_pool, short_code="AID")
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "problems": team.lineup.validate(),
        "human_roster": [_player_json(_PLAYER_BY_ID[pid]) for pid in session.human_roster],
    })


from .webapp_state import app as _app
_app.register_blueprint(bp)
