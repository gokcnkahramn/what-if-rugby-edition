"""Every club of a year with its players.

Up to the last year of the data everybody is where he really played, after that where he was
at last, only older. What has been decided in the game comes on top: `moved` says to which
club somebody went in it, and nobody else has to be saved.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Collection, Dict, List, Mapping, NamedTuple, Optional, Tuple

from ..data.clubs import CLUB_POOLS
from ..data.sources.club_registry import CLUBS_BY_CODE, CLUBS_BY_LEAGUE, clubs_active_in_season
from ..data.sources.prepare import prepare_clubs
from ..models.player import Player
from ..tournament.season_plan import FIRST_YEAR, LAST_KNOWN_YEAR
from .ageing import age_in, grown_older
from .contracts import years_bound
from .money import level, pay

# Instead of the name of a club.
NOWHERE, STOPPED = "", "-"
_TOO_OLD_FOR_A_NEW_CLUB = 36
_FROM_THE_ACADEMY = 21  # at most

_FIRST_TEAM = {club.name: CLUBS_BY_CODE[club.first_team].name for club in CLUBS_BY_CODE.values() if club.first_team}


class Found(NamedTuple):
    """Somebody in one year of the data. `clubs`: one, or two if he also plays for the second team."""
    player: Player
    clubs: List[str]


def _latest(found: List[Found]) -> Found:
    """Where somebody was at last of whom several clubs say that he is theirs. A club whose
    page lists him, and for which he hasn't played yet, has him now."""
    return max(found, key=lambda one: one.player.last_match or "9")


def who_was_where(year: int) -> Dict[str, Found]:
    """By `Player.key`, up to the last year of the data."""
    claims: Dict[str, List[Found]] = {}
    for league in CLUBS_BY_LEAGUE:
        for club in clubs_active_in_season(league, str(year)):
            for player in CLUB_POOLS[club.code](season=str(year)):
                claims.setdefault(player.key, []).append(Found(player, [club.name]))
    everybody = {}
    for key, found in claims.items():
        one = _latest(found)
        first = _FIRST_TEAM.get(one.clubs[0], one.clubs[0])
        family = [other for other in found if other.clubs[0] == first or _FIRST_TEAM.get(other.clubs[0]) == first]
        if len(family) > 1:  # the first team's numbers count
            one = Found(min(family, key=lambda other: other.clubs[0] in _FIRST_TEAM).player, [other.clubs[0] for other in family])
        everybody[key] = one
    return everybody


