"""The Draft Cup: a squad of 23, one out of five players for every place, and then four
matches that all have to be won, each against a stronger side.

All five squads come out of the whole player database (`data/sources/master_catalog.py`).
They know nothing of each other, so the same man can be in several of them. That is on
purpose: it is a game of "what if" and no league with one owner for every player.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from functools import partial
from typing import Dict, List, Optional, Tuple

from .data.sources.auto_draft import leader, random_draft_team
from .data.sources.background_image import STADIUM_PHOTOS
from .data.sources.master_catalog import get_master_catalog
from .data.sources.venues import VENUES
from .engine.rules.replacements import PlannedChange
from .kept_match import next_match
from .match_sessions import MatchSession, create_session, keep
from .models import Lineup, Player, Position, Team
from .open_games import OpenGames
from .saves import read_match, read_save, write_save
from .webapp_state import _register

# In the order they are offered: the shirts from 1 to 15, and eight seats on the bench for
# anybody at all.
PLACES: List[Optional[Position]] = [*Position, *[None] * 8]
OPTIONS_PER_PLACE = 5
# So many players are drawn from the database for one place, and the five are chosen out of them.
# That is as random as choosing out of all of them, and nobody waits until all are rated.
DRAWN = 1500
# So many of them play there by nature, the others may be good at it all the same.
AT_LEAST_AT_HOME = 3
# The four rivals choose as well, each of them out of more players than the one before, so
# the cup gets harder with every match.
RIVALS_CHOOSE_OUT_OF = (1, 2, 3, 4)
MATCHES = len(RIVALS_CHOOSE_OUT_OF)


@dataclass
class DraftCup:
    rng: random.Random
    picked: List[Player] = field(default_factory=list)  # in the order of `PLACES`
    options: List[Player] = field(default_factory=list)  # for the next place

    # Once the squad is complete: the teams, each with the code of its crest, and the ground.
    team: Optional[Team] = None  # goes into every match as it was left in the one before
    rivals: List[Team] = field(default_factory=list)
    venue: str = ""

    # The series. What the manager has decided goes on with the team.
    results: List[Tuple[int, int]] = field(default_factory=list)  # his points and theirs
    engine: str = "old"
    tactics: Dict[str, str] = field(default_factory=dict)
    plan: List[PlannedChange] = field(default_factory=list)

    save_id: Optional[str] = None
    match: Optional[MatchSession] = None  # the one that is on

    # -- the draft --------------------------------------------------------------------------

    def offer(self) -> None:
        """Five players for the next place."""
        if self.is_complete:
            self.options = []
            return
        gone = {player.key for player in self.picked}  # everybody is there once per season
        self.options = candidates([player for player in self._draw() if player.key not in gone], PLACES[len(self.picked)], self.rng)
        _register(self.options)

    def _draw(self) -> List[Player]:
        catalog = get_master_catalog()
        return self.rng.sample(catalog, min(DRAWN, len(catalog)))

    @property
    def is_complete(self) -> bool:
        return len(self.picked) == len(PLACES)

    def pick(self, player: Player) -> None:
        self.picked.append(player)
        self.offer()

    def meet_the_rivals(self, crests: List[str]) -> None:
        """`crests`: the codes of all five, the user's first."""
        self.team = Team("Your draft XV", crests[0], _lineup_of(self.picked))
        rivals = [random_draft_team("Rivals", self._draw(), rng=self.rng, choices=choices) for choices in RIVALS_CHOOSE_OUT_OF]
        self.rivals = sorted(rivals, key=strength)
        for number, rival in enumerate(self.rivals, 1):
            rival.name, rival.short_code = f"Rivals {number}", crests[number]
            _register(rival.lineup.matchday_squad())
        self.venue = self.rng.choice([slug for slug in VENUES if slug in STADIUM_PHOTOS])

    # -- the series ---------------------------------------------------------------------------

    @property
    def is_over(self) -> bool:
        return len(self.results) == MATCHES or any(ours <= theirs for ours, theirs in self.results)

    def open_match(self, engine: Optional[str] = None) -> MatchSession:
        """The one that is on, or the next one."""
        if self.match is None:
            new_match = partial(
                create_session, home=self.team, away=self.rivals[len(self.results)], managed_sides=["home"],
                tactics={"home": self.tactics}, plans={"home": self.plan},
            )
            self.match = next_match(self.save_id, len(self.results), new_match, engine=engine or self.engine)
        keep(self.match)
        return self.match

    def take_the_result(self) -> None:
        match, self.match = self.match, None
        match.is_done_with()
        self.team, self.engine = match.setup.home, match.engine
        self.tactics, self.plan = match.tactics["home"], match.setup.plans["home"]
        self.results.append(match.score)

    # -- on disk --------------------------------------------------------------------------------

    def save(self) -> None:
        summary = {
            "mode": "cup", "title": "Draft Cup", "picked": len(self.picked), "places": len(PLACES), "matches": MATCHES,
            "won": sum(ours > theirs for ours, theirs in self.results), "finished": self.is_over, "results": len(self.results),
        }
        write_save(self.save_id, summary, {name: value for name, value in vars(self).items() if name not in ("save_id", "match")})


def _from_save(save_id: str) -> DraftCup:
    cup = DraftCup(**read_save(save_id), save_id=save_id)
    _register(cup.picked + cup.options)
    for team in filter(None, (cup.team, *cup.rivals)):
        _register(team.lineup.matchday_squad())
    if read_match(save_id, len(cup.results)):
        cup.open_match()
    return cup


CUPS = OpenGames("cup", _from_save)


def candidates(players: List[Player], position: Optional[Position], rng: random.Random) -> List[Player]:
    """Not the best five, and not just anybody: those who aren't at home there are out of the
    best tenth in this position. For the bench it can be anybody."""
    if position is None:
        return rng.sample(players, min(OPTIONS_PER_PLACE, len(players)))
    at_home = [player for player in players if position in player.positions]
    chosen = rng.sample(at_home, min(AT_LEAST_AT_HOME, len(at_home)))
    taken = {id(player) for player in chosen}
    others = [player for player in players if id(player) not in taken]
    others.sort(key=lambda player: player.rating_at(position), reverse=True)
    wanted = OPTIONS_PER_PLACE - len(chosen)
    chosen += rng.sample(others[:max(wanted, len(others) // 10)], min(wanted, len(others)))
    rng.shuffle(chosen)
    return chosen


def _lineup_of(picked: List[Player]) -> Lineup:
    lineup = Lineup(bench=picked[len(Position):])
    for position, player in zip(Position, picked):
        lineup.set_starter(position, player)
    lineup.captain = leader(lineup.starters)
    return lineup


def strength(team: Team) -> float:
    return sum(slot.player.rating_at(position) for position, slot in team.lineup.starters.items())
