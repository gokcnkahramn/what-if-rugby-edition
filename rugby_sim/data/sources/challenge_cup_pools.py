"""Real, official EPCR Challenge Cup pool-stage draws, hardcoded per season
(`season` = the year the season STARTS, e.g. "2023" = the real 2023-24
season) - same convention as `champions_cup_pools.py` (read that module's
own docstring for why structural pool recovery doesn't work for either
European cup).

Challenge Cup's real format is NOT simply a smaller mirror of Champions
Cup's: its own pool count/size changes independently each era (3 pools of
5 in 2021-22, 2 uneven pools of 10/8 in 2022-23, 3 pools of 6 from 2023-24
onward - confirmed live, season by season, below), and - unlike Champions
Cup - its real knockout stage draws SOME of its Round-of-16 field directly
from Champions Cup's own pool-stage 5th/9th/10th/11th-placed finishers
(the two cups' real formats are explicitly linked: a club that just misses
Champions Cup qualification drops into the Challenge Cup knockout instead
of being eliminated outright). That cross-competition link is NOT modeled
here - this project runs each competition as its own independent
`Tournament`, with no mechanism for one competition's simulated result to
feed into a separate, independently-simulated run of the other. Modeling it
for real would need a structural change (coupling two Tournament runs
together), which is out of scope for this pass.

Approximation used instead (documented honestly, not hidden): `QUALIFY_PER_
POOL` records each season's own GUARANTEED direct quota per pool (always
accurate to the real rule); any remaining Round-of-16 slots needed to reach
the real total bracket size (always 16, every era) are filled by this
competition's OWN next-best pool finishers across every pool (ranked by
league points), standing in for the real Champions-Cup-sourced teams this
project can't actually simulate together. This means Round-of-16 features
one of this project's OWN simulated Challenge Cup pool runners-up/thirds
instead of the real cross-competition entrant, but every other part of the
real structure (pool membership, guaranteed quota, pairing/seeding rule,
knockout bracket size) is faithful.

Club names below use this project's own `club_registry.CLUB_REGISTRY`
spelling - confirmed to match exactly (reconciling Wikipedia-sourced names
this data was researched from, e.g. "Pau" -> "Section Paloise", "Toulon" ->
"RC Toulon", "Newcastle Falcons"/"Newcastle Red Bulls" -> this project's one
registered spelling "Newcastle Red Bulls" regardless of the season's own
real sponsor-name era). 3 real participants (Cheetahs, Biarritz Olympique,
Black Lion) needed a brand new `ClubEntry` added to `club_registry.py`
specifically for this fix - confirmed live they have real, usable rugbydata
player rosters, so no Wikipedia-fallback squad gap, unlike several Tier 2
unions.

Sources (Wikipedia, read live): "20XX-YY EPCR Challenge Cup pool stage" (or
the competition's own season page where no separate pool-stage page
exists) for each season listed below.
"""

from __future__ import annotations

from typing import Dict, List

CHALLENGE_CUP_POOLS: Dict[str, Dict[str, List[str]]] = {
    "2021": {
        "Pool A": ["RC Toulon", "Newcastle Red Bulls", "Biarritz Olympique", "Worcester Warriors", "Zebre Parma"],
        "Pool B": ["Lyon OU", "Gloucester Rugby", "Benetton Rugby", "USA Perpignan", "Dragons RFC"],
        "Pool C": ["Edinburgh Rugby", "London Irish", "Saracens", "Brive", "Section Paloise"],
    },
    "2022": {
        "Pool A": [
            "RC Toulon", "Glasgow Warriors", "Cardiff Rugby", "Bristol Bears", "Connacht Rugby",
            "Brive", "Newcastle Red Bulls", "Bath Rugby", "USA Perpignan", "Zebre Parma",
        ],
        "Pool B": [
            "Scarlets", "Benetton Rugby", "Lions", "Stade Francais", "Dragons RFC",
            "Cheetahs", "Section Paloise", "Aviron Bayonnais",
        ],
    },
    "2023": {
        "Pool 1": ["Sharks", "Section Paloise", "Cheetahs", "Zebre Parma", "Dragons RFC", "Oyonnax"],
        "Pool 2": ["Benetton Rugby", "Montpellier Herault Rugby", "Ospreys", "Lions", "Newcastle Red Bulls", "USA Perpignan"],
        "Pool 3": ["Gloucester Rugby", "ASM Clermont Auvergne", "Edinburgh Rugby", "Castres Olympique", "Black Lion", "Scarlets"],
    },
    "2024": {
        "Pool 1": ["Connacht Rugby", "Lyon OU", "USA Perpignan", "Cardiff Rugby", "Cheetahs", "Zebre Parma"],
        "Pool 2": ["Montpellier Herault Rugby", "Ospreys", "Section Paloise", "Lions", "Dragons RFC", "Newcastle Red Bulls"],
        "Pool 3": ["Edinburgh Rugby", "Aviron Bayonnais", "Scarlets", "Gloucester Rugby", "Vannes", "Black Lion"],
    },
    "2025": {
        "Pool 1": ["Montpellier Herault Rugby", "Zebre Parma", "Connacht Rugby", "Ospreys", "Black Lion", "US Montauban"],
        "Pool 2": ["Benetton Rugby", "Newcastle Red Bulls", "Dragons RFC", "USA Perpignan", "Lions", "Lyon OU"],
        "Pool 3": ["Ulster Rugby", "Stade Francais", "Exeter Chiefs", "Cardiff Rugby", "Racing 92", "Cheetahs"],
    },
}

#: Real, guaranteed per-pool qualification quota for that season (see module
#: docstring for the remaining slots, filled by this competition's own
#: next-best finishers rather than the real Champions-Cup-sourced entrants).
QUALIFY_PER_POOL: Dict[str, int] = {
    "2021": 3, "2022": 6, "2023": 4, "2024": 4, "2025": 4,
}

#: Real total Round-of-16 bracket size - the same every season (confirmed
#: live), even though the pool count/size/quota that feeds it varies by era.
BRACKET_SIZE = 16
