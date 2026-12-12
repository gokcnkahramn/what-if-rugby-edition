"""Real, official European Rugby Champions Cup pool-stage draws, hardcoded
per season (`season` = the year the season STARTS, e.g. "2023" = the real
2023-24 season) - same convention `pool_builder.py` already uses for real
World Cup pool draws, needed here because (confirmed live) this
competition's seeded cross-league draw makes its real pool membership
structurally UNRECOVERABLE from fixture data alone: unlike Rugby Europe
Championship/Pacific Nations Cup (where every pool-stage fixture is
provably intra-pool only, so the pools are just the connected components of
the "who played whom" graph), Champions Cup's real draw rule (no two
same-league-same-tier clubs share a pool) deliberately interconnects clubs
across pools enough that several seasons' real fixture graphs come back as
ONE single 24-team connected component with no separable structure at all
(confirmed live for seasons 2021/2022/2024 specifically).

Every club name below is this project's own `club_registry.CLUB_REGISTRY`
spelling (confirmed to match exactly, reconciling the Wikipedia-sourced
names this data was researched from, e.g. "La Rochelle" -> "Stade
Rochelais", "Clermont" -> "ASM Clermont Auvergne", "Toulouse" -> "Stade
Toulousain") - every single club in every pool below IS a club this project
already tracks (full squad data, no gaps), confirmed live, unlike Challenge
Cup's real pools (see `challenge_cup_pools.py`'s own docstring for why that
one's coverage is NOT complete).

Sources (Wikipedia, read live): "20XX-YY European Rugby Champions Cup pool
stage" for each season listed below.

Format eras (confirmed live): 2021/2022 ("2021-22"/"2022-23" seasons) ran 2
pools of 12, top 8 of each advancing to a 16-team knockout; 2023 onward
("2023-24" season and later) runs 4 pools of 6, top 4 of each advancing to
the same 16-team knockout shape. Both eras produce the same 16-qualifier
bracket size, just reached via a different pool count/size - `QUALIFY_PER_POOL`
below records each season's actual per-pool quota.
"""

from __future__ import annotations

from typing import Dict, List

CHAMPIONS_CUP_POOLS: Dict[str, Dict[str, List[str]]] = {
    "2021": {
        "Pool A": [
            "Racing 92", "Ulster Rugby", "Stade Rochelais", "Leinster Rugby",
            "Sale Sharks", "Exeter Chiefs", "Montpellier Herault Rugby", "ASM Clermont Auvergne",
            "Glasgow Warriors", "Northampton Saints", "Bath Rugby", "Ospreys",
        ],
        "Pool B": [
            "Leicester Tigers", "Harlequins", "Munster Rugby", "Bristol Bears",
            "Connacht Rugby", "Bordeaux Begles", "Stade Toulousain", "Stade Francais",
            "Cardiff Rugby", "Wasps RFC", "Castres Olympique", "Scarlets",
        ],
    },
    "2022": {
        "Pool A": [
            "Leinster Rugby", "Exeter Chiefs", "Sharks", "Saracens",
            "Edinburgh Rugby", "Harlequins", "Bulls", "Gloucester Rugby",
            "Lyon OU", "Racing 92", "Bordeaux Begles", "Castres Olympique",
        ],
        "Pool B": [
            "Stade Rochelais", "Stade Toulousain", "Stormers", "Leicester Tigers",
            "Ospreys", "Munster Rugby", "Montpellier Herault Rugby", "Ulster Rugby",
            "ASM Clermont Auvergne", "Sale Sharks", "London Irish", "Northampton Saints",
        ],
    },
    "2023": {
        "Pool A": ["Bordeaux Begles", "Bulls", "Lyon OU", "Saracens", "Connacht Rugby", "Bristol Bears"],
        "Pool B": ["Stade Toulousain", "Harlequins", "Bath Rugby", "Racing 92", "Ulster Rugby", "Cardiff Rugby"],
        "Pool C": ["Northampton Saints", "Exeter Chiefs", "Glasgow Warriors", "Munster Rugby", "Aviron Bayonnais", "RC Toulon"],
        "Pool D": ["Leinster Rugby", "Stormers", "Stade Rochelais", "Leicester Tigers", "Sale Sharks", "Stade Francais"],
    },
    "2024": {
        "Pool 1": ["Bordeaux Begles", "Stade Toulousain", "Leicester Tigers", "Ulster Rugby", "Sharks", "Exeter Chiefs"],
        "Pool 2": ["Leinster Rugby", "Stade Rochelais", "Benetton Rugby", "ASM Clermont Auvergne", "Bath Rugby", "Bristol Bears"],
        "Pool 3": ["Northampton Saints", "Castres Olympique", "Munster Rugby", "Saracens", "Bulls", "Stade Francais"],
        "Pool 4": ["RC Toulon", "Glasgow Warriors", "Sale Sharks", "Harlequins", "Racing 92", "Stormers"],
    },
    "2025": {
        "Pool 1": ["Glasgow Warriors", "Stade Toulousain", "Sale Sharks", "Saracens", "Sharks", "ASM Clermont Auvergne"],
        "Pool 2": ["Bath Rugby", "RC Toulon", "Castres Olympique", "Edinburgh Rugby", "Munster Rugby", "Gloucester Rugby"],
        "Pool 3": ["Leinster Rugby", "Harlequins", "Stormers", "Leicester Tigers", "Stade Rochelais", "Aviron Bayonnais"],
        "Pool 4": ["Bordeaux Begles", "Northampton Saints", "Bristol Bears", "Bulls", "Section Paloise", "Scarlets"],
    },
}

#: Real per-pool qualification quota for that season's knockout stage - see
#: module docstring for the 2-pool-of-12/top-8 vs 4-pool-of-6/top-4 eras.
QUALIFY_PER_POOL: Dict[str, int] = {
    "2021": 8, "2022": 8, "2023": 4, "2024": 4, "2025": 4,
}
