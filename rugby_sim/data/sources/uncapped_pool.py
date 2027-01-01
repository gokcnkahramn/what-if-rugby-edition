"""Players who could play for a country but never have, from the squads of the clubs on Wikipedia
(`club_pages.py`).

The match log can't help, it doesn't know where a club player comes from. On the page of a club
everybody has the flag of the country he plays or could play for, and is marked once he has
played for it. Who isn't marked is in this pool. That is what the editors of the page think, not
a check of the rules: where somebody was born or has lived isn't on it.

A country gets its players from all leagues, whoever plays in them: the URC alone has clubs of
five countries.
"""

from __future__ import annotations

from typing import List

from ...models.player import Player
from .attribute_mapping import UNION_STRENGTH
from .club_pages import (
    CLUB_POS_HEADING_MAP, LEAGUE_PAGES, fetch_league_club_names, fetch_super_rugby_club_titles, parse_senior_squad,
)
from .kept_on_disk import kept_on_disk
from .known_players import HOW_RATED, rate
from .position_mapping import with_unknown_twin
from .wikipedia_squad import fetch_wikitext

# They are there even if the page of their league can't be read.
ALWAYS = ("Leicester Tigers", "Saracens F.C.", "Stade Toulousain", "Racing 92")


def _pages_of_all_clubs() -> List[str]:
    of_leagues = [title for league in LEAGUE_PAGES for title in fetch_league_club_names(league)]
    return list(dict.fromkeys([*ALWAYS, *of_leagues, *fetch_super_rugby_club_titles()]))


@kept_on_disk
def build_uncapped_pool(nation_code: str, nation_display_name: str) -> List[Player]:
    """[] for a country this game has no squad of."""
    if nation_code not in UNION_STRENGTH:
        return []
    pool: dict = {}
    for title in _pages_of_all_clubs():
        for entry in parse_senior_squad(fetch_wikitext(title) or ""):
            name, position = entry["name"], CLUB_POS_HEADING_MAP.get(entry["pos"])
            key = name.strip().lower()
            if entry["nat"] != nation_code or entry["capped"] or position is None or key in pool:
                continue
            rating = rate(name, position)
            pool[key] = Player(
                name=name,
                nation=nation_display_name,
                natural_position=position,
                also_plays=with_unknown_twin(position)[1:],
                attributes=rating.in_union(UNION_STRENGTH[nation_code]),
                era="'26",
                notes=(
                    f"Listed on {title}'s current Wikipedia squad under the {nation_display_name} flag with no "
                    "'cap=y' (capped international) marker - i.e. club-registered/eligible but never (yet) capped "
                    "for the national side, per that club's own squad listing. Not a verified legal-eligibility "
                    "check (residency/ancestry rules aren't visible from a squad list). " + HOW_RATED[rating.source]
                ),
                data_source="uncapped_wikipedia" if rating.source == "wikipedia" else "uncapped_wikipedia_archetype",
            )
    return list(pool.values())
