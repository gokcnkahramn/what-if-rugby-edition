"""A possession of the Old Engine is played phase by phase."""

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.old.chances import PHASE_TRY_RAMP
from rugby_sim.engine.old.drives import MAX_PHASES_PER_DRIVE
from rugby_sim.engine.rules.tactics import TACTIC_CHOICES

from squads import make_squad


@pytest.fixture
def phases_of_each_drive(monkeypatch):
    """How many phases every possession of a match took."""
    counts = []
    resolve_drive, resolve_phase = MatchEngine._resolve_drive, MatchEngine._resolve_phase

    def drive(self, *sides):
        counts.append(0)
        return resolve_drive(self, *sides)

    def phase(self, drive, number):
        counts[-1] += 1
        assert number == counts[-1]
        return resolve_phase(self, drive, number)

    monkeypatch.setattr(MatchEngine, "_resolve_drive", drive)
    monkeypatch.setattr(MatchEngine, "_resolve_phase", phase)
    return counts


def test_a_possession_ends_sooner_or_later(phases_of_each_drive):
    for seed in range(5):
        MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=seed).run()
    assert max(phases_of_each_drive) == MAX_PHASES_PER_DRIVE
    # None at all: a card, or a scrum or lineout that was lost.
    assert 0 in phases_of_each_drive


def test_most_carries_end_in_a_ruck_and_nearly_all_of_them_are_won():
    matches = [MatchEngine(make_squad("Home", 1), make_squad("Away", 2), seed=seed).run() for seed in range(10)]
    carries, won, lost = (sum(getattr(stats, name) for match in matches for stats in match.stats.values())
                          for name in ("carries", "rucks_won", "rucks_lost"))
    assert 0.6 * carries < won < 0.95 * carries
    assert 0.02 * won < lost < 0.08 * won


def test_a_try_needs_a_defence_that_is_no_longer_in_order():
    assert 0 < PHASE_TRY_RAMP[1] < PHASE_TRY_RAMP[2] < 1
    assert 3 not in PHASE_TRY_RAMP  # full strength from there on


def test_the_better_attack_scores_many_more_tries():
    no_plan = dict.fromkeys(TACTIC_CHOICES, "balanced")

    def tries(level):
        home, away = make_squad("Home", 1, level), make_squad("Away", 2)
        return sum(MatchEngine(home, away, seed=seed, tactics={"Home": no_plan, "Away": no_plan}).run().stats["Home"].tries
                   for seed in range(40))

    assert tries(76) > 1.8 * tries(56)
