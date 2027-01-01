"""A transfer window of the user's club: who could come, who could go, and what it costs.

In the summer everybody in the world is on the market. In the window in the middle of a
season only players without a club are, and one of them may come.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, NamedTuple, Optional

from ..data.sources.club_registry import CLUBS_BY_CODE, ClubEntry
from ..models.player import Player
from .contracts import LONGEST, Talks, begin_talks, longer, says_yes
from .money import MARQUEE_LEAGUE, SALARY_CAP, buy_out_fee, cap_room, level, rounded, severance, worth
from .quotas import foreign_limit, foreigners, has_room_for, home_country
from .whereabouts import NOWHERE, Clubs

if TYPE_CHECKING:
    from .career import Career

SUMMER, JOKER = "summer", "joker"
SMALLEST_SQUAD = 23
_USUAL = 2  # years of a new contract
_OFFERS = (2, 4)  # from other clubs, at the beginning of a summer
_SECOND_TEAMS = {club.name for club in CLUBS_BY_CODE.values() if club.first_team}


class NotPossible(ValueError):
    """Why something can't be done, for the user to read."""


@dataclass
class Offer:
    """Another club wants one of the user's players."""
    key: str
    club: str
    fee: int


@dataclass
class Window:
    """What has to be saved of a window that is open."""
    kind: str = SUMMER
    had_foreigners: int = 0
    talks: Dict[str, Talks] = field(default_factory=dict)
    offers: List[Offer] = field(default_factory=list)
    signed: List[str] = field(default_factory=list)  # keys
    earlier_deals: int = 0  # of this season, before it opened


class Answer(NamedTuple):
    accepted: bool
    asks: Optional[int] = None  # now, for as many years as were offered
    is_over: bool = False  # he won't talk any more


