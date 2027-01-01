"""When players were born, and for which country they play.

`birth_dates.csv` is from Wikidata (CC0). It was asked once for every rugby union player born
since 1976, and the file has the ones whose names are in this project's own data: the name as
`person_key` writes it, a day ("1996-11-15", for some only the year) and the countries he
belongs to. About one player in six isn't in there, mostly of the second divisions.

`played_for.csv` is from this game's own national squads. Wikidata often says where somebody
was born, not for whom he plays, and for most British players it has no country.
"""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ...models.player import Player, person_key
from ..sources.union_registry import NATION_TO_CODE

_BORN, _PLAYED_FOR = (Path(__file__).with_name(name) for name in ("birth_dates.csv", "played_for.csv"))
# Somebody of that name who would be younger or older than this is somebody else.
_YOUNGEST, _OLDEST = 16, 45


@lru_cache(maxsize=1)
def _everybody() -> Dict[str, List[Tuple[str, List[str]]]]:
    found: Dict[str, List[Tuple[str, List[str]]]] = {}
    for row in _rows(_BORN):
        countries = row["countries"].split("|") if row["countries"] else []
        found.setdefault(row["name"], []).append((row["born"], countries))
    return found


@lru_cache(maxsize=1)
def _played_for() -> Dict[str, str]:
    return {row["name"]: row["country"] for row in _rows(_PLAYED_FOR)}


def _rows(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8") as file:
        return list(csv.DictReader(line for line in file if not line.startswith("#")))


def age_on(player: Player, day: str) -> Optional[int]:
    """`day`: "2026-09-04" or "20260904". None if nobody knows it, or if two players of that
    name can't be told apart."""
    day = day.replace("-", "")
    nation = player.real_nation or NATION_TO_CODE.get(player.nation)
    same_name = [(_years(born, day), countries) for born, countries in _everybody().get(player.key, ())]
    possible = [(age, countries) for age, countries in same_name if _YOUNGEST <= age <= _OLDEST]
    if len(possible) > 1:
        possible = [(age, countries) for age, countries in possible if nation in countries]
    return possible[0][0] if len(possible) == 1 else None


def only_country(name: str) -> Optional[str]:
    """Which country he plays for or belongs to, if there is no doubt about it."""
    key = person_key(name)
    countries = {country for _born, of_one in _everybody().get(key, ()) for country in of_one}
    return _played_for().get(key) or (countries.pop() if len(countries) == 1 else None)


def _years(born: str, day: str) -> int:
    birthday = born.replace("-", "").ljust(8, "0")  # only the year is known: on the first day of it
    return int(day[:4]) - int(birthday[:4]) - (day[4:] < birthday[4:])
