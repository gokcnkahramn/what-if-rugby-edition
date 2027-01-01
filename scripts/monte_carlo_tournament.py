"""Experimental calibration tool: Monte Carlo replay of a whole real
tournament, not just a single fixture.

This is a *sanity-check* tool, same spirit as `calibrate_ratings.py` - not
a claim of predictive accuracy. Where `calibrate_ratings.py` asks "does the
engine pick the real winner of each individual fixture," this one asks "if
we replay the WHOLE real tournament many times (fresh squads auto-drafted
fixture to fixture, exactly like a real interactive Tournament-mode run),
what's the real percentage distribution of who tops the table / wins it?"
This stays purely a diagnostic script - it is deliberately NOT wired into
the web app's own Tournament mode, which stays single-outcome "what if" by
design.

Each run uses `Tournament(squads=..., historical=False).run_real(...)` -
the same real-fixture-order, auto-drafted-per-match mechanism Tournament
mode itself uses - with a different seed per run, and tallies which team
topped the final standings table each time.

Run: `python scripts/monte_carlo_tournament.py`
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.tournament.tournament import Tournament

SEASON = "2026"
TOURNAMENT_KEY = "six_nations"
RUNS = 200

UNIONS = {
    "ENG": "England", "FRA": "France", "IRE": "Ireland",
    "SCO": "Scotland", "WAL": "Wales", "ITA": "Italy",
}


def main() -> None:
    print(f"Building {SEASON} {TOURNAMENT_KEY.replace('_', ' ').title()} squads from real rugbydata box scores...")
    squads = {}
    for code, nation in UNIONS.items():
        pool = build_union_pool(code, season=SEASON)
        squads[nation] = pool
        print(f"  {nation}: {len(pool)} players")

    print(f"\nRunning {RUNS} full tournament replays (fresh auto-draft every fixture, new seed each run)...")
    champion_counts: Counter = Counter()
    runner_up_counts: Counter = Counter()

    for i in range(RUNS):
        t = Tournament(squads=squads)
        report = t.run_real(TOURNAMENT_KEY, SEASON, seed=1000 + i * 37)
        table = report.standings.table()
        champion_counts[table[0].team] += 1
        runner_up_counts[table[1].team] += 1
        if (i + 1) % 25 == 0:
            print(f"  ...{i + 1}/{RUNS} done")

    print(f"\n=== Table-topper distribution over {RUNS} simulated {SEASON} {TOURNAMENT_KEY.replace('_', ' ').title()} replays ===")
    for nation, count in champion_counts.most_common():
        pct = 100.0 * count / RUNS
        print(f"  {nation:<12} {count:>4}/{RUNS}  ({pct:5.1f}%)")

    print(f"\n=== Runner-up distribution (2nd place) ===")
    for nation, count in runner_up_counts.most_common():
        pct = 100.0 * count / RUNS
        print(f"  {nation:<12} {count:>4}/{RUNS}  ({pct:5.1f}%)")


if __name__ == "__main__":
    main()
