"""A match before kick-off. No engine has a part in it: the line-ups, the tactics and
everybody's form are the same whichever plays it."""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from ..data.sources.auto_draft import auto_draft_lineup, leader
from ..engine.commentary import CommentaryEvent
from ..engine.results import MatchResult, TeamMatchStats
from ..engine.rules.form import Mood
from ..engine.rules.replacements import PlannedChange
from ..models.player import Player
from ..models.position import Position
from ..models.team import Lineup, SquadSlot, Team
from .game import Game
from .sheet import SIDES, Listed, Sheet

if TYPE_CHECKING:
    from ..tournament.availability import Absence


@dataclass
class Setup:
    """Everything an engine has to know at kick-off."""

    home: Team
    away: Team
    seed: int
    managed_sides: Tuple[str, ...] = ()  # those with a person who decides
    tactics: Dict[str, dict] = field(default_factory=dict)  # by side, see `team_tactics.TeamPlan`
    initial_condition: Dict[int, float] = field(default_factory=dict)  # by id(player), of whoever is still tired
    home_advantage_for: Optional[str] = None  # the name of the team that is really at home
    decide_winner: bool = False  # a level match goes on
    weather: str = "dry"
    # All by side. The changes a manager has planned, and who of the squad isn't among the
    # 23: those who could play, and those who can't.
    plans: Dict[str, List[PlannedChange]] = field(default_factory=dict)
    reserves: Dict[str, List[Player]] = field(default_factory=dict)
    absent: Dict[str, List[Absence]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # What a manager changes now counts for this match only.
        self.home, self.away = _with_own_lineup(self.home), _with_own_lineup(self.away)
        self.tactics = {side: {axis: choice for axis, choice in (self.tactics.get(side) or {}).items() if choice} for side in SIDES}
        self.plans, self.reserves, self.absent = (
            {side: list(of_side.get(side) or ()) for side in SIDES} for of_side in (self.plans, self.reserves, self.absent))
        everybody = [player for side in SIDES for player in self.team(side).lineup.matchday_squad()]
        everybody += [player for side in SIDES for player in self.reserves[side]]
        self.mood = Mood()
        dice = random.Random(f"{self.seed}/form")
        for player in everybody:
            self.mood.arrives(player, dice)
        # By id(player): how good he is in every position, in the order of the shirts.
        self.fits = {id(player): [round(player.rating_at(position), 1) for position in Position] for player in everybody}

    def team(self, side: str) -> Team:
        return self.home if side == "home" else self.away

    def squad(self, side: str) -> List[Player]:
        """Everybody who is there, whether he is among the 23 or not."""
        return self.team(side).lineup.matchday_squad() + self.reserves[side]

    def side_of(self, team_name: str) -> Optional[str]:
        """None for a line of the commentary that is about both."""
        return next((side for side in SIDES if self.team(side).name == team_name), None)


def _with_own_lineup(team: Team) -> Team:
    own, lineup = copy.copy(team), team.lineup
    in_order = {position: lineup.starters[position] for position in Position if position in lineup.starters}
    own.lineup = Lineup(in_order, list(lineup.bench), lineup.captain)
    return own


def _gives_his_place_to(successor: Player, player: Player, among: List[Player]) -> None:
    among[:] = [successor if one is player else one for one in among]


class BeforeKickOff(Game):
    """The manager names his team."""

    told: List[CommentaryEvent] = []
    clock_seconds, minute, score = 0.0, 0, (0, 0)
    finished, pending_penalty, shootout_winner = False, None, None

    def __init__(self, setup: Setup):
        self._setup = setup
        self._captains = {side: setup.team(side).lineup.captain for side in SIDES}

    def substitute(self, side: str, position: Position, player: Player) -> bool:
        """The two change places, and that costs none of the replacements. He may be one of
        the reserves as well."""
        lineup = self._setup.team(side).lineup
        outgoing = lineup.starters[position].player
        lineup.starters[position] = SquadSlot(position, player)
        for others in (lineup.bench, self._setup.reserves[side]):
            _gives_his_place_to(outgoing, player, others)
        self._names_a_captain(side)
        return True

    def call_up(self, side: str, on_the_bench: Player, reserve: Player) -> None:
        """The two change places."""
        _gives_his_place_to(reserve, on_the_bench, self._setup.team(side).lineup.bench)
        _gives_his_place_to(on_the_bench, reserve, self._setup.reserves[side])

    def pick(self, side: str) -> None:
        """The best line-up on the day out of everybody, as the assistant sees it."""
        setup, lineup = self._setup, self._setup.team(side).lineup
        squad = setup.squad(side)
        best = auto_draft_lineup(squad, condition=setup.initial_condition)
        lineup.starters, lineup.bench = best.starters, best.bench
        named = {id(player) for player in best.matchday_squad()}
        setup.reserves[side] = [player for player in squad if id(player) not in named]
        self._names_a_captain(side)

    def _names_a_captain(self, side: str) -> None:
        """The one who was chosen, for as long as he starts."""
        lineup, chosen = self._setup.team(side).lineup, self._captains[side]
        starts = any(slot.player is chosen for slot in lineup.starters.values())
        lineup.captain = chosen if starts else leader(lineup.starters)

    def swap(self, side: str, one: Position, other: Position) -> bool:
        starters = self._setup.team(side).lineup.starters
        first, second = starters[one].player, starters[other].player
        starters[one], starters[other] = SquadSlot(one, second), SquadSlot(other, first)
        return True

    def set_tactics(self, side: str, choices: dict) -> None:
        pass  # the engine hears of it at kick-off

    def set_plan(self, side: str, changes: List[PlannedChange]) -> None:
        pass  # as well

    def sheet(self, side: str) -> Sheet:
        lineup = self._setup.team(side).lineup
        return Sheet([self._listed(slot.player, side, position) for position, slot in lineup.starters.items()],
                     [self._listed(player, side) for player in lineup.bench], 0,
                     [self._listed(player, side) for player in self._setup.reserves[side]])

    def _listed(self, player: Player, side: str, position: Optional[Position] = None) -> Listed:
        mood = self._setup.mood
        return Listed(player, position, self._setup.initial_condition.get(id(player), 100.0),
                      mood.form(player), mood.shown_momentum(player, side, 0))

    def stats(self) -> Dict[str, TeamMatchStats]:
        return {side: TeamMatchStats(territory_pct=50.0) for side in SIDES}

    def picture(self) -> None:
        return None

    def _standing(self) -> tuple:
        return ()

    # -- nothing to do before kick-off --

    def _step(self) -> None:
        raise RuntimeError("the match hasn't kicked off yet")

    def decide_penalty(self, choice: str) -> None:
        raise RuntimeError("the match hasn't kicked off yet")

    def leave_to_the_assistant(self) -> None:
        pass

    def show_more(self, moments_only: bool) -> float:
        raise RuntimeError("the match hasn't kicked off yet")

    def rush(self) -> None:
        raise RuntimeError("the match hasn't kicked off yet")

    def result(self) -> MatchResult:
        raise RuntimeError("the match hasn't kicked off yet")
