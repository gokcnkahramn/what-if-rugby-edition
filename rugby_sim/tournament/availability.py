"""Who can play in a team's next match, and how fresh everybody is.

An injury keeps somebody out for as many of the team's matches as its severity says
(`engine/rules/injuries.py`), a red card for one. A yellow card costs nothing but the ten
minutes. Real recovery times and suspensions differ much more, this only has to matter.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Dict, List, NamedTuple, Optional, Tuple

from ..engine.results import MatchResult
from ..models.player import Player
from .tiredness import Tiredness

# For a result that doesn't say how bad an injury was.
INJURY_LAYOFF_MATCHES = 1
RED_CARD_SUSPENSION_MATCHES = 1


class Layoff(NamedTuple):
    matches: int  # so many more of the team's matches
    reason: str  # "injury" | "suspension"


class Absence(NamedTuple):
    player: Player
    matches: int
    reason: str


@dataclass
class TournamentAvailability:
    """Everything here is keyed by team name and `Player.key`, never by
    object: squads are read from file again after a restart, and an injured
    player has to stay injured."""

    _layoffs: Dict[Tuple[str, str], Layoff] = field(default_factory=dict)
    _tiredness: Tiredness = field(default_factory=Tiredness)

    def starting_condition(self, team_name: str, pool: List[Player], date: Optional[str] = None) -> Dict[int, float]:
        """`{id(player): condition at kick-off}`, only of those who aren't fresh. `date`: of
        the match, YYYYMMDD, if anybody knows it."""
        conditions = {id(player): self._tiredness.condition(team_name, player, date) for player in pool}
        return {player_id: condition for player_id, condition in conditions.items() if condition < 100}

    # -- who is out ------------------------------------------------------------------

    def filter_available(self, team_name: str, pool: List[Player]) -> List[Player]:
        """Who can be picked for this team's next match."""
        return [p for p in pool if not self.is_sidelined(team_name, p)]

    def absences(self, team_name: str, pool: List[Player]) -> List[Absence]:
        """Who can't."""
        return [Absence(player, *self._layoffs[team_name, player.key]) for player in pool if self.is_sidelined(team_name, player)]

    def is_sidelined(self, team_name: str, player: Player) -> bool:
        return (team_name, player.key) in self._layoffs

    def matches_remaining(self, team_name: str, player: Player) -> int:
        """How many more of this team's matches `player` misses as of now, 0
        if available."""
        layoff = self._layoffs.get((team_name, player.key))
        return layoff.matches if layoff else 0

    def sideline(self, team_name: str, player: Player, matches: int, reason: str) -> None:
        """An overlap never shortens a layoff that is already running."""
        self._layoffs[team_name, player.key] = Layoff(max(self.matches_remaining(team_name, player), matches), reason)

    def record_match(self, result: MatchResult, date: Optional[str] = None) -> None:
        """Call once after every match. The two teams that played have one
        match less to sit out; every other team's layoffs stay as they are.
        Injuries and red cards from this match are added afterwards, so they
        always start with the team's next match."""
        self._tiredness.add_match(result, date)
        for team in (result.home, result.away):
            self._serve_one_match(team.name)

        # One detail per injury, in the same order (`MatchEngine._apply_injury`).
        for (team_name, player), detail in zip_longest(result.injured_players, result.injury_details, fillvalue={}):
            layoff = detail.get("layoff_matches", INJURY_LAYOFF_MATCHES)
            if layoff > 0:  # a knock costs no match
                self.sideline(team_name, player, layoff, "injury")

        for team_name, player, card_type in result.carded_players:
            if card_type == "red":
                self.sideline(team_name, player, RED_CARD_SUSPENSION_MATCHES, "suspension")

    def _serve_one_match(self, team_name: str) -> None:
        for key, layoff in [(key, layoff) for key, layoff in self._layoffs.items() if key[0] == team_name]:
            if layoff.matches > 1:
                self._layoffs[key] = layoff._replace(matches=layoff.matches - 1)
                continue
            del self._layoffs[key]
            if layoff.reason == "injury":  # a suspended player has trained with the others
                self._tiredness.comes_back(*key)
