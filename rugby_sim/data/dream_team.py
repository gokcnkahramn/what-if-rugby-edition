"""World Rugby Men's 15s Dream Team of the Year - a real, curated,
official best-XV selection, distinct from the much older (since 2001)
"World Rugby Player of the Year" award. The annual Dream Team itself is a
newer award - the earliest verified, sourced squad found (Wikipedia,
"World Rugby Awards") is 2021; this module only carries years that were
directly verified against a real source (not guessed/interpolated).

Scope, per the user's own explicit request: selectable as a real team in
Friendly, Draft, and Custom Tournament modes, and mixable into Season
mode's own squad-draft pool (never into Tournament mode's actual
competing-union slots) - a real honour, not a real competing union with
its own schedule/ranking, so it never plays as a "nation" in a simulated
real competition. See `webapp.py`'s `/api/dream_team/*` endpoints and
`rugby_sim/web/app.js`'s `TeamBuilder` (`allowDreamTeam` option) for where
that scoping lives.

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

# 2023, 2024, 2025 - supplied directly by the user (the real published
# roster, same "a real source handed to us directly" convention 2026's own
# announcement image already used), not independently re-verified against
# Wikipedia by this session - the 2024/2025 names match this project's
# EARLIER summary-derived research closely, which is reassuring but not a
# substitute for a direct read; flagged here honestly rather than silently
# treated as equally certain as the 2021/2022/2026 entries below.
DREAM_TEAM_2023: List[DreamTeamEntry] = [
    DreamTeamEntry(1, "Cyril Baille", "France", Position.LOOSEHEAD_PROP),
    DreamTeamEntry(2, "Dan Sheehan", "Ireland", Position.HOOKER),
    DreamTeamEntry(3, "Tadhg Furlong", "Ireland", Position.TIGHTHEAD_PROP),
    DreamTeamEntry(4, "Eben Etzebeth", "South Africa", Position.LOCK_1),
    DreamTeamEntry(5, "Scott Barrett", "New Zealand", Position.LOCK_2),
    DreamTeamEntry(6, "Caelan Doris", "Ireland", Position.BLINDSIDE_FLANKER),
    DreamTeamEntry(7, "Charles Ollivon", "France", Position.OPENSIDE_FLANKER),
    DreamTeamEntry(8, "Ardie Savea", "New Zealand", Position.NUMBER_8),
    DreamTeamEntry(9, "Antoine Dupont", "France", Position.SCRUM_HALF),
    DreamTeamEntry(10, "Richie Mo'unga", "New Zealand", Position.FLY_HALF),
    DreamTeamEntry(11, "Will Jordan", "New Zealand", Position.LEFT_WING),
    DreamTeamEntry(12, "Bundee Aki", "Ireland", Position.INSIDE_CENTRE),
    DreamTeamEntry(13, "Garry Ringrose", "Ireland", Position.OUTSIDE_CENTRE),
    DreamTeamEntry(14, "Damian Penaud", "France", Position.RIGHT_WING),
    DreamTeamEntry(15, "Thomas Ramos", "France", Position.FULLBACK),
]

DREAM_TEAM_2024: List[DreamTeamEntry] = [
    DreamTeamEntry(1, "Ox Nche", "South Africa", Position.LOOSEHEAD_PROP),
    DreamTeamEntry(2, "Malcolm Marx", "South Africa", Position.HOOKER),
    DreamTeamEntry(3, "Tyrel Lomax", "New Zealand", Position.TIGHTHEAD_PROP),
    DreamTeamEntry(4, "Eben Etzebeth", "South Africa", Position.LOCK_1),
    DreamTeamEntry(5, "Tadhg Beirne", "Ireland", Position.LOCK_2),
    DreamTeamEntry(6, "Pablo Matera", "Argentina", Position.BLINDSIDE_FLANKER),
    DreamTeamEntry(7, "Pieter-Steph du Toit", "South Africa", Position.OPENSIDE_FLANKER),
    DreamTeamEntry(8, "Caelan Doris", "Ireland", Position.NUMBER_8),
    DreamTeamEntry(9, "Jamison Gibson-Park", "Ireland", Position.SCRUM_HALF),
    DreamTeamEntry(10, "Damian McKenzie", "New Zealand", Position.FLY_HALF),
    DreamTeamEntry(11, "James Lowe", "Ireland", Position.LEFT_WING),
    DreamTeamEntry(12, "Damian de Allende", "South Africa", Position.INSIDE_CENTRE),
    DreamTeamEntry(13, "Jesse Kriel", "South Africa", Position.OUTSIDE_CENTRE),
    DreamTeamEntry(14, "Cheslin Kolbe", "South Africa", Position.RIGHT_WING),
    DreamTeamEntry(15, "Will Jordan", "New Zealand", Position.FULLBACK),
]

DREAM_TEAM_2025: List[DreamTeamEntry] = [
    DreamTeamEntry(1, "Ox Nché", "South Africa", Position.LOOSEHEAD_PROP),
    DreamTeamEntry(2, "Malcolm Marx", "South Africa", Position.HOOKER),
    DreamTeamEntry(3, "Thomas du Toit", "South Africa", Position.TIGHTHEAD_PROP),
    DreamTeamEntry(4, "Maro Itoje", "England", Position.LOCK_1),
    DreamTeamEntry(5, "Tadhg Beirne", "Ireland", Position.LOCK_2),
    DreamTeamEntry(6, "Pieter-Steph du Toit", "South Africa", Position.BLINDSIDE_FLANKER),
    DreamTeamEntry(7, "Tom Curry", "England", Position.OPENSIDE_FLANKER),
    DreamTeamEntry(8, "Harry Wilson", "Australia", Position.NUMBER_8),
    DreamTeamEntry(9, "Cam Roigard", "New Zealand", Position.SCRUM_HALF),
    DreamTeamEntry(10, "Sacha Feinberg-Mngomezulu", "South Africa", Position.FLY_HALF),
    DreamTeamEntry(11, "Louis Bielle-Biarrey", "France", Position.LEFT_WING),
    DreamTeamEntry(12, "Len Ikitau", "Australia", Position.INSIDE_CENTRE),
    DreamTeamEntry(13, "Huw Jones", "Scotland", Position.OUTSIDE_CENTRE),
    DreamTeamEntry(14, "Cheslin Kolbe", "South Africa", Position.RIGHT_WING),
    DreamTeamEntry(15, "Will Jordan", "New Zealand", Position.FULLBACK),
]

# 2021/2022: verified live against https://en.wikipedia.org/wiki/World_Rugby_Awards
# (the "Dream Team" sub-section under each year's own heading) - read
# verbatim, not reconstructed from memory.
DREAM_TEAM_2021: List[DreamTeamEntry] = [
    DreamTeamEntry(1, "Wyn Jones", "Wales", Position.LOOSEHEAD_PROP),
    DreamTeamEntry(2, "Malcolm Marx", "South Africa", Position.HOOKER),
    DreamTeamEntry(3, "Tadhg Furlong", "Ireland", Position.TIGHTHEAD_PROP),
    DreamTeamEntry(4, "Maro Itoje", "England", Position.LOCK_1),
    DreamTeamEntry(5, "Eben Etzebeth", "South Africa", Position.LOCK_2),
    DreamTeamEntry(6, "Siya Kolisi", "South Africa", Position.BLINDSIDE_FLANKER),
    DreamTeamEntry(7, "Michael Hooper", "Australia", Position.OPENSIDE_FLANKER),
    DreamTeamEntry(8, "Ardie Savea", "New Zealand", Position.NUMBER_8),
    DreamTeamEntry(9, "Antoine Dupont", "France", Position.SCRUM_HALF),
    DreamTeamEntry(10, "Beauden Barrett", "New Zealand", Position.FLY_HALF),
    DreamTeamEntry(11, "Makazole Mapimpi", "South Africa", Position.LEFT_WING),
    DreamTeamEntry(12, "Samu Kerevi", "Australia", Position.INSIDE_CENTRE),
    DreamTeamEntry(13, "Lukhanyo Am", "South Africa", Position.OUTSIDE_CENTRE),
    DreamTeamEntry(14, "Will Jordan", "New Zealand", Position.RIGHT_WING),
    DreamTeamEntry(15, "Stuart Hogg", "Scotland", Position.FULLBACK),
]

DREAM_TEAM_2022: List[DreamTeamEntry] = [
    DreamTeamEntry(1, "Ellis Genge", "England", Position.LOOSEHEAD_PROP),
    DreamTeamEntry(2, "Malcolm Marx", "South Africa", Position.HOOKER),
    DreamTeamEntry(3, "Tadhg Furlong", "Ireland", Position.TIGHTHEAD_PROP),
    DreamTeamEntry(4, "Tadhg Beirne", "Ireland", Position.LOCK_1),
    DreamTeamEntry(5, "Sam Whitelock", "New Zealand", Position.LOCK_2),
    DreamTeamEntry(6, "Pablo Matera", "Argentina", Position.BLINDSIDE_FLANKER),
    DreamTeamEntry(7, "Josh van der Flier", "Ireland", Position.OPENSIDE_FLANKER),
    DreamTeamEntry(8, "Grégory Alldritt", "France", Position.NUMBER_8),
    DreamTeamEntry(9, "Antoine Dupont", "France", Position.SCRUM_HALF),
    DreamTeamEntry(10, "Johnny Sexton", "Ireland", Position.FLY_HALF),
    DreamTeamEntry(11, "Marika Koroibete", "Australia", Position.LEFT_WING),
    DreamTeamEntry(12, "Damian de Allende", "South Africa", Position.INSIDE_CENTRE),
    DreamTeamEntry(13, "Lukhanyo Am", "South Africa", Position.OUTSIDE_CENTRE),
    DreamTeamEntry(14, "Will Jordan", "New Zealand", Position.RIGHT_WING),
    DreamTeamEntry(15, "Freddie Steward", "England", Position.FULLBACK),
]

DREAM_TEAM_SQUADS: Dict[int, List[DreamTeamEntry]] = {
    2021: DREAM_TEAM_2021,
    2022: DREAM_TEAM_2022,
    2023: DREAM_TEAM_2023,
    2024: DREAM_TEAM_2024,
    2025: DREAM_TEAM_2025,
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
