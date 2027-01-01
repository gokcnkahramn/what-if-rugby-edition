from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.models import Lineup, Team


def _team(name):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = ENGLAND_SAMPLE[0]
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_try_events_name_a_real_on_field_scorer():
    home, away = _team("Home"), _team("Away")
    events = [e for seed in range(3) for e in MatchEngine(home, away, seed=seed).run().events]
    tries = [e for e in events if e.kind.startswith("try")]
    assert tries
    for e in tries:
        assert e.player in {p.name for p in ENGLAND_SAMPLE}
        assert e.text.startswith("TRY!") and e.player in e.text


def test_player_stats_points_match_team_totals():
    home, away = _team("Home"), _team("Away")
    result = MatchEngine(home, away, seed=3).run()
    for team_name, stats in result.stats.items():
        expected_points = (
            stats.tries * 5 + stats.conversions * 2 + stats.penalty_goals * 3 + stats.drop_goals * 3
        )
        actual_points = sum(ps.points for ps in result.player_stats if ps.team == team_name)
        assert actual_points == expected_points


def test_the_player_of_the_match_has_the_best_rating():
    result = MatchEngine(_team("Home"), _team("Away"), seed=3).run()
    # Both sides are picked from one list, so the same player can be in both.
    his = [ps.rating10 for ps in result.player_stats if ps.player is result.player_of_the_match]
    assert max(his) == max(ps.rating10 for ps in result.player_stats)
