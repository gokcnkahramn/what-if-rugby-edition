"""Who is on the field: replacements, swaps, injuries and the sin bin."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Dict, List, NamedTuple, Optional, Sequence

from ...models.player import Player
from ...models.position import Position
from ..rules.goal_kicks import pick_kicker
from ..rules.injuries import roll_injury, who_gets_hurt
from ..rules.match_day import MAX_SUBSTITUTIONS
from ..rules.replacements import Coach, PlannedChange
from .constants import FIELD_X_MAX, FIELD_X_MIN, HALFWAY_X
from .phase import RUN
from .pitch import SIDES, Point, distance, nearer_touchline
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .simulation import SpatialSimulation

# How often somebody gets hurt in one of these: together about once a match. An
# exhausted side has this much more of it (`INJURY_FATIGUE_MULTIPLIER` of the Old
# Engine).
HURT = {"ruck": 0.0038, "scrum": 0.004, "maul": 0.005}
TIRED_COUNTS = 1.5
# No side gets smaller than this by injuries.
FEWEST_ON_THE_FIELD = 10
# A coach waits for a stoppage of so many seconds to bring on fresh legs.
TIME_FOR_FRESH_LEGS_S, TIME_FOR_THE_HURT_S = 24, 12
# Where somebody waits who can't be seen any more.
_OUT_OF_SIGHT: Point = (-10.0, -5.0)
_STANDS_OUT_FOR_S = 8.0


class Change(NamedTuple):
    """Somebody comes on for somebody else as soon as the ball is dead."""

    outgoing: PlayerAgent
    incoming: Player


class Walk(NamedTuple):
    """Somebody is on his way off the field."""

    agent: PlayerAgent
    to: Point
    is_there: Callable[[], None]


class Personnel:
    def __init__(self, sim: SpatialSimulation, condition: Dict[int, float]):
        """`condition`: id(player) -> 0 to 100 at kick-off, for whoever comes in
        tired (`tournament/tiredness.py`)."""
        self._sim = sim
        self._condition = condition
        self.bench: Dict[str, List[Player]] = {side: list(sim.team(side).lineup.bench) for side in SIDES}
        self.used = dict.fromkeys(SIDES, 0)  # how many of the `MAX_SUBSTITUTIONS`
        self._coaches = {side: Coach(bench, sim.rng) for side, bench in self.bench.items()}
        self._due: List[Change] = []
        self._hurt: List[PlayerAgent] = []
        self._walks: List[Walk] = []
        self._kickers: Dict[str, Player] = {}
        for side in SIDES:
            for position in Position:
                player = sim.team(side).lineup.starters[position].player
                sim.state.agents.append(self._agent(player, position, side))

    def _agent(self, player: Player, position: Position, side: str, point: Point = (0.0, 0.0)) -> PlayerAgent:
        return PlayerAgent.of(player, position, side, point, self.condition(player))

    def condition(self, player: Player) -> float:
        """Of somebody who hasn't played yet."""
        return self._condition.get(id(player), 100.0)

    def kicker(self, side: str) -> PlayerAgent:
        """Who takes the kicks at goal, the same player for as long as he is on
        the field."""
        playing = self._sim.state.playing(side)
        kicker = next((a for a in playing if a.player is self._kickers.get(side)), None)
        if kicker is None:
            player = self._kickers[side] = pick_kicker(playing, self._sim.rng)
            kicker = next(a for a in playing if a.player is player)
        return kicker

    # -- when somebody comes on ----------------------------------------------------------

    def at_a_stoppage(self, seconds: float) -> None:
        for agent in self._sim.state.agents:
            if agent.back_at is not None and agent.back_at <= self._sim.state.time:
                self._comes_back(agent)
        if seconds >= TIME_FOR_THE_HURT_S:
            self._make_the_changes(self._walks_off)
            self._look_after_the_hurt(self._walks_off)
        if seconds >= TIME_FOR_FRESH_LEGS_S:
            self._fresh_legs(self._walks_off)

    def in_the_changing_room(self) -> None:
        """The same during a break, when nobody sees it."""
        for walk in list(self._walks):
            walk.is_there()
        self._walks.clear()
        for change in (self._make_the_changes, self._look_after_the_hurt, self._fresh_legs):
            change(self._is_replaced)

    def step(self) -> None:
        for walk in [w for w in self._walks if distance(w.agent.point, w.to) < 1.0]:
            self._walks.remove(walk)
            walk.is_there()

    def _fresh_legs(self, replace: Callable) -> None:
        """If the coach wants them."""
        sim = self._sim
        for side in SIDES:
            while self.used[side] < MAX_SUBSTITUTIONS:
                playing = {a.position: a for a in sim.state.playing(side) if not a.substituting}
                change = self._coaches[side].due(sim.state.minutes, self.bench[side], {
                    position: (a.player, sim.day.ability(a, a.slot.fit_rating)) for position, a in playing.items()
                }, is_managed=side in sim.manual_penalty_sides)
                if change is None:
                    break
                position, player = change
                self._takes_from_the_bench(side, player)
                replace(playing[position], player)
                self._is_told("substitution", playing[position], player)

    def _make_the_changes(self, replace: Callable) -> None:
        """Those the managers have asked for."""
        due, self._due = self._due, []
        for outgoing, player in due:
            if not outgoing.on_field:  # was sent off in the meantime
                self.bench[outgoing.team_side].append(player)
                self.used[outgoing.team_side] -= 1
                continue
            replace(outgoing, player)
            self._is_told("substitution", outgoing, player)

    def _takes_from_the_bench(self, side: str, player: Player) -> None:
        self.bench[side].remove(player)
        self.used[side] += 1

    def _is_told(self, kind: str, outgoing: PlayerAgent, player: Player, **details: str) -> None:
        sim, side, position = self._sim, outgoing.team_side, outgoing.position.value
        sim.box.note_side(side, substitutions=1)
        sim.state.substitutions.append({
            "minute": sim.state.minute, "team": side, "out": outgoing.player.name, "in": player.name, "position": position})
        if kind == "substitution":
            sim.story.tell(kind, side, self._agent(player, outgoing.position, side), position=position,
                           going_off=outgoing.player.name)
        else:
            sim.story.tell(kind, side, outgoing, position=position, coming_on=player.name, **details)

    # -- how it looks ------------------------------------------------------------------------

    def _is_replaced(self, outgoing: PlayerAgent, player: Player) -> None:
        """At once."""
        agents = self._sim.state.agents
        self._leaves(outgoing)
        incoming = self._agent(player, outgoing.position, outgoing.team_side, outgoing.point)
        incoming.came_on_at = self._sim.state.minutes
        agents[agents.index(outgoing)] = incoming
        self._sim.plans.work_out(self._sim.state)

    def _walks_off(self, outgoing: PlayerAgent, player: Player) -> None:
        """To the nearest corner. The other one comes on when he is gone."""
        corner = (FIELD_X_MIN if outgoing.x < HALFWAY_X else FIELD_X_MAX, nearer_touchline(outgoing.y))

        def is_there() -> None:
            self._is_replaced(outgoing, player)
            incoming = next(a for a in self._sim.state.agents if a.player is player and a.team_side == outgoing.team_side)
            incoming.stands_at(corner)
            incoming.new_until = self._sim.state.time + _STANDS_OUT_FOR_S

        outgoing.substituting = True
        self._goes_off(outgoing, corner, is_there)

    def _goes_off(self, agent: PlayerAgent, to: Point, is_there: Callable[[], None]) -> None:
        self._leaves(agent)
        agent.go(to, RUN)
        self._walks.append(Walk(agent, to, is_there))

    def _leaves(self, agent: PlayerAgent) -> None:
        if agent.on_field:
            self._sim.box.went_off(agent)
            agent.on_field = agent.bound = agent.celebrating = agent.jumping = False
            self._sim.plans.work_out(self._sim.state)

    # -- cards ---------------------------------------------------------------------------------

    def leaves_for_a_card(self, agent: PlayerAgent, back_at: Optional[float]) -> None:
        """`back_at`: when his time in the sin bin is over, None after a red card."""
        agent.back_at = back_at
        self._goes_off(agent, (agent.x, nearer_touchline(agent.y)), lambda: agent.stands_at(_OUT_OF_SIGHT))

    def _comes_back(self, agent: PlayerAgent) -> None:
        agent.back_at, agent.on_field = None, True
        agent.came_on_at = self._sim.state.minutes
        agent.stands_at((HALFWAY_X, 0.0))
        self._sim.plans.work_out(self._sim.state)

    # -- injuries --------------------------------------------------------------------------------

    def maybe_hurt(self, agents: Sequence[PlayerAgent], where: str) -> None:
        """`where`: one of `HURT`. He carries on until the ball is dead."""
        agents = [a for a in agents if a.on_field and a not in self._hurt]
        if not agents:
            return
        tired = 1 - sum(a.stamina for a in agents) / len(agents) / 100
        if self._sim.rng.random() < HURT[where] * (1 + tired * TIRED_COUNTS):
            self._hurt.append(agents[who_gets_hurt([a.stamina for a in agents], self._sim.rng)])

    def _look_after_the_hurt(self, replace: Callable) -> None:
        hurt, self._hurt = self._hurt, []
        for agent in hurt:
            side = agent.team_side
            if agent.on_field and not agent.substituting and len(self._sim.state.playing(side)) > FEWEST_ON_THE_FIELD:
                self._cannot_go_on(agent, replace)

    def _cannot_go_on(self, agent: PlayerAgent, replace: Callable) -> None:
        sim, side = self._sim, agent.team_side
        injury = roll_injury(sim.rng)
        agent.injured = True
        sim.box.note_side(side, injuries=1)
        sim.state.injuries.append({
            "minute": sim.state.minute, "team": side, "player": agent.player.name, "position": agent.position.value,
            **injury._asdict()})
        if self.bench[side] and self.used[side] < MAX_SUBSTITUTIONS:
            player = max(self.bench[side], key=lambda p: p.rating_at(agent.position))
            self._takes_from_the_bench(side, player)
            replace(agent, player)
            self._is_told("injury", agent, player, injury=injury.type)
        else:
            sim.story.tell("injury_without_cover", side, agent, position=agent.position.value, injury=injury.type)
            self._goes_off(agent, (agent.x, nearer_touchline(agent.y)), lambda: agent.stands_at(_OUT_OF_SIGHT))

    # -- what a manager does -----------------------------------------------------------------------

    def plan(self, side: str, changes: Sequence[PlannedChange]) -> None:
        """Instead of all he has planned before. The seats are those of the bench at kick-off."""
        self._coaches[side].plan(changes)

    def _playing_at(self, side: str, position: Position) -> Optional[PlayerAgent]:
        return next((a for a in self._sim.state.playing(side) if a.position is position and not a.substituting), None)

    def substitute(self, side: str, position: Position, player: Player) -> bool:
        """Brings somebody on as soon as the ball is dead. Before kick-off that is
        team selection: the two just change places, and no replacement is used up.
        False if it can't be done: nobody plays there, the player isn't on the bench
        or all replacements are used."""
        outgoing, bench = self._playing_at(side, position), self.bench[side]
        if outgoing is None or player not in bench:
            return False
        if self._sim.phase is None:
            agents = self._sim.state.agents
            agents[agents.index(outgoing)] = self._agent(player, position, side)
            bench[bench.index(player)] = outgoing.player
            self._sim.lines_up()
            return True
        if self.used[side] >= MAX_SUBSTITUTIONS:
            return False
        self._takes_from_the_bench(side, player)
        outgoing.substituting = True
        self._due.append(Change(outgoing, player))
        if self._sim.phase.ball_is_dead and self._sim.phase.left >= TIME_FOR_THE_HURT_S:
            self._make_the_changes(self._walks_off)
        return True

    def swap(self, side: str, one: Position, other: Position) -> bool:
        """Two players on the field change positions."""
        first, second = self._playing_at(side, one), self._playing_at(side, other)
        if one is other or first is None or second is None:
            return False
        first.plays_at(other)
        second.plays_at(one)
        if self._sim.phase is None:
            self._sim.lines_up()
        else:
            self._sim.story.tell("swap", side, first, position=one.value, partner=second.player.name, to=other.value)
            self._sim.plans.work_out(self._sim.state)
        return True
