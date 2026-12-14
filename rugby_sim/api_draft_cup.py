"""Blueprint for Draft Cup mode: a FIFA-Ultimate-Team-"Draft"-style
position-by-position draft (5 random, position-fitting candidates per slot,
pick one) for the human's own 23-man squad, then a best-of-4 series against
4 INDEPENDENT, fully auto-drafted random opponent squads (one per match,
each its own random crest - no human interactivity there, same convention
Draft mode's own AI side already uses) - win all 4 to lift the (fictional)
Draft Cup.

Every one of the 5 squads (the human's + all 4 opponents') draws its own
INDEPENDENT random selection from the SAME shared master player catalog -
drafting a real player onto your own squad never removes them from any
other squad's pool (confirmed with the user: the same real player can
legitimately turn out on more than one of the 5 squads in a single Draft
Cup run - this is a "what if" sandbox, not a fantasy-league exclusivity
draft).

The master catalog itself (every real union + every real club + every Hall
of Fame Legend + every World Rugby Dream Team of the Year edition - the
whole database, not a small random sample of a couple of unions/clubs) is
NOT specific to Draft Cup - it lives in
`data/sources/master_catalog.py` (`get_master_catalog()`), warmed once in
the background at server startup (`webapp.py`'s `main()`/import), so any
OTHER mode that ever wants "any player in our database" can reuse the exact
same already-warm catalog instead of growing its own copy of this logic.

Crests (the human's own pick of 1 of 5, and each opponent's random-but-
distinct crest) are cosmetic only and stay entirely client-side
(`app_draft_cup.js`, reusing the already-loaded `LOGOS` map) - nothing
about them needs a backend route.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from flask import Blueprint, jsonify, request

from .data.sources.auto_draft import random_draft_team
from .data.sources.master_catalog import get_master_catalog, is_master_catalog_ready
from .data.sources.venues import VENUES
from .models import Lineup, Player, Position, Team
from .webapp_state import _player_json, _register, _register_team

bp = Blueprint("draft_cup", __name__)

DRAFT_CUP_ROSTER_TARGET = 23
DRAFT_CUP_BENCH_SIZE = 8
DRAFT_CUP_OPPONENTS = 4
OPTIONS_PER_SLOT = 5
# The 23 slots offered in order: the 15 real starting positions, then 8
# bench slots (no fixed position - a bench slot is deliberately "whoever
# you want", same as `auto_draft_lineup`'s own bench-fill has no per-slot
# position requirement either).
DRAFT_CUP_SLOTS: List[Optional[Position]] = list(Position) + [None] * DRAFT_CUP_BENCH_SIZE


def _get_master_pool() -> List[Player]:
    """The shared, app-wide master catalog (see `master_catalog.py`),
    registered into this web server's player/id registry the first time
    Draft Cup actually needs it - other modes that reuse `get_master_catalog()`
    directly would do the same `_register` step themselves."""
    pool = get_master_catalog()
    _register(pool)
    return pool


def _slot_label(position: Optional[Position], bench_index: int) -> str:
    return position.value if position is not None else f"Bench {bench_index}"


_CLUB_NAME_TO_CODE: Optional[Dict[str, str]] = None
_NATION_NAME_TO_CODE: Optional[Dict[str, str]] = None


def _crest_lookup_tables():
    global _CLUB_NAME_TO_CODE, _NATION_NAME_TO_CODE
    if _CLUB_NAME_TO_CODE is None:
        from .data.sources.club_registry import CLUB_REGISTRY
        from .data.sources.pool_builder import NATION_TO_CODE
        _CLUB_NAME_TO_CODE = {c.name.strip().lower(): c.code for c in CLUB_REGISTRY}
        _NATION_NAME_TO_CODE = {name.strip().lower(): code for name, code in NATION_TO_CODE.items()}
    return _CLUB_NAME_TO_CODE, _NATION_NAME_TO_CODE


def _crest_code_for_player(p: Player) -> Optional[str]:
    """The club crest this player should be shown with on the "drafted so
    far" pitch view - their real current club when known (`p.club`), else
    whichever of `p.club`/`p.nation` happens to match a known club name
    (club-sourced players carry their club's identity in `nation` - see
    `club_pool_builder.py`), falling back to their national union's crest
    when no club match exists at all (most historical union-pool players).
    None (no crest shown) only when neither resolves - never guessed."""
    club_by_name, nation_by_name = _crest_lookup_tables()
    for candidate in (p.club, p.nation):
        if candidate and candidate.strip().lower() in club_by_name:
            return club_by_name[candidate.strip().lower()]
    if p.nation and p.nation.strip().lower() in nation_by_name:
        return nation_by_name[p.nation.strip().lower()]
    return None


MIN_NATURAL_CANDIDATES = 3


def _offer_candidates(remaining: List[Player], position: Optional[Position], rng: random.Random) -> List[Player]:
    """5 random candidates for one draft slot. For a real starting
    position, drawn from the better-fitting half of whoever's left (ranked
    by `rating_at(position)`) rather than the single best or the whole
    remaining pool uniformly - "random, but still plausible for this slot",
    per the user's own explicit request. A bench slot has no position to
    fit, so it's a plain random sample of whoever's left.

    At least `MIN_NATURAL_CANDIDATES` of the 5 options must actually play
    this position naturally (not just rate well at it out of position) -
    the rest of the slot can still include versatile alternates."""
    if not remaining:
        return []
    if position is None:
        return rng.sample(remaining, min(OPTIONS_PER_SLOT, len(remaining)))

    naturals = [p for p in remaining if p.natural_position == position]
    natural_count = min(MIN_NATURAL_CANDIDATES, len(naturals), OPTIONS_PER_SLOT)
    chosen = rng.sample(naturals, natural_count) if natural_count else []

    others = [p for p in remaining if p not in chosen]
    slots_left = OPTIONS_PER_SLOT - len(chosen)
    if slots_left and others:
        ranked = sorted(others, key=lambda p: p.rating_at(position), reverse=True)
        fit_pool = ranked[:max(slots_left, len(ranked) // 2)]
        chosen += rng.sample(fit_pool, min(slots_left, len(fit_pool)))

    rng.shuffle(chosen)
    return chosen


def _remove_player(remaining: List[Player], player: Player) -> List[Player]:
    # Excludes by name too, not just identity - see `auto_draft_lineup`'s own
    # comment for why (a real player with no recorded left/right split
    # exists in the pool as two distinct `Player` objects sharing one name,
    # one per twin position - picking either must remove both copies so the
    # same real person can never be drafted into two slots of the SAME
    # squad at once). This is scoped to one side's own `remaining` copy only
    # - it never touches the shared master pool or any other side's draft.
    return [p for p in remaining if p is not player and p.name != player.name]


@dataclass
class DraftCupSession:
    remaining: List[Player]     # this session's own copy - picks here never affect the master pool or any other side
    picked: List[Player] = field(default_factory=list)   # in slot order - picked[0..14] are starters, picked[15..22] are bench
    slot_index: int = 0
    current_options: List[Player] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)


_DRAFT_CUP_SESSIONS: Dict[str, DraftCupSession] = {}
_next_draft_cup_session_id = 1


def _player_slot_json(p: Player, slot_label: str) -> dict:
    """Same as `_player_json`, plus which slot this player fills and their
    resolved club crest - used for every "players placed on the pitch" view
    (the live draft's "drafted so far", the finalized squad reveal, and each
    opponent's preview), never for the candidate options themselves (those
    stay crest-free, per the user's own request: the crest/overall treatment
    is for seeing a squad take shape, not for the picking decision itself)."""
    return {
        **_player_json(p),
        "slot_label": slot_label,
        "crest_code": _crest_code_for_player(p),
    }


def _roster_so_far_json(picked: List[Player]) -> List[dict]:
    entries = []
    for i, p in enumerate(picked):
        bench_index = i - 15 + 1 if i >= 15 else 0
        position = DRAFT_CUP_SLOTS[i] if i < len(DRAFT_CUP_SLOTS) else None
        entries.append(_player_slot_json(p, _slot_label(position, bench_index)))
    return entries


def _team_summary_json(team: Team) -> dict:
    """A richer, Draft-Cup-specific team summary (name, captain, overall
    squad rating, starters/bench each with their slot + resolved crest) -
    used for the human's finalized squad and each of the 4 opponents'
    previews, so every squad view in Draft Cup (drafting, reveal, opponents)
    shares the exact same per-player shape `_player_slot_json` builds."""
    starters = [
        _player_slot_json(slot.player, position.value)
        for position, slot in sorted(team.lineup.starters.items(), key=lambda kv: list(Position).index(kv[0]))
    ]
    bench = [
        _player_slot_json(p, f"Bench {i + 1}")
        for i, p in enumerate(team.lineup.bench)
    ]
    ratings = [e["natural_fit"] for e in starters + bench]
    return {
        "name": team.name,
        "captain": team.lineup.captain.name if team.lineup.captain else None,
        "overall": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "starters": starters,
        "bench": bench,
    }


def _session_json(session_id: str, s: DraftCupSession) -> dict:
    done = s.slot_index >= len(DRAFT_CUP_SLOTS)
    bench_index = s.slot_index - 15 + 1 if s.slot_index >= 15 else 0
    return {
        "session_id": session_id,
        "done": done,
        "slot_index": s.slot_index,
        "total_slots": len(DRAFT_CUP_SLOTS),
        "slot_label": None if done else _slot_label(DRAFT_CUP_SLOTS[s.slot_index], bench_index),
        "options": [] if done else [_player_json(p) for p in s.current_options],
        "roster_so_far": _roster_so_far_json(s.picked),
    }


@bp.post("/api/draft_cup/start")
def api_draft_cup_start():
    """Opens an interactive draft session for the human: offers 5
    position-fitting candidates for the first slot (Loosehead Prop), drawn
    from the FULL shared master catalog (every union, every club, every
    Legend, every Dream Team of the Year) - not a small random sample.
    The frontend picks one via `/pick`, repeated for all 23 slots (15
    starters + 8 bench)."""
    global _next_draft_cup_session_id
    body = request.get_json(force=True) if request.data else {}
    seed = body.get("seed")
    rng = random.Random(seed) if seed is not None else random.Random()

    master_pool = _get_master_pool()
    if len(master_pool) < DRAFT_CUP_ROSTER_TARGET:
        return jsonify({"error": "master player catalog is empty - try again"}), 400

    session_id = f"dc{_next_draft_cup_session_id}"
    _next_draft_cup_session_id += 1
    session = DraftCupSession(remaining=list(master_pool), rng=rng)
    session.current_options = _offer_candidates(session.remaining, DRAFT_CUP_SLOTS[0], rng)
    _DRAFT_CUP_SESSIONS[session_id] = session

    return jsonify(_session_json(session_id, session))


@bp.get("/api/draft_cup/warm_status")
def api_draft_cup_warm_status():
    """Lets the frontend show "still building the full player catalog..."
    instead of silently hanging on the very first Draft Cup open on a
    freshly-started server."""
    return jsonify({"ready": is_master_catalog_ready()})


@bp.post("/api/draft_cup/<session_id>/pick")
def api_draft_cup_pick(session_id: str):
    session = _DRAFT_CUP_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft cup session {session_id}"}), 404
    if session.slot_index >= len(DRAFT_CUP_SLOTS):
        return jsonify({"error": "draft is already complete"}), 400

    body = request.get_json(force=True)
    player_id = body.get("player_id")
    from .webapp_state import _PLAYER_BY_ID
    picked = _PLAYER_BY_ID.get(player_id)
    if picked is None or picked not in session.current_options:
        return jsonify({"error": "that player isn't one of the current slot's options"}), 400

    session.picked.append(picked)
    session.remaining = _remove_player(session.remaining, picked)
    session.slot_index += 1

    if session.slot_index < len(DRAFT_CUP_SLOTS):
        session.current_options = _offer_candidates(session.remaining, DRAFT_CUP_SLOTS[session.slot_index], session.rng)
    else:
        session.current_options = []

    return jsonify(_session_json(session_id, session))


def _build_lineup_from_picks(picked: List[Player]) -> Lineup:
    lineup = Lineup()
    for position, player in zip(list(Position), picked[:15]):
        lineup.set_starter(position, player)
    for player in picked[15:15 + DRAFT_CUP_BENCH_SIZE]:
        lineup.add_bench(player)
    if lineup.starters:
        lineup.captain = max(lineup.starters.values(), key=lambda slot: slot.player.attributes.leadership).player
    return lineup


@bp.post("/api/draft_cup/<session_id>/finalize")
def api_draft_cup_finalize(session_id: str):
    """Once all 23 slots are drafted: builds the human's `Team` from the
    picks, independently auto-drafts (no interactivity, same as Draft
    mode's own AI side) 4 separate random opponent squads - one per match
    of the series, each its own fully independent random draw from the SAME
    shared master catalog - and picks one neutral venue for the whole
    series."""
    session = _DRAFT_CUP_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft cup session {session_id}"}), 404
    if session.slot_index < len(DRAFT_CUP_SLOTS):
        return jsonify({"error": "draft isn't finished yet"}), 400

    human_lineup = _build_lineup_from_picks(session.picked)
    human_team = Team(name="Your Draft XV", short_code="YOU", lineup=human_lineup)
    human_team_id = _register_team(human_team)

    master_pool = _get_master_pool()
    opponent_team_ids = []
    opponent_teams = []
    for i in range(DRAFT_CUP_OPPONENTS):
        opp_team = random_draft_team(f"Draft Cup Rivals {i + 1}", master_pool, short_code=f"AI{i + 1}", rng=session.rng)
        opponent_team_ids.append(_register_team(opp_team))
        opponent_teams.append(_team_summary_json(opp_team))

    del _DRAFT_CUP_SESSIONS[session_id]

    venue_slug = session.rng.choice(list(VENUES.keys()))
    venue = VENUES[venue_slug]

    return jsonify({
        "human_team_id": human_team_id,
        "human_team": _team_summary_json(human_team),
        "opponent_team_ids": opponent_team_ids,
        "opponent_teams": opponent_teams,
        "venue": {"slug": venue_slug, "name": venue.name, "city": venue.city, "country": venue.country},
    })


from .webapp_state import app as _app

_app.register_blueprint(bp)
