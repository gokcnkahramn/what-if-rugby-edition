"""The Spatial Engine: a match played by 30 players who run, pass, tackle and kick on
a real pitch, ten steps a second. `SPATIAL_ENGINE_MODEL.md` next to this file explains
the model.

This module only keeps the match going: it holds what belongs to a match, moves the
clock and goes from one phase to the next. The rest:

    phase, next_phase      a phase of play and a stoppage; what comes next
    open_play, ruck, maul  the ball in hand, on the ground, held up
    scrum, lineout, kicks  set pieces; the ball in the air
    attack, defence        what the 15 with the ball do, and the 15 without it
    contact, mistakes      tackles; dropped balls
    kicking                when a side kicks, and which kick
    scoring, penalties     tries and kicks at goal; penalties and advantage
    cards, personnel       cards; replacements, swaps, injuries
    periods                half-time, extra time, the end
    shapes                 where everybody stands
    movement, steering     how they get there, and what it costs them
    on_the_day             abilities with form, momentum, tiredness, home advantage
    team_tactics           how both sides want to play
    box_score, story       the statistics; the commentary
    result_adapter         the result, in the shape both engines have
"""

from __future__ import annotations

import random
from typing import Dict, Optional, Set

from ...models.team import Team
from ..rules.form import Mood
from . import penalties
from .box_score import BoxScore
from .constants import SIM_DT
from .match_state import SpatialMatchState
from .next_phase import NextPhase
from .on_the_day import OnTheDay
from .periods import Periods
from .personnel import Personnel
from .phase import Phase
from .player_agent import PlayerAgent
from .referee import name_of_the_referee
from .story import Story
from .team_tactics import Plans


class SpatialSimulation:
    def __init__(self, home: Team, away: Team, seed: Optional[int] = None, home_tactics: Optional[dict] = None,
                 away_tactics: Optional[dict] = None, initial_condition: Optional[Dict[int, float]] = None,
                 home_advantage_for: Optional[str] = None, decide_winner: bool = False, mood: Optional[Mood] = None):
        """`home_tactics`, `away_tactics`: see `TeamPlan`. `initial_condition`: id(player)
        -> condition at kick-off, for whoever is still tired. `home_advantage_for`: the
        name of the team that is really at home, None at a neutral venue.
        `decide_winner`: a match that is level goes on until somebody has won. `mood`:
        everybody's form, if it is known already."""
        for team in (home, away):
            problems = team.lineup.validate()
            if problems:
                raise ValueError(f"{team.name} lineup invalid: {problems}")
        self.home, self.away = home, away
        self.home_advantage_for = home_advantage_for
        self.rng = random.Random(seed)
        # Other dice for the words, so that they never change what happens.
        words = random.Random(None if seed is None else f"{seed}/words")
        self.state = SpatialMatchState(home.name, away.name, name_of_the_referee(words))
        self.day = OnTheDay(self.state, home.lineup.matchday_squad() + away.lineup.matchday_squad(), self.rng,
                            {home.name: "home", away.name: "away"}.get(home_advantage_for), mood)
        self.plans = Plans({"home": home_tactics, "away": away_tactics})
        self.box = BoxScore(self.state)
        self.story = Story(self.state, words)
        self.next = NextPhase(self)
        self.personnel = Personnel(self, initial_condition or {})
        self.periods = Periods(self, decide_winner)
        # The penalty play goes back to if the side it is for makes nothing of the ball.
        self.advantage: Optional[penalties.Advantage] = None

        self.paused = False
        # Sides with a manager. The match waits for one whenever that side has a
        # penalty: `pending_penalty` says what for, `resolve_pending_decision` ends it.
        self.manual_penalty_sides: Set[str] = set()
        self.pending_penalty: Optional[dict] = None

        self.phase: Optional[Phase] = None  # None before kick-off
        self._first = self.periods.first_kick()
        self.lines_up()

    @property
    def finished(self) -> bool:
        return self.periods.finished

    def team(self, side: str) -> Team:
        return self.home if side == "home" else self.away

    # -- the match goes on ---------------------------------------------------------------

    def step(self) -> None:
        """A tenth of a second. The first one kicks off."""
        if self.paused or self.finished:
            return
        if self.phase is None:
            self.begin(self._first)
        self.state.time += SIM_DT
        if not self.phase.clock_stands:
            self.state.clock_seconds += SIM_DT
        self.personnel.step()
        if not self.phase.ball_is_dead:
            self.box.time_passes(SIM_DT)
            penalties.watch_advantage(self)
        self.phase.step(self, SIM_DT)

    def play_to_the_end(self) -> None:
        """Or until a manager has to decide something."""
        while not (self.finished or self.paused):
            self.step()

    def begin(self, phase: Phase) -> None:
        """The phase that was on is over, and this one comes next: unless there is a
        penalty to go back to, or the half is over."""
        if penalties.goes_back(self, phase):
            phase = penalties.back_to_the_mark(self)
        elif self.periods.ends_before(phase):
            phase = self.periods.goes_on_with()
            if phase is None:
                return
        self.phase = phase
        phase.begin(self)

    def has_the_ball(self, agent: PlayerAgent) -> None:
        self.state.give_ball(agent)
        self.box.possession(agent.team_side)

    def lines_up(self) -> None:
        """Everybody at his place for the first kick-off, also after a change of the
        line-up before it."""
        self.plans.work_out(self.state)
        self.state.ball.lies_at(self._first.mark)
        for agent, point in self._first.places(self).items():
            agent.stands_at(point)

    # -- what a manager can do --------------------------------------------------------------

    def resolve_pending_decision(self, choice: str) -> None:
        """`choice`: one of `rules/tactics.PENALTY_CHOICES`, or "auto" to leave it to the
        engine. Play goes on."""
        if self.pending_penalty is None:
            return
        self.pending_penalty, self.paused = None, False
        self.phase.takes(self, None if choice == "auto" else choice)

    def update_tactics(self, side: str, choices: Optional[dict]) -> None:
        """Replaces all this side had chosen. What isn't named follows from its players."""
        self.plans.change(side, choices)
        self.plans.work_out(self.state)
