"""Abnormal-score sanity check for the spatial engine, across several real
matchup TYPES - not a win-rate accuracy check (see
`calibrate_spatial_ratings.py`/`calibrate_spatial_ratings_full.py` for that),
but a direct "does this engine ever produce an unrealistic scoreline" check.

Matchup types sampled, each with real squads (never invented):
- rich-rich: England vs France (both real, fully-rated 2024 national squads)
- rich-poor: England vs Hall of Fame Legends (the asymmetric-data case)
- poor-poor: Hall of Fame Legends vs the 2026 World Rugby Dream Team (the
  canonical blowout matchup this project already investigated and partially
  fixed via a damped attribute backfill - see `rugby_sim/data/legends.py`)
- club-club: Leicester Tigers vs Saracens (both real 2024 Premiership squads)

"Abnormal" ceiling, per this project's own prior calibration work on the
Legends/Dream-Team matchup (see that file's backfill-damping comments): a
realistic worst-case elite-union blowout tops out around a 60-70 total and a
40-50 margin; this script flags anything at or beyond 90 points either side,
or beyond 70 margin, as abnormal - clearly past what the project's own
research called a plausible "worst realistic" result, not just a strict
boundary nudge.

Run: `PYTHONPATH=. python scripts/spatial_abnormal_score_check.py`
"""

from __future__ import annotations

import time
from collections import defaultdict

from rugby_sim.data.legends import get_all_legends
from rugby_sim.data.dream_team import DREAM_TEAM_DEFAULT_NAME, available_dream_team_years, get_dream_team_pool
from rugby_sim.data.sources.auto_draft import auto_draft_lineup, auto_draft_team
from rugby_sim.data.sources.club_pool_builder import build_club_pool
from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.engine.spatial.constants import SIM_DT
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.team import Team

SEEDS_PER_TYPE = 8
FULL_MATCH_SECONDS = 4800.0
ABNORMAL_SIDE_SCORE = 90   # either side reaching this is flagged
ABNORMAL_MARGIN = 70       # a margin at/beyond this is flagged


def _dedupe(players):
    seen = set()
    out = []
    for p in players:
        key = p.name.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out


def build_matchups() -> dict:
    print("Building real squads for each matchup type...")

    eng_pool = build_union_pool("ENG", season="2024")
    fra_pool = build_union_pool("FRA", season="2024")
    england = Team(name="England", short_code="ENG", lineup=auto_draft_lineup(eng_pool))
    france = Team(name="France", short_code="FRA", lineup=auto_draft_lineup(fra_pool))

    legends_pool = get_all_legends()
    legends = auto_draft_team("Hall of Fame Legends", legends_pool, short_code="LEG")

    dreamteam_pool = []
    for year in available_dream_team_years():
        dreamteam_pool.extend(get_dream_team_pool(year))
    dreamteam_pool = _dedupe(dreamteam_pool)
    dreamteam = auto_draft_team(DREAM_TEAM_DEFAULT_NAME, dreamteam_pool, short_code="WRD")

    leicester_pool = build_club_pool("LEI", season="2024")
    saracens_pool = build_club_pool("SAR", season="2024")
    leicester = auto_draft_team("Leicester Tigers", leicester_pool, short_code="LEI")
    saracens = auto_draft_team("Saracens", saracens_pool, short_code="SAR")

    return {
        "rich-rich (England vs France)": (england, france),
        "rich-poor (England vs Legends)": (england, legends),
        "poor-poor (Legends vs Dream Team)": (legends, dreamteam),
        "club-club (Leicester vs Saracens)": (leicester, saracens),
    }


def run_match(home: Team, away: Team, seed: int) -> tuple[float, float]:
    sim = SpatialSimulation(home, away, seed=seed)
    ticks = int(round(FULL_MATCH_SECONDS / SIM_DT))
    for _ in range(ticks):
        sim.step()
    return sim.state.score_home, sim.state.score_away


def main() -> None:
    matchups = build_matchups()
    print(f"\nRunning {SEEDS_PER_TYPE} seeds per matchup type "
          f"({len(matchups)} types, {SEEDS_PER_TYPE * len(matchups)} matches total)...\n")

    abnormal_by_type: dict = defaultdict(list)
    all_scores_by_type: dict = defaultdict(list)
    t_start = time.perf_counter()

    for label, (home, away) in matchups.items():
        print(f"--- {label} ---", flush=True)
        for i in range(SEEDS_PER_TYPE):
            seed = hash((label, i)) & 0xFFFFFFFF
            t0 = time.perf_counter()
            hs, as_ = run_match(home, away, seed)
            dt = time.perf_counter() - t0
            margin = abs(hs - as_)
            is_abnormal = hs >= ABNORMAL_SIDE_SCORE or as_ >= ABNORMAL_SIDE_SCORE or margin >= ABNORMAL_MARGIN
            all_scores_by_type[label].append((hs, as_))
            flag = ""
            if is_abnormal:
                abnormal_by_type[label].append((hs, as_, margin))
                flag = "  <-- ABNORMAL"
            print(f"  seed {i}: {hs:.0f}-{as_:.0f} (margin {margin:.0f}, {dt:.1f}s){flag}", flush=True)

    total_matches = SEEDS_PER_TYPE * len(matchups)
    total_abnormal = sum(len(v) for v in abnormal_by_type.values())
    print(f"\n=== Abnormal-score check summary ({total_matches} matches, "
          f"{(time.perf_counter() - t_start) / 60:.1f} min total) ===")
    for label, scores in all_scores_by_type.items():
        n_abnormal = len(abnormal_by_type.get(label, []))
        max_total = max(hs + as_ for hs, as_ in scores)
        max_margin = max(abs(hs - as_) for hs, as_ in scores)
        print(f"  {label}: {n_abnormal}/{len(scores)} abnormal "
              f"(ceiling: >={ABNORMAL_SIDE_SCORE} a side or >={ABNORMAL_MARGIN} margin), "
              f"max total this run={max_total:.0f}, max margin this run={max_margin:.0f}")
        if abnormal_by_type.get(label):
            for hs, as_, margin in abnormal_by_type[label]:
                print(f"      abnormal scoreline: {hs:.0f}-{as_:.0f} (margin {margin:.0f})")
    print(f"\nTotal abnormal matches across all types: {total_abnormal}/{total_matches}")


if __name__ == "__main__":
    main()
