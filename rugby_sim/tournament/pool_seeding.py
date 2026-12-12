"""Pool-based qualification helpers shared by the real-world competitions
that replace a single combined table with several real pools (Champions/
Challenge Cup, Rugby Europe Championship) - split out of `tournament.py` so
`club_leagues.py`/`international_cups.py` can both use them without a
circular import back into `tournament.py` itself."""

from __future__ import annotations

from typing import Dict, List, Optional

from .real_fixtures import RealFixture
from .standings import Standings


def _detect_two_pools(fixtures: List[RealFixture], tournament_key: str, season: str) -> Dict[str, set]:
    """Recovers real pool membership from a pool-stage-only fixture list
    structurally, for a competition whose real pool groupings change season
    to season (so they can't be hardcoded like `nations_championship`'s
    fixed `NORTH_POOL`/`SOUTH_POOL`) and aren't recorded anywhere in this
    dataset. Relies on a confirmed-live property of the real fixture data:
    every pool-stage fixture is intra-pool only (no cross-pool match is
    ever present in the recovered rows), so the two real pools are exactly
    the two connected components of the "who played whom" graph. Raises
    loudly rather than guessing if the data doesn't actually split into
    exactly two components (e.g. a genuinely incomplete fixture recovery
    for that season) - silently assuming a pool split that isn't really
    there would be worse than refusing."""
    adjacency: Dict[str, set] = {}
    for fx in fixtures:
        adjacency.setdefault(fx.home, set()).add(fx.away)
        adjacency.setdefault(fx.away, set()).add(fx.home)

    unvisited = set(adjacency)
    components: List[set] = []
    while unvisited:
        start = next(iter(unvisited))
        stack = [start]
        component = set()
        while stack:
            team = stack.pop()
            if team in component:
                continue
            component.add(team)
            stack.extend(adjacency[team] - component)
        components.append(component)
        unvisited -= component

    if len(components) != 2:
        raise ValueError(
            f"Expected '{tournament_key}' {season} to split into exactly 2 real pools from its "
            f"fixture graph, found {len(components)} - the fixture recovery for this season may "
            f"be incomplete (missing/extra fixtures would break this structural pool detection)."
        )
    return {f"Pool {chr(65 + i)}": component for i, component in enumerate(
        sorted(components, key=lambda c: sorted(c)[0])
    )}


def _european_cup_tiered_seeding(
    pool_standings: Dict[str, Standings], quota_per_pool: int, total_needed: Optional[int] = None,
) -> List[str]:
    """Real European cup qualification (confirmed live, Champions Cup's
    2-pool-of-12 era, its 4-pool-of-6 era, AND Challenge Cup's own 3
    distinct eras): a GUARANTEED quota qualifies from EACH pool - never "the
    best N clubs by one combined cross-pool ranking", which is the bug this
    replaces (a flat single table ranks clubs from unequal-strength,
    unequal-opponent pools against each other, and could easily let one
    strong pool supply more than its real quota while shutting out a
    genuine group winner from a weaker pool).

    Seed order within the guaranteed qualifiers follows the real finish-TIER
    rule, confirmed explicit for Champions Cup's 4-pool era ("all 4 pool
    winners = seeds 1-4, all 4 runners-up = seeds 5-8, ..."): every pool's
    Nth-place finisher is grouped into tier N together (ties within a tier
    broken by that team's own league points, highest first) - so seed order
    is tier-by-tier, not pool-by-pool.

    `total_needed` (Challenge Cup only - omit/leave `None` for Champions
    Cup, where the guaranteed quota already sums to the real bracket size
    exactly): Challenge Cup's real Round-of-16 field is PARTLY filled by
    Champions Cup's own pool-stage near-misses, a cross-competition link
    this project can't model (see `challenge_cup_pools.py`'s own docstring
    for why) - so once every pool's guaranteed quota is exhausted, this
    keeps pulling the next-best remaining tier (across every pool, by
    points) until `total_needed` is reached, standing in for those real
    cross-competition entrants with this competition's own next-best
    finishers instead."""
    seeded: List[str] = []
    tier = 0
    target = total_needed if total_needed is not None else quota_per_pool * len(pool_standings)
    while len(seeded) < target:
        tier_rows = [
            standings.table()[tier]
            for standings in pool_standings.values()
            if len(standings.table()) > tier
        ]
        if not tier_rows:
            break
        tier_rows.sort(key=lambda row: row.table_points, reverse=True)
        if tier < quota_per_pool:
            seeded.extend(row.team for row in tier_rows)
        else:
            seeded.extend(row.team for row in tier_rows[: target - len(seeded)])
        tier += 1
    return seeded
