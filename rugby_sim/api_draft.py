"""Endpoints of the draft: a pool the user has put together, a coin, 23 picks each in turn,
and three rounds of protecting and poaching.

Nobody gets a position during the draft, it only decides whose player somebody is. The
line-ups are made afterwards, by the user on the page and by `auto_draft_team` for the
computer.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List, Optional

from flask import Blueprint, jsonify, request

from .data.sources.auto_draft import auto_draft_team
from .models import Player
from .open_games import OpenGames
from .saves import read_save, write_save
from .webapp_state import _PLAYER_BY_ID, _player_json, _register, _register_team, app

bp = Blueprint("draft", __name__)

DRAFT_ROSTER_TARGET = 23  # a real matchday squad: 15 starters + 8 bench, each side drafts this many before the protect phase
PROTECT_ROUNDS = 3


@dataclass
class DraftSession:
    remaining: List[Player]       # not yet drafted by either side
    human_roster: List[Player] = field(default_factory=list)
    ai_roster: List[Player] = field(default_factory=list)
    first_picker: str = "human"   # who the coin flip gave first pick to
    turn: str = "human"           # whose turn it is right now ("human" | "ai")
    phase: str = "drafting"       # "drafting" | "protect" | "done"
    protect_round: int = 0        # 0..PROTECT_ROUNDS, completed rounds so far
    protected_human: List[Player] = field(default_factory=list)
    protected_ai: List[Player] = field(default_factory=list)
    log: List[str] = field(default_factory=list)  # what has happened in the rounds after the draft


def _from_save(save_id: str) -> DraftSession:
    session = DraftSession(**read_save(save_id))
    _register(session.remaining + session.human_roster + session.ai_roster)
    return session


DRAFTS = OpenGames("draft", _from_save)


def _best_of(players: List[Player]) -> Optional[Player]:
    """Whom the computer would take: the one who is best in his own position."""
    return max(players, key=lambda player: player.rating_at(player.natural_position), default=None)


def _is_in(players: List[Player], player: Optional[Player]) -> bool:
    return any(one is player for one in players)


def _draft_session_json(session_id: str, s: DraftSession) -> dict:
    def players(some: List[Player]) -> List[dict]:
        return [_player_json(player) for player in some]

    def ids(some: List[Player]) -> List[int]:
        return [player["id"] for player in players(some)]

    return {
        "id": session_id, "phase": s.phase, "turn": s.turn, "first_picker": s.first_picker,
        "protect_round": s.protect_round, "protect_rounds_total": PROTECT_ROUNDS,
        "remaining_pool": players(s.remaining), "human_roster": players(s.human_roster), "ai_roster": players(s.ai_roster),
        "protected_human": ids(s.protected_human), "protected_ai": ids(s.protected_ai), "log": s.log,
    }


def _saved(session_id: str, session: DraftSession):
    """Saves what has changed. The answer is how the draft stands now."""
    summary = {"mode": "draft", "title": "Draft", "phase": session.phase, "picked": len(session.human_roster), "each": DRAFT_ROSTER_TARGET}
    write_save(session_id, summary, vars(session))
    return jsonify(_draft_session_json(session_id, session))


@bp.post("/api/draft/start")
def api_draft_start():
    """body: {player_ids, seed?}. The same person of another season counts once."""
    body = request.get_json(force=True) or {}
    by_name = {}
    for player_id in body.get("player_ids") or []:
        if player_id in _PLAYER_BY_ID:
            by_name.setdefault(_PLAYER_BY_ID[player_id].name, _PLAYER_BY_ID[player_id])
    if len(by_name) < 2 * DRAFT_ROSTER_TARGET:
        return jsonify({"error": f"only {len(by_name)} different players, two squads need {2 * DRAFT_ROSTER_TARGET}"}), 400

    first_picker = "human" if random.Random(body.get("seed")).random() < 0.5 else "ai"
    session = DraftSession(remaining=list(by_name.values()), first_picker=first_picker, turn=first_picker)
    return _saved(DRAFTS.add(session), session)


@bp.get("/api/draft/<session_id>")
def api_draft_state(session_id: str):
    return jsonify(_draft_session_json(session_id, DRAFTS.find(session_id)))


def _run_ai_pick(session: DraftSession) -> None:
    player = _best_of(session.remaining)
    if player is not None:
        _take(session, session.ai_roster, player)
        session.turn = "human"


def _take(session: DraftSession, roster: List[Player], player: Player) -> None:
    session.remaining = _without(session.remaining, [player])
    roster.append(player)
    if min(len(session.human_roster), len(session.ai_roster)) >= DRAFT_ROSTER_TARGET:
        session.phase = "protect"


def _without(players: List[Player], gone: List[Player]) -> List[Player]:
    return [player for player in players if not _is_in(gone, player)]


@bp.post("/api/draft/<session_id>/pick")
def api_draft_pick(session_id: str):
    """body: {player_id}. The computer answers with its own pick at once. If it has the
    first pick, this only lets it begin, without a `player_id`."""
    session = DRAFTS.find(session_id)
    if session.phase != "drafting":
        return jsonify({"error": f"draft is not in its drafting phase (phase: {session.phase})"}), 400
    if session.turn == "human":
        player = _PLAYER_BY_ID.get((request.get_json(force=True) or {}).get("player_id"))
        if not _is_in(session.remaining, player):
            return jsonify({"error": "that player isn't in the remaining shared pool"}), 400
        _take(session, session.human_roster, player)
        session.turn = "ai"
    if len(session.ai_roster) < DRAFT_ROSTER_TARGET:
        _run_ai_pick(session)
    return _saved(session_id, session)


@bp.post("/api/draft/<session_id>/protect_round")
def api_draft_protect_round(session_id: str):
    """body: {protect_id?, poach_id?}. Both sides protect one of their own players, then each
    takes one from the other. Whoever has been protected, in this round or an earlier one,
    can't be taken. The computer protects its best player and takes the best it can get."""
    session = DRAFTS.find(session_id)
    if session.phase != "protect":
        return jsonify({"error": f"not in the protect phase (phase: {session.phase})"}), 400
    body = request.get_json(force=True) or {}
    protect, poach = (_PLAYER_BY_ID.get(body.get(name)) for name in ("protect_id", "poach_id"))

    if _is_in(_without(session.human_roster, session.protected_human), protect):
        _protect(session, session.protected_human, protect, "You protect {}.")
    _protect(session, session.protected_ai, _best_of(_without(session.ai_roster, session.protected_ai)), "The computer protects {}.")

    if _is_in(_without(session.ai_roster, session.protected_ai), poach):
        _poach(session, session.ai_roster, session.human_roster, poach, "You take {} from the computer.")
    elif poach is not None:
        session.log.append(f"{poach.name} is protected, you can't take him.")
    _poach(session, session.human_roster, session.ai_roster, _best_of(_without(session.human_roster, session.protected_human)),
           "The computer takes {} from you.")

    session.protect_round += 1
    if session.protect_round >= PROTECT_ROUNDS:
        session.phase = "done"
    return _saved(session_id, session)


def _protect(session: DraftSession, protected: List[Player], player: Optional[Player], words: str) -> None:
    if player is not None:
        protected.append(player)
        session.log.append(words.format(player.name))


def _poach(session: DraftSession, from_: List[Player], to: List[Player], player: Optional[Player], words: str) -> None:
    if player is not None:
        from_[:] = _without(from_, [player])
        to.append(player)
        session.log.append(words.format(player.name))


@bp.post("/api/draft/<session_id>/finalize_ai")
def api_draft_finalize_ai(session_id: str):
    """The computer picks its line-up."""
    session = DRAFTS.find(session_id)
    if session.phase != "done":
        return jsonify({"error": f"protect phase isn't finished yet (phase: {session.phase})"}), 400
    team = auto_draft_team("Computer XV", session.ai_roster, short_code="AID")
    return jsonify({"team_id": _register_team(team), "name": team.name})


app.register_blueprint(bp)
