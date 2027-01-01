"""What tactics do in the Old Engine. Which of them suits whom is in
`test_matchups.py`."""

from statistics import mean

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.old.game_plan import CAREFUL, CAREFUL_MINUTES
from rugby_sim.engine.rules.matchups import plan_pays, strengths
from rugby_sim.engine.rules.tactics import KICK_STYLE_BOOST, OTHER_KICKS, TACTIC_CHOICES

from squads import make_squad

BALANCED = {axis: "balanced" for axis in TACTIC_CHOICES}


def started(home_plan=None, away_plan=None, seeds=(1, 2), **more):
    home, away = (make_squad(name, seed) for name, seed in zip(("Home", "Away"), seeds))
    engine = MatchEngine(home, away, seed=1, tactics={"Home": home_plan or {}, "Away": away_plan or {}}, **more)
    engine.start()
    return engine


# -- choosing -----------------------------------------------------------------

def test_a_choice_replaces_what_suits_the_line_up():
    engine, untouched = started({"attack_shape": "forward_heavy", "defensive_style": "drift"}), started()
    assert engine._attack_shape_tendency(engine.home) == 0.8
    assert engine._defensive_style(engine.home) == -0.8
    assert engine._kick_tendency(engine.home) == untouched._kick_tendency(untouched.home) != 0
    assert engine._attack_shape_tendency(engine.away) == untouched._attack_shape_tendency(untouched.away) != 0


def test_the_manager_can_change_the_plan_during_the_match():
    engine = started({"attack_shape": "backs_heavy"})
    engine.advance_to(30)
    engine.update_tactics("Home", {"defensive_style": "blitz", "kick_style": "chip"})
    assert engine._attack_shape_tendency(engine.home) == -0.8  # as before
    assert engine._defensive_style(engine.home) == 0.8
    engine.update_tactics("Home", {"attack_shape": "balanced"})
    assert engine._attack_shape_tendency(engine.home) == 0  # a choice too
    assert engine._kick_style_boost(engine.home, "chip") > 1


def test_what_does_not_exist_changes_nothing():
    engine = started({"attack_shape": "all_out", "kick_style": "banana", "mood": "happy"})
    untouched = started()
    assert engine._attack_shape_tendency(engine.home) == untouched._attack_shape_tendency(untouched.home)
    assert engine._kick_style_boost(engine.home, "grubber") == 1


def test_the_kick_that_a_manager_likes_takes_the_place_of_the_others():
    engine = started({"kick_style": "grubber"})
    assert engine._kick_style_boost(engine.home, "grubber") == KICK_STYLE_BOOST > 1
    assert engine._kick_style_boost(engine.home, "box_kick") == OTHER_KICKS < 1
    assert engine._kick_style_boost(engine.away, "grubber") == 1


# -- what a choice wins and costs ---------------------------------------------

def test_a_blitz_wins_balls_and_leaves_room():
    waiting, rushing = started(BALANCED, BALANCED), started(BALANCED, {**BALANCED, "defensive_style": "blitz"})
    # The same edge for both: this is about the rest.
    before, after = (engine._set_out(engine.home, engine.away) for engine in (waiting, rushing))
    assert after.ruck_lost > before.ruck_lost
    assert rushing._card_chance(rushing.away) > waiting._card_chance(waiting.away)
    chances = [engine._try_chance(engine.away, 0.0, 3, "attacking_22") for engine in (waiting, rushing)]
    assert chances[0] < chances[1]
    for engine in (waiting, rushing):
        engine._decay_stamina(engine.away, engine.home, 40)
    tired = [mean(engine.condition_for(slot.player) for slot in engine._active["Away"].values()) for engine in (waiting, rushing)]
    assert tired[1] < tired[0]


def test_the_plans_count_in_the_attack():
    """The edge of an attack moves by what the plans are worth, whatever they are."""
    neutral = started(BALANCED, BALANCED)
    without = neutral._set_out(neutral.home, neutral.away).edge
    own, theirs = (strengths(team.lineup.starters.values()) for team in (neutral.home, neutral.away))
    for axis, choices in TACTIC_CHOICES.items():
        for choice, plan in choices.items():
            attacks = axis != "defensive_style"
            plans = [{**BALANCED, axis: choice}, BALANCED]
            engine = started(*(plans if attacks else reversed(plans)))
            gained = engine._set_out(engine.home, engine.away).edge - without
            worth = plan_pays(axis, plan, own, theirs) if attacks else -plan_pays(axis, plan, theirs, own)
            assert gained == pytest.approx(worth / 100 * 5)


def test_a_favourite_counts_as_well():
    best = max(make_squad("Home", 1).lineup.starters.values(), key=lambda slot: slot.sub_ratings["attack"]).player.name
    engine, without = started(BALANCED, BALANCED, favored_players={"Home": best}), started(BALANCED, BALANCED)
    assert engine._set_out(engine.home, engine.away).edge > without._set_out(without.home, without.away).edge


def test_the_right_plans_win_more_than_the_wrong_ones():
    own, theirs = (strengths(make_squad(name, seed).lineup.starters.values()) for name, seed in (("Home", 1), ("Away", 2)))
    right = {axis: max(choices, key=lambda c: plan_pays(axis, choices[c], own, theirs)) for axis, choices in TACTIC_CHOICES.items()}
    wrong = {axis: min(choices, key=lambda c: plan_pays(axis, choices[c], own, theirs)) for axis, choices in TACTIC_CHOICES.items()}

    def margin(plan):
        results = [MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=seed, tactics={"Home": plan, "Away": BALANCED}).run()
                   for seed in range(80)]
        return mean(r.score_home - r.score_away for r in results)

    assert margin(right) > margin(wrong) + 4


# -- score and clock ----------------------------------------------------------

def test_a_side_that_is_behind_takes_risks_and_one_that_leads_does_not():
    engine = started()

    def pressure(minute, home, away):
        engine._minute, engine.result.score_home, engine.result.score_away = minute, home, away
        return engine._score_pressure(engine.home)

    assert pressure(20, 0, 21) == 0  # too early
    assert pressure(70, 7, 7) == 0
    assert pressure(70, 14, 0) < 0 < pressure(45, 0, 14) < pressure(78, 0, 14) <= 1


def test_both_halves_begin_carefully():
    engine = started()

    def risks(minute):
        engine._minute = minute
        return engine._careful_start()

    assert risks(0) == risks(40) == CAREFUL
    assert CAREFUL < risks(3) < risks(6) < risks(CAREFUL_MINUTES) == risks(20) == risks(79) == 1