class Market:
    def __init__(self, club: ClubEntry, squad: List[Player], clubs: Clubs, career: Career, log: List[dict]):
        """`squad`, `career` and the `log` of transfers are changed by every deal."""
        self.club, self.squad, self.clubs, self.career, self.log = club, squad, clubs, career, log
        self.league, self.year = clubs.league_of[club.name], clubs.year
        self.window: Window = career.window

    @classmethod
    def opened(cls, kind: str, club: ClubEntry, squad: List[Player], clubs: Clubs, career: Career, log: List[dict]) -> Market:
        career.window = Window(kind, foreigners(squad, club.code), earlier_deals=len(log))
        market = cls(club, squad, clubs, career, log)
        if kind == SUMMER:
            market._others_make_offers()
        return market

    # -- where it stands --------------------------------------------------------------------

    @property
    def cap(self) -> int:
        return SALARY_CAP[self.league]

    @property
    def room(self) -> int:
        """Of the salary cap. Whose contract is over doesn't cost anything."""
        return cap_room((player for player in self.squad if player.contract_years_left), self.league)

    @property
    def quota(self) -> Optional[dict]:
        """None for a club without a limit for foreign players."""
        limit = foreign_limit(self.club.code, self.window.had_foreigners)
        return limit and {"limit": limit, "have": foreigners(self.squad, self.club.code), "home": home_country(self.club.code)}

    @property
    def has_marquee(self) -> bool:
        return self.league == MARQUEE_LEAGUE

    def targets(self) -> List[Player]:
        """Everybody who can be asked."""
        return self.clubs.without if self.window.kind == JOKER else self.clubs.on_the_market()

    def asks(self, player: Player, years: int = 1) -> int:
        """A year, for a contract over so many years."""
        return longer(self._talks(player).asks, years, player, self.year)

    def ran_out(self) -> List[Player]:
        """Whose contracts are over. Without a new one they leave when the season begins."""
        return [player for player in self.squad if not player.contract_years_left]

    def problem(self) -> Optional[str]:
        """Why a season can't begin with this squad."""
        staying = len(self.squad) - len(self.ran_out())
        if staying < SMALLEST_SQUAD:
            return f"You need {SMALLEST_SQUAD} players under contract, and you have {staying}."
        if self.room < 0:
            return f"Your squad costs £{-self.room:,} more than the salary cap of £{self.cap:,} allows."
        return None

    # -- somebody comes, or stays --------------------------------------------------------------

    def _talks(self, player: Player) -> Talks:
        """Not remembered before the first offer, it would be the same again."""
        talks = self.window.talks.get(player.key)
        if talks:
            return talks
        its_level = self.clubs.levels.get(player.nation, 0.0) if player not in self.squad else 0.0
        return begin_talks(player, self.league, self.year, steps_down=max(0.0, its_level - level(self.squad)))

    def offer(self, player: Player, salary: int, years: int) -> Answer:
        """A new contract for a player of his own, or one for somebody who would have to come."""
        is_ours, years = player in self.squad, max(1, min(LONGEST, years))
        if is_ours:
            self._check_it_is_summer()
        else:
            self._check_he_may_come(player)
        room = self.room + (int(player.salary or 0) if is_ours and player.contract_years_left and not player.is_marquee else 0)
        if salary > room:
            raise NotPossible(f"That is £{salary - room:,} more than your salary cap has left.")
        talks = self.window.talks.setdefault(player.key, self._talks(player))
        if talks.are_over:
            raise NotPossible(f"{player.name} won't talk to you any more in this window.")
        asks = says_yes(talks, salary, years, player, self.year)
        if asks is not None:
            return Answer(False, asks, talks.are_over)
        came_from, fee = player.nation, 0 if is_ours else buy_out_fee(player)
        if not is_ours:
            self._comes(player, fee)
        player.salary, player.contract_years_left = salary, years
        del self.window.talks[player.key]
        self._note(player, came_from, self.club.name, fee)
        return Answer(True)

    def renew_all(self) -> int:
        """Everybody whose contract is over gets what he wants for a new one, the best first, as
        long as the salary cap allows it. How many that were."""
        renewed = 0
        for player in sorted(self.ran_out(), key=lambda player: -player.best_rating):
            asks = self.asks(player, _USUAL)
            if asks <= self.room and not self._talks(player).are_over:
                renewed += self.offer(player, asks, _USUAL).accepted
        return renewed

    def _check_it_is_summer(self) -> None:
        if self.window.kind != SUMMER:
            raise NotPossible("In this window you can sign one player without a club, and nothing else.")

    def _check_he_may_come(self, player: Player) -> None:
        if self.window.signed or player.contract_years_left:
            self._check_it_is_summer()
        if not has_room_for(player, self.squad, self.club.code, self.window.had_foreigners):
            raise NotPossible(f"You have {self.quota['have']} foreign players, and your league allows you no more.")
        if buy_out_fee(player) > self.career.budget:
            raise NotPossible(f"His club wants £{buy_out_fee(player):,}, and your transfer budget is £{self.career.budget:,}.")

    def _comes(self, player: Player, fee: int) -> None:
        self.career.budget -= fee
        self.clubs.leaves(player.key)
        player.nation = self.club.name
        self.squad.append(player)
        self.career.moved[player.key] = self.club.name
        self.window.signed.append(player.key)

    # -- somebody goes -----------------------------------------------------------------------------

    def _others_make_offers(self) -> None:
        chance = random.Random(f"{self.career.luck} {self.year} offers")
        best = sorted(self.squad, key=lambda player: -player.best_rating)[:20]
        for player in chance.sample(best, min(len(best), chance.randint(*_OFFERS))):
            clubs = self._who_wants(player)
            if clubs and player.contract_years_left:
                self._add_offer(player, chance.choice(clubs), chance.uniform(1.0, 1.35))

    def _add_offer(self, player: Player, club: str, share: float) -> Offer:
        offer = Offer(player.key, club, rounded(buy_out_fee(player) * share))
        self.window.offers.append(offer)
        return offer

    def _who_wants(self, player: Player) -> List[str]:
        """Clubs for which he would be good, which can pay him and may have him."""
        codes, league_of = {club.name: code for code, club in CLUBS_BY_CODE.items()}, self.clubs.league_of
        return [
            name for name, squad in self.clubs.squads.items()
            if name not in (self.club.name, *_SECOND_TEAMS) and player.best_rating >= self.clubs.levels[name] - 2
            and (player.salary or 0) * 0.8 <= worth(player, league_of[name]) <= cap_room(squad, league_of[name])
            and has_room_for(player, squad, codes[name], foreigners(squad, codes[name]))
        ]

    def find_a_buyer(self, player: Player) -> Offer:
        """Somebody who is offered to other clubs brings less than somebody they ask for."""
        self._check_it_is_summer()
        known = next((offer for offer in self.window.offers if offer.key == player.key), None)
        if known:
            return known
        clubs = self._who_wants(player)
        if not clubs:
            raise NotPossible(f"No club wants {player.name} for what he earns.")
        chance = random.Random(f"{player.key} {self.year} for sale")
        return self._add_offer(player, chance.choice(clubs), chance.uniform(0.6, 0.95))

    def sell(self, player: Player) -> None:
        """To whoever has made an offer for him."""
        self._check_it_is_summer()
        offer = next((offer for offer in self.window.offers if offer.key == player.key), None)
        if offer is None:
            raise NotPossible(f"Nobody has made an offer for {player.name}.")
        self.career.budget += offer.fee
        self._goes(player, offer.club, offer.fee)

    def refuse(self, player: Player) -> None:
        self.window.offers = [offer for offer in self.window.offers if offer.key != player.key]

    def let_go(self, player: Player) -> None:
        self._check_it_is_summer()
        costs = severance(player)
        if costs > self.career.budget:
            raise NotPossible(f"His contract would have to be paid off with £{costs:,}, and your transfer budget is £{self.career.budget:,}.")
        self.career.budget -= costs
        self._goes(player, NOWHERE, costs)

    def _goes(self, player: Player, club: str, fee: int) -> None:
        self.refuse(player)
        self.squad.remove(player)
        player.is_marquee = False
        self.career.moved[player.key] = club
        self.clubs.takes(player, club)
        self._note(player, self.club.name, club, fee)

    def choose_marquee(self, player: Optional[Player]) -> None:
        """One at most."""
        for one in self.squad:
            one.is_marquee = one is player and self.has_marquee

    def close(self) -> List[Player]:
        """The season begins, or goes on. Returns who has left because his contract was over."""
        leaving = self.ran_out() if self.window.kind == SUMMER else []
        for player in leaving:
            self._goes(player, NOWHERE, 0)
        self.career.window = None
        return leaving

    def _note(self, player: Player, from_club: str, to_club: str, fee: int) -> None:
        self.log.append(transfer_line(player, from_club, to_club, fee))


def transfer_line(player: Player, from_club: str, to_club: str, fee: int = 0) -> dict:
    """One line of a season's list of transfers. No club: he had none, or has none now. Twice
    the same one: he has a new contract. `fee`: what was paid for him, or to him when he was
    sent away."""
    return {"player_name": player.name, "from_club": from_club, "to_club": to_club, "salary": int(player.salary or 0),
            "years": player.contract_years_left, "fee": int(fee)}
