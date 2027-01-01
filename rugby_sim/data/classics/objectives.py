"""A classic match, and what can be asked of its manager. There are only these few kinds of
objectives, each of them for any match and team. "base" objectives are needed to complete the
match, "bonus" ones come on top."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Literal, Optional

from ...engine.results import MatchResult, PlayerMatchStats


@dataclass
class Objective:
    key: str
    tier: Literal["base", "bonus"]
    description: str
    check: Callable[[MatchResult], bool]


@dataclass
class ClassicMatch:
    id: str
    tournament: str  # "rwc" | "six_nations" | "rugby_championship"
    year: int
    display_name: str
    date: str  # "1995-06-24"
    home_code: str
    home_name: str
    away_code: str
    away_name: str
    blurb: str
    real_score: str
    # The side that is managed and that the objectives are about.
    focus_team: Literal["home", "away"] = "home"
    objectives: List[Objective] = field(default_factory=list)
    # A knockout match goes on until somebody wins (`engine/rules/knockout.py`).
    must_have_winner: bool = False
    # A key of `sources/venues.py`. With the date it also tells the weather of that day.
    venue: Optional[str] = None


def _lead(result: MatchResult, team: str) -> int:
    """Points ahead, below zero if behind."""
    of_home = result.score_home - result.score_away
    return {result.home.name: of_home, result.away.name: -of_home}.get(team, 0)


def _lines_of(result: MatchResult, team: str, who: str) -> List[PlayerMatchStats]:
    """`who`: a name, or a usual position like "Left Wing"."""
    return [line for line in result.player_stats
            if line.team == team and who in (line.player.name, line.player.natural_position.value)]


def win(team: str) -> Objective:
    return Objective(f"win:{team}", "base", f"{team} win the match", lambda result: _lead(result, team) > 0)


def win_margin_at_least(team: str, margin: int) -> Objective:
    """`margin`: at least 3, one point more is what every win has."""
    return Objective(f"win_margin:{team}", "base", f"{team} win by {margin}+ points",
                     lambda result: _lead(result, team) >= margin)


def no_cards(team: str) -> Objective:
    return Objective(f"no_cards:{team}", "base", f"{team} finish with no cards",
                     lambda result: result.stats[team].yellow_cards == result.stats[team].red_cards == 0)


def team_tries_at_least(team: str, n: int) -> Objective:
    return Objective(f"team_tries:{team}:{n}", "bonus", f"{team} score {n}+ tries",
                     lambda result: result.stats[team].tries >= n)


def team_drop_goals_at_least(team: str, n: int) -> Objective:
    return Objective(f"team_drop_goals:{team}:{n}", "bonus", f"{team} kick {n}+ drop goals",
                     lambda result: result.stats[team].drop_goals >= n)


def player_points_at_least(team: str, who: str, n: int) -> Objective:
    return Objective(f"player_points:{team}:{who}:{n}", "bonus", f"A {who} for {team} scores {n}+ points",
                     lambda result: any(line.points >= n for line in _lines_of(result, team, who)))


def player_tries_at_least(team: str, who: str, n: int) -> Objective:
    return Objective(f"player_tries:{team}:{who}:{n}", "bonus", f"A {who} for {team} scores {n}+ tries",
                     lambda result: any(line.tries >= n for line in _lines_of(result, team, who)))


def total_points_at_least(n: int) -> Objective:
    return Objective(f"total_points:{n}", "bonus", f"The match produces {n}+ combined points",
                     lambda result: result.score_home + result.score_away >= n)
