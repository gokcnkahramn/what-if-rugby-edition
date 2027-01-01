"""What is a round in a list of real fixtures, and where a league ends and its playoffs begin.
The data says neither.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Tuple

from .dates import days_between

if TYPE_CHECKING:
    from .real_fixtures import RealFixture

# A round is spread over a weekend.
DAYS_BETWEEN_ROUNDS = 3


def rounds_of(fixtures: List[RealFixture]) -> List[List[RealFixture]]:
    """Needs them by date."""
    rounds: List[List[RealFixture]] = []
    for fixture in fixtures:
        if rounds and days_between(rounds[-1][-1].date, fixture.date) < DAYS_BETWEEN_ROUNDS:
            rounds[-1].append(fixture)
        else:
            rounds.append([fixture])
    return rounds


def split_regular_season_and_playoffs(fixtures: List[RealFixture]) -> Tuple[List[RealFixture], List[List[RealFixture]]]:
    """The matches of the league, and the rounds of its playoffs, none if it hasn't got there.

    In a round of the league nearly everybody plays, in the playoffs only the best few. So
    the playoffs are all the rounds at the end without nearly everybody. That holds for every
    league and year, whatever its bracket looks like.

    A club can be thrown out in the middle of a season (Worcester and Wasps in 2022-23).
    Without them no later round would have nearly everybody, so whoever has played his last
    match in the first half of the season doesn't count."""
    rounds = rounds_of(fixtures)
    last_round: Dict[str, int] = {}
    for number, matches in enumerate(rounds):
        for match in matches:
            last_round[match.home] = last_round[match.away] = number
    stayed = {team for team, last in last_round.items() if last >= len(rounds) / 2}

    def has_nearly_everybody(matches: List[RealFixture]) -> bool:
        return len({team for match in matches for team in (match.home, match.away)} & stayed) >= 0.9 * len(stayed)

    end = len(rounds)
    while end and not has_nearly_everybody(rounds[end - 1]):
        end -= 1
    return [match for matches in rounds[:end] for match in matches], rounds[end:]


def has_a_final(playoffs: List[List[RealFixture]]) -> bool:
    """Not if the data ends before it. A match for the third place can be on the same day."""
    teams_left = 2 * len(playoffs[0]) if len(playoffs) == 1 else len(playoffs[-2]) if playoffs else 0
    return teams_left == 2
