"""Builds the player pool of a national team.

What everybody capped that season did (`match_history.py`) is ranked among all
internationals (`peer_groups.py`) and turned into `Attributes`
(`attribute_mapping.py`). Unions without player data in the dataset get their
Wikipedia squad instead, and a squad too thin for a match-day 23 is filled up
(`squad_depth.py`).

`Player.era` is the season the numbers really come from ("'26"), which can be
an earlier one than asked for; `data_source` says how a rating was made.
"""

from __future__ import annotations

from typing import Dict, List

from ...models.player import Player
from .attribute_mapping import (
    DEFAULT_UNION_STRENGTH,
    UNION_STRENGTH,
    map_stats_to_attributes,
    scale_to_union_strength,
)
from .kept_on_disk import kept_on_disk
from .match_history import era_label
from .peer_groups import Squad, international_peers, union_form
from .squad_depth import lacks_depth, with_reserves
from .uncapped_pool import build_uncapped_pool
from .union_registry import ALL_TEAM_IDS, WIKI_ONLY_NATIONS
from .wikipedia_squad import WIKI_UNION_PAGES, build_wikipedia_pool

DEFAULT_SEASON = "2026"

# Internationals are ranked among each other, and that is a better group than
# a whole league. With this 150 players of 2025 are on average as good for
# their country as for their club.
_AHEAD_OF_A_LEAGUE = 0.08


@kept_on_disk
def build_union_pool(short_code: str, season: str = DEFAULT_SEASON, allow_fallback: bool = True) -> List[Player]:
    """Everybody capped by this union in `season`. Without any player data for
    that season it is the latest one that has some, and a squad that can't
    name a match-day 23 is filled up; `allow_fallback=False` turns both off."""
    if short_code not in ALL_TEAM_IDS:
        raise ValueError(f"Unknown union short code: {short_code}")
    team_id, _dataset_name, nation = ALL_TEAM_IDS[short_code]
    if team_id is None:
        return _in_era(season, build_wikipedia_pool(short_code, nation, season=season))

    squad, actual_season = union_form(short_code, season, allow_fallback)
    pool = _capped_players(squad, short_code, actual_season)
    if allow_fallback and lacks_depth(pool):
        pool = with_reserves(pool, _capped_the_year_before(short_code, actual_season))
    if allow_fallback and lacks_depth(pool):
        listed = build_wikipedia_pool(short_code, nation, season=season)
        pool += _in_era(actual_season, _not_yet_in(pool, listed))
    return pool


def _capped_the_year_before(short_code: str, season: str) -> List[Player]:
    year_before = str(int(season) - 1)
    return _capped_players(union_form(short_code, year_before, allow_fallback=False)[0], short_code, year_before)


def _capped_players(squad: Squad, short_code: str, season: str) -> List[Player]:
    nation = ALL_TEAM_IDS[short_code][2]
    strength = UNION_STRENGTH.get(short_code, DEFAULT_UNION_STRENGTH)
    peers = international_peers(season)
    return [
        Player(
            name=name, nation=nation, natural_position=form.position, also_plays=form.positions[1:],
            attributes=scale_to_union_strength(
                map_stats_to_attributes(
                    form.stats, form.matches, form.position, peers.get(form.position, {}), proven_in=form.proven_in,
                    head_start=_AHEAD_OF_A_LEAGUE),
                strength),
            era=era_label(season), data_source="rugbydata",
            notes=f"{form.matches} cap(s) for {nation} in {season} (rugbydata-derived ratings - approximate).",
        )
        for name, form in squad.items()
    ]


def _in_era(season: str, pool: List[Player]) -> List[Player]:
    for player in pool:
        player.era = era_label(season)
    return pool


def _not_yet_in(pool: List[Player], others: List[Player]) -> List[Player]:
    taken = {p.key for p in pool}
    return [p for p in others if p.key not in taken]


def build_season_pool(short_code: str, year: int, include_uncapped: bool = False) -> List[Player]:
    """Season mode's roster for one union and year, every name once.
    `include_uncapped` adds the union's never-capped club players
    (`uncapped_pool.py`); a capped player wins over the same name there."""
    pool = _in_era(str(year), build_union_pool(short_code, season=str(year)))
    if include_uncapped:
        pool += build_uncapped_pool(short_code, ALL_TEAM_IDS[short_code][2])
    first_with_name: Dict[str, Player] = {}
    for player in pool:
        first_with_name.setdefault(player.key, player)
    return list(first_with_name.values())


def build_widest_season_pool(short_code: str, year: int) -> List[Player]:
    """What the user's own nation may pick from in Season mode. Every other
    nation gets the plain `build_season_pool`."""
    return build_season_pool(short_code, year, include_uncapped=True)


@kept_on_disk
def build_union_pool_2026(short_code: str) -> List[Player]:
    """The best pool for 2026: everybody with real 2026 caps in the dataset,
    then the rest of the union's current Wikipedia squad."""
    if short_code in WIKI_ONLY_NATIONS:
        return build_wikipedia_pool(short_code, WIKI_ONLY_NATIONS[short_code])
    capped = build_union_pool(short_code, season="2026", allow_fallback=False)
    if short_code not in WIKI_UNION_PAGES:
        return capped
    listed = build_wikipedia_pool(short_code, ALL_TEAM_IDS[short_code][2])
    return capped + _not_yet_in(capped, listed)
