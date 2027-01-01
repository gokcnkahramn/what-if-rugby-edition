"""What the board of a club, or a union, wants from its manager, and what it thinks of him.

The goal of a season comes from how good his squad is next to the others. Its confidence goes
from 0 to 100. It decides how much money there is next summer, and when nothing is left of
it, the board looks for somebody else.
"""

from __future__ import annotations

from math import log2
from typing import Dict, List, NamedTuple, Optional

from ..tournament.report import TournamentReport
from ..tournament.season_plan import TEST_MATCHES, SeasonFixtureBlock

FIRST_CONFIDENCE = 60
LOSES_HIS_JOB = 10
_OTHER_TITLE = 10
_STAGES = {1: "Win", 2: "Reach the final of", 4: "Reach the semi-finals of", 8: "Reach the quarter-finals of"}


class Goal(NamedTuple):
    competition: str  # the key of its block
    name: str
    kind: str  # "title" | "place" | "play-offs" | "stage" | "wins"
    number: int = 1  # the worst place that is good enough, so many teams are left, or so many wins

    @property
    def words(self) -> str:
        return {
            "title": f"Win the {self.name}", "play-offs": f"Reach the play-offs of the {self.name}",
            "place": f"Finish {ordinal(self.number)} or better in the {self.name}",
            "stage": f"{_STAGES.get(self.number, 'Get out of your pool at')} the {self.name}",
            "wins": f"Win {self.number} {'match' if self.number == 1 else 'matches'} of the {self.name}",
        }[self.kind]


class Verdict(NamedTuple):
    reached: bool
    change: int  # of the board's confidence
    words: str


def ordinal(number: int) -> str:
    ending = "th" if number % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


def goal_for(blocks: List[SeasonFixtureBlock], my_team: str, strengths: Dict[str, float], play_offs: int = 0) -> Goal:
    """`strengths`: of every team. `play_offs`: how many clubs of the league get into them."""
    block = _the_one_that_counts(blocks, my_team)
    name = block.display_name.rsplit(" ", 1)[0].removeprefix("The ").removesuffix(" Rugby")
    rank = 1 + sum(strengths.get(team, 0) > strengths.get(my_team, 0) for team in block.team_names)
    if "world_cup" in block.kind:
        stage = next((left for left in (2, 4, 8) if rank <= left), None)
        return Goal(block.key, name, "stage", stage) if stage else Goal(block.key, name, "wins", 2 if rank <= 14 else 1)
    if not block.can_be_won:
        mine = sum(my_team in (one.home, one.away) for one in block.fixtures or ())
        return Goal(block.key, name, "wins", max(1, round(mine * (0.7 if rank <= 4 else 0.5 if rank <= 10 else 0.3))))
    if rank == 1:
        return Goal(block.key, name, "title")
    if rank <= play_offs:
        return Goal(block.key, name, "play-offs", play_offs)
    return Goal(block.key, name, "place", min(rank + (len(block.team_names) > 8), len(block.team_names) - 1))


def _the_one_that_counts(blocks: List[SeasonFixtureBlock], my_team: str) -> SeasonFixtureBlock:
    """A World Cup before everything else, then the first one with a table."""
    mine = [block for block in blocks if my_team in block.team_names]
    return min(mine, key=lambda block: ("world_cup" not in block.kind, not block.can_be_won))


def place_of(team: str, report: TournamentReport) -> Optional[int]:
    """In the table, as far as it has got."""
    tables = [report.standings] if report.standings else list((report.pools or {}).values())
    for table in tables:
        for place, row in enumerate(table.table(), 1):
            if row.team == team:
                return place
    return None


def teams_left(team: str, report: TournamentReport) -> int:
    """How many teams were left when this one went out, 1 for the champion."""
    if report.champion == team:
        return 1
    rounds = [2 * len(round_.fixtures) for round_ in report.bracket
              if any(team in (one.home, one.away) for one in round_.fixtures) and "third" not in round_.stage.lower()]
    return min(rounds, default=32)


def where_it_stands(goal: Goal, report: TournamentReport, my_team: str) -> str:
    """In a few words, while the competition of the goal is played."""
    if goal.kind == "wins":
        return f"{_wins(report, my_team)} won so far"
    place = place_of(my_team, report)
    return f"{ordinal(place)} now" if place else ""


def _wins(report: TournamentReport, team: str) -> int:
    return sum(result.winner is not None and result.winner.name == team for result in report.results)


def verdict(goal: Optional[Goal], reports: Dict[str, Optional[TournamentReport]], my_team: str) -> Verdict:
    """`reports`: of every competition of the season by the key of its block, None if it isn't
    over. Games from before there was a board have no goal."""
    report = goal and reports.get(goal.competition)
    if report is None:
        return Verdict(True, 0, "The board had no goal for this season.")
    better = _better_than(goal, report, my_team)  # below 0: not reached
    won = sum(one is not None and one.winner == my_team for key, one in reports.items() if key not in (goal.competition, TEST_MATCHES))
    change = (min(20, 8 + 3 * better) if better >= 0 else max(-30, 6 * better)) + _OTHER_TITLE * won
    words = ("The board is delighted." if change >= 15 else "The board is satisfied." if change >= 0
             else "The board expected more." if change >= -12 else "The board is very disappointed.")
    return Verdict(better >= 0, change, words)


def _better_than(goal: Goal, report: TournamentReport, my_team: str) -> int:
    """By so many steps the team has done better than it had to."""
    if goal.kind == "stage":
        return round(log2(goal.number) - log2(teams_left(my_team, report)))
    if goal.kind == "wins":
        return _wins(report, my_team) - goal.number
    place = place_of(my_team, report) or len(report.results)
    if goal.kind == "title":
        return 2 if report.winner == my_team else -max(1, place - 1)
    return goal.number - place + (3 if report.champion == my_team else 0)
