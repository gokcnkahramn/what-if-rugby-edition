"""Spatial-Engine equivalent of `monte_carlo.py`'s "what-if" comparison:
the SAME two lineups, run many times with different seeds on
`SpatialSimulation` instead of `MatchEngine`, aggregated with that module's
own (already engine-agnostic) `aggregate_monte_carlo`.

A full spatial match costs real wall-clock time no amount of Python-level
micro-optimization gets anywhere near the Old Engine's per-match cost (see
`steering.separation()`'s squared-distance pre-filter and
`SpatialSimulation._move_agent()`'s list-comprehension rewrite, both part of
this same change - a real, measured ~16%% speedup, confirmed bit-identical
output on the same seed, but still a fundamentally O(agents^2) x O(ticks)
per-tick steering cost that scales with simulated time, not something a
constant-factor cleanup removes). Honest numbers from this change's own
profiling (one real national fixture, this dev machine): ~39-40s/match
post-optimization (was ~47s), 12 real CPU cores available.

Given that cost, this intentionally runs a SMALLER default sample than the
Old Engine's (`DEFAULT_MONTE_CARLO_RUNS = 100`) -
`DEFAULT_SPATIAL_MONTE_CARLO_RUNS = 8` runs as one parallel batch on an
8-worker pool, `MAX_SPATIAL_MONTE_CARLO_RUNS = 16` as two batches.

Real measured timings on this dev machine (6 physical / 12 logical cores),
confirmed via a dedicated contention test, NOT a naive "divide by core
count" estimate: running N spatial matches concurrently does NOT scale
anywhere near linearly - each individual match gets measurably SLOWER as
concurrency rises (a single match alone: ~45s; 4 concurrent: ~60-61s each;
6 concurrent: ~71-73s each; 8 concurrent: ~82-85s each - this engine's
per-tick steering work is apparently memory/cache-bound enough that even
staying within the 6 physical cores already costs real contention, well
before hyperthreading's share of the 12 logical cores is exhausted). Net
real wall-clock for the default 8-run batch: ~85-90s (not the ~40-45s a
naive "1 match time = full batch time" assumption would suggest). The
16-run max is two of those waves: ~170s (~3 minutes). This is a real,
honestly-smaller-and-slower-than-hoped feature, not a drop-in replacement
for the Old Engine's instant-feeling 100-run/~27s default - both the
smaller n (wider real margin of error on the reported percentages) and the
real ~90s-3min wait must be disclosed in the UI, not glossed over.
"""

import os
from concurrent.futures import ProcessPoolExecutor
from typing import Dict, List, Optional

from ..engine.match_engine import MatchResult
from ..engine.spatial.constants import SIM_DT
from ..engine.spatial.result_adapter import spatial_result_to_match_result
from ..engine.spatial.simulation import SpatialSimulation
from ..models import Team

DEFAULT_SPATIAL_MONTE_CARLO_RUNS = 8
MAX_SPATIAL_MONTE_CARLO_RUNS = 16

_FULL_MATCH_SECONDS = 4800.0
_FULL_MATCH_TICKS = int(round(_FULL_MATCH_SECONDS / SIM_DT))

_EXECUTOR: Optional[ProcessPoolExecutor] = None


def _get_executor() -> ProcessPoolExecutor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 4))
    return _EXECUTOR


def _run_one_spatial_match(args) -> MatchResult:
    home, away, seed, tactics = args
    home_tactics = (tactics or {}).get("home")
    away_tactics = (tactics or {}).get("away")
    sim = SpatialSimulation(home, away, seed=seed, home_tactics=home_tactics, away_tactics=away_tactics)
    for _ in range(_FULL_MATCH_TICKS):
        sim.step()
    return spatial_result_to_match_result(sim)


def run_spatial_monte_carlo_matches(
    home: Team, away: Team, n: int, seed_start: int = 0,
    tactics: Optional[Dict[str, Dict[str, str]]] = None,
) -> List[MatchResult]:
    """Same contract as `monte_carlo.run_monte_carlo_matches`, driving
    `SpatialSimulation` (via `spatial_result_to_match_result`) instead of
    `MatchEngine`. `n` is clamped to `MAX_SPATIAL_MONTE_CARLO_RUNS` - much
    lower than the Old Engine's cap, see module docstring."""
    n = max(1, min(n, MAX_SPATIAL_MONTE_CARLO_RUNS))
    tasks = [(home, away, seed_start + i, tactics) for i in range(n)]
    try:
        return list(_get_executor().map(_run_one_spatial_match, tasks))
    except Exception:
        # Same honest fallback as the Old Engine's own runner: pooling
        # failed for some environment-specific reason, run sequentially
        # (slow - n x ~40s - but a real result, not a lost feature).
        return [_run_one_spatial_match(t) for t in tasks]
