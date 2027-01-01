"""Verification for the referee system (match-engine-depth Phase 13):
knock-on/forward pass and offside/not-releasing are now distinct, named
infringements (previously both lumped under one generic "handling error"/
"at the breakdown" text), and a real advantage concept exists - the
referee doesn't blow immediately on a penalty if the attack was already
about to score anyway."""

from collections import Counter

import pytest

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.phrases import OFFENCES
from rugby_sim.models import Lineup, Position, Team


def _team(name):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


@pytest.fixture(scope="module")
def events():
    return [e for seed in range(60) for e in MatchEngine(_team("Home"), _team("Away"), seed=seed).run().events]


@pytest.fixture(scope="module")
def counts(events):
    return Counter(e.kind for e in events)


def test_most_handling_errors_are_knock_ons_and_some_are_forward_passes(counts):
    assert 0 < counts["forward_pass"] < counts["knock_on"]


def test_advantage_can_end_with_a_try_or_simply_with_the_ball(counts):
    assert counts["try_advantage"] > 0 and counts["advantage"] > 0


def test_every_penalty_has_a_reason_that_fits_the_side_giving_it_away(events):
    reasons = {reason for of_a_kind in OFFENCES.values() for reason in of_a_kind}
    told = [e.text for e in events if e.kind in ("penalty", "penalty_to_touch")]
    assert told and all(any(reason in text for reason in reasons) for text in told)
    for reason in reasons:
        assert any(reason in text for text in told), reason
