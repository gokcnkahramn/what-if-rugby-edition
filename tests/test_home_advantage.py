"""Home advantage (`home_advantage_for`, a team name): a small bonus, given
only where a side is really at home - real league and championship fixtures
and the host of a World Cup. Finals weekends, friendlies, draft matches and
made-up tournaments stay neutral."""

import pytest

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.data.sources.nations_championship_2026 import NORTH_POOL, SOUTH_POOL
from rugby_sim.engine import MatchEngine
from rugby_sim.models import Lineup, Team
from rugby_sim.tournament import Tournament
from rugby_sim.tournament.fixtures import NextMatch
from rugby_sim.tournament.named_tournaments import TOURNAMENTS
from rugby_sim.tournament.world_cup_2027 import HOST_NATION, POOLS_2027
from tests.dice_engine import throw_dice


def _team(name):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = ENGLAND_SAMPLE[0]
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


# -------------------------- on the scoreboard -------------------------------

def _average_margin(at_home):
    """Of Alpha over an identical Beta."""
    results = [
        MatchEngine(_team("Alpha"), _team("Beta"), seed=seed, home_advantage_for=at_home).run() for seed in range(400)
    ]
    return sum(r.score_home - r.score_away for r in results) / len(results)


def test_playing_at_home_is_worth_a_few_points_whoever_is_named_first():
    neutral = _average_margin(None)
    assert 1.5 < _average_margin("Alpha") - neutral < 7
    assert 1.5 < neutral - _average_margin("Beta") < 7


def test_scores_in_the_report_stay_the_right_way_round_when_the_away_side_is_at_home():
    # A World Cup host can be drawn as the away side.
    for seed in range(5):
        tournament = Tournament(teams={"Guest": _team("Guest"), "Host": _team("Host")})
        result = tournament.play_match(NextMatch("Guest", "Host", seed=seed, home_advantage_for="Host"))
        assert (result.home.name, result.away.name) == ("Guest", "Host")
        assert result.home_advantage_for == "Host"
        final = result.events[-1]
        assert (final.score_home, final.score_away) == (result.score_home, result.score_away)


# -- who is at home in a competition ----------------------------------------------------

@pytest.fixture
def played(monkeypatch):
    """Every match in the order it was played, the scores are only dice."""
    throw_dice(monkeypatch)
    matches = []
    play_match = Tournament.play_match
    monkeypatch.setattr(Tournament, "play_match", lambda self, match: (matches.append(match), play_match(self, match))[1])
    return matches


def _teams(names):
    return {name: _team(name) for name in sorted(names)}


def test_who_is_at_home_in_a_real_fixture_plays_at_home(played):
    Tournament(_teams(TOURNAMENTS["six_nations"].teams)).run_real("six_nations", season="2026", seed=1)
    assert len(played) == 15
    assert all(match.home_advantage_for == match.home for match in played)


def test_the_finals_of_the_nations_championship_are_on_neutral_ground(played):
    Tournament(_teams(NORTH_POOL | SOUTH_POOL)).run_nations_championship(year=2026, seed=1)
    assert all(match.home_advantage_for == match.home for match in played[:-6])
    assert all(match.home_advantage_for is None for match in played[-6:])


def test_only_the_host_of_a_world_cup_plays_at_home(played):
    host = HOST_NATION[2027]
    Tournament(_teams(name for pool in POOLS_2027.values() for name in pool)).run_world_cup_2027(seed=1)
    assert sum(host in (match.home, match.away) for match in played) >= 3
    assert all(match.home_advantage_for == (host if host in (match.home, match.away) else None) for match in played)


def test_a_match_of_mine_has_the_same_home_side_as_any_other():
    calls = []

    def pause_hook(home, away, seed, decide_winner=False, home_advantage_for=None):
        calls.append((home.team.name, away.team.name, home_advantage_for))
        return MatchEngine(home.team, away.team, seed=seed).run()

    tournament = Tournament(_teams(["Home", "Away"]), my_team="Home", pause_hook=pause_hook)
    tournament.play_match(NextMatch("Home", "Away", seed=1, home_advantage_for="Home"))
    assert calls == [("Home", "Away", "Home")]
