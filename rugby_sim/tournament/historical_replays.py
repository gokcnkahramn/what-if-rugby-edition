"""Historical Six Nations (2000-2021) and Rugby Championship/Tri Nations
(1996-2025) replays with real historical squads - split out of
`tournament.py`. `Tournament.run_historical_six_nations`/
`run_historical_rugby_championship` (in `tournament.py`) are thin wrappers
that just call the matching function here - every `self.`-prefixed name
below is exactly the same `Tournament` instance attribute/method it always
was."""

from __future__ import annotations

from typing import List, Optional

from ..engine.match_engine import MatchResult
from .fixtures import round_robin
from .report import TournamentReport
from .standings import Standings
from .tournament_stats import attach_tournament_awards


def run_historical_six_nations(self, year: int, seed: Optional[int] = None) -> TournamentReport:
    """Replays a historical Six Nations edition with that year's real
    squads (see `historical_six_nations.get_six_nations_year_data`) -
    plain round-robin + bonus-point table, same shape as `run_real`.
    For 2000-2008, this now replays the REAL chronological fixture
    order (`get_six_nations_year_fixtures` - parsed straight off the
    season's own article, see `season_match_pages.py`); for 2009-2021
    the real match-by-match order still isn't recoverable (the squads
    page it reads has no fixture list), so those years fall back to a
    synthetic generated order - the final table's shape (10 matches,
    everyone plays everyone once) is real either way, only the PLAYED
    ORDER differs by year range."""
    from ..data.sources.historical_six_nations import get_six_nations_year_data, get_six_nations_year_fixtures

    squads = get_six_nations_year_data(year)
    known = self.known_names()
    missing = [name for name in squads if name not in known]
    if missing:
        raise ValueError(
            f"Missing a Team for: {', '.join(sorted(missing))} - "
            f"draft every {year} Six Nations side before running it."
        )
    team_names = list(squads.keys())
    standings = Standings(team_names)
    base_stage = f"{year} Six Nations"
    self.current_stage = base_stage
    self.current_standings = standings
    results: List[MatchResult] = []
    # A real Six Nations weekend is always 3 matches (6 teams); no real
    # date is available for the real-fixture-order branch below (just a
    # chronological (home, away, score, score) tuple list), but the
    # real order always interleaves a full round before repeating, so
    # chunking every 3 consecutive matches is a safe stand-in for real
    # round grouping - matches the synthetic branch's own `fx.round_no`.
    round_size = max(len(team_names) // 2, 1)

    real_fixtures = get_six_nations_year_fixtures(year)
    if real_fixtures:
        order_note = "real fixture order"
        total_rounds = -(-len(real_fixtures) // round_size)
        for i, (home, away, _hs, _as) in enumerate(real_fixtures):
            self.current_stage = f"{base_stage} - Round {i // round_size + 1} of {total_rounds}"
            result = self._play(home, away, seed=None if seed is None else seed + i)
            standings.add_result(result)
            results.append(result)
    else:
        order_note = "synthetic fixture order"
        fixtures = round_robin(team_names)
        total_rounds = max((f.round_no for f in fixtures), default=1)
        for i, fx in enumerate(fixtures):
            self.current_stage = f"{base_stage} - Round {fx.round_no} of {total_rounds}"
            result = self._play(fx.home, fx.away, seed=None if seed is None else seed + i)
            standings.add_result(result)
            results.append(result)
    return attach_tournament_awards(TournamentReport(
        name=f"{year} Six Nations Championship (historical squads, {order_note})",
        standings=standings, results=results,
    ))


def run_historical_rugby_championship(self, year: int, seed: Optional[int] = None) -> TournamentReport:
    """Replays a historical Tri Nations (1996-2011)/Rugby Championship
    (2012+) edition with that year's real squads AND real chronological
    fixture order - both parsed straight off the season's own article
    (see `historical_rugby_championship.get_rugby_championship_year_data`/
    `season_match_pages.py`), same shape as `run_historical_six_nations`."""
    from ..data.sources.historical_rugby_championship import get_rugby_championship_year_data

    squads, fixtures = get_rugby_championship_year_data(year)
    known = self.known_names()
    missing = [name for name in squads if name not in known]
    if missing:
        raise ValueError(
            f"Missing a Team for: {', '.join(sorted(missing))} - "
            f"draft every {year} Rugby Championship/Tri Nations side before running it."
        )
    team_names = list(squads.keys())
    standings = Standings(team_names)
    competition = "Tri Nations Series" if year < 2012 else "Rugby Championship"
    base_stage = f"{year} {competition}"
    self.current_stage = base_stage
    self.current_standings = standings
    results: List[MatchResult] = []
    # Same real-weekend chunking `run_historical_six_nations` uses - no
    # real date is available for this fixture list either, just real
    # chronological (home, away, score, score) order.
    round_size = max(len(team_names) // 2, 1)
    total_rounds = -(-len(fixtures) // round_size) if fixtures else 1
    for i, (home, away, _hs, _as) in enumerate(fixtures):
        self.current_stage = f"{base_stage} - Round {i // round_size + 1} of {total_rounds}"
        result = self._play(home, away, seed=None if seed is None else seed + i)
        standings.add_result(result)
        results.append(result)
    return attach_tournament_awards(TournamentReport(
        name=f"{year} {competition} (historical squads, real fixture order)",
        standings=standings, results=results,
    ))
