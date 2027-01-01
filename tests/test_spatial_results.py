"""What a competition learns from a match that was played on the Spatial Engine, and what
that match knows of the competition."""

import pytest

from rugby_sim.engine.spatial import cards
from rugby_sim.engine.spatial.result_adapter import spatial_result_to_match_result
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.fixture_pause import finish_user_fixture, user_fixture_hook
from rugby_sim.models.position import Position
from rugby_sim.tournament.matchday_team import MatchdayTeam
from rugby_sim.tournament.pausable import PausableSession
from tests.app_client import play_out
from tests.spatial_moments import agent, carries_it, kicked_off, play, play_until, told
from tests.squads import make_squad


@pytest.fixture
def sim():
    return kicked_off()


def _is_replaced(sim, side: str, position: Position) -> None:
    """The player has gone off and somebody from the bench plays there now."""
    before = agent(sim, side, position)
    assert sim.personnel.substitute(side, position, sim.personnel.bench[side][0])
    sim.next.scrum("home", (60.0, 35.0))
    play_until(sim, lambda: before not in sim.state.agents, 60)


def test_injuries_and_cards_of_players_who_left_the_field_count(sim, monkeypatch):
    monkeypatch.setattr(cards, "STRAIGHT_RED", 1.0)
    hooker, wing = agent(sim, "home", Position.HOOKER), agent(sim, "away", Position.LEFT_WING)
    cards.show(sim, wing)
    sim.personnel._hurt.append(hooker)
    sim.next.scrum("home", (60.0, 35.0))
    play_until(sim, lambda: hooker not in sim.state.agents, 60)

    result = spatial_result_to_match_result(sim)
    assert result.injured_players == [("Home", hooker.player)]
    assert result.injury_details[0]["layoff_matches"] >= 0 and result.injury_details[0]["team"] == "Home"
    assert result.carded_players == [("Away", wing.player, "red")]
    assert result.stats["Home"].injuries == 1 and result.stats["Away"].red_cards == 1


def test_tries_and_kicks_of_players_who_left_the_field_stay_theirs(sim):
    wing = carries_it(sim, "home", Position.LEFT_WING, 99.5).player
    play_until(sim, lambda: sim.state.score["home"] == 5, 5)
    kicker = sim.personnel.kicker("home")
    play_until(sim, lambda: told(sim)[-1].startswith("conversion"), 120)
    _is_replaced(sim, "home", Position.LEFT_WING)
    _is_replaced(sim, "home", kicker.position)

    result = spatial_result_to_match_result(sim)
    stats = {ps.player.name: ps for ps in result.player_stats}
    assert stats[wing.name].tries == 1 and stats[wing.name].position is Position.LEFT_WING
    kicks = stats[kicker.player.name]
    assert kicks.conversions + kicks.goal_kicks_missed == 1
    assert result.stats["Home"].tries == 1 and result.stats["Home"].conversions == kicks.conversions


def test_the_same_person_in_both_teams_is_counted_twice_not_mixed_up():
    home, away = make_squad("Home", 1), make_squad("Away", 2)
    both = home.lineup.starters[Position.OPENSIDE_FLANKER].player
    away.lineup.set_starter(Position.OPENSIDE_FLANKER, both)
    sim = SpatialSimulation(home, away, seed=5)
    sim.step()
    sim.box.note(agent(sim, "away", Position.OPENSIDE_FLANKER), tackles_made=3)
    counted = {ps.team: ps.tackles_made for ps in sim.box.players() if ps.player is both}
    assert counted == {"Home": 0, "Away": 3}
    assert sim.box.ratings()["away", both.name] > sim.box.ratings()["home", both.name]


def test_statistics_can_be_looked_at_during_the_match_without_changing_them(sim):
    play(sim, 120)
    once = [(ps.player.name, ps.minutes) for ps in sim.box.players()]
    assert [(ps.player.name, ps.minutes) for ps in sim.box.players()] == once
    assert all(minutes == pytest.approx(sim.state.minutes, abs=0.01) for _, minutes in once)


class Competition(PausableSession):
    """One that only has the user's match, on the Spatial Engine. `condition`: of the home side."""

    def __init__(self, my_team: str, home=None, condition=None, **fixture):
        super().__init__(my_team=my_team, engine="spatial", tactics={"attack_shape": "backs_heavy"}, favored_player=f"{my_team} Fly-half")
        home, away = MatchdayTeam(home or make_squad("Home", 1), condition or {}, [], []), MatchdayTeam(make_squad("Away", 2), {}, [], [])
        self.result = None

        def work():
            self.result = user_fixture_hook(self)(home, away, 3, **fixture)

        self.start(work)
        self.match.kick_off()
        self.sim = self.match.game._sim


@pytest.mark.parametrize("my_team, my_side, other_side", [("Home", "home", "away"), ("Away", "away", "home")])
def test_a_competition_hands_over_tactics_and_favourite(my_team, my_side, other_side):
    competition = Competition(my_team)
    mine, theirs = competition.sim.plans[my_side], competition.sim.plans[other_side]
    assert list(competition.match.setup.managed_sides) == [my_side]
    assert mine.attack_shape == -0.8 and mine.favourite == f"{my_team} Fly-half"
    assert theirs.favourite is None and theirs.attack_shape != -0.8


def test_a_competition_hands_over_who_is_tired_where_it_is_played_and_whether_it_needs_a_winner():
    home = make_squad("Home", 1)
    tired = home.lineup.starters[Position.NUMBER_8].player
    sim = Competition("Home", home, {id(tired): 58.0}, decide_winner=True, home_advantage_for="Away").sim
    assert agent(sim, "home", Position.NUMBER_8).stamina == pytest.approx(58, abs=0.01)
    assert agent(sim, "home", Position.HOOKER).stamina == pytest.approx(100, abs=0.01)
    assert sim.home_advantage_for == "Away" and sim.periods._decide_winner
    assert not Competition("Home").sim.periods._decide_winner


def test_a_competition_gets_the_result_and_keeps_what_the_manager_has_chosen():
    competition = Competition("Away")
    assert "hasn't finished" in finish_user_fixture(competition)
    competition.match.set_tactics("away", {"attack_shape": "forward_heavy"})
    play_out(competition.match)
    score = competition.match.score
    assert finish_user_fixture(competition) is None
    assert competition.status == "finished" and competition.match is None
    assert (competition.result.score_home, competition.result.score_away) == score
    assert (competition.engine, competition.tactics, competition.favored_player) == ("spatial", {"attack_shape": "forward_heavy"}, None)
    assert "no match" in finish_user_fixture(competition)


def test_nobody_starts_a_match_fresher_than_he_came(sim):
    home, away = make_squad("Home", 1), make_squad("Away", 2)
    tired = home.lineup.starters[Position.FLY_HALF].player
    sim = SpatialSimulation(home, away, seed=5, initial_condition={id(tired): 62.0})
    sim.step()
    play(sim, 120)
    assert agent(sim, "home", Position.FLY_HALF).stamina < 62.0
