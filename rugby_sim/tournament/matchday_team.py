"""The side a team sends out for its next match of a competition, without anybody who is
injured or suspended."""

from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional

from ..models.player import Player
from ..models.team import Team
from .availability import Absence, TournamentAvailability
from .team_sheet import TeamSheet

STARTERS = 15


class MatchdayTeam(NamedTuple):
    """Also who of the squad isn't in it."""

    team: Team
    condition: Dict[int, float]  # at kick-off, by id(player), of everybody who isn't fresh
    reserves: List[Player]  # they could play
    absent: List[Absence]  # they can't


def name_the_team(
    name: str, squad: List[Player], availability: TournamentAvailability, code: Optional[str] = None,
    sheet: Optional[TeamSheet] = None, date: Optional[str] = None,
) -> MatchdayTeam:
    """As `sheet` wants it, or the best line-up without one: a tired starter can lose a close
    call to somebody who is fresher. `code`: whose crest and shirts they wear, if their name
    doesn't say it. `date`: of the match, YYYYMMDD."""
    pool = availability.filter_available(name, squad)
    if not pool:
        raise ValueError(
            f"No available players left for '{name}' this match - everyone in their pool is currently sidelined."
        )
    if len(pool) < STARTERS:
        # A thin squad after a run of injuries. An injured player has to
        # play rather than leave a shirt empty.
        pool = pool + [p for p in squad if p not in pool][: STARTERS - len(pool)]
    condition = availability.starting_condition(name, pool, date)
    lineup = (sheet or TeamSheet()).lineup_from(pool, condition)
    named = {player.key for player in lineup.matchday_squad()}
    return MatchdayTeam(
        Team(name, code or name[:3].upper(), lineup), condition, [player for player in pool if player.key not in named],
        [absence for absence in availability.absences(name, squad) if absence.player.key not in named],
    )