class Clubs:
    """`squads`: by the club's name, everybody with his salary and the years of his contract.
    `without`: who has no club. `academy`: the young ones who really played for the user's club
    this year for the first time. `wanted_to_come`: the keys of everybody else who really came
    to it this year. He is still at his old club, and free to go."""

    def __init__(self, year: int, moved: Mapping[str, str], my_club: Optional[str] = None, mine: Collection[str] = (),
                 places: Mapping[str, str] = {}):
        """`mine`: the keys of the user's squad. They are nowhere in here. `places`: see
        `plan_for_a_club`."""
        self.year, self._known = year, min(year, LAST_KNOWN_YEAR)
        prepare_clubs([str(self._known - 1), str(self._known)])  # all in one go instead of one after the other
        self._years: Dict[int, Dict[str, Found]] = {}
        self._moved, self._my_club, self._mine = moved, my_club, set(mine)
        self.wanted_to_come: set = set()
        self.academy: List[Player] = []
        self.without: List[Player] = []
        # Some clubs went up or down in between, so their league depends on the year.
        really = {club.name: league for league in CLUBS_BY_LEAGUE for club in clubs_active_in_season(league, str(self._known))}
        self.league_of = {**really, **{now: really[name] for name, now in places.items() if name in really}}
        self.squads: Dict[str, List[Player]] = {name: [] for name in self.league_of}
        self._settle()
        self.levels = {name: level(squad) for name, squad in self.squads.items()}

    def _in(self, year: int) -> Dict[str, Found]:
        if year not in self._years:
            self._years[year] = who_was_where(year) if year >= FIRST_YEAR - 1 else {}
        return self._years[year]

    # -- who is where ---------------------------------------------------------------------

    def _settle(self) -> None:
        now = self._in(self._known)
        for key, found in now.items():
            if key not in self._mine and key not in self._moved:
                self._put(grown_older(found.player, self._known, self.year), self._clubs_of(key, found))
        for key, club in self._moved.items():
            player = None if key in self._mine or club == STOPPED else self.as_in_the_data(key)
            if player:
                self._put(player, [club] if club in self.squads else [])
        for key, found in self._in(self._known - 1).items():
            if key not in now and key not in self._moved and key not in self._mine:
                self._put(grown_older(found.player, self._known - 1, self.year), [], is_gone=True)
        for name, squad in self.squads.items():
            self._sign(name, squad)

    def _clubs_of(self, key: str, found: Found) -> List[str]:
        """The user's club signs its players itself."""
        if self._my_club not in found.clubs or not self._mine:
            return found.clubs
        before, age = self._in(self._known - 1).get(key), age_in(found.player, self.year)
        if before and self._my_club in before.clubs:  # he was one of ours and isn't any more
            return []
        if before is None and age is not None and age <= _FROM_THE_ACADEMY:
            return [self._my_club]
        if self.year == self._known:
            self.wanted_to_come.add(key)
        return before.clubs if before else []

    def _put(self, player: Optional[Player], clubs: List[str], is_gone: bool = False) -> None:
        """`is_gone`: from the data as well, so he may have stopped."""
        if player is None:
            return
        clubs = [name for name in clubs if name in self.squads]
        if self._my_club in clubs and self._mine:
            self.academy.append(replace(player, nation=self._my_club))
        elif clubs:
            for name in clubs:
                self.squads[name].append(replace(player, nation=name))
        else:
            age = age_in(player, self.year)
            if age is not None and age < _TOO_OLD_FOR_A_NEW_CLUB or age is None and not is_gone:
                self.without.append(replace(player, nation=NOWHERE, salary=0, contract_years_left=0))

    def _sign(self, name: str, squad: List[Player]) -> None:
        pay(squad, self.league_of[name])
        for player in squad:
            player.contract_years_left = 0 if player.key in self.wanted_to_come else years_bound(player, self.year)

    def as_in_the_data(self, key: str) -> Optional[Player]:
        """Somebody as he is in this year, from the last one he played in."""
        for year in range(self._known, FIRST_YEAR - 2, -1):
            if key in self._in(year):
                return grown_older(self._in(year)[key].player, year, self.year)
        return None

    def is_in_the_data(self, key: str) -> bool:
        """This very season, so nobody has to guess how good he is now."""
        return self.year == self._known and key in self._in(self.year)

    def really_moved(self, leagues: Collection[str]) -> List[Tuple[Player, str, str]]:
        """(player, from, to) of this summer as it really was, as far as these leagues are
        concerned and nobody has gone somewhere else in the game."""
        if self.year != self._known:
            return []
        before, moves = self._in(self.year - 1), []
        for name in (name for name, league in self.league_of.items() if league in leagues and name not in _FIRST_TEAM):
            for player in self.squads[name]:
                was = before.get(player.key)
                if was and name not in was.clubs and player.key not in self._moved:
                    moves.append((player, was.clubs[0], name))
        return moves

    def taken_over(self, club: str) -> List[Player]:
        """It is the user's from now on, who gets its squad."""
        squad = self.squads.get(club, [])[:]
        if not squad:
            raise ValueError(f"We know no squad of {club} in {self.year}.")
        self._my_club, self._mine = club, {player.key for player in squad}
        for player in squad:
            self.leaves(player.key)
        return squad

    # -- for a market ------------------------------------------------------------------------

    def on_the_market(self) -> List[Player]:
        """Everybody of every club once, then who has none. Somebody in two teams of one club
        is in the first one."""
        once: Dict[str, Player] = {}
        for name in sorted(self.squads, key=lambda name: name in _FIRST_TEAM):
            if name != self._my_club:
                for player in self.squads[name]:
                    once.setdefault(player.key, player)
        return [*once.values(), *self.without]

    def takes(self, player: Player, club: str) -> None:
        """Somebody leaves the user's club for this one, or for NOWHERE."""
        if club in self.squads:
            self.squads[club].append(replace(player, nation=club))
        else:
            self._put(player, [])

    def leaves(self, key: str) -> None:
        for squad in (*self.squads.values(), self.without):
            squad[:] = [player for player in squad if player.key != key]
