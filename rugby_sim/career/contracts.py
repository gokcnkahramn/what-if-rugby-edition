"""How long a player is bound to his club, and what he asks another one for.

Nobody publishes contracts. Everybody has one by rules that always give the same answer for
the same player and year, so a player of another club needs nothing that had to be saved.
"""

from __future__ import annotations

import random
import zlib
from dataclasses import dataclass
from typing import Optional

from ..models.player import Player
from .ageing import age_in
from .money import rounded, worth

LONGEST = 3  # years
_PATIENCE = 3  # offers that are too low, then he won't talk any more
_AN_INSULT = 0.7  # of what he would take


def years_bound(player: Player, year: int) -> int:
    """So many seasons from `year` on, 0 to 3. A quarter of all contracts ends every summer,
    and half of those players have signed a new one before."""
    number = zlib.crc32(player.key.encode())
    years = (number - year) % 4
    return 2 if years == 0 and (number // 4 + year // 4) % 2 else years


@dataclass
class Talks:
    """With one player, in one window."""

    asks: int  # for a contract over one year
    least: int  # what he would take
    patience: int = _PATIENCE

    @property
    def are_over(self) -> bool:
        return self.patience <= 0


def begin_talks(player: Player, league: str, year: int, *, steps_down: float = 0.0) -> Talks:
    """`league`: of the club that wants him. `steps_down`: how much better his own club is,
    see `money.level`."""
    usual, earns = worth(player, league), player.salary or 0
    if not player.contract_years_left:
        least = max(usual * 0.95, earns * 0.85)
    else:
        least = max(usual, earns * 1.05)
    least *= 1 + min(0.4, max(0.0, steps_down - 1) * 0.05)
    character = random.Random(f"{player.key} {year}")
    least *= character.uniform(0.94, 1.06)
    return Talks(asks=rounded(least * character.uniform(1.04, 1.14)), least=rounded(least))


def longer(amount: int, years: int, player: Player, year: int) -> int:
    """What he wants a year if the contract goes over `years`. The old want to be safe, the
    young expect to be worth more soon."""
    age = age_in(player, year)
    a_year_more = 0.0 if age is None else -0.05 if age >= 30 else 0.04 if age <= 23 else 0.0
    return rounded(amount * (1 + a_year_more * (years - 1)))


def says_yes(talks: Talks, offer: int, years: int, player: Player, year: int) -> Optional[int]:
    """None if he takes the offer, otherwise what he asks for now. Every offer that is too low
    costs patience, and he comes half of the way down."""
    least = longer(talks.least, years, player, year)
    if offer >= least:
        return None
    talks.patience -= 2 if offer < least * _AN_INSULT else 1
    talks.asks = rounded((talks.asks + talks.least) / 2)
    return longer(talks.asks, years, player, year)
