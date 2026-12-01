"""World Rugby Men's 15s Dream Team of the Year - a real, curated,
official best-XV selection, distinct from the much older (since 2001)
"World Rugby Player of the Year" award. The annual Dream Team itself is a
newer award - the earliest verified, sourced squad found (Wikipedia,
"World Rugby Awards") is 2021; this module only carries years that were
directly verified against a real source (not guessed/interpolated).

Scope, per the user's own explicit request: selectable ONLY in Friendly,
Draft, and Custom Tournament modes - never in Tournament/Season mode. This
is a real honour, but not a real competing union with a real schedule or
ranking, so it stays out of the modes that simulate an actual competition.
See `webapp.py`'s `/api/dream_team/*` endpoints and `rugby_sim/web/app.js`'s
`TeamBuilder` (`allowDreamTeam` option) for where that scoping lives.

Every named player here is a current, capped international, so real
rugbydata-derived attributes should resolve for nearly all of them via the
same cross-reference chain `wikipedia_squad._cross_reference_attributes`
already uses for a current-season pool - this is NOT an archetype-only
roster like `legends.py`'s pre-2018 Hall of Famers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .sources.pool_builder import _global_reference_peer_proxies
from .sources.wikipedia_squad import _archetype_attributes, _cross_reference_attributes
from ..models.player import Player
from ..models.position import Position


@dataclass(frozen=True)
class DreamTeamEntry:
    jersey: int
    name: str
    nation: str
    position: Position


# Verified directly from World Rugby's own official announcement graphic
# ("Men's 15s Dream Team of the Year 2026") - not scraped, the real image
# was supplied directly. Jersey numbers follow the real, standard rugby
# positional numbering (1-15) the graphic itself uses.
DREAM_TEAM_2026: List[DreamTeamEntry] = [
    DreamTeamEntry(1, "Ox Nché", "South Africa", Position.LOOSEHEAD_PROP),
    DreamTeamEntry(2, "Malcolm Marx", "South Africa", Position.HOOKER),
    DreamTeamEntry(3, "Wilco Louw", "South Africa", Position.TIGHTHEAD_PROP),
    DreamTeamEntry(4, "Florian Verhaeghe", "France", Position.LOCK_1),
    DreamTeamEntry(5, "Ruan Nortjé", "South Africa", Position.LOCK_2),
    DreamTeamEntry(6, "Pieter-Steph du Toit", "South Africa", Position.BLINDSIDE_FLANKER),
    DreamTeamEntry(7, "Peter Lakai", "New Zealand", Position.OPENSIDE_FLANKER),
    DreamTeamEntry(8, "Ben Earl", "England", Position.NUMBER_8),
    DreamTeamEntry(9, "Antoine Dupont", "France", Position.SCRUM_HALF),
    DreamTeamEntry(10, "Matthieu Jalibert", "France", Position.FLY_HALF),
    DreamTeamEntry(11, "Louis Bielle-Biarrey", "France", Position.LEFT_WING),
    DreamTeamEntry(12, "Jordie Barrett", "New Zealand", Position.INSIDE_CENTRE),
    DreamTeamEntry(13, "Jesse Kriel", "South Africa", Position.OUTSIDE_CENTRE),
    DreamTeamEntry(14, "Will Jordan", "New Zealand", Position.RIGHT_WING),
    DreamTeamEntry(15, "Thomas Ramos", "France", Position.FULLBACK),
]

DREAM_TEAM_SQUADS: Dict[int, List[DreamTeamEntry]] = {
    2026: DREAM_TEAM_2026,
}

DREAM_TEAM_DEFAULT_NAME = "World Rugby Dream Team"

_CACHE: Dict[int, List[Player]] = {}


def available_dream_team_years() -> List[int]:
    return sorted(DREAM_TEAM_SQUADS.keys())


def get_dream_team_pool(year: int) -> List[Player]:
    """Builds the real 15 (+ any future bench) for `year`'s Dream Team,
    cross-referencing each real name against the same rugbydata-backed
    registry a current-season union pool already uses - never an invented
    rating, and never a position-archetype placeholder unless that lookup
    genuinely finds nothing (same honesty ladder every other real-player
    pool in this project already follows)."""
    if year in _CACHE:
        return _CACHE[year]
    entries = DREAM_TEAM_SQUADS.get(year)
    if not entries:
        raise ValueError(f"No World Rugby Dream Team data for {year}")

    peer_proxies_by_position = _global_reference_peer_proxies("2026")
    pool: List[Player] = []
    for e in entries:
        attrs, source = _cross_reference_attributes(
            e.name, peer_proxies=peer_proxies_by_position.get(e.position),
            position=e.position, nation=e.nation,
        )
        if attrs is None:
            attrs = _archetype_attributes(e.position)
            source = "wikipedia_archetype"
        pool.append(Player(
            name=e.name,
            nation=e.nation,
            natural_position=e.position,
            attributes=attrs,
            era=f"'{str(year)[-2:]}",
            notes=f"World Rugby Men's 15s Dream Team of the Year {year}.",
            data_source=source,
        ))
    _CACHE[year] = pool
    return pool
