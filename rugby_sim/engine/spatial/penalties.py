"""Penalties: who gives them away, advantage, and what a side does with one."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, Optional

from ...models.position import Position
from . import attack, cards, scoring, shapes
from .constants import MIDDLE_Y
from .phase import Phase, Places
from .pitch import OTHER, Point, ahead, angle_to_posts, between, distance, gained, nearer_touchline, own_metres, set_piece_mark, x_at
from .player_agent import PlayerAgent
from .steering import nearest

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

# How often the referee lets play go on when the other side has the ball. After so
# many seconds with it, or so many metres, the advantage is over and nobody comes
# back to the penalty. As soon as they lose the ball it is given after all.
PLAYS_ON = 0.45
ADVANTAGE_S, ADVANTAGE_M = 10.0, 15.0
# Between ordinary players, for every 25 points of discipline.
INDISCIPLINE_COUNTS = 0.35
# With every so many penalties a side loses a step of momentum.
FRUSTRATED_AFTER = 3

# A shot at goal: how often an ordinary kicker is sent for it, by the metres to the
# line. Late in the match nobody turns down three points that level it or win it.
_SHOT_FROM = ((8, 0.40), (30, 0.62), (100, 0.52))
LATE_MINUTE = 60
KICKS_TO_TOUCH_M, KICKS_TO_TOUCH_SPREAD_M = 34, 6


class Advantage(NamedTuple):
    side: str  # who has it
    point: Point  # where the penalty would be
    until: float


def indiscipline(sim: SpatialSimulation, side: str) -> float:
    """How many times as often as an ordinary side it is penalised."""
    return max(0.3, 1 + (57 - sim.day.side_rating(side, "discipline")) / 25 * INDISCIPLINE_COUNTS)


def high_tackle(sim: SpatialSimulation, tackler: PlayerAgent, point: Point, chance: float) -> bool:
    better = tackler.player.attributes.discipline - 60
    if sim.rng.random() >= chance * max(0.3, 1 - better / 25 * INDISCIPLINE_COUNTS):
        return False
    award(sim, tackler, "defence", point, high=True)
    return True


def award(sim: SpatialSimulation, culprit: PlayerAgent, committed_in: str, point: Point, high: bool = False) -> None:
    """`committed_in`: "scrum", "attack" or "defence", as in `phrases.OFFENCES`.
    Either play goes on under advantage, or this ends the phase."""
    against, side, state = culprit.team_side, OTHER[culprit.team_side], sim.state
    sim.box.note(culprit, penalties_conceded=1)
    if sim.box.teams[against].penalties_conceded % FRUSTRATED_AFTER == 0:
        sim.day.lifts(against, -1)
    sim.story.penalty(against, culprit, committed_in)
    carded = cards.maybe_shown(sim, culprit, point, high)
    has_the_ball = committed_in == "defence" and state.possession == side and sim.phase.can_play_on
    if has_the_ball and not carded and sim.advantage is None and sim.rng.random() < PLAYS_ON:
        sim.advantage = Advantage(side, point, state.time + ADVANTAGE_S)
    else:
        sim.advantage = None
        sim.begin(Decision(side, set_piece_mark(point)))


def goes_back(sim: SpatialSimulation, phase: Phase) -> bool:
    """Play goes back to the penalty if the side it is for has lost the ball, or if
    the ball is dead."""
    return sim.advantage is not None and (phase.ball_is_dead or phase.side == OTHER[sim.advantage.side])


def back_to_the_mark(sim: SpatialSimulation) -> Decision:
    advantage, sim.advantage = sim.advantage, None
    return Decision(advantage.side, set_piece_mark(advantage.point))


def watch_advantage(sim: SpatialSimulation) -> None:
    """Every step: have they made enough of it? A kick counts only when they have the
    ball again."""
    advantage = sim.advantage
    if advantage is None or sim.phase.side != advantage.side:
        return
    if sim.state.time >= advantage.until or gained(advantage.side, advantage.point[0], sim.state.ball.x) >= ADVANTAGE_M:
        sim.advantage = None
        sim.story.tell("advantage", advantage.side)


class Decision(Phase):
    """A side has won a penalty and says what it does with it."""

    def __init__(self, side: str, mark: Point):
        self.side = side
        self.mark = mark

    def begin(self, sim: SpatialSimulation) -> None:
        sim.state.ball.lies_at(self.mark)
        sim.state.possession = self.side
        if self.side in sim.manual_penalty_sides:
            # The match waits for the manager: `SpatialSimulation.resolve_pending_decision`.
            kicker = sim.personnel.kicker(self.side)
            sim.pending_penalty = {
                "team": self.side, "point": self.mark, "can_go_for_posts": scoring.in_reach(kicker, self.mark),
                "distance_m": round(distance(self.mark, (x_at(self.side, 100), MIDDLE_Y)), 1),
            }
            sim.paused = True
        else:
            self.takes(sim, None)

    def takes(self, sim: SpatialSimulation, choice: Optional[str]) -> None:
        """`choice`: one of `rules/tactics.PENALTY_CHOICES`, None for what suits
        the side."""
        side, mark = self.side, self.mark
        choice = choice or _suits(sim, side, mark)
        kicker = sim.personnel.kicker(side)
        if choice == "posts" and scoring.in_reach(kicker, mark):
            sim.next.shot_at_goal(side, mark)
        elif choice == "scrum":
            sim.story.tell("scrum_choice", side)
            sim.next.scrum(side, mark, still_to_play=True)
        elif choice == "quick_tap":
            sim.story.tell("quick_tap", side)
            sim.next.quick_tap(side, mark)
        else:
            _to_touch(sim, side, mark, kicker)


def _suits(sim: SpatialSimulation, side: str, mark: Point) -> str:
    kicker = sim.personnel.kicker(side)
    if not scoring.in_reach(kicker, mark):
        return "touch"
    behind = -sim.state.lead(side)
    if sim.state.minute >= LATE_MINUTE and 0 < behind <= scoring.PENALTY_GOAL:
        return "posts"
    metres = 100 - own_metres(side, mark[0])
    wants_to = next(chance for end, chance in _SHOT_FROM if metres <= end)
    skill = sim.day.ability(kicker, kicker.player.attributes.goal_kicking)
    wants_to += (skill - 65) / 100 - angle_to_posts(side, mark) / 200
    if sim.periods.time_is_up and behind > scoring.PENALTY_GOAL:
        return "touch"
    return "posts" if sim.rng.random() < wants_to else "touch"


def _to_touch(sim: SpatialSimulation, side: str, mark: Point, kicker: PlayerAgent) -> None:
    """The throw stays with the side that kicks."""
    skill = sim.day.ability(kicker, kicker.player.attributes.kicking_game)
    metres = max(10.0, sim.rng.gauss(KICKS_TO_TOUCH_M + (skill - 60) * 0.15, KICKS_TO_TOUCH_SPREAD_M))
    x = x_at(side, between(own_metres(side, mark[0]) + metres, 0, 95))
    close = own_metres(side, mark[0]) > 60
    sim.story.tell("to_the_corner" if close else "to_touch", side, kicker)
    sim.next.lineout(side, (x, nearer_touchline(mark[1])), after_a_penalty=True)


class QuickTap(Phase):
    """The nearest one takes it before the other side is ready."""

    can_play_on = True

    def __init__(self, side: str, mark: Point, going: int):
        self.side = side
        self.mark = mark
        self.going = going

    def places(self, sim: SpatialSimulation) -> Places:
        side = self.side
        self._lines_up = shapes.attack_at_a_ruck(side, self.mark, self.going, sim.state.playing(side), sim.plans[side])
        self._against = shapes.defence_line(OTHER[side], self.mark, self.going, sim.state.playing(OTHER[side]), sim.plans[OTHER[side]], back=10.0)
        return {**self._lines_up, **self._against.places}

    def begin(self, sim: SpatialSimulation) -> None:
        own = sim.state.playing(self.side)
        taker = next((a for a in own if a.position is Position.SCRUM_HALF), None) or nearest(own, self.mark)
        taker.stands_at((ahead(self.side, self.mark[0], -0.5), self.mark[1]))
        sim.has_the_ball(taker)
        play = attack.choose_play(sim, taker, self.going, "ruck")
        sim.next.open_play(self.side, self.going, play, self._lines_up, self._against)
