"""Who did what: the statistics of a Spatial Engine match, written down while it
is played."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional, Tuple

from ...models.player import Player
from ..results import PlayerMatchStats, TeamMatchStats
from ..rules.zones import SEEN_BY_THE_ATTACK
from .match_state import SpatialMatchState
from .pitch import OTHER, SIDES, gained, to_go, zone_number
from .player_agent import PlayerAgent

# Fields that `TeamMatchStats` calls something else than `PlayerMatchStats`, and
# those it doesn't have.
_TEAM_FIELD = {"knock_ons": "handling_errors", "kicks": "kicks_attempted"}
_ONLY_PLAYERS = ("goal_kicks_missed",)


class BoxScore:
    def __init__(self, state: SpatialMatchState):
        self._state = state
        self._names = {"home": state.home_name, "away": state.away_name}
        self.teams: Dict[str, TeamMatchStats] = {side: TeamMatchStats() for side in SIDES}
        # Where each side has taken the ball from the other, as the other sees it.
        self.won_where: Dict[str, Counter] = {side: Counter() for side in SIDES}
        self._players: Dict[tuple, PlayerMatchStats] = {}
        self._in_their_half = dict.fromkeys(SIDES, 0.0)  # seconds
        self._possession_of = ""
        self._got_into_the_22 = False

    def of(self, side: str, player: Player) -> PlayerMatchStats:
        # With the side: two sides picked from one pool can have the same player.
        key = (side, id(player))
        if key not in self._players:
            self._players[key] = PlayerMatchStats(player=player, team=self._names[side])
        return self._players[key]

    def note(self, agent: PlayerAgent, **counts: float) -> None:
        """What a player did, for him and for his side."""
        own = self.of(agent.team_side, agent.player)
        for name, count in counts.items():
            setattr(own, name, getattr(own, name) + count)
        self.note_side(agent.team_side, **{
            _TEAM_FIELD.get(name, name): count for name, count in counts.items() if name not in _ONLY_PLAYERS})

    def note_side(self, side: str, **counts: float) -> None:
        """What nobody in particular did."""
        stats = self.teams[side]
        for name, count in counts.items():
            setattr(stats, name, getattr(stats, name) + count)

    def carried(self, agent: PlayerAgent, start_x: float, end_x: float) -> int:
        """He ran with the ball. `start_x`: where he got it, or the gain line if
        that is further ahead. Returns the metres."""
        metres = max(0, round(gained(agent.team_side, start_x, end_x)))
        self.note(agent, carries=1, metres_gained=metres)
        return metres

    def possession(self, side: str) -> None:
        """Called whenever a side has the ball in its hands."""
        if side != self._possession_of:
            self._possession_of, self._got_into_the_22 = side, False
            self.note_side(side, possessions=1)
        if not self._got_into_the_22 and to_go(side, self._state.ball.x) <= 22:
            self._got_into_the_22 = True
            self.note_side(side, red_zone_possessions=1)

    def try_scored(self, scorer: PlayerAgent) -> None:
        self.note(scorer, tries=1)
        self.note_side(scorer.team_side, red_zone_tries=1 if self._got_into_the_22 else 0)

    def lost_the_ball(self, side: str, dropped_by: Optional[PlayerAgent] = None,
                      won_by: Optional[PlayerAgent] = None) -> None:
        """A turnover: by a mistake or to a steal, not by a kick."""
        if dropped_by is not None:
            self.note(dropped_by, knock_ons=1)
        if won_by is not None:
            self.of(won_by.team_side, won_by.player).turnovers_won += 1
            self.won_where[OTHER[side]][SEEN_BY_THE_ATTACK[zone_number(side, self._state.ball.x)]] += 1
        self.note_side(side, turnovers_conceded=1)
        self.note_side(OTHER[side], turnovers_won=1)

    def time_passes(self, dt: float) -> None:
        """While the ball is in play: whose half it is in."""
        half = "home" if to_go("home", self._state.ball.x) < 50 else "away"
        self._in_their_half[half] += dt

    def went_off(self, agent: PlayerAgent) -> None:
        """Adds up his minutes, and where he played last."""
        own = self.of(agent.team_side, agent.player)
        own.minutes += self._state.minutes - agent.came_on_at
        own.position = agent.position

    def territory_pct(self, side: str) -> float:
        total = sum(self._in_their_half.values())
        return 100 * self._in_their_half[side] / total if total else 50.0

    def players(self) -> List[PlayerMatchStats]:
        """Everybody who has played, at this moment of the match."""
        return [own for _, own in self._so_far()]

    def ratings(self) -> Dict[Tuple[str, str], float]:
        """Their match ratings by side and name, 1 to 10."""
        return {(side, own.player.name): own.rating10 for side, own in self._so_far()}

    def _so_far(self) -> List[Tuple[str, PlayerMatchStats]]:
        state = self._state
        for agent in state.agents:
            if agent.on_field:
                self.went_off(agent)
                agent.came_on_at = state.minutes
        for (side, _), own in self._players.items():
            own.team_score_diff = state.lead(side)
        return [(side, own) for (side, _), own in self._players.items() if own.position is not None]
