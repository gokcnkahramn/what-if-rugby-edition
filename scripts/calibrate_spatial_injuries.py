"""Spatial-engine injury-rate calibration.

Measures how many injuries/match the spatial engine's injury system
(`rugby_sim/engine/spatial/injuries.py`) actually produces, against the old
engine's own baseline: `P_INJURY_PER_DRIVE=0.012` x ~32 drives/match x 2
teams =~ 0.77/match before its own up-to-1.5x fatigue multiplier (so a
realistic target band is roughly 0.7-1.3 injuries/match).

Small sample (a full 80-minute spatial match costs real wall-clock seconds -
see `calibrate_spatial_ratings.py`'s own docstring for the same caveat), not
a predictive-accuracy claim - a directional check to tune the per-event
chance constants in `injuries.py` into a realistic band, same honesty rule as
every other calibration script in this project.

Run: `python scripts/calibrate_spatial_injuries.py` (same pre-existing
PYTHONPATH quirk as every other `scripts/*.py` here for non-ASCII checkout
paths - see `calibrate_spatial_ratings.py`).
"""

from __future__ import annotations

import time
from collections import Counter

from rugby_sim.data.sources.auto_draft import auto_draft_lineup
from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.engine.spatial.constants import SIM_DT
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.team import Team

RUNS = 12
FULL_MATCH_SECONDS = 4800.0


def main() -> None:
    pool_home = build_union_pool("ENG", season="2024")
    pool_away = build_union_pool("FRA", season="2024")
    home = Team(name="England", short_code="ENG", lineup=auto_draft_lineup(pool_home))
    away = Team(name="France", short_code="FRA", lineup=auto_draft_lineup(pool_away))

    totals = []
    severity_counts: Counter = Counter()
    type_counts: Counter = Counter()
    no_cover_count = 0
    t_start = time.perf_counter()
    for run_i in range(RUNS):
        sim = SpatialSimulation(home, away, seed=1000 + run_i)
        ticks = int(round(FULL_MATCH_SECONDS / SIM_DT))
        for _ in range(ticks):
            sim.step()
        injuries = sim.state.injuries
        totals.append(len(injuries))
        for inj in injuries:
            severity_counts[inj["severity"]] += 1
            type_counts[inj["type"]] += 1
        # Agents that ended the match injured with no replacement are still
        # in `sim.state.agents` parked off-pitch (x == -10) - count them to
        # sanity-check the no-bench-cover path actually gets exercised.
        no_cover_count += sum(1 for a in sim.state.agents if a.injured and a.x == -10.0)
        print(f"  run {run_i}: {len(injuries)} injuries -> {[i['type'] for i in injuries]}")

    elapsed = time.perf_counter() - t_start
    mean = sum(totals) / len(totals)
    print(f"\n{RUNS} full 80-minute matches, {elapsed:.0f}s total ({elapsed / RUNS:.1f}s/match)")
    print(f"Mean injuries/match: {mean:.2f} (target band: ~0.7-1.3, old engine's own baseline)")
    print(f"Per-match counts: {totals}")
    print(f"Severity breakdown: {dict(severity_counts)}")
    print(f"Type breakdown: {dict(type_counts)}")
    print(f"Agents left on with no bench cover (played a player down): {no_cover_count}")


if __name__ == "__main__":
    main()
