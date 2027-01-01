"""Who is on the field in the Spatial Engine: replacements, swaps, injuries and cards."""

import pytest

from rugby_sim.engine.spatial import cards, personnel
from rugby_sim.engine.spatial.constants import FIELD_X_MAX, FIELD_Y_MAX
from rugby_sim.engine.spatial.periods import SECOND_HALF
from rugby_sim.engine.spatial.phase import Stoppage
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.position import Position
from tests.spatial_moments import agent, carries_it, kicked_off, make_match, play, play_until, told
from tests.squads import make_squad

CORNERS = [(x, y) for x in (0.0, FIELD_X_MAX) for y in (0.0, FIELD_Y_MAX)]


@pytest.fixture
def sim():
    return kicked_off()


def _names(sim, side: str) -> list:
    return [a.player.name for a in sim.state.playing(side)]


def _stoppage(sim, seconds: float = 60) -> None:
    """A scrum is set, and it takes its time."""
    sim.next.scrum("home", (60.0, 35.0))
    sim.phase.left = seconds


# -- replacements ----------------------------------------------------------------------

def test_a_replacement_waits_for_the_ball_to_be_dead(sim):
    carries_it(sim, "away", Position.NUMBER_8, 50)
    hooker, fresh = agent(sim, "home", Position.HOOKER), sim.personnel.bench["home"][0]
    assert sim.personnel.substitute("home", Position.HOOKER, fresh)
    play(sim, 1)
    assert hooker.on_field and hooker.substituting, "still on, and marked"
    assert sim.personnel.used == {"home": 1, "away": 0}
    _stoppage(sim)
    assert not hooker.on_field


def test_who_goes_off_has_left_through_a_corner_before_the_other_one_appears(sim):
    hooker, fresh = agent(sim, "home", Position.HOOKER), sim.personnel.bench["home"][0]
    sim.personnel.substitute("home", Position.HOOKER, fresh)
    _stoppage(sim)
    here = []
    while hooker in sim.state.agents:
        assert fresh.name not in _names(sim, "home"), "never both"
        here.append(hooker.point)
        sim.step()
    assert min(abs(here[-1][0] - x) + abs(here[-1][1] - y) for x, y in CORNERS) < 2.5
    incoming = agent(sim, "home", Position.HOOKER)
    assert incoming.player is fresh and incoming.new_until > sim.state.time
    assert len(sim.state.playing("home")) == 15
    [line] = [e for e in sim.story.events if e.kind == "substitution"]
    assert fresh.name in line.text and hooker.player.name in line.text


def test_whoever_has_been_replaced_does_not_come_back(sim):
    hooker, fresh = agent(sim, "home", Position.HOOKER).player, sim.personnel.bench["home"][0]
    sim.personnel.substitute("home", Position.HOOKER, fresh)
    assert hooker not in sim.personnel.bench["home"] and fresh not in sim.personnel.bench["home"]
    assert not sim.personnel.substitute("home", Position.HOOKER, hooker)
    assert not sim.personnel.substitute("home", Position.HOOKER, sim.personnel.bench["home"][0]), "he is on his way off"


def test_eight_replacements_and_no_more(sim):
    sim.personnel.used["home"] = 8
    assert not sim.personnel.substitute("home", Position.HOOKER, sim.personnel.bench["home"][0])


def test_before_kick_off_it_is_team_selection():
    sim = make_match()
    hooker, other = agent(sim, "home", Position.HOOKER).player, sim.personnel.bench["home"][0]
    assert sim.personnel.substitute("home", Position.HOOKER, other)
    assert agent(sim, "home", Position.HOOKER).player is other
    assert hooker in sim.personnel.bench["home"] and sim.personnel.used["home"] == 0
    assert not told(sim)


def test_the_coach_brings_on_his_bench_but_not_that_of_a_managed_side():
    sim = kicked_off()
    sim.manual_penalty_sides = {"home"}
    sim.periods._now = SECOND_HALF
    sim.state.clock_seconds, sim.state.period_ends_at = 76 * 60, 80 * 60
    for _ in range(10):
        _stoppage(sim)
        play(sim, 20)
    assert sim.personnel.used["home"] == 0 and 5 <= sim.personnel.used["away"] <= 8
    assert len(sim.state.playing("away")) == 15


def test_two_players_change_positions(sim):
    ten, fifteen = (agent(sim, "home", p) for p in (Position.FLY_HALF, Position.FULLBACK))
    assert sim.personnel.swap("home", Position.FLY_HALF, Position.FULLBACK)
    assert (ten.position, fifteen.position) == (Position.FULLBACK, Position.FLY_HALF)
    assert ten.slot.fit_rating == ten.player.rating_at(Position.FULLBACK)
    assert not sim.personnel.swap("home", Position.HOOKER, Position.HOOKER)
    assert told(sim)[-1] == "swap"


