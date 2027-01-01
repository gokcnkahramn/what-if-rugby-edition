"""Whole matches of the Spatial Engine: who is on the field, what is counted, and that a
match looks like one."""

from collections import Counter, defaultdict
from statistics import mean

import pytest

from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.engine.spatial.open_play import OpenPlay
from rugby_sim.engine.spatial.phase import Stoppage
from rugby_sim.engine.spatial.pitch import SIDES, gained
from rugby_sim.engine.spatial.result_adapter import spatial_result_to_match_result
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.position import FORWARDS, Position
from tests.spatial_moments import make_match, play, told
from tests.squads import make_squad

SEEDS = (11, 12)


class Watched:
    """A match that is played to its end, with notes about every step of it."""

    def __init__(self, seed: int):
        self.sim = sim = make_match(seed)
        self.most_on_the_field = Counter()
        self.nobody_there = 0  # steps with the ball in the hands of somebody who is off
        self.passes = []  # metres a pass went forward
        self.dead_s = 0.0
        throw = OpenPlay._throw

        def noted(play_, sim_, receiver):
            self.passes.append(gained(play_.side, play_.carrier.x, receiver.x))
            throw(play_, sim_, receiver)

        OpenPlay._throw = noted
        try:
            while not sim.finished:
                sim.step()
                self._look()
        finally:
            OpenPlay._throw = throw
        self.result = spatial_result_to_match_result(sim)

    def _look(self) -> None:
        state = self.sim.state
        for side in SIDES:
            self.most_on_the_field[side] = max(self.most_on_the_field[side], len(state.playing(side)))
        carrier = state.ball.carrier
        self.nobody_there += carrier is not None and not carrier.on_field
        self.dead_s += 0.1 if isinstance(self.sim.phase, Stoppage) else 0.0


@pytest.fixture(scope="module", params=SEEDS)
def match(request):
    return Watched(request.param)


def test_a_match_lasts_eighty_minutes_and_the_ball_is_in_play_for_less_than_half_of_it(match):
    minutes = match.sim.state.time / 60
    assert 80 <= minutes < 90, "with the time added on"
    assert 30 <= minutes - match.dead_s / 60 <= 46


def test_there_are_never_more_than_fifteen_and_the_ball_is_with_one_of_them(match):
    assert match.most_on_the_field == {"home": 15, "away": 15}
    assert match.nobody_there == 0


def test_passes_never_go_forward(match):
    assert len(match.passes) > 200
    assert max(match.passes) < 0


def test_the_score_is_what_was_scored(match):
    result = match.result
    for name, points in ((result.home.name, result.score_home), (result.away.name, result.score_away)):
        stats = result.stats[name]
        scored = stats.tries * 5 + stats.conversions * 2 + stats.penalty_goals * 3 + stats.drop_goals * 3
        assert points == scored == sum(ps.points for ps in result.player_stats if ps.team == name)


def test_a_side_has_done_what_its_players_have_done(match):
    fields = {"tries": "tries", "carries": "carries", "metres_gained": "metres_gained", "passes": "passes",
              "tackles_made": "tackles_made", "tackles_missed": "tackles_missed", "defenders_beaten": "defenders_beaten",
              "penalties_conceded": "penalties_conceded", "knock_ons": "handling_errors", "kicks": "kicks_attempted"}
    for name, stats in match.result.stats.items():
        own = [ps for ps in match.result.player_stats if ps.team == name]
        for of_player, of_side in fields.items():
            assert sum(getattr(ps, of_player) for ps in own) == getattr(stats, of_side), of_player


def test_what_one_side_wins_the_other_one_loses(match):
    home, away = match.result.stats.values()
    for own, other in ((home, away), (away, home)):
        assert own.turnovers_won == other.turnovers_conceded
        assert own.defenders_beaten == other.tackles_missed
        assert own.lineouts_won <= own.lineouts_contested and own.scrums_won <= own.scrums_contested
        assert own.lineouts_won + other.lineouts_won > 0
    assert home.territory_pct + away.territory_pct == pytest.approx(100)


def test_the_minutes_of_everybody_add_up(match):
    for name in match.result.stats:
        own = [ps for ps in match.result.player_stats if ps.team == name]
        assert max(ps.minutes for ps in own) <= 80.01
        for_cards = sum(80 - ps.minutes if ps.red_cards else 12 * ps.yellow_cards for ps in own)
        missing = 15 * 80 - sum(ps.minutes for ps in own)
        # The rest is the time in which one walks off and the other one isn't there yet.
        assert -0.01 <= missing <= for_cards + 5


def test_everybody_does_the_work_of_his_position(match):
    own = defaultdict(Counter)
    for ps in match.result.player_stats:
        own[ps.position].update(passes=ps.passes, tackles=ps.tackles_made, carries=ps.carries, kicks=ps.kicks)
    assert max(own, key=lambda p: own[p]["passes"]) is Position.SCRUM_HALF
    assert max(own, key=lambda p: own[p]["kicks"]) in (Position.SCRUM_HALF, Position.FLY_HALF)
    pack = sum(own[p]["tackles"] for p in FORWARDS) / 8
    others = sum(own[p]["tackles"] for p in own if p not in FORWARDS) / 7
    assert pack > 1.4 * others


def _condition_after_the_whole_match(player_stats: list, condition_of) -> list:
    return [condition_of(ps.player) for ps in player_stats if ps.minutes > 79.9]


def test_a_match_tires_as_much_as_one_of_the_old_engine(match):
    """In a season both decide who is fresh for the next round."""
    condition = {id(a.player): a.stamina for a in match.sim.state.agents}
    here = _condition_after_the_whole_match(match.result.player_stats, lambda player: condition[id(player)])
    there = []
    for seed in range(8):
        old = MatchEngine(match.sim.home, match.sim.away, seed=seed)
        there += _condition_after_the_whole_match(old.run().player_stats, old.condition_for)
    assert mean(here) == pytest.approx(mean(there), abs=9), "one match of this engine is up to five points off its own average"
    assert all(4 <= stats.substitutions <= 8 for stats in match.result.stats.values())


def test_a_match_is_told_like_one(match):
    kinds = Counter(told(match.sim))
    assert {"penalty", "kick_in_play", "knock_on", "substitution", "half_time"} <= set(kinds)
    assert kinds["half_time"] == 1
    assert sum(n for kind, n in kinds.items() if kind.startswith("try_")) == sum(s.tries for s in match.result.stats.values())
    assert not any("{" in e.text or "None" in e.text for e in match.result.events)
    minutes = [e.minute for e in match.result.events]
    assert minutes == sorted(minutes) and minutes[-1] <= 80


def _moment(sim) -> tuple:
    return (sim.state.score_home, sim.state.score_away, [a.point for a in sim.state.agents], [e.text for e in sim.story.events])


def test_the_same_seed_gives_the_same_match_and_another_one_does_not():
    one, same, other = make_match(7), make_match(7), make_match(8)
    for sim in (one, same, other):
        play(sim, 240)
    assert _moment(one) == _moment(same) != _moment(other)


def test_the_words_never_change_what_happens(monkeypatch):
    one, other = make_match(7), make_match(7)
    monkeypatch.setattr(other.story._narrator, "says", lambda *args, **details: "")
    for sim in (one, other):
        play(sim, 240)
    assert _moment(one)[:3] == _moment(other)[:3]


def test_a_team_without_enough_players_is_refused():
    home = make_squad("Home", 1)
    del home.lineup.starters[Position.HOOKER]
    with pytest.raises(ValueError, match="Home lineup invalid"):
        SpatialSimulation(home, make_squad("Away", 2))
