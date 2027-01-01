"""What a manager is told about the other side: what they are good at, how they play, and what
his own tactics are worth against them. It goes by who is on the field right now."""

from __future__ import annotations

from typing import List

from ..engine.rules.matchups import Outlook, favourite_pays, outlook, plays_by_itself, strengths
from ..engine.rules.tactics import TACTIC_CHOICES
from ..models.position import CATEGORY_POSITION_GROUPS
from ..models.team import SquadSlot
from .session import MatchSession
from .sheet import SIDES

# Two parts of the game that only some of the players take part in.
_SET_PIECE = ("scrum", "lineout")


def scouting_json(match: MatchSession, side: str) -> dict:
    """For the manager of `side`. `strengths`: his, then theirs. `tactics`: for each of his
    choices what it pays, in points of ability, and why (`matchups.Outlook`, `ahead` as a
    list because its order counts). `favourites`: what it pays to look for one player all
    the time."""
    with match.lock:
        us, them = _on_the_field(match, side), _on_the_field(match, next(one for one in SIDES if one != side))
        own, theirs = strengths(us), strengths(them)
        kicker = max((slot.player for slot in them), key=lambda player: player.attributes.goal_kicking)
        return {
            "strengths": {name: [round(of[name], 1) for of in ({**own, **_set_piece(us)}, {**theirs, **_set_piece(them)})]
                          for name in (*own, *_SET_PIECE)},
            "they_play": plays_by_itself(them),
            "kicker": {"name": kicker.name, "goal_kicking": kicker.attributes.goal_kicking},
            "tactics": {axis: _outlook_json(outlook(axis, own, theirs)) for axis in TACTIC_CHOICES},
            "favourites": {slot.player.name: round(favourite_pays(us, slot.player.name), 1) for slot in us},
        }


def _on_the_field(match: MatchSession, side: str) -> List[SquadSlot]:
    return [SquadSlot(listed.position, listed.player) for listed in match.sheet(side).lineup if not listed.off]


def _set_piece(slots: List[SquadSlot]) -> dict:
    """Of those who do the work there."""
    work = {name: [slot.sub_ratings[name] for slot in slots if slot.position in CATEGORY_POSITION_GROUPS[name]] for name in _SET_PIECE}
    return {name: sum(values) / max(1, len(values)) for name, values in work.items()}


def _outlook_json(axis: Outlook) -> dict:
    return {"pays": {choice: round(points, 1) for choice, points in axis.pays.items()},
            "ahead": [[name, round(by, 1)] for name, by in axis.ahead.items()]}
