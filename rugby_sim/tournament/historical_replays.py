"""The Six Nations and the Rugby Championship (the Tri Nations before 2012) of years before
the fixture lists of `real_fixtures.py`, with the squads of then."""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable, List, Optional

from ..data.sources.historical_rugby_championship import get_rugby_championship_year_data
from ..data.sources.historical_six_nations import get_six_nations_year_data, get_six_nations_year_fixtures
from .fixtures import Fixture, round_robin
from .stages import Matches, Stages
from .standings import Standings

if TYPE_CHECKING:
    from .tournament import Tournament


def historical_six_nations(t: Tournament, year: int, seed: Optional[int] = None) -> Matches:
    """In the real order until 2008. Of the years after that only the squads are known, the
    table is the same either way: everybody plays everybody once."""
    teams = _all_there(t, get_six_nations_year_data(year), f"{year} Six Nations side")
    real = get_six_nations_year_fixtures(year)
    fixtures = _in_rounds(real, teams) if real else round_robin(teams)
    name = f"{year} Six Nations Championship (historical squads, {'real' if real else 'synthetic'} fixture order)"
    return _one_table(t, fixtures, teams, f"{year} Six Nations", name, seed)


def historical_rugby_championship(t: Tournament, year: int, seed: Optional[int] = None) -> Matches:
    squads, real = get_rugby_championship_year_data(year)
    teams = _all_there(t, squads, f"{year} Rugby Championship/Tri Nations side")
    competition = "Tri Nations Series" if year < 2012 else "Rugby Championship"
    name = f"{year} {competition} (historical squads, real fixture order)"
    return _one_table(t, _in_rounds(real, teams), teams, f"{year} {competition}", name, seed)


def _all_there(t: Tournament, squads: Iterable[str], what: str) -> List[str]:
    missing = set(squads) - t.known_names()
    if missing:
        raise ValueError(f"Missing a Team for: {', '.join(sorted(missing))} - draft every {what} before running it.")
    return list(squads)


def _in_rounds(matches: List[tuple], teams: List[str]) -> List[Fixture]:
    """No dates are known, but the real order always finished a round before the next one."""
    per_round = max(len(teams) // 2, 1)
    return [Fixture(home, away, round_no=i // per_round + 1) for i, (home, away, *_score) in enumerate(matches)]


def _one_table(t: Tournament, fixtures: List[Fixture], teams: List[str], stage: str, name: str, seed: Optional[int]) -> Matches:
    stages = Stages(t, seed)
    t.current_standings = table = Standings(teams)
    yield from stages.generated_list(fixtures, f"{stage} - Round", table.add_result)
    return stages.report(name, standings=table)
