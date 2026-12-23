"""Spatial-engine calibration harness: does the spatial engine predict real
winners too, or no better than chance?

Mirrors `calibrate_ratings.py`'s exact method and dataset (real, hardcoded
2024 Six Nations results - see that file's own docstring for sourcing/
caveats) so the two engines are compared on identical real fixtures/squads,
but drives `SpatialSimulation` instead of `MatchEngine`. The "Monte Carlo
win-rate accuracy" metric is the same: for each real fixture, what fraction
of RUNS_PER_FIXTURE seeded runs backed the side that actually won in real
life.

Sample size is deliberately much smaller than the old engine's calibration
scripts - a full 80-minute spatial match costs real wall-clock seconds per
run (measured at ~53s/match on the machine this was last run on, printed at
the end of every run), so the old engine's 15 fixtures x 21 seeds would take
over 4 hours here. This script runs FIXTURES_TO_RUN x RUNS_PER_FIXTURE below
(5 fixtures x 2 runs by default, ~9 minutes) as a feasibility/first-
measurement check, not a claim of predictive accuracy - same honesty rule as
every other calibration script in this project: the number is reported
as-measured, never tuned toward a target. Raise either constant for a less
noisy sample if you have the wall-clock budget for it.

Run: `python scripts/calibrate_spatial_ratings.py` (same pre-existing
environment quirk as every other `scripts/*.py` in this repo: if your
checkout path contains non-ASCII characters, run with
`PYTHONPATH=. python scripts/calibrate_spatial_ratings.py` instead, or the
`rugby_sim` import fails).
"""

from __future__ import annotations

import time
from collections import Counter

from rugby_sim.data.sources.auto_draft import auto_draft_lineup
from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.engine.spatial.constants import SIM_DT
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.team import Team

SEASON = "2024"
RUNS_PER_FIXTURE = 2  # much lower than the old engine's 21 - see module docstring
FULL_MATCH_SECONDS = 4800.0  # same constant api_spatial_demo.py uses for "full time"

UNIONS = {
    "ENG": "England", "FRA": "France", "IRE": "Ireland",
    "SCO": "Scotland", "WAL": "Wales", "ITA": "Italy",
}

# Same real, hardcoded 2024 Six Nations results as calibrate_ratings.py
# (home, away, home_score, away_score).
REAL_RESULTS = [
    ("France", "Ireland", 17, 38),
    ("Italy", "England", 24, 27),
    ("Wales", "Scotland", 26, 27),
    ("Scotland", "France", 16, 20),
    ("England", "Wales", 16, 14),
    ("Ireland", "Italy", 36, 0),
    ("France", "Italy", 13, 13),
    ("England", "Ireland", 23, 22),
    ("Scotland", "England", 30, 21),
    ("Italy", "Scotland", 31, 29),
    ("Ireland", "Wales", 31, 7),
    ("Wales", "Italy", 21, 24),
    ("Ireland", "Scotland", 17, 13),
    ("France", "England", 33, 31),
    ("Wales", "France", 24, 45),
]

# First-feasibility subset: this script's own docstring explains why this is
# smaller than the full 15-fixture set - see the real measured per-match
# cost printed at runtime and the honest report this script ends with.
# (measured at ~49s/match on this machine - a full 15x21 run like the old
# engine's calibration would take ~4.3 hours, infeasible for this check)
FIXTURES_TO_RUN = REAL_RESULTS[:5]


def real_winner(home_score: int, away_score: int, home: str, away: str) -> str:
    if home_score == away_score:
        return "draw"
    return home if home_score > away_score else away


def run_spatial_match(home: Team, away: Team, seed: int) -> tuple[str, int, int]:
    sim = SpatialSimulation(home, away, seed=seed)
    ticks = int(round(FULL_MATCH_SECONDS / SIM_DT))
    for _ in range(ticks):
        sim.step()
    hs, as_ = sim.state.score_home, sim.state.score_away
    if hs == as_:
        return "draw", hs, as_
    return (home.name if hs > as_ else away.name), hs, as_


def main() -> None:
    print(f"Building {SEASON} Six Nations squads from real rugbydata box scores...")
    teams: dict[str, Team] = {}
    for code, nation in UNIONS.items():
        pool = build_union_pool(code, season=SEASON)
        lineup = auto_draft_lineup(pool)
        teams[nation] = Team(name=nation, short_code=code, lineup=lineup)
        print(f"  {nation}: {len(pool)} players in pool, lineup valid: {lineup.validate() == []}")

    total = len(FIXTURES_TO_RUN)
    print(
        f"\nSimulating {total} fixtures x {RUNS_PER_FIXTURE} runs each on the "
        f"SPATIAL engine (full 80-minute matches)...\n"
    )

    modal_correct = 0
    win_rate_sum = 0.0
    per_match_times: list[float] = []
    for home, away, hs, as_ in FIXTURES_TO_RUN:
        actual = real_winner(hs, as_, home, away)
        outcomes: Counter = Counter()
        for run_i in range(RUNS_PER_FIXTURE):
            seed = hash((home, away, run_i)) & 0xFFFFFFFF
            t0 = time.perf_counter()
            w, sh, sa = run_spatial_match(teams[home], teams[away], seed)
            per_match_times.append(time.perf_counter() - t0)
            outcomes[w] += 1
        predicted, votes = outcomes.most_common(1)[0]
        hit = predicted == actual
        modal_correct += hit
        fixture_win_rate = outcomes.get(actual, 0) / RUNS_PER_FIXTURE
        win_rate_sum += fixture_win_rate
        mark = "OK" if hit else "MISS"
        print(
            f"[{mark}] {home} vs {away}: real={actual} (real {hs}-{as_}), "
            f"predicted={predicted} ({votes}/{RUNS_PER_FIXTURE} runs) -> {dict(outcomes)}, "
            f"win-rate for real winner={fixture_win_rate:.0%}"
        )

    mc_accuracy = 100 * win_rate_sum / total
    mean_match_s = sum(per_match_times) / len(per_match_times)
    print(f"\n{SEASON} Six Nations calibration, SPATIAL engine:")
    print(f"  Monte Carlo win-rate accuracy (headline): {mc_accuracy:.1f}% "
          f"(mean, across {total} fixtures, of the model's own run-fraction that backed the real winner)")
    print(f"  Modal-vote accuracy (legacy, kept for continuity): {modal_correct}/{total} "
          f"({100 * modal_correct / total:.0f}%)")
    print(f"  Real measured per-match wall-clock cost: {mean_match_s:.2f}s mean "
          f"over {len(per_match_times)} full 80-minute matches "
          f"(total runtime for this script: {sum(per_match_times):.0f}s of match-simulation alone)")
    print(
        "\nThis is a directional sanity check on a deliberately small sample (see this "
        "script's own docstring for why) - not a predictive-accuracy claim."
    )


if __name__ == "__main__":
    main()
