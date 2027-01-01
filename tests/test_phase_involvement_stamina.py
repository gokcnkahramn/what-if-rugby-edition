"""Verification for per-phase involvement stamina (match-engine-depth Phase
7): a player directly credited with a carry/tackle on a "continue" phase
(see `_credit_phase_continue`) now pays a small EXTRA stamina cost on top
of the existing once-per-drive team-wide decay - so a team's go-to
ball-carrier/tackler genuinely tires faster than a teammate who's rarely
involved, which the old once-per-drive-only model had no way to express."""

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.old.stamina import PHASE_INVOLVEMENT_STAMINA_COST, STAMINA_FLOOR
from rugby_sim.models import Lineup, Position, Team


def _team(name):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_apply_phase_involvement_stamina_is_small_and_floored():
    home, away = _team("Home"), _team("Away")
    engine = MatchEngine(home, away, seed=1)
    engine.start()
    player = home.lineup.starters[Position.SCRUM_HALF].player

    before = engine.condition_for(player)
    engine._apply_phase_involvement_stamina(player)
    after = engine.condition_for(player)
    assert abs((before - after) - PHASE_INVOLVEMENT_STAMINA_COST) < 1e-9

    # Repeated involvement can't push condition below the documented floor.
    for _ in range(1000):
        engine._apply_phase_involvement_stamina(player)
    assert engine.condition_for(player) == STAMINA_FLOOR


def test_the_player_who_does_all_the_work_is_more_tired_at_the_end():
    # The same seed twice. Who carries and tackles never changes what comes of
    # it, so the condition can only differ by the work itself.
    def condition_at_the_end(does_everything):
        engine = MatchEngine(_team("Home"), _team("Away"), seed=9)
        centre = engine.home.lineup.starters[Position.OUTSIDE_CENTRE]
        shares_of = engine._shares_of
        if does_everything:
            engine._shares_of = lambda team, statistic: (
                ([centre], [1.0]) if team is engine.home and statistic in ("carries", "tackles_made")
                else shares_of(team, statistic)
            )
        engine.run()
        return engine.condition_for(centre.player)

    assert condition_at_the_end(True) < condition_at_the_end(False)
