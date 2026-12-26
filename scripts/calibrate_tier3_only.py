"""Tier 3 only (Wikipedia-only stats, HKG/ZIM) - re-run after fixing the
build_union_pool -> build_union_pool_2026 pool-builder entry point for
wiki_only_nation unions. See calibrate_by_data_source.py for full context;
tiers 1 and 2 already completed successfully there."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calibrate_by_data_source import (
    OLD_SEEDS, SPATIAL_SEEDS_TIER13, accuracy_check, run_old, run_spatial,
)

from rugby_sim.data.sources.auto_draft import auto_draft_lineup
from rugby_sim.data.sources.pool_builder import build_union_pool_2026
from rugby_sim.models.team import Team


def main():
    print("=== TIER 3: Wikipedia-only stats (HKG/ZIM, no ground truth) ===")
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
