"""The same teams and seed must give the same match, event for event.

This is the safety net for moving engine code around: a pure refactoring
leaves `fixed_seed_results.json` untouched. After a change that is meant to
alter match results, record the new ones with:

    python -m tests.test_fixed_seed_results
"""

import hashlib
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytest

from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.engine.spatial.result_adapter import spatial_result_to_match_result
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from tests.squads import make_squad

RESULTS_FILE = Path(__file__).with_name("fixed_seed_results.json")
OLD_SEEDS = range(1, 21)
SPATIAL_SEEDS = (1, 2, 3)
SPATIAL_OPENING_S = 600


def _digest(parts: list) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _teams(seed: int) -> tuple:
    return make_squad("Harbour", seed), make_squad("Valley", seed + 1000)


def old_engine(seed: int) -> dict:
    home, away = _teams(seed)
    result = MatchEngine(home, away, seed=seed).run()
    events = [(e.minute, e.team, e.text, e.score_home, e.score_away) for e in result.events]
    stats = [vars(result.stats[team.name]) for team in (home, away)]
    players = [(p.player.name, p.rating10, p.carries, p.tackles_made) for p in result.player_stats]
    return {"score": [result.score_home, result.score_away], "events": len(events), "digest": _digest([events, stats, players])}


def spatial_engine(seed: int, seconds: float = math.inf) -> dict:
    """The first `seconds` on the clock, or the whole match."""
    sim = SpatialSimulation(*_teams(seed), seed=seed)
    while not sim.finished and sim.state.clock_seconds < seconds:
        sim.step()
    result = spatial_result_to_match_result(sim)
    events = [(e.minute, e.team, e.text, round(e.second, 1), e.score_home, e.score_away) for e in result.events]
    positions = [(a.player.name, round(a.x, 3), round(a.y, 3), round(a.stamina, 2)) for a in sim.state.agents]
    players = [(p.player.name, p.rating10, p.carries, p.tackles_made) for p in result.player_stats]
    return {"score": [result.score_home, result.score_away], "events": len(events),
            "digest": _digest([events, positions, players])}


def _recorded(kind: str) -> dict:
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8"))[kind]


def test_old_engine_matches_are_unchanged():
    assert {str(seed): old_engine(seed) for seed in OLD_SEEDS} == _recorded("old")


@pytest.mark.parametrize("seed", SPATIAL_SEEDS)
def test_spatial_engine_openings_are_unchanged(seed):
    assert spatial_engine(seed, SPATIAL_OPENING_S) == _recorded("spatial_opening")[str(seed)]


def test_a_full_spatial_engine_match_is_unchanged():
    assert spatial_engine(4) == _recorded("spatial_full")["4"]


def record() -> None:
    with ProcessPoolExecutor(6) as processes:
        old = {seed: processes.submit(old_engine, seed) for seed in OLD_SEEDS}
        opening = {seed: processes.submit(spatial_engine, seed, SPATIAL_OPENING_S) for seed in SPATIAL_SEEDS}
        full = {4: processes.submit(spatial_engine, 4)}
        results = {
            kind: {seed: job.result() for seed, job in jobs.items()}
            for kind, jobs in (("old", old), ("spatial_opening", opening), ("spatial_full", full))
        }
    RESULTS_FILE.write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    record()
    print(f"written to {RESULTS_FILE.name}")
