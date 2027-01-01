"""`calibrate_spatial_ratings.py` with every national match from 2022 on whose result
is in rugbydata: the fixtures of `calibrate_ratings_full_history.py`, so the share can
be compared with the one of the Old Engine there.

Run: `python scripts/calibrate_spatial_ratings_full.py` (about ten minutes)
"""

from __future__ import annotations

from calibrate_ratings_full_history import build_national_teams, collect_national_fixtures
from calibrate_spatial_ratings import Fixture, check

RUNS_PER_FIXTURE = 5


def main() -> None:
    fixtures, unions = collect_national_fixtures()
    teams = build_national_teams(unions, {year for year, *_ in fixtures})
    known = [Fixture(teams[year, home], teams[year, away], hs, as_) for year, home, away, hs, as_ in fixtures
             if (year, home) in teams and (year, away) in teams]
    print(f"{len(fixtures)} real matches, {len(known)} of them with a full squad on both sides\n")
    check(known, RUNS_PER_FIXTURE)


if __name__ == "__main__":
    main()