# -- injuries -----------------------------------------------------------------------------

def _gets_hurt(sim, side: str, position: Position):
    hurt = agent(sim, side, position)
    sim.personnel._hurt.append(hurt)
    _stoppage(sim)
    return hurt


def test_somebody_who_is_hurt_is_replaced_by_the_best_one_for_his_place(sim):
    bench = list(sim.personnel.bench["away"])
    hurt = _gets_hurt(sim, "away", Position.SCRUM_HALF)
    [injury] = sim.state.injuries
    assert injury["player"] == hurt.player.name and injury["team"] == "away"
    assert injury["layoff_matches"] >= 0 and injury["type"] and injury["severity"]
    play_until(sim, lambda: len(sim.state.playing("away")) == 15, 60)
    assert agent(sim, "away", Position.SCRUM_HALF).player is max(bench, key=lambda p: p.rating_at(Position.SCRUM_HALF))
    assert sim.personnel.used["away"] == 1 and sim.box.teams["away"].injuries == 1


def test_without_a_bench_a_side_plays_on_with_one_less():
    home, away = make_squad("Home", 1), make_squad("Away", 2)
    away.lineup.bench.clear()
    sim = SpatialSimulation(home, away, seed=5)
    sim.step()
    _gets_hurt(sim, "away", Position.SCRUM_HALF)
    play(sim, 40)
    assert len(sim.state.playing("away")) == 14
    assert "injury_without_cover" in told(sim) and not sim.state.substitutions


def test_hard_work_gets_somebody_hurt_now_and_then_and_more_often_when_tired(sim, monkeypatch):
    pack = sim.state.playing("home")[:8]

    def hurt_in_a_thousand() -> int:
        found = 0
        for _ in range(1000):
            sim.personnel.maybe_hurt(pack, "scrum")
            found += len(sim.personnel._hurt)
            sim.personnel._hurt.clear()
        return found

    monkeypatch.setitem(personnel.HURT, "scrum", 0.1)
    fresh = hurt_in_a_thousand()
    for a in pack:
        a.stamina = 20
    assert 60 < fresh < 0.75 * hurt_in_a_thousand()


# -- cards -----------------------------------------------------------------------------------

def _shown(sim, monkeypatch, side: str, position: Position, straight_red: float = 0.0):
    monkeypatch.setattr(cards, "STRAIGHT_RED", straight_red)
    culprit = agent(sim, side, position)
    cards.show(sim, culprit)
    return culprit


def test_a_yellow_card_costs_ten_minutes(sim, monkeypatch):
    culprit = _shown(sim, monkeypatch, "home", Position.BLINDSIDE_FLANKER)
    assert len(sim.state.playing("home")) == 14 and sim.state.cards[0]["card_type"] == "yellow"
    sim.state.time += 9 * 60
    _stoppage(sim)
    assert not culprit.on_field
    sim.state.time += 61
    _stoppage(sim)
    assert culprit.on_field and len(sim.state.playing("home")) == 15


def test_a_red_card_and_a_second_yellow_one_are_for_the_rest_of_the_match(sim, monkeypatch):
    lock = _shown(sim, monkeypatch, "home", Position.LOCK_1, straight_red=1.0)
    flanker = _shown(sim, monkeypatch, "home", Position.OPENSIDE_FLANKER)
    sim.state.time += 601
    _stoppage(sim)
    assert flanker.on_field and not lock.on_field
    _shown(sim, monkeypatch, "home", Position.OPENSIDE_FLANKER)
    assert [c["card_type"] for c in sim.state.cards] == ["red", "yellow", "red"]
    assert sim.state.cards[-1]["escalated_second_yellow"]
    sim.state.time += 1200
    _stoppage(sim)
    assert not flanker.on_field and len(sim.state.playing("home")) == 13
    assert sim.box.teams["home"].red_cards == 2 and sim.box.teams["home"].yellow_cards == 1


def test_nobody_is_brought_on_for_somebody_who_has_been_sent_off(sim, monkeypatch):
    fresh = sim.personnel.bench["home"][3]
    assert sim.personnel.substitute("home", Position.LOCK_1, fresh)
    _shown(sim, monkeypatch, "home", Position.LOCK_1, straight_red=1.0)
    _stoppage(sim)
    play(sim, 20)
    assert len(sim.state.playing("home")) == 14
    assert fresh in sim.personnel.bench["home"] and sim.personnel.used["home"] == 0


def test_who_is_off_the_field_takes_no_part(sim, monkeypatch):
    culprit = _shown(sim, monkeypatch, "home", Position.SCRUM_HALF)
    assert isinstance(sim.phase, Stoppage) or culprit not in sim.state.free("home")
    assert culprit not in sim.state.playing("home")
    play(sim, 300)
    assert sim.state.ball.carrier is not culprit
    assert sim.box.of("home", culprit.player).passes <= 1
