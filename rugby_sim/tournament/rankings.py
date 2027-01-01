"""The world ranking, counted as World Rugby counts it: two teams exchange points after every
match, more of them if the weaker one wins (`points_exchanged`). One competition, a whole
season and the later seasons of a career go on with the same numbers (`TeamRankingTracker`)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

# World Rugby's points of about the end of 2025, entered by hand and rounded: roughly right, not
# a record. From here on the matches that are played in the game move them.
WR_RANKING_SEED: Dict[str, float] = {
    "South Africa": 92.5,
    "New Zealand": 91.0,
    "Ireland": 89.0,
    "France": 88.0,
    "England": 83.5,
    "Argentina": 82.0,
    "Scotland": 81.0,
    "Fiji": 79.5,
    "Australia": 79.0,
    "Italy": 76.0,
    "Wales": 74.0,
    "Japan": 73.0,
    "Georgia": 72.5,
    "Samoa": 72.0,
    "Tonga": 70.5,
    "USA": 69.0,
    "Spain": 67.0,
    "Portugal": 68.0,
    "Romania": 65.0,
    "Uruguay": 64.5,
    "Canada": 63.5,
    "Chile": 62.0,
    "Namibia": 61.0,
    "Hong Kong": 58.0,
    "Zimbabwe": 56.0,
}

# For everybody else (the Barbarians, a team of the user's own, a union that isn't in the list):
# the lowest of these numbers, so nobody looks better than is known.
DEFAULT_RATING = min(WR_RANKING_SEED.values())

# In a competition of the past everybody starts level. The ranking exists since October 2003 and
# there is no list of it by date here, so it only shows how far these matches moved a team.
HISTORICAL_NEUTRAL_RATING = 70.0

# What World Rugby counts with. Whoever is at home is taken for three points better. A lead of
# ten points or more is a lead of ten: a victory brings nothing then. A clear victory moves
# half as much again, a World Cup twice as much.
HOME_ADVANTAGE = 3.0
GREATEST_LEAD = 10.0
CLEAR_MARGIN, CLEAR_FACTOR = 15, 1.5
WORLD_CUP_FACTOR = 2.0

# "Years of winning" of a country, which the engine gets as `team_legacy_rating`: its points in
# the ranking and how good the squad of this very match is. These shares did best against the
# real results from 2022 to 2026 (`scripts/calibrate_ratings_full_history.py`).
NATIONAL_RANKING_WEIGHT = 0.30
NATIONAL_SQUAD_WEIGHT = 0.70


def blended_national_rating(ranking_points: float, squad_quality: float) -> float:
    return ranking_points * NATIONAL_RANKING_WEIGHT + squad_quality * NATIONAL_SQUAD_WEIGHT


def points_exchanged(
    rating: float, other_rating: float, score: int, other_score: int, at_home: int = 0, is_world_cup: bool = False,
) -> float:
    """What the first side wins, the other one loses as much. `at_home`: 1 if the first one is,
    -1 if the other one is, 0 on neutral ground."""
    lead = max(-GREATEST_LEAD, min(GREATEST_LEAD, rating - other_rating + HOME_ADVANTAGE * at_home))
    result = (score > other_score) - (score < other_score)
    clear = CLEAR_FACTOR if abs(score - other_score) > CLEAR_MARGIN else 1.0
    return (result - lead / GREATEST_LEAD) * clear * (WORLD_CUP_FACTOR if is_world_cup else 1.0)


@dataclass
class TeamRankingTracker:
    """The points of every team. Whoever hasn't played yet has those it began with."""

    ratings: Dict[str, float] = field(default_factory=dict)
    # What a team begins with if it isn't what it really had: in the later seasons of a career.
    at_first: Dict[str, float] = field(default_factory=dict)
    use_real_seed: bool = True  # False in a competition of the past, see `HISTORICAL_NEUTRAL_RATING`

    def first_rating(self, team_name: str) -> float:
        if team_name in self.at_first:
            return self.at_first[team_name]
        return WR_RANKING_SEED.get(team_name, DEFAULT_RATING) if self.use_real_seed else HISTORICAL_NEUTRAL_RATING

    def rating(self, team_name: str) -> float:
        return self.ratings.setdefault(team_name, self.first_rating(team_name))

    def record_result(
        self, home: str, away: str, home_score: int, away_score: int, at_home: Optional[str] = None, is_world_cup: bool = False,
    ) -> None:
        """Once after every match. `at_home`: the name of the side that really is, if one is."""
        side = (at_home == home) - (at_home == away)
        won = points_exchanged(self.rating(home), self.rating(away), home_score, away_score, side, is_world_cup)
        self.ratings[home] += won
        self.ratings[away] -= won
