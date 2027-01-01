"""How matches between two line-ups end: the same two teams play many times, each time
with another seed, and the results are counted. Nothing is estimated or smoothed, and
whatever never happened isn't in the numbers at all.
"""

from __future__ import annotations

import logging
import math
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import fields
from typing import Dict, List, NamedTuple, Optional, Sequence

from ..engine.match_engine import MatchEngine
from ..engine.results import MatchResult, TeamMatchStats
from ..engine.rules.replacements import PlannedChange
from ..engine.spatial.result_adapter import spatial_result_to_match_result
from ..engine.spatial.simulation import SpatialSimulation
from ..models import Team

logger = logging.getLogger(__name__)

# A match on the Spatial Engine takes a hundred times as long, so there are fewer of them.
USUAL_RUNS = {"old": 100, "spatial": 16}
MOST_RUNS = {"old": 300, "spatial": 32}

# Numbers with more different values than this are put into so many equal steps.
MOST_LABELS, STEPS = 10, 6

_EXECUTOR: Optional[ProcessPoolExecutor] = None


class Fixture(NamedTuple):
    """What is the same in all of these matches."""

    home: Team
    away: Team
    engine: str = "old"
    tactics: Dict[str, dict] = {}  # by side, see `team_tactics.TeamPlan`
    weather: str = "dry"
    home_advantage_for: Optional[str] = None
    condition: Dict[str, float] = {}  # at kick-off, by `Player.key`, of everybody who isn't fresh
    plans: Dict[str, List[PlannedChange]] = {}  # by side: the changes its manager has planned


def play_many(fixture: Fixture, runs: Optional[int] = None, first_seed: int = 0) -> List[MatchResult]:
    """The results of `runs` matches with the seeds from `first_seed` on, played on several
    processor cores."""
    runs = max(1, min(runs or USUAL_RUNS[fixture.engine], MOST_RUNS[fixture.engine]))
    tasks = [(fixture, seed) for seed in range(first_seed, first_seed + runs)]
    try:
        return list(_executor().map(_play, tasks))
    except Exception as e:  # not every computer lets a program start others
        logger.warning("[monte carlo] one match after the other, there are no processes: %s", e)
        return [_play(task) for task in tasks]


def _executor() -> ProcessPoolExecutor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 4))
    return _EXECUTOR


def _play(task: tuple) -> MatchResult:
    fixture, seed = task
    home, away, tactics, plans, teams = fixture.home, fixture.away, fixture.tactics, fixture.plans, {"home": fixture.home, "away": fixture.away}
    both = {"seed": seed, "home_advantage_for": fixture.home_advantage_for, "initial_condition": {
        id(player): fixture.condition[player.key] for team in teams.values() for player in team.lineup.matchday_squad()
        if player.key in fixture.condition}}
    if fixture.engine == "spatial":
        sim = SpatialSimulation(home, away, home_tactics=tactics.get("home"), away_tactics=tactics.get("away"), **both)
        for side, changes in plans.items():
            sim.personnel.plan(side, changes)
        sim.play_to_the_end()
        return spatial_result_to_match_result(sim)
    match = MatchEngine(home, away, weather=fixture.weather, tactics={team.name: tactics.get(side) or {} for side, team in teams.items()}, **both)
    match.start()
    for side, changes in plans.items():
        match.plan_changes(teams[side], changes)
    return match.run()


# -- counting ------------------------------------------------------------------------

def in_percent(results: Sequence[MatchResult], home: str, away: str) -> dict:
    """How often each side won, scored how much, had how much of every number in
    `TeamMatchStats`, and who was the best player how often."""
    runs = len(results)
    winners = Counter(
        "home_win" if one.score_home > one.score_away else "away_win" if one.score_away > one.score_home else "draw" for one in results)
    best = Counter(one.player_of_the_match.name for one in results if one.player_of_the_match)
    return {
        "runs": runs,
        "outcome_pct": {how: _share(winners[how], runs) for how in ("home_win", "draw", "away_win")},
        "score_distribution": {
            home: _how_often([one.score_home for one in results]), away: _how_often([one.score_away for one in results])},
        "player_of_the_match_distribution": [{"name": name, "pct": _share(count, runs)} for name, count in best.most_common()],
        "team_stats_distribution": {
            team: {one.name: _how_often([getattr(result.stats[team], one.name) for result in results]) for one in fields(TeamMatchStats)}
            for team in (home, away)
        },
    }


def _share(count: int, runs: int) -> float:
    return round(100 * count / runs, 1)


def _how_often(values: Sequence[float]) -> List[dict]:
    """[{label, pct}, ...], the lowest first."""
    counts, runs = Counter(values), len(values)
    if len(counts) <= MOST_LABELS:
        return [{"label": f"{value:g}", "pct": _share(counts[value], runs)} for value in sorted(counts)]
    lowest, highest = min(values), max(values)
    are_whole = all(float(value).is_integer() for value in values)  # there are no half points
    width = math.ceil((highest - lowest + 1) / STEPS) if are_whole else (highest - lowest) / STEPS
    steps = Counter(min(STEPS - 1, int((value - lowest) / width)) for value in values)
    begins = [lowest + step * width for step in range(max(steps) + 1)]
    return [{"label": f"{first:.0f}–{first + width - are_whole:.0f}", "pct": _share(steps[step], runs)} for step, first in enumerate(begins)]
