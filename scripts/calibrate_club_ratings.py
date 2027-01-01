"""How often does the Old Engine pick the real winner in one league and one year? Once with the
two line-ups alone and once with what a club is worth besides (`club_legacy_rating`).

The quick version of `calibrate_ratings_full_history.py`, which takes every league and year.
Rugby has upsets, so nobody should expect much more than half.

Run: `python scripts/calibrate_club_ratings.py` (about a minute)
"""

from __future__ import annotations

from calibrate_ratings_full_history import build_club_teams, mc_metric
from real_results import club_results

from rugby_sim.data.sources.club_registry import CLUBS_BY_LEAGUE
from rugby_sim.data.sources.club_strength import club_legacy_rating

LEAGUE = "premiership"
YEAR = "2024"
RUNS_PER_FIXTURE = 21  # odd, so two sides seldom win equally often


def main() -> None:
    codes = {club.name: club.code for club in CLUBS_BY_LEAGUE[LEAGUE]}
    known = [tuple(result) for result in club_results({YEAR}).values() if {result.team, result.other} <= set(codes)]
    teams = build_club_teams({YEAR})
    print(f"{len(known)} matches of the {LEAGUE} in {YEAR} have a known result.")

    def worth(year: str, *names: str) -> dict:
        return {name: club_legacy_rating(codes[name], teams[year, name], year=int(year)) for name in names}

    for label, legacy in (("the line-ups alone", lambda *_: None), ("with what the clubs are worth", worth)):
        share, usual, played = mc_metric(known, teams, legacy, RUNS_PER_FIXTURE, label)
        print(f"{label}: the real winner won {share:.1f} % of the matches, and more often than the other side in {usual:.1f} % of {played} fixtures.")


if __name__ == "__main__":
    main()
