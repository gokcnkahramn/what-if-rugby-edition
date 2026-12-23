"""Scaled-up spatial-engine calibration: the same real national-fixture pool
and Monte Carlo win-rate method as `calibrate_ratings_full_history.py`
(2022-2026, every real, scored national fixture this project can resolve
from rugbydata - 152 fixtures as of this run), but driving `SpatialSimulation`
instead of `MatchEngine`, directly comparable to that script's reported
53.2%/55.5% national accuracy.

This does NOT attempt the old engine's literal 21-seeds-per-fixture scale -
a full 80-minute spatial match costs real wall-clock time (re-measured on
this machine just before this script was built: ~47s/match, 3 fresh timed
runs), so 152 fixtures x 21 seeds would take about 41 hours here, infeasible.
Instead this takes an evenly-spaced STRIDE through the full real 152-fixture
list (every 5th fixture by `collect_national_fixtures()`'s own order, which
is itself grouped by union - striding keeps multi-year/multi-union coverage
instead of only sampling one season) at 3 seeds per fixture, chosen to fit
roughly a 60-90 minute wall-clock budget. Still a materially larger, more
real-fixture-diverse sample than the earlier `calibrate_spatial_ratings.py`
feasibility check (5 fixtures x 2 seeds, single season) - that script is
left as-is for a quick/cheap smoke check; this one is the "same test, bigger
sample" comparison point against the old engine's full-history number.

Run: `PYTHONPATH=. python scripts/calibrate_spatial_ratings_full.py`
(same non-ASCII-checkout-path import quirk as every other scripts/*.py here).
"""

from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calibrate_ratings_full_history import build_national_teams, collect_national_fixtures

from rugby_sim.engine.spatial.constants import SIM_DT
from rugby_sim.engine.spatial.simulation import SpatialSimulation

STRIDE = 5  # every 5th real fixture -> ~30 fixtures, spans all 5 real seasons/unions
RUNS_PER_FIXTURE = 3
FULL_MATCH_SECONDS = 4800.0


def real_winner(hs: float, as_: float) -> str:
    if hs == as_:
        return "draw"
    return "home" if hs > as_ else "away"


def run_spatial_match(home, away, seed: int) -> tuple[str, float, float]:
    sim = SpatialSimulation(home, away, seed=seed)
    ticks = int(round(FULL_MATCH_SECONDS / SIM_DT))
    for _ in range(ticks):
        sim.step()
    hs, as_ = sim.state.score_home, sim.state.score_away
    if hs == as_:
        return "draw", hs, as_
    return "home", hs, as_


def main() -> None:
    print("Collecting real national fixtures (2022-2026, same source as "
          "calibrate_ratings_full_history.py)...")
    all_fixtures, unions = collect_national_fixtures()
    fixtures = all_fixtures[::STRIDE]
    years_needed = {f[0] for f in fixtures}
    print(f"  {len(all_fixtures)} real fixtures total, sampling every "
          f"{STRIDE}th -> {len(fixtures)} fixtures across years {sorted(years_needed)}")

    print("Building real per-season squads (disk-cached rugbydata pulls)...")
    teams = build_national_teams(unions, years_needed)

    runnable = [f for f in fixtures if (f[0], f[1]) in teams and (f[0], f[2]) in teams]
    skipped = len(fixtures) - len(runnable)
    print(f"  {len(runnable)}/{len(fixtures)} fixtures have both sides' squads resolvable "
          f"({skipped} honestly skipped - pool builder couldn't fill a legal XV that season)")

    total = len(runnable)
    print(f"\nSimulating {total} fixtures x {RUNS_PER_FIXTURE} seeds each on the "
          f"SPATIAL engine (full 80-minute matches, ~{total * RUNS_PER_FIXTURE} matches total)...\n")

    win_rate_sum = 0.0
    modal_correct = 0
    per_match_times: list[float] = []
    for i, (year, home, away, hs, as_) in enumerate(runnable, start=1):
        actual = real_winner(hs, as_)
        home_team, away_team = teams[(year, home)], teams[(year, away)]
        outcomes: Counter = Counter()
        for run_i in range(RUNS_PER_FIXTURE):
            seed = hash((year, home, away, run_i)) & 0xFFFFFFFF
            t0 = time.perf_counter()
            result, sh, sa = run_spatial_match(home_team, away_team, seed)
            per_match_times.append(time.perf_counter() - t0)
            outcomes[result] += 1
        predicted, votes = outcomes.most_common(1)[0]
        hit = predicted == actual
        modal_correct += hit
        fixture_win_rate = outcomes.get(actual, 0) / RUNS_PER_FIXTURE
        win_rate_sum += fixture_win_rate
        mark = "OK" if hit else "MISS"
        elapsed_total = sum(per_match_times)
        print(
            f"[{mark}] {i}/{total} ({100*i/total:.0f}%) {year} {home} vs {away}: "
            f"real={actual} ({hs:.0f}-{as_:.0f}), predicted={predicted} "
            f"({votes}/{RUNS_PER_FIXTURE}) -> {dict(outcomes)}, win-rate={fixture_win_rate:.0%} "
            f"[elapsed {elapsed_total/60:.1f}min]",
            flush=True,
        )

    mc_accuracy = 100 * win_rate_sum / total
    mean_match_s = sum(per_match_times) / len(per_match_times)
    print(f"\nScaled-up SPATIAL engine national calibration ({total} real fixtures x "
          f"{RUNS_PER_FIXTURE} seeds, {len(per_match_times)} matches total):")
    print(f"  Monte Carlo win-rate accuracy (headline): {mc_accuracy:.1f}% "
          f"(compare to Old Engine's 53.2% baseline / 55.5% with combined signal, "
          f"same metric, 152 fixtures x 21 seeds)")
    print(f"  Modal-vote accuracy: {modal_correct}/{total} ({100*modal_correct/total:.0f}%)")
    print(f"  Real measured per-match wall-clock cost: {mean_match_s:.2f}s mean "
          f"over {len(per_match_times)} full 80-minute matches "
          f"(total match-simulation time: {sum(per_match_times)/60:.1f} min)")


if __name__ == "__main__":
    main()
