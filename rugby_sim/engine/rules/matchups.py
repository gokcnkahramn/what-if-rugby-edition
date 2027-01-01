"""Which plan suits a side and which one pays against a certain opponent, in both
engines.

Something speaks for each end of an axis of `TACTIC_CHOICES` (`_SPEAKS_FOR`). A
side without a manager only looks at itself: it plays to what it is unusually
good at (`natural_plan`). What a plan is worth depends on both sides: it pays
where one is further ahead of the other than elsewhere (`plan_pays`). So no plan
is the right one against everybody.
"""

from __future__ import annotations

from typing import Dict, Iterable, NamedTuple, Optional, Tuple

from ...models.position import BACKS, CATEGORY_POSITION_GROUPS, FORWARDS
from ...models.team import SquadSlot
from .tactics import TACTIC_CHOICES

# What a line-up has of everything a plan can build on (`strengths`): whose
# abilities they are, and which.
_STRENGTHS = {
    "power": (FORWARDS, ("strength",)),
    "running": (BACKS, ("pace", "footwork", "offload")),
    "hands": (None, ("handling",)),
    "kicking": (CATEGORY_POSITION_GROUPS["kicking"], ("kicking_game",)),
    "catching": (CATEGORY_POSITION_GROUPS["aerial"], ("aerial",)),
    "front_line": (FORWARDS, ("tackling",)),
    "cover": (BACKS, ("tackling", "positioning")),
    "tackling": (None, ("tackling",)),
    "technique": (None, ("tackle_technique",)),
    "reading": (None, ("positioning",)),
}


# Being better than the other side at the first two speaks for the plan at 1, at
# the last two for the one at -1.
_SPEAKS_FOR = {
    # through the forwards, or out to the backs
    "attack_shape": (("power", "front_line"), ("running", "cover")),
    # a line that rushes up (it needs technique, and poor hands on the other
    # side), or one that waits (it needs players who read the game)
    "defensive_style": (("technique", "hands"), ("reading", "running")),
    # kicks for ground, or the ball in hand
    "kick_tendency": (("kicking", "catching"), ("hands", "tackling")),
}
# By how much the first normally outweigh the second in one side, and how much
# more or less makes it go all the way. Measured on 12 unions and 99 clubs.
_USUAL = {"attack_shape": (2.2, 4.0), "defensive_style": (-4.3, 3.0), "kick_tendency": (7.2, 5.0)}
# Points of ability for every point that speaks for a plan: more where sides
# differ less. And the most that it can be.
WORTH = {"attack_shape": 2.0, "defensive_style": 3.0, "kick_tendency": 1.8}
MOST = 8.0
# How far ahead of the average with the ball in hand somebody has to be before it
# pays to look for him all the time. The best runner usually is by 16.
FAVOURITE_AHEAD, FAVOURITE_WORTH, FAVOURITE_MOST = 12.0, 0.15, 2.0


def strengths(slots: Iterable[SquadSlot]) -> Dict[str, float]:
    slots = list(slots)
    return {name: _average(slots, group, abilities) for name, (group, abilities) in _STRENGTHS.items()}


def _average(slots: Iterable[SquadSlot], group: Optional[set], abilities: Tuple[str, ...]) -> float:
    found = [getattr(slot.player.attributes, ability) * slot.fit_rating / 100
             for slot in slots if group is None or slot.position in group for ability in abilities]
    return sum(found) / len(found) if found else 50.0


def _outweighs(axis: str, side: Dict[str, float]) -> float:
    """By how much what speaks for the plan at 1 is better than the rest."""
    one, other = (sum(side[name] for name in names) / len(names) for names in _SPEAKS_FOR[axis])
    return one - other


def natural_plan(axis: str, own: Dict[str, float]) -> float:
    """-1 to 1, on the scale of `TACTIC_CHOICES`: how a side with these
    `strengths` plays if nobody chooses."""
    usual, far = _USUAL[axis]
    return max(-1.0, min(1.0, (_outweighs(axis, own) - usual) / far))


def plays_by_itself(slots: Iterable[SquadSlot]) -> Dict[str, str]:
    """Axis -> which of its `TACTIC_CHOICES` comes closest to what these players do if
    nobody chooses."""
    own = strengths(slots)
    return {
        axis: min(choices, key=lambda choice: abs(choices[choice] - natural_plan(axis, own)))
        for axis, choices in TACTIC_CHOICES.items()
    }


def plan_pays(axis: str, plan: float, own: Dict[str, float], theirs: Dict[str, float]) -> float:
    """What a plan is worth against this opponent, in points of ability. Below 0
    the opposite would have been better."""
    speaks_for_it = _outweighs(axis, own) - _outweighs(axis, theirs)
    return plan * max(-MOST, min(MOST, speaks_for_it * WORTH[axis]))


class Outlook(NamedTuple):
    """What there is to know about one axis of `TACTIC_CHOICES` before a match."""

    pays: Dict[str, float]  # choice -> `plan_pays`; "" for what the line-up does by itself
    # How far the side is ahead of the other in what speaks for the plan at 1 (the first
    # two) and for the one at -1 (the last two).
    ahead: Dict[str, float]


def outlook(axis: str, own: Dict[str, float], theirs: Dict[str, float]) -> Outlook:
    plans = {**TACTIC_CHOICES[axis], "": natural_plan(axis, own)}
    return Outlook({choice: plan_pays(axis, plan, own, theirs) for choice, plan in plans.items()},
                   {name: own[name] - theirs[name] for names in _SPEAKS_FOR[axis] for name in names})


def favourite_pays(slots: Iterable[SquadSlot], name: Optional[str]) -> float:
    """The same for a player who is to see more of the ball than the others."""
    with_the_ball = {slot.player.name: slot.sub_ratings["attack"] for slot in slots}
    if name not in with_the_ball:
        return 0.0
    ahead = with_the_ball[name] - sum(with_the_ball.values()) / len(with_the_ball)
    return max(-FAVOURITE_MOST, min(FAVOURITE_MOST, (ahead - FAVOURITE_AHEAD) * FAVOURITE_WORTH))
