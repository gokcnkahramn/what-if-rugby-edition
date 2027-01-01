"""What a country or a club plays in a year, with everybody else who is in those
competitions.

The real fixture lists end with 2026. A later year is played by the list of an earlier one
of its kind: World Cups come every four years, the Nations Championship every two, and who
was at home last time plays away the next.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from ..data.sources.club_registry import CLUBS_BY_CODE, EUROPEAN_CUP_KEYS, LEAGUE_DISPLAY_NAMES
from ..data.sources.historical_rwc import AVAILABLE_RWC_YEARS, get_rwc_year_data
from ..data.sources.union_registry import ALL_TEAM_IDS
from .club_leagues import CUP_POOLS
from .dates import years_after
from .editions import SEASONS, is_complete
from .formats import teams_in
from .club_fixtures import load_real_club_fixtures
from .named_tournaments import TOURNAMENTS
from .real_fixtures import RealFixture, load_real_fixtures
from .world_cup_2027 import POOLS_2027

FIRST_YEAR, LAST_KNOWN_YEAR = int(SEASONS[0]), int(SEASONS[-1])
# Without made-up young players the squads of today can't go on for ever.
LAST_YEAR = 2030

# In the order of the calendar.
TEST_MATCHES = "international_test_matches"
NATIONAL_COMPETITIONS = (
    "six_nations", "rugby_europe_championship", "rugby_championship", "pacific_nations_cup", "nations_championship", TEST_MATCHES,
)

# The last of the first one and the best of the second one change places after a season.
UP_AND_DOWN = {"top14": "pro_d2", "pro_d2": "top14"}

Pools = Dict[str, List[str]]


@dataclass
class SeasonFixtureBlock:
    """One competition of a year."""

    kind: str  # "real" | "real_club" | "historical_world_cup" | "world_cup_2027"
    key: str  # in `TOURNAMENTS` or `LEAGUE_DISPLAY_NAMES`, of a World Cup the year
    display_name: str
    team_names: List[str]
    # Who plays whom. None for a World Cup, where it follows from the pools, and in saves of
    # earlier versions, where it is the real list of the year.
    fixtures: Optional[List[RealFixture]] = None
    pools: Optional[Pools] = None  # of a European cup

    @property
    def code(self) -> str:
        """Of its logo."""
        return "world_cup" if "world_cup" in self.kind else self.key

    @property
    def can_be_won(self) -> bool:
        """Not a row of test matches, although it has a table."""
        return self.key != TEST_MATCHES


def _moved_on(fixtures: List[RealFixture], years: int, other_ends: bool = False) -> List[RealFixture]:
    """The same list so many years later. `other_ends`: everybody who was at home plays away."""
    return [
        RealFixture(
            *((one.away, one.home) if other_ends else (one.home, one.away)), date=years_after(one.date, years),
            match_id=f"{one.match_id}+{years}", competition_id=one.competition_id,
        ) for one in fixtures
    ]


# -- countries ------------------------------------------------------------------------------

def plan_for_a_nation(nation_code: str, year: int) -> List[SeasonFixtureBlock]:
    """Every competition between countries in that year, also those without this one: all of
    them move the world ranking."""
    if nation_code not in ALL_TEAM_IDS:
        raise ValueError(f"Unknown union short code: {nation_code}")
    blocks = []
    for key in NATIONAL_COMPETITIONS:
        fixtures = _national_list(key, year)
        if fixtures:
            blocks.append(SeasonFixtureBlock("real", key, f"{TOURNAMENTS[key].name} {year}", teams_in(fixtures), fixtures))
    return blocks + _world_cup(year)


def _national_list(key: str, year: int) -> List[RealFixture]:
    known = load_real_fixtures(key, str(year))
    if known or year <= LAST_KNOWN_YEAR:
        return known
    alike = (earlier for earlier in range(LAST_KNOWN_YEAR, FIRST_YEAR - 1, -1) if _kind_of(earlier) == _kind_of(year))
    return next((_moved_on(fixtures, year - earlier) for earlier in alike if (fixtures := load_real_fixtures(key, str(earlier)))), [])


def _kind_of(year: int) -> str:
    return "World Cup" if year % 4 == 3 else "Nations Championship" if year % 2 == 0 else "neither"


def _world_cup(year: int) -> List[SeasonFixtureBlock]:
    if year == 2027:
        kind, pools = "world_cup_2027", POOLS_2027
    elif year in AVAILABLE_RWC_YEARS:
        kind, pools = "historical_world_cup", get_rwc_year_data(year)[0]
    else:
        return []
    teams = sorted({name for pool in pools.values() for name in pool})
    return [SeasonFixtureBlock(kind, str(year), f"Rugby World Cup {year}", teams)]


# -- clubs ----------------------------------------------------------------------------------

def plan_for_a_club(club_code: str, year: int, last_table: Sequence[str] = (), places: Mapping[str, str] = {}) -> List[SeasonFixtureBlock]:
    """Its league and the European cup it is in. `last_table`: the league as it ended the year
    before, the best first. It says who of this league is in which cup. Without it that is as
    it really was. `places`: club -> who has its place since somebody went up or down in the
    game."""
    if club_code not in CLUBS_BY_CODE:
        raise ValueError(f"Unknown club code: {club_code}")
    name = CLUBS_BY_CODE[club_code].name
    league = league_in(name, year, places)
    if league is None:
        return []
    in_cups = _places_in_the_cups(year, last_table, places)
    blocks = [_club_block(league, year, places)] + [_club_block(cup, year, in_cups) for cup in EUROPEAN_CUP_KEYS]
    return [block for block in blocks if block is not None and name in block.team_names]


def league_in(club: str, year: int, places: Mapping[str, str] = {}) -> Optional[str]:
    """None if it has no matches that year. A few clubs are in the list of two leagues, and some
    come to a European cup without a league in the data."""
    own = [entry for entry in CLUBS_BY_CODE.values() if entry.name == club]
    leagues = dict.fromkeys([entry.league for entry in own] + [UP_AND_DOWN[entry.league] for entry in own if entry.league in UP_AND_DOWN])
    return next((league for league in leagues if club in clubs_of(league, year, places)), None) or (
        own[0].league if own and not any(_club_list(league, year)[0] for league in leagues) else None)


def clubs_of(league: str, year: int, places: Mapping[str, str] = {}) -> List[str]:
    return sorted(places.get(name, name) for name in teams_in(_club_list(league, year)[0]))


def known_until(league: str, year: int) -> Optional[int]:
    """The latest season up to `year` of which every match is known."""
    return next((one for one in range(min(year, LAST_KNOWN_YEAR), FIRST_YEAR - 1, -1)
                 if is_complete(load_real_club_fixtures(league, str(one)))), None)


def _club_list(league: str, year: int) -> Tuple[List[RealFixture], Optional[Pools]]:
    known = known_until(league, year)
    if known is None:
        return [], None
    fixtures, pools = load_real_club_fixtures(league, str(known)), CUP_POOLS.get(league, {}).get(str(known))
    if known == year:
        return fixtures, pools
    return _with_places_changed(
        _moved_on(fixtures, year - known, other_ends=(year - known) % 2 == 1), pools, _changes_since(league, known, year))


def _changes_since(league: str, known: int, year: int) -> Dict[str, str]:
    """If the list is an earlier year's, somebody in it may have gone up to the Top 14 or down
    from it since. Club -> who has its place now."""
    was, now = (set(teams_in(load_real_club_fixtures("top14", str(one)))) for one in (known, min(year, LAST_KNOWN_YEAR)))
    came_up, went_down = sorted(now - was), sorted(was - now)
    if league == "pro_d2":
        return dict(zip(came_up, went_down))
    return dict(zip(went_down, came_up)) if league in EUROPEAN_CUP_KEYS else {}


def _with_places_changed(
    fixtures: List[RealFixture], pools: Optional[Pools], places: Mapping[str, str],
) -> Tuple[List[RealFixture], Optional[Pools]]:
    """`places`: club -> who has its place now."""
    return [
        RealFixture(places.get(one.home, one.home), places.get(one.away, one.away), one.date, one.match_id, one.competition_id)
        for one in fixtures
    ], pools and {name: [places.get(team, team) for team in teams] for name, teams in pools.items()}


def _club_block(league: str, year: int, places: Mapping[str, str]) -> Optional[SeasonFixtureBlock]:
    fixtures, pools = _with_places_changed(*_club_list(league, year), places)
    if not fixtures:
        return None
    # Some only come into the Challenge Cup when they are out of the other one.
    teams = sorted(team for pool in pools.values() for team in pool) if pools else teams_in(fixtures)
    return SeasonFixtureBlock("real_club", league, f"{LEAGUE_DISPLAY_NAMES[league]} {season_name(year, fixtures)}", teams, fixtures, pools)


def _places_in_the_cups(year: int, table: Sequence[str], places: Mapping[str, str]) -> Dict[str, str]:
    """As many clubs of a league as really were in the Champions Cup, but its best ones. Who
    comes in changes places with who drops out, in both cups."""
    were_in = [club for club in clubs_of("champions_cup", year, places) if club in table]
    best = list(table)[:len(were_in)]
    new, out = [club for club in best if club not in were_in], [club for club in were_in if club not in best]
    return changed_places(places, dict(zip(out, new)))


def changed_places(places: Mapping[str, str], pairs: Mapping[str, str]) -> Dict[str, str]:
    """`places` after both clubs of every pair have changed theirs."""
    swapped = {**pairs, **{other: one for one, other in pairs.items()}}
    return {name: now for name in {*places, *swapped} if (now := swapped.get(places.get(name, name), places.get(name, name))) != name}


def season_name(year: int, fixtures: Optional[List[RealFixture]]) -> str:
    """"2026", or "2026–27" if it goes on after New Year."""
    last = int(fixtures[-1].date[:4]) if fixtures else year
    return f"{year}–{last % 100:02d}" if last > year else str(year)
