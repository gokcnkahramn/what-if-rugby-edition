"""How often does the Spatial Engine pick the real winner? The method and the matches
are those of `calibrate_ratings.py` (Six Nations 2024): every match is played a few
times, and what counts is the share of them that goes to the side which really won.

A sanity check, not a claim to predict anything. `calibrate_spatial_ratings_full.py`
does the same with every national match from 2022 on.

Run: `python scripts/calibrate_spatial_ratings.py` (about two minutes)
"""

from __future__ import annotations

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import List, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calibrate_ratings import REAL_RESULTS, SEASON, UNIONS  # noqa: E402

from rugby_sim.data.sources.auto_draft import auto_draft_team  # noqa: E402
from rugby_sim.data.sources.pool_builder import build_union_pool  # noqa: E402
from rugby_sim.engine.spatial.simulation import SpatialSimulation  # noqa: E402
from rugby_sim.models.team import Team  # noqa: E402

RUNS_PER_FIXTURE = 7
WORKERS = 6


class Fixture(NamedTuple):
    home: Team
    away: Team
    real_home: float
    real_away: float


def winner(points_home: float, points_away: float) -> str:
    if points_home == points_away:
        return "draw"
    return "home" if points_home > points_away else "away"


def spatial_score(home: Team, away: Team, seed: int) -> tuple:
    sim = SpatialSimulation(home, away, seed=seed)
    sim.play_to_the_end()
    return sim.state.score_home, sim.state.score_away


def _simulated_winner(job: tuple) -> str:
    return winner(*spatial_score(*job))


def check(fixtures: List[Fixture], runs: int) -> None:
    """Prints a line for every fixture, and how often the real winner won."""
    jobs = [(f.home, f.away, 1000 * i + run) for i, f in enumerate(fixtures) for run in range(runs)]
    share = favourites = 0.0
    with ProcessPoolExecutor(WORKERS) as pool:
        winners = pool.map(_simulated_winner, jobs)
        for f in fixtures:
            real, played = winner(f.real_home, f.real_away), Counter(next(winners) for _ in range(runs))
            won, usual = played[real] / runs, played.most_common(1)[0][0]
            share += won / len(fixtures)
            favourites += (usual == real) / len(fixtures)
            print(f"{'  ' if usual == real else '! '}{f.home.name} v {f.away.name}: really {f.real_home:.0f}-{f.real_away:.0f} "
                  f"({real}), here {dict(played)}", flush=True)
    print(f"\n{len(fixtures)} fixtures, {runs} matches each. The real winner won {share:.1%} of the matches, "
          f"and was the usual winner in {favourites:.0%} of the fixtures.")


def main() -> None:
    teams = {nation: auto_draft_team(nation, build_union_pool(code, season=SEASON), short_code=code)
             for code, nation in UNIONS.items()}
    check([Fixture(teams[home], teams[away], hs, as_) for home, away, hs, as_ in REAL_RESULTS], RUNS_PER_FIXTURE)


if __name__ == "__main__":
    main()
