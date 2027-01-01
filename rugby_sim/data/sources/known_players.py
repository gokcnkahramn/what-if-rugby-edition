"""Rates players of whom a squad list only gives the name and the position: a
World Cup squad of 1995, a Dream Team, a union's current squad on Wikipedia.

`rate` looks the name up wherever it may be known and takes the first find:

1. `legends.py`: rated by hand
2. the Rugby 08 game: 16 ratings per player (`rugby08_dataset.py`)
3. his matches since 2018 (`match_history.py`)
4. nothing: an average player of that position, better with more caps

A name alone can be somebody else, so 2 and 3 are only asked for years in
which those players can have played.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, Iterable, List, Mapping, NamedTuple, Optional, Tuple

from ...models.attributes import Attributes
from ...models.player import Player
from ...models.position import Position
from ..legends import CURATED_LEGENDS
from .ability_scale import UNPROVEN, attributes_at
from .attribute_mapping import (
    DEFAULT_UNION_STRENGTH, LEAGUE_STRENGTH, UNION_STRENGTH, map_stats_to_attributes, scale_to_union_strength,
)
from .club_registry import LEAGUE_COMPETITION_IDS
from .match_history import MatchHistory, era_label, match_history
from .missing_sources import remembered
from .peer_groups import international_peers
from .position_mapping import Positions
from .rugby08_dataset import rugby08_attributes
from .rugby_data_client import fetch_player_registry, fuzzy_match_name
from .season_match_pages import MATCH_POSITIONS
from .union_registry import NATION_TO_CODE

# The Rugby 08 generation was still around until about then ...
_LAST_YEAR_OF_RUGBY_08 = 2013
# ... and somebody who played before this year was no longer around in 2018,
# when the match data begins.
_FIRST_YEAR_OF_MATCH_DATA = 2007
_LATEST_FULL_SEASON = "2026"

# So many caps make an international as good as his position usually gets
# without anything else to go by.
_CAPS_OF_A_REGULAR = 60
_EXPERIENCE = 0.30  # what they add to his place in the range of his position

# source -> how the rating was made. Sources that rate the man himself aren't
# lowered by the strength of his union.
_ABOUT_THE_MAN = {
    "legends_curated": "World Rugby Hall of Fame - rated by hand (legends.CURATED_LEGENDS).",
    "rugby08_dataset": "Individual ratings from the Rugby 08 (EA Sports) player database (rugby08_dataset.py).",
}
_ABOUT_HIS_KIND = {
    "wikipedia": "Attributes from his real matches since 2018 (rugbydata, found by name).",
    "historical_proxy": "No match data for this name: rated by position, caps and tournament scoring - not a scouted rating.",
    "historical_archetype": "No match data for this name: an average player of the position - not a scouted rating.",
}
HOW_RATED = {**_ABOUT_THE_MAN, **_ABOUT_HIS_KIND}


_STRENGTH_OF_COMPETITION = {
    competition: strength for league, strength in LEAGUE_STRENGTH.items() for competition in LEAGUE_COMPETITION_IDS[league]
}


class Rating(NamedTuple):
    attributes: Attributes
    source: str  # a key of `HOW_RATED`
    level: float = 1.0  # how strong the competitions are he played in, see `LEAGUE_STRENGTH`

    def in_union(self, strength: float) -> Attributes:
        return self.attributes if self.source in _ABOUT_THE_MAN else scale_to_union_strength(self.attributes, strength)

    def in_league(self, strength: float) -> Attributes:
        """A new signing from a weaker league has shown what he can do only there."""
        return self.in_union(min(strength, self.level))


def rate(name: str, position: Position, *, nation: Optional[str] = None, year: Optional[int] = None,
         peers: Optional[Mapping[str, List[float]]] = None, caps: Optional[int] = None,
         scored: Optional[Mapping[str, int]] = None) -> Rating:
    """`year` is the year he is wanted for, None for today. `scored` holds
    his `tries` and `points` in that year's tournament. `peers` are the
    players he is compared with, usually all internationals."""
    legend = _legends_by_name().get(_plain(name))
    if legend:
        return legend
    if year is not None and year <= _LAST_YEAR_OF_RUGBY_08:
        attributes = rugby08_attributes(position, name, nation=nation)
        if attributes:
            return Rating(attributes, "rugby08_dataset")
    if year is None or year >= _FIRST_YEAR_OF_MATCH_DATA:
        rating = _from_his_matches(name, position, peers)
        if rating:
            return rating
    return estimate(name, position, caps, scored)


def estimate(name: str, position: Position, caps: Optional[int] = None,
             scored: Optional[Mapping[str, int]] = None) -> Rating:
    """For a name that is known nowhere."""
    experience = min(1.0, (caps or 0) / _CAPS_OF_A_REGULAR)
    attributes = attributes_at(position, UNPROVEN + _EXPERIENCE * experience, name)
    tries, points = (scored or {}).get("tries") or 0, (scored or {}).get("points") or 0
    if not (experience or tries or points):
        return Rating(attributes, "historical_archetype")
    abilities = attributes.as_dict()
    for ability in ("pace", "footwork", "handling"):
        abilities[ability] += min(6, 2 * tries)
    by_boot = points - 5 * tries
    if by_boot >= 15:  # he was the goal kicker
        abilities["goal_kicking"] = max(abilities["goal_kicking"], 62 + min(30, by_boot // 4))
        abilities["place_kicking_range"] = max(abilities["place_kicking_range"], abilities["goal_kicking"] - 5)
    return Rating(Attributes(**abilities).clamp(), "historical_proxy")


def union_strength(nation: str) -> float:
    return UNION_STRENGTH.get(NATION_TO_CODE.get(_TODAYS_NAME.get(nation, nation), ""), DEFAULT_UNION_STRENGTH)


_TODAYS_NAME = {"Western Samoa": "Samoa", "United States": "USA"}


def historical_player(name: str, nation: str, positions: Positions, year: int, squad: str,
                      caps: Optional[int] = None, scored: Optional[Mapping[str, int]] = None) -> Player:
    """Somebody from the `squad` (what to call it in his notes) of a past year."""
    rating = rate(name, positions[0], nation=nation, year=year, caps=caps, scored=scored)
    return Player(
        name=name, nation=nation, natural_position=positions[0], also_plays=positions[1:],
        attributes=rating.in_union(union_strength(nation)),
        era=era_label(str(year)), caps=caps, notes=f"{squad}. {HOW_RATED[rating.source]}",
        data_source="historical_wikipedia" if rating.source == "wikipedia" else rating.source,
    )


def match_day_squad(listed: Iterable[Tuple[str, str]], nation: str, year: int, squad: str) -> List[Player]:
    """Everybody in `listed` (position code, name) once, at every position he
    is listed for."""
    played: Dict[str, Dict[Position, None]] = {}
    for code, name in listed:
        if name.strip() and code in MATCH_POSITIONS:
            played.setdefault(name.strip(), {}).update(dict.fromkeys(MATCH_POSITIONS[code]))
    return [historical_player(name, nation, tuple(positions), year, squad) for name, positions in played.items()]


def _plain(name: str) -> str:
    return name.strip().lower()


@lru_cache(maxsize=1)
def _legends_by_name() -> Dict[str, Rating]:
    return {_plain(p.name): Rating(p.attributes, "legends_curated") for p in CURATED_LEGENDS}


@remembered
def _registry_names() -> List[Tuple[str, str]]:
    """(name in lower case, player id) of everybody in the dataset."""
    registry = fetch_player_registry()
    if registry is None or registry.empty:
        return []
    names = registry["player_name"].astype(str).str.replace("*", "", regex=False).str.strip().str.lower()
    return list(zip(names, registry["player_id"]))


def _registry_ids(name: str) -> List[str]:
    """Everybody of that name, else everybody with a nearly identical one."""
    everybody = _registry_names()
    ids = [player_id for other, player_id in everybody if other == name]
    if ids:
        return ids
    close = fuzzy_match_name(name, [other for other, _id in everybody], n=3)
    return [player_id for other, player_id in everybody if other in close]


def _level(history: MatchHistory) -> float:
    strengths = [_STRENGTH_OF_COMPETITION.get(competition, 1.0) for competition in history.competitions]
    return sum(strengths) / len(strengths)


def _from_his_matches(name: str, position: Position, peers: Optional[Mapping[str, List[float]]]) -> Optional[Rating]:
    if peers is None:
        peers = international_peers(_LATEST_FULL_SEASON).get(position, {})
    for player_id in _registry_ids(_plain(name)):
        history = match_history(player_id)
        form = history and history.average_season()
        if form:
            attributes = map_stats_to_attributes(form.stats, form.matches, position, peers, proven_in=form.proven_in)
            return Rating(attributes, "wikipedia", _level(history))
    return None
