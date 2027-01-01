"""Real results between two teams of the game, for the scripts that compare the engines with them.

The logs of the dataset write a name in several ways, so teams are found by their ids. And in
about one club match of six the two scores stand there the wrong way round: the tries and
kicks of the same row say whose points they are. A match in which they don't is left out.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, NamedTuple

from rugby_sim.data.sources.club_registry import CLUB_REGISTRY
from rugby_sim.data.sources.rugby_data_client import fetch_team_matches
from rugby_sim.data.sources.union_registry import UNION_REGISTRY

WORTH = {"tries": 5, "conversions": 2, "penalty_goals": 3, "drop_goals": 3}
CLOSE_ENOUGH = 2  # a penalty try has no conversion


class Result(NamedTuple):
    year: str
    team: str  # nobody knows which of the two was at home
    other: str
    score: float
    other_score: float

    @property
    def winner(self) -> str:
        return "draw" if self.score == self.other_score else self.team if self.score > self.other_score else self.other


def national_results(years: Iterable[str]) -> Dict[str, Result]:
    """By the id of the match, like the other one."""
    return _results({union.dataset_team_id: union.nation for union in UNION_REGISTRY if union.dataset_team_id}, set(years))


def club_results(years: Iterable[str]) -> Dict[str, Result]:
    names = {}
    for club in CLUB_REGISTRY:
        for team_id in filter(None, (club.dataset_team_id, club.alt_dataset_team_id)):
            names.setdefault(team_id, club.name)
    return _results(names, set(years), check_the_scores=True)


def _results(names: Dict[str, str], years: set, check_the_scores: bool = False) -> Dict[str, Result]:
    found: Dict[str, Result] = {}
    for team_id, name in names.items():
        log = fetch_team_matches(team_id)
        if log is None or "score" not in log:
            continue
        for row in log.dropna(subset=["score", "team_vs_score", "match_id"]).itertuples():
            year, other = str(row.game_date)[:4], names.get(row.team_vs_id)
            if year not in years or other in (None, name) or row.match_id in found:
                continue
            scores = _in_order(row) if check_the_scores else [row.score, row.team_vs_score]
            if scores:
                found[row.match_id] = Result(year, name, other, *map(float, scores))
    return found


def _in_order(row) -> List[float]:
    """The points of the team first, or nothing if that can't be told."""
    own = sum((getattr(row, what, None) or 0) * points for what, points in WORTH.items())
    fits, other_fits = (abs(own - score) <= CLOSE_ENOUGH for score in (row.score, row.team_vs_score))
    if row.score == row.team_vs_score or (fits and not other_fits):
        return [row.score, row.team_vs_score]
    return [row.team_vs_score, row.score] if other_fits and not fits else []
