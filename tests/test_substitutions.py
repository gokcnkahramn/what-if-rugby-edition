from dataclasses import replace

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.rules.match_day import MAX_SUBSTITUTIONS
from rugby_sim.models import Lineup, Position, Team


def _reserve(number):
    """A player as good as one of the starters, under another name."""
    starter = ENGLAND_SAMPLE[number]
    return replace(starter, name=f"{starter.name} (reserve)")


def _team_with_bench(name):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = ENGLAND_SAMPLE[0]
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_match_runs_fine_with_no_bench_at_all():
    # No bench players set - injuries should just down-man the team instead
    # of crashing when a replacement isn't available.
    home, away = _team_with_bench("Home"), _team_with_bench("Away")
    result = MatchEngine(home, away, seed=1).run()
    assert result.score_home >= 0 and result.score_away >= 0


def test_injury_substitution_swaps_in_a_bench_player_and_is_logged():
    home = _team_with_bench("Home")
    away = _team_with_bench("Away")
    home.lineup.add_bench(_reserve(0))

    engine = MatchEngine(home, away, seed=1)
    # Force at least one injury roll to fire deterministically.
    from rugby_sim.engine.old import personnel as me
    original = me.P_INJURY_PER_DRIVE
    me.P_INJURY_PER_DRIVE = 1.0
    try:
        result = engine.run()
    finally:
        me.P_INJURY_PER_DRIVE = original

    assert result.stats["Home"].injuries >= 1
    assert "injury" in [e.kind for e in result.events]


def test_apply_substitution_hook_respects_bench_and_cap():
    home = _team_with_bench("Home")
    away = _team_with_bench("Away")
    home.lineup.add_bench(_reserve(0))
    engine = MatchEngine(home, away, seed=5)
    engine.run()  # populates _active/_bench

    # No bench left for Away (never added any).
    assert engine.apply_substitution(away, Position.HOOKER) is False


def test_no_more_than_max_substitutions_per_team():
    home = _team_with_bench("Home")
    away = _team_with_bench("Away")
    for number in range(8):
        home.lineup.add_bench(_reserve(number))
    engine = MatchEngine(home, away, seed=1)
    from rugby_sim.engine.old import personnel as me
    original = me.P_INJURY_PER_DRIVE
    me.P_INJURY_PER_DRIVE = 1.0
    try:
        result = engine.run()
    finally:
        me.P_INJURY_PER_DRIVE = original
    assert result.stats["Home"].substitutions <= MAX_SUBSTITUTIONS


def test_advance_to_and_finish_produce_the_same_shape_as_run():
    home = _team_with_bench("Home")
    away = _team_with_bench("Away")
    engine = MatchEngine(home, away, seed=42)
    engine.advance_to(20)
    # drives are 1-4 minutes each, so a checkpoint can overshoot slightly -
    # "at least 20" is the actual contract, not an exact minute
    assert 20 <= engine.minute <= 20 + 4
    assert not engine.is_finished()
    result = engine.finish()
    assert result.player_of_the_match is not None or result.player_stats == []
    assert result.score_home >= 0 and result.score_away >= 0

    # a second call to finish() must not double-finalize (e.g. double-count
    # territory % or re-run Player of the Match selection differently)
    result_again = engine.finish()
    assert result_again is result
    assert result_again.score_home == result.score_home


def test_run_interactive_allows_a_manual_substitution_at_a_checkpoint():
    home = _team_with_bench("Home")
    away = _team_with_bench("Away")
    reserve = _reserve(0)
    home.lineup.add_bench(reserve)
    # Reseeded (7 -> 1): a later engine addition this session (grubber/chip
    # kick types, the period-caution strategy tier) shifted this seed's RNG
    # consumption enough that an auto (injury/tactical) substitution now
    # uses up the small bench before this test's own manual-substitution
    # checkpoint - same documented reseed convention this file's own
    # history already uses for every prior per-drive-roll addition.
    engine = MatchEngine(home, away, seed=1)

    checkpoints_seen = []

    def on_checkpoint(eng, minute):
        checkpoints_seen.append(minute)
        if len(checkpoints_seen) == 2:  # the "40" checkpoint
            starting_hooker = eng.active_lineup(home)[Position.HOOKER].player
            made_sub = eng.apply_substitution(home, Position.HOOKER, bench_player=reserve)
            assert made_sub is True
            assert eng.active_lineup(home)[Position.HOOKER].player is reserve
            assert eng.active_lineup(home)[Position.HOOKER].player is not starting_hooker

    result = engine.run_interactive([20, 40, 60], on_checkpoint)
    # checkpoints can overshoot slightly (1-4 minute drive granularity) but
    # must be reached in order and each at or past its target
    assert len(checkpoints_seen) == 3
    for target, seen in zip([20, 40, 60], checkpoints_seen):
        assert target <= seen <= target + 4
    assert result.stats["Home"].substitutions >= 1
    assert "substitution" in [e.kind for e in result.events]


def test_apply_substitution_rejects_a_player_not_on_the_bench():
    home = _team_with_bench("Home")
    away = _team_with_bench("Away")
    home.lineup.add_bench(_reserve(0))
    engine = MatchEngine(home, away, seed=1)
    engine.start()
    not_on_bench = ENGLAND_SAMPLE[1]
    assert engine.apply_substitution(home, Position.HOOKER, bench_player=not_on_bench) is False
