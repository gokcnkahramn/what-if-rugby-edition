"""Data-source-tier calibration check, both engines.

This project's player attributes come from three genuinely different real
sources with different richness (see `rugby_sim/data/sources/ATTRIBUTE_MAPPING.md`):

  1. Rugby08 stats     - real 2007 EA Sports Rugby 08 per-attribute ratings,
                          used for historical/Legends-era players (`CURATED_LEGENDS`,
                          `rugby08_dataset.rugby08_attributes`). No real fixture
                          this project tracks ever pitted these squads against
                          each other (Legends vs. Dream Team is a hypothetical
                          "what-if" matchup, not a recorded real result) - so
                          there is NO ground-truth score to check "accuracy"
                          against for this tier. Measured instead: cross-seed
                          CONSISTENCY (winner agreement, score spread).
  2. 2022+ real box-score stats - rugbydata match logs, tier1/tier2 unions
                          with a `dataset_team_id` (`build_union_pool`). This
                          is the ONLY tier with real recorded fixture results
                          to check predictions against, so this is the only
                          tier where "accuracy" (Monte Carlo win-rate vs. the
                          real recorded result) is actually measurable - same
                          metric already used in `calibrate_ratings_full_history.py`
                          / `calibrate_spatial_ratings_full.py`.
  3. Wikipedia-only stats - `UNION_REGISTRY` entries with tier == "wiki_only_nation"
                          (Hong Kong, Zimbabwe): no `dataset_team_id` at all, so
                          `build_union_pool` falls back to `build_wikipedia_pool`
                          (archetype-estimated attributes, no real box-score
                          backing). Like tier 1, no real recorded fixture
                          result exists between these sides in this project's
                          data pipeline (rugbydata doesn't track them) - so,
                          same as tier 1, this measures CONSISTENCY, not
                          accuracy against a real score.

Real time budget (spatial engine ~47-52s/match, confirmed in prior calibration
rounds): tier 2 gets 3 real fixtures x 3 seeds on the spatial engine (9 matches,
~7-8 min) and 3 fixtures x 21 seeds on the old engine (fast, <1s/match); tiers
1 and 3 get one real matchup each x 5 seeds on the spatial engine (10 matches,
~8 min) and x 21 seeds on the old engine.

Run: `PYTHONPATH=. python scripts/calibrate_by_data_source.py`
"""

from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calibrate_ratings_full_history import build_national_teams, collect_national_fixtures

from rugby_sim.data.dream_team import DREAM_TEAM_DEFAULT_NAME, available_dream_team_years, get_dream_team_pool
from rugby_sim.data.legends import get_all_legends
from rugby_sim.data.sources.auto_draft import auto_draft_lineup, auto_draft_team
from rugby_sim.data.sources.pool_builder import build_union_pool, build_union_pool_2026
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.engine.spatial.constants import SIM_DT
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.team import Team

OLD_SEEDS = 21
SPATIAL_SEEDS_TIER2 = 3
SPATIAL_SEEDS_TIER13 = 5
FULL_MATCH_SECONDS = 4800.0


def real_winner(hs, as_):
    if hs == as_:
        return "draw"
    return "home" if hs > as_ else "away"


def run_old(home, away, seed):
    result = MatchEngine(home, away, seed=seed).run()
    return real_winner(result.score_home, result.score_away), result.score_home, result.score_away


def run_spatial(home, away, seed):
    sim = SpatialSimulation(home, away, seed=seed)
    ticks = int(round(FULL_MATCH_SECONDS / SIM_DT))
    for _ in range(ticks):
        sim.step()
    hs, as_ = sim.state.score_home, sim.state.score_away
    return real_winner(hs, as_), hs, as_


def dedupe_by_name(pool):
    seen, out = set(), []
    for p in pool:
        if p.name in seen:
            continue
        seen.add(p.name)
        out.append(p)
    return out


