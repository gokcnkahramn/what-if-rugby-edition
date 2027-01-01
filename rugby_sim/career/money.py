"""What players cost. Every amount is in pounds a year.

Two salary caps are published: the Premiership's 6.4 million pounds and the Top 14's 10.7
million euros, both for 2025/26. The other leagues publish none that could be compared, so
theirs are estimates, and so is every single salary: nobody publishes those.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Sequence

from ..models.player import Player

SALARY_CAP: Dict[str, int] = {
    "premiership": 6_400_000,
    "top14": 9_200_000,
    "urc": 5_500_000,
    "japan_league_one": 5_500_000,
    "super_rugby": 3_500_000,
    "pro_d2": 3_100_000,
    "currie_cup": 1_000_000,
    "georgia_rugby": 500_000,
}
# One player of a Premiership club is paid outside of the cap (a real rule).
MARQUEE_LEAGUE = "premiership"

# Somebody five points better earns twice as much. In these units a player rated 70 is one,
# and so many of them are a whole squad of that league (the median of 2022 to 2026).
_TWICE_AS_MUCH = 5
_SQUAD_IN_UNITS = {
    "premiership": 53, "top14": 55, "urc": 51, "japan_league_one": 24, "super_rugby": 46,
    "pro_d2": 27, "currie_cup": 20, "georgia_rugby": 9,
}
_USUALLY_SPENT = 0.92  # of the cap
_MOST_SPENT = 0.95  # by a club whose squad is better than usual: everybody earns a little less
_LOWEST_SALARY = 10_000

# Money for buying players out of their contracts, as a share of the salary cap.
_TRANSFER_BUDGET = 0.08


def rounded(amount: float) -> int:
    return int(round(amount, -3))


def worth(player: Player, league: str) -> int:
    """What a league usually pays somebody as good as him."""
    unit = SALARY_CAP[league] * _USUALLY_SPENT / _SQUAD_IN_UNITS[league]
    return max(_LOWEST_SALARY, rounded(unit * 2 ** ((player.best_rating - 70) / _TWICE_AS_MUCH)))


def pay(squad: List[Player], league: str) -> None:
    """Gives everybody the salary he has at a club with this squad."""
    wages = [worth(player, league) for player in squad]
    share = min(1.0, _MOST_SPENT * SALARY_CAP[league] / max(1, sum(wages)))
    for player, wage in zip(squad, wages):
        player.salary = rounded(wage * share)


def wage_bill(squad: Iterable[Player], league: str) -> int:
    """What counts against the cap."""
    return sum(int(player.salary or 0) for player in squad if not (player.is_marquee and league == MARQUEE_LEAGUE))


def cap_room(squad: Iterable[Player], league: str) -> int:
    return SALARY_CAP[league] - wage_bill(squad, league)


def buy_out_fee(player: Player) -> int:
    """A club lets somebody go for what the rest of his contract is worth."""
    return rounded((player.salary or 0) * (player.contract_years_left or 0))


def severance(player: Player) -> int:
    """What he gets if his own club sends him away."""
    return rounded(buy_out_fee(player) / 2)


def transfer_budget(league: str, confidence: int = 50, left: float = 0) -> int:
    """For one season. `confidence`: of the board, 0 to 100. `left`: from the season before."""
    return rounded(SALARY_CAP[league] * _TRANSFER_BUDGET * (0.5 + confidence / 100) + max(0, left) / 2)


def level(squad: Sequence[Player]) -> float:
    """How good a club is: its best thirty players."""
    best = sorted((player.best_rating for player in squad), reverse=True)[:30]
    return sum(best) / len(best) if best else 0.0
