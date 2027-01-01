"""The classic matches: real matches with a story, for a manager to play again from one side.

    objectives.py                              what a match is, and what can be asked of its manager
    squads.py                                  who can be picked for both teams
    world_cups_*, six_nations_*, rugby_championship_*      the matches, one after the other

Every date, result and story is real and was looked up, and a match without known line-ups isn't
here. Only the objectives are this game's own idea: most ask for a bit more than what happened.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from . import (
    rugby_championship_since_2018, rugby_championship_until_2017, six_nations_2006_to_2017, six_nations_since_2018,
    six_nations_until_2005, world_cups_since_2011, world_cups_until_2007,
)
from .objectives import ClassicMatch

CLASSIC_MATCHES: List[ClassicMatch] = [match for part in (
    world_cups_until_2007, world_cups_since_2011,
    six_nations_until_2005, six_nations_2006_to_2017, six_nations_since_2018,
    rugby_championship_until_2017, rugby_championship_since_2018,
) for match in part.MATCHES]


def group_by_tournament() -> Dict[str, List[ClassicMatch]]:
    """Each tournament with its matches, the oldest first."""
    groups: Dict[str, List[ClassicMatch]] = {}
    for match in CLASSIC_MATCHES:
        groups.setdefault(match.tournament, []).append(match)
    return groups


def get_classic_match(match_id: str) -> Optional[ClassicMatch]:
    return next((match for match in CLASSIC_MATCHES if match.id == match_id), None)
