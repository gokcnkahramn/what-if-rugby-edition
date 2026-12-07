"""Registry of domestic CLUB player pools (Premiership, Top 14, URC, Super
Rugby Pacific) - the club equivalent of `rugby_sim/data/national_teams/`'s
`POOLS`.

Unlike the national-team package, no per-club module/special-casing is
needed here (no Barbarians-style manual fallback, no wiki-only exception -
every club in `club_registry.CLUB_REGISTRY` has a real `dataset_team_id`,
confirmed live when that registry was built), so `CLUB_POOLS` is built
directly from the registry instead of one hand-written file per club - same
"single source of truth, no boilerplate per entry" spirit as the auto-
discovery convention `national_teams/__init__.py` uses, just without the
need for per-file overrides.

`CLUB_POOLS[code]` is a zero-arg callable (like `POOLS[code]`), calling it
triggers (and disk-caches) the real data pull the first time.
"""

from __future__ import annotations

from functools import partial
from typing import Callable, Dict, List

from ...models.player import Player
from ..sources.club_pool_builder import build_club_pool
from ..sources.club_registry import CLUB_REGISTRY

CLUB_POOLS: Dict[str, Callable[[], List[Player]]] = {
    entry.code: partial(build_club_pool, entry.code) for entry in CLUB_REGISTRY
}

__all__ = ["CLUB_POOLS"]
