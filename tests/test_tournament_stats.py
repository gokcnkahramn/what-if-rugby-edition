from types import SimpleNamespace

from rugby_sim.data import POOLS
from rugby_sim.data.sources.auto_draft import auto_draft_team
from rugby_sim.engine.results import MatchResult, PlayerMatchStats
from rugby_sim.models.position import Position
from rugby_sim.tournament import Tournament
from rugby_sim.tournament.report import BracketRound
from rugby_sim.tournament.tournament_stats import aggregate_player_stats, has_late_knockout_stage
from tests.squads import make_squad


def _teams(codes):
    teams = {}
    for code in codes:
        pool = POOLS[code](season="2026")
        teams[code] = auto_draft_team(code, pool, short_code=code)
    return teams


def test_round_robin_tournament_has_awards_with_no_late_stage_restriction():
    teams = _teams(["ENG", "FRA", "IRE", "SCO"])
    report = Tournament(teams).run_round_robin(seed=4)

    assert report.team_stats
    for code in teams:
        assert report.team_stats[code].played == 3  # round-robin of 4: 3 games each

    assert report.player_stats_aggregate
    assert len(report.team_of_tournament) <= 15
    assert all(isinstance(pos, Position) for pos in report.team_of_tournament)

    assert report.player_of_tournament is not None
    # no bracket at all in a plain round-robin - the semi-final restriction
    # must not apply, and the top overall performer should still be found
    assert report.player_of_tournament.matches_started > 0


def test_pool_and_knockout_tournament_restricts_player_of_tournament_to_late_stage():
    teams = _teams(["ENG", "FRA", "IRE", "SCO", "WAL", "ITA", "NZL", "RSA"])
    report = Tournament(teams).run_pool_and_knockout(pool_count=2, seed=6)

    assert any(rnd.stage in ("semi-final", "final") for rnd in report.bracket)
    pot = report.player_of_tournament
    assert pot is not None
    assert pot.played_late_stage is True


def test_team_of_tournament_never_repeats_the_same_player_twice():
    teams = _teams(["ENG", "FRA", "IRE", "SCO"])
    report = Tournament(teams).run_round_robin(seed=1)
    chosen_players = [(s.team, id(s.player)) for s in report.team_of_tournament.values()]
    assert len(chosen_players) == len(set(chosen_players))


def _match(**scored) -> MatchResult:
    """Lions v Bears, new objects every time (as after a restart). `scored`
    is what the Lions' first substitute did."""
    lions, bears = make_squad("Lions", 1), make_squad("Bears", 2)
    substitute = lions.lineup.bench[0]
    return MatchResult(home=lions, away=bears, player_stats=[PlayerMatchStats(substitute, "Lions", **scored)])


def _totals(*matches):
    return aggregate_player_stats(SimpleNamespace(results=list(matches), bracket=[]))


def test_a_substitutes_points_count():
    totals = _totals(_match(tries=2, drop_goals=1))
    scorers = [s for s in totals.values() if s.points]
    assert [(s.player.name, s.points, s.matches_started) for s in scorers] == [("Lions 16 Hooker", 13, 0)]
    assert scorers[0].primary_position == Position.HOOKER


def test_a_player_keeps_one_line_when_the_squad_was_loaded_again():
    totals = _totals(_match(tries=1), _match(tries=1))
    assert len(totals) == 2 * 15 + 1  # both starting line-ups and the one substitute
    assert {s.matches_started for s in totals.values()} == {0, 2}
    assert [s.tries for s in totals.values() if s.tries] == [2]


def test_club_play_offs_are_a_late_stage_too():
    # The club leagues write "Semi-final", the made-up tournaments "semi-final".
    match = _match()
    report = SimpleNamespace(results=[match], bracket=[BracketRound(stage="Semi-final", fixtures=[], results=[match])])
    assert has_late_knockout_stage(report)
    assert all(s.played_late_stage for s in aggregate_player_stats(report).values() if s.matches_started)
