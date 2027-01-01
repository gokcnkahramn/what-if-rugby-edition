"""The real results the calibration scripts compare with (`scripts/real_results.py`)."""

from types import SimpleNamespace

import pytest

from scripts import real_results


@pytest.mark.parametrize("score, other, kicks, expected", [
    (31, 17, (4, 4, 1), [31, 17]),
    (17, 31, (4, 4, 1), [31, 17]),  # the wrong way round
    (29, 17, (4, 3, 1), [29, 17]),  # a penalty try: seven points, and no conversion is counted
    (20, 20, (2, 2, 2), [20, 20]),
    (40, 12, (4, 4, 1), []),  # fits nobody
    (30, 29, (4, 2, 2), []),  # fits both
])
def test_the_tries_and_kicks_say_whose_points_they_are(score, other, kicks, expected):
    tries, conversions, penalty_goals = kicks
    row = SimpleNamespace(score=score, team_vs_score=other, tries=tries, conversions=conversions, penalty_goals=penalty_goals, drop_goals=None)
    assert real_results._in_order(row) == expected


def test_strong_clubs_have_really_won_more():
    """Toulouse, champions of France in 2025. Read by names and without the tries it had lost most of its matches."""
    matches = [result for result in real_results.club_results({"2025"}).values() if "Stade Toulousain" in (result.team, result.other)]
    assert len(matches) >= 15
    assert sum(result.winner == "Stade Toulousain" for result in matches) / len(matches) > .6
