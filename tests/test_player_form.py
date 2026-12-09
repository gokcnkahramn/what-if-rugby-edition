"""Verification for per-match player form ("gunun formu"): a real
FIFA/PES-style concept this engine had no equivalent of before - every
player gets a randomly rolled, discrete form level (-2..+2, bell-weighted,
see `PLAYER_FORM_LEVELS`/`PLAYER_FORM_WEIGHTS`) for THIS match only, which
nudges (never replaces) the specific individual's own rating wherever a
named player's own attribute already decides a real outcome (goal-kicking
success, the per-phase individual-break/kick mechanics) - never a whole
team's average, and never who gets picked for a role."""

from collections import Counter
from unittest.mock import patch

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.match_engine import PLAYER_FORM_LEVELS, PLAYER_FORM_WEIGHTS
from rugby_sim.models import Lineup, Position, Team


def _team(name):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_every_player_in_both_squads_gets_a_real_form_level_at_match_start():
    home, away = _team("Home"), _team("Away")
    engine = MatchEngine(home, away, seed=1)
    engine.start()
    all_players = (
        [slot.player for slot in home.lineup.starters.values()] + list(home.lineup.bench)
        + [slot.player for slot in away.lineup.starters.values()] + list(away.lineup.bench)
    )
    assert all_players, "sample squads must have real starters/bench to check"
    for player in all_players:
        level = engine._player_form.get(id(player))
        assert level is not None
        assert level in PLAYER_FORM_LEVELS


def test_form_roll_distribution_roughly_matches_the_bell_shaped_weights():
    engine = MatchEngine(_team("Home"), _team("Away"), seed=1)
    counts = Counter(engine._roll_form_level() for _ in range(6000))
    total_weight = sum(PLAYER_FORM_WEIGHTS)
    for level, weight in zip(PLAYER_FORM_LEVELS, PLAYER_FORM_WEIGHTS):
        expected_share = weight / total_weight
        actual_share = counts[level] / 6000
        assert abs(actual_share - expected_share) < 0.035
    # The centre level (0) must clearly dominate - a real bell shape, not
    # a flat/uniform roll.
    assert counts[0] > counts[-2] and counts[0] > counts[2]


def test_elite_form_measurably_raises_a_kickers_conversion_and_penalty_success_rate():
    def run_with_forced_form(level: int, seeds: int = 150) -> int:
        made = 0
        for seed in range(seeds):
            home, away = _team("Home"), _team("Away")
            engine = MatchEngine(home, away, seed=seed)
            with patch.object(MatchEngine, "_roll_form_level", return_value=level):
                result = engine.run()
            made += result.stats["Home"].conversions + result.stats["Home"].penalty_goals
        return made

    elite_made = run_with_forced_form(2)
    poor_made = run_with_forced_form(-2)
    assert elite_made > poor_made


def test_form_is_also_applied_team_wide_via_team_sub_rating_scrum_and_discipline():
    # `_team_sub_rating` (the chokepoint behind `scrum_atk/def`,
    # `discipline_atk/def`, `tackling_def`, `attack_rating`,
    # `handling_rating`, etc.) now runs every player's own sub-rating
    # through `_form_adjusted` too, not just the handful of individually-
    # named mechanics (goal-kicking, snipe/jackal/wing-break) - so a whole
    # front row having a poor day should concede measurably more scrum
    # penalties than one having a great day, with every real attribute
    # otherwise identical.
    def run_with_forced_home_form(level: int, seeds: int = 150) -> int:
        conceded = 0
        for seed in range(seeds):
            home, away = _team("Home"), _team("Away")
            engine = MatchEngine(home, away, seed=seed)
            engine.start()
            for slot in home.lineup.starters.values():
                engine._player_form[id(slot.player)] = level
            result = engine.finish()
            conceded += result.stats["Home"].penalties_conceded
        return conceded

    elite_conceded = run_with_forced_home_form(2)
    poor_conceded = run_with_forced_home_form(-2)
    assert poor_conceded > elite_conceded
