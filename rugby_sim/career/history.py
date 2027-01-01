"""The seasons of a career that are over, and how this one would be remembered."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, NamedTuple, Optional

from ..tournament.report import TournamentReport
from ..tournament.tournament_stats import aggregate_player_stats
from .board import Verdict, ordinal, place_of, verdict

if TYPE_CHECKING:
    from ..tournament.season import SeasonSession

# Of all matches, for the player of a season.
_OFTEN_ENOUGH = 1 / 3


class PastCompetition(NamedTuple):
    name: str
    code: str  # for its logo
    ended: str  # "2nd, lost the final"
    won: bool


class PastSeason(NamedTuple):
    year: int
    competitions: List[PastCompetition]
    won: int
    drawn: int
    lost: int
    goal: str
    verdict: Verdict
    confidence: int  # of the board after it
    best_player: Optional[str]
    best_rating: Optional[float]


def look_back(session: SeasonSession) -> PastSeason:
    """At a season that is over."""
    me, career = session.my_team, session.career
    reports: Dict[str, Optional[TournamentReport]] = {part.block.key: part.report for part in session.parts}
    judged = verdict(career.goal, reports, me)
    matches = [result for result in session.all_results if me in (result.home.name, result.away.name)]
    winners = [result.winner and result.winner.name for result in matches]
    player, rating = _best_player(session, len(matches))
    return PastSeason(
        session.year,
        [PastCompetition(part.block.display_name, part.block.code, how_it_ended(me, part.report, part.block.can_be_won), part.winner == me)
         for part in session.parts if me in part.block.team_names and part.report],
        winners.count(me), winners.count(None), len(winners) - winners.count(me) - winners.count(None),
        career.goal.words if career.goal else "", judged, max(0, min(100, career.confidence + judged.change)), player, rating,
    )


def how_it_ended(team: str, report: TournamentReport, can_be_won: bool = True) -> str:
    place = can_be_won and place_of(team, report)
    in_table = place and ordinal(place) + ("" if report.standings else " in the pool")
    stages = [one.stage for round_ in report.bracket for one in round_.fixtures if team in (one.home, one.away)]
    last = stages[-1].lower().replace("-of-", " of ") if stages else None
    in_knockout = "champions" if report.champion == team else "lost the final" if last in ("final", "grand final") else last
    if in_table or in_knockout:
        return ", ".join(one for one in (in_table, in_knockout) if one)
    winners = [one.winner and one.winner.name for one in report.results if team in (one.home.name, one.away.name)]
    return f"{winners.count(team)} of {len(winners)} won"


def _best_player(session: SeasonSession, matches: int):
    """(name, average rating) of the best one who has played often enough."""
    done = aggregate_player_stats(TournamentReport(name="", results=session.all_results))
    mine = [one for (team, _key), one in done.items() if team == session.my_team and one.matches_rated >= matches * _OFTEN_ENOUGH]
    best = max(mine, key=lambda one: one.average_rating10 or 0, default=None)
    return (best.player.name, best.average_rating10) if best else (None, None)
