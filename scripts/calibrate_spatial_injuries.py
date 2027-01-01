"""How many injuries a match on the Spatial Engine has, which ones, and how often
nobody is left to come on.

The Old Engine has about one a match, more when both sides are tired. What to change
if this one is far from it is `personnel.HURT`.

Run: `python scripts/calibrate_spatial_injuries.py` (about a minute)
"""

from __future__ import annotations

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from realism import PAIRS, SQUAD_SEASON, WORKERS, build_squads  # noqa: E402

from rugby_sim.engine.spatial.simulation import SpatialSimulation  # noqa: E402

MATCHES = 60


def _injuries(job: tuple) -> tuple:
    home, away, seed = job
    sim = SpatialSimulation(home, away, seed=seed)
    sim.play_to_the_end()
    return sim.state.injuries, sum(event.kind == "injury_without_cover" for event in sim.story.events)


def main() -> None:
    squads = {code: team for (code, _season), team in build_squads((SQUAD_SEASON,)).items()}
    jobs = [(squads[a], squads[b], 1000 + i) for i, (a, b) in enumerate((PAIRS * 2)[:MATCHES])]
    with ProcessPoolExecutor(WORKERS) as pool:
        matches = list(pool.map(_injuries, jobs))
    injuries = [injury for found, _ in matches for injury in found]
    print(f"{MATCHES} matches, {len(injuries) / MATCHES:.2f} injuries in each of them (about 1 is right)")
    print("in a match:", dict(sorted(Counter(len(found) for found, _ in matches).items())))
    print("severity:  ", dict(Counter(injury["severity"] for injury in injuries).most_common()))
    print("type:      ", dict(Counter(injury["type"] for injury in injuries).most_common()))
    print("nobody left to come on:", sum(uncovered for _, uncovered in matches))


if __name__ == "__main__":
    main()