def accuracy_check(label, fixtures_with_teams, engine_runner, seeds):
    """fixtures_with_teams: [(label, home_team, away_team, actual_winner_or_None)].
    If actual_winner is None, this fixture has no ground truth - report
    consistency (winner agreement + score spread) instead of accuracy."""
    print(f"\n--- {label} ({engine_runner.__name__}, {seeds} seeds/fixture) ---")
    acc_sum, acc_n = 0.0, 0
    for name, home, away, actual in fixtures_with_teams:
        outcomes = Counter()
        margins = []
        t0 = time.perf_counter()
        for i in range(seeds):
            seed = hash((name, i)) & 0xFFFFFFFF
            winner, hs, as_ = engine_runner(home, away, seed)
            outcomes[winner] += 1
            margins.append(hs - as_)
        elapsed = time.perf_counter() - t0
        n_distinct = len(outcomes)
        top_winner, top_votes = outcomes.most_common(1)[0]
        agree_pct = 100 * top_votes / seeds
        if actual is not None:
            hit_rate = 100 * outcomes.get(actual, 0) / seeds
            acc_sum += hit_rate
            acc_n += 1
            print(f"  [{name}] real={actual}, outcomes={dict(outcomes)}, "
                  f"accuracy={hit_rate:.0f}%, margins={margins} ({elapsed:.1f}s)")
        else:
            print(f"  [{name}] NO GROUND TRUTH - outcomes={dict(outcomes)}, "
                  f"winner-agreement={agree_pct:.0f}% ({n_distinct} distinct outcome(s)), "
                  f"margins={margins} ({elapsed:.1f}s)")
    if acc_n:
        print(f"  => {label} mean accuracy: {acc_sum/acc_n:.1f}% over {acc_n} fixture(s)")


def main():
    print("=== TIER 2: 2022+ real box-score stats (ground truth available) ===")
    all_fixtures, unions = collect_national_fixtures()
    years_needed = {f[0] for f in all_fixtures}
    print(f"Building real national squads for {sorted(years_needed)}...")
    teams = build_national_teams(unions, years_needed)
    runnable = [f for f in all_fixtures if (f[0], f[1]) in teams and (f[0], f[2]) in teams]
    # Pick 3 real, varied fixtures: different years/unions, deterministic selection
    # (evenly spaced through the runnable list, same "keep multi-year/union
    # coverage" reasoning as calibrate_spatial_ratings_full.py's STRIDE).
    picks = [runnable[0], runnable[len(runnable)//2], runnable[-1]]
    tier2_fixtures = []
    for year, home, away, hs, as_ in picks:
        tier2_fixtures.append((f"{year} {home} v {away}", teams[(year, home)], teams[(year, away)],
                                real_winner(hs, as_)))
        print(f"  picked: {year} {home} v {away} (real score {hs:.0f}-{as_:.0f})")

    accuracy_check("Tier 2 / Old Engine", tier2_fixtures, run_old, OLD_SEEDS)
    accuracy_check("Tier 2 / Spatial Engine", tier2_fixtures, run_spatial, SPATIAL_SEEDS_TIER2)

    print("\n=== TIER 1: Rugby08 stats (Legends, no ground truth) ===")
    legends_pool = get_all_legends()
    dreamteam_pool = []
    for year in available_dream_team_years():
        dreamteam_pool.extend(get_dream_team_pool(year))
    dreamteam_pool = dedupe_by_name(dreamteam_pool)
    home = auto_draft_team("Hall of Fame Legends", legends_pool, short_code="LEG")
    away = auto_draft_team(DREAM_TEAM_DEFAULT_NAME, dreamteam_pool, short_code="WRD")
    tier1_fixtures = [("Legends v Dream Team", home, away, None)]
    print(f"  picked: Legends ({len(legends_pool)}-player pool, rugby08/EA-rated) "
          f"v Dream Team ({len(dreamteam_pool)}-player pool)")

    accuracy_check("Tier 1 / Old Engine", tier1_fixtures, run_old, OLD_SEEDS)
    accuracy_check("Tier 1 / Spatial Engine", tier1_fixtures, run_spatial, SPATIAL_SEEDS_TIER13)

    print("\n=== TIER 3: Wikipedia-only stats (HKG/ZIM, no ground truth) ===")
    hkg_pool = build_union_pool_2026("HKG")
    zim_pool = build_union_pool_2026("ZIM")
    hkg_lineup, zim_lineup = auto_draft_lineup(hkg_pool), auto_draft_lineup(zim_pool)
    hkg = Team(name="Hong Kong", short_code="HKG", lineup=hkg_lineup)
    zim = Team(name="Zimbabwe", short_code="ZIM", lineup=zim_lineup)
    tier3_fixtures = [("Hong Kong v Zimbabwe", hkg, zim, None)]
    print(f"  picked: Hong Kong ({len(hkg_pool)}-player pool, Wikipedia-only) "
          f"v Zimbabwe ({len(zim_pool)}-player pool, Wikipedia-only)")

    accuracy_check("Tier 3 / Old Engine", tier3_fixtures, run_old, OLD_SEEDS)
    accuracy_check("Tier 3 / Spatial Engine", tier3_fixtures, run_spatial, SPATIAL_SEEDS_TIER13)

    print("\nDone.")


if __name__ == "__main__":
    main()
