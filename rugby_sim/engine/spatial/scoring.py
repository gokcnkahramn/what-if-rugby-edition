"""Tries and kicks at goal."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, NamedTuple, Optional

from ...models.position import FORWARDS, Position
from ..rules.goal_kicks import DROP_GOAL_POINTS, drops_it_over
from . import shapes
from .constants import MIDDLE_Y
from .movement import move_everybody
from .phase import Phase, Places
from .pitch import OTHER, Point, angle_to_posts, between, distance, to_go, x_at
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

TRY = 5


class AtGoal(NamedTuple):
    """One of the three ways to kick at goal."""

    points: int
    counts_as: str  # field of the statistics
    told_as: str  # kinds of `phrases.py`
    missed: str


KICKS_AT_GOAL: Dict[str, AtGoal] = {
    "conversion": AtGoal(2, "conversions", "conversion", "conversion_missed"),
    "penalty": AtGoal(3, "penalty_goals", "penalty_goal", "penalty_missed"),
    "drop_goal": AtGoal(DROP_GOAL_POINTS, "drop_goals", "drop_goal", "drop_goal_missed"),
}
PENALTY_GOAL = KICKS_AT_GOAL["penalty"].points
# How a kick at goal gets harder: by the metres beyond the 22, and by the degrees
# to the side. For a good kicker in front of the posts it is nearly certain.
IN_FRONT, PER_METRE, PER_DEGREE = 0.93, 0.007, 0.0034
GOOD_KICKER, SKILL_COUNTS = 70, 1 / 170
# How far somebody can kick from the ground with a range of 0 and of 100.
SHORTEST_M, LONGEST_M = 34, 56
CELEBRATES_WITHIN_M = 9

# The kinds of try in `phrases.py` for what led to it, if anything special did.
_TOLD_AS = {"break": "try_long", "grubber": "try_grubber", "chip": "try_chip", "cross_field": "try_cross_field",
            "scrum": "try_scrum", "maul": "try_maul"}


def score_try(sim: SpatialSimulation, scorer: PlayerAgent, told_as: Optional[str] = None,
              kicker: Optional[PlayerAgent] = None) -> None:
    """`told_as`: how it came about, one of `_TOLD_AS`."""
    side, state = scorer.team_side, sim.state
    state.score[side] += TRY
    sim.box.try_scored(scorer)
    sim.day.lifts(side, +1)
    sim.day.lifts(OTHER[side], -1)
    wing = " down the left wing" if scorer.y < 15 else " down the right wing" if scorer.y > 55 else ""
    under_advantage = sim.advantage is not None and told_as is None
    kind = "try_advantage" if under_advantage else _TOLD_AS.get(told_as or "", _by_position(scorer))
    sim.advantage = None
    sim.story.tell(kind, side, scorer, wing=wing, kicker=kicker.player.name if kicker else "")
    for agent in state.playing(side):
        agent.celebrating = distance(agent.point, scorer.point) < CELEBRATES_WITHIN_M
    sim.next.conversion(side, scorer.point)


def _by_position(scorer: PlayerAgent) -> str:
    if scorer.position in FORWARDS:
        return "try_forward"
    if scorer.position is Position.SCRUM_HALF:
        return "try_snipe"
    return "try_wing" if scorer.position in shapes.WINGS else "try_back"


def chance_of_a_goal(sim: SpatialSimulation, kicker: PlayerAgent, mark: Point) -> float:
    side = kicker.team_side
    away = distance(mark, (x_at(side, 100), MIDDLE_Y))
    skill = sim.day.ability(kicker, kicker.player.attributes.goal_kicking)
    chance = IN_FRONT + (skill - GOOD_KICKER) * SKILL_COUNTS
    return between(chance - max(0.0, away - 22) * PER_METRE - angle_to_posts(side, mark) * PER_DEGREE, 0.1, 0.97)


def reaches_m(kicker: PlayerAgent) -> float:
    return SHORTEST_M + (LONGEST_M - SHORTEST_M) * kicker.player.attributes.place_kicking_range / 100


def conversion_mark(side: str, try_point: Point) -> Point:
    """In line with the try, and the further back the wider it was."""
    back = 16 + abs(try_point[1] - MIDDLE_Y) * 0.45
    return x_at(side, 100 - back), try_point[1]


class GoalKick(Phase):
    """The ball is on its way to the posts."""

    FLIES_S = 1.8

    def __init__(self, by: str, mark: Point, kind: str):
        """`by`: the side that kicks. `kind`: one of `KICKS_AT_GOAL`."""
        self.by = by
        self.mark = mark
        self.kind = kind
        self._good = False
        self._since = 0.0

    def places(self, sim: SpatialSimulation) -> Places:
        return shapes.kick_at_goal(sim.personnel.kicker(self.by), self.mark, sim.state.playing(self.by),
                                   sim.state.playing(OTHER[self.by]))

    def begin(self, sim: SpatialSimulation) -> None:
        self._since = sim.state.time
        self._kicker = self._who_kicks(sim)
        self._good = sim.rng.random() < self._chance(sim)
        self._aims_at = x_at(self.by, 100), MIDDLE_Y + (0 if self._good else sim.rng.choice((-5.5, 5.5)))

    def _who_kicks(self, sim: SpatialSimulation) -> PlayerAgent:
        return sim.personnel.kicker(self.by)

    def _chance(self, sim: SpatialSimulation) -> float:
        return chance_of_a_goal(sim, self._kicker, self.mark)

    def step(self, sim: SpatialSimulation, dt: float) -> None:
        part = (sim.state.time - self._since) / self.FLIES_S
        sim.state.ball.flies(self.mark, self._aims_at, min(1.0, part))
        move_everybody(sim.state, dt)
        if part >= 1:
            self._is_over(sim)

    def _is_over(self, sim: SpatialSimulation) -> None:
        side, kicker, good, kick = self.by, self._kicker, self._good, KICKS_AT_GOAL[self.kind]
        if good:
            sim.state.score[side] += kick.points
            sim.box.note(kicker, **{kick.counts_as: 1})
            sim.advantage = None  # nobody goes back to a penalty after points
        elif self.kind != "drop_goal":
            sim.box.note(kicker, goal_kicks_missed=1)
        sim.day.lifts_player(kicker.player, +1 if good else -1)
        sim.story.tell(kick.told_as if good else kick.missed, side, kicker)
        if good or self.kind == "conversion":
            sim.next.kick_off(OTHER[side])
        else:
            sim.next.drop_out(OTHER[side], from_the_22=True)


class DropGoal(GoalKick):
    """The same out of play, from where the kicker stands and with everybody running."""

    def __init__(self, kicker: PlayerAgent):
        super().__init__(kicker.team_side, kicker.point, "drop_goal")
        self._kicker = kicker

    def _who_kicks(self, sim: SpatialSimulation) -> PlayerAgent:
        return self._kicker

    def _chance(self, sim: SpatialSimulation) -> float:
        attributes = self._kicker.player.attributes
        return drops_it_over(sim.day.ability(self._kicker, (attributes.goal_kicking + attributes.composure) / 2))


def in_reach(kicker: PlayerAgent, mark: Point) -> bool:
    side = kicker.team_side
    return to_go(side, mark[0]) > 0 and distance(mark, (x_at(side, 100), MIDDLE_Y)) <= reaches_m(kicker)
