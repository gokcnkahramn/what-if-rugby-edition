"""Cards in the Old Engine: the sin bin, the second yellow, the card report,
and that only a red keeps a player out of his side's next match."""

from dataclasses import replace

import pytest

from rugby_sim.competition_json import competition_json
from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.models import Lineup, Team
from rugby_sim.tournament.availability import TournamentAvailability
from rugby_sim.tournament.rankings import TeamRankingTracker
from rugby_sim.tournament.report import TournamentReport
from rugby_sim.webapp_state import _MATCH_RESULTS
from tests.squads import make_squad

YELLOW, RED = 0.5, 0.01  # a roll above and one below `STRAIGHT_RED`


class _Dice:
    """Always the colour that is asked for, and always the same player: the
    first one on the list who is still there."""

    def __init__(self, roll):
        self.roll = roll

    def random(self):
        return self.roll

    def choice(self, slots):
        return min(slots, key=lambda entry: entry[0].value)


def _team(name):
    lineup = Lineup()
    for player in ENGLAND_SAMPLE:
        lineup.set_starter(player.natural_position, player)
    lineup.captain = ENGLAND_SAMPLE[0]
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


@pytest.fixture
def engine():
    engine = MatchEngine(_team("Home"), _team("Away"), seed=1)
    engine.home.lineup.add_bench(replace(ENGLAND_SAMPLE[0], name="Reserve"))
    engine.start()
    return engine


def card(engine, minute, roll=YELLOW):
    """Somebody of the home side is carded. Returns the player and what the
    report says about it."""
    engine.rng, engine._minute = _Dice(roll), minute
    engine._issue_card(engine.home)
    return engine.result.carded_players[-1][1], engine.result.card_details[-1]


def test_a_second_yellow_is_a_red(engine):
    player, first = card(engine, 10)
    engine._expire_cards(engine.home, 20)  # back from the sin bin
    same_player, second = card(engine, 20)

    assert same_player is player
    assert (first["card_type"], first["escalated_second_yellow"]) == ("yellow", False)
    assert (second["card_type"], second["escalated_second_yellow"]) == ("red", True)
    assert ("Home", player, "red") in engine.result.carded_players
    stats = engine.result.stats["Home"]
    assert (stats.yellow_cards, stats.red_cards) == (1, 1)


@pytest.mark.parametrize("roll, back_after_ten_minutes", [(YELLOW, True), (RED, False)])
def test_a_carded_player_is_off_the_field(engine, roll, back_after_ten_minutes):
    home = engine.home
    before = engine.active_lineup(home)
    carded, _ = card(engine, 10, roll)
    position = next(p for p, slot in before.items() if slot.player is carded)

    def plays():
        return any(slot.player is carded for slot in engine._active["Home"].values())

    assert not plays()
    assert engine.is_off_field(home, position)
    assert engine.apply_substitution(home, position, bench_player=home.lineup.bench[0]) is False
    engine._expire_cards(home, 19)
    assert not plays()
    engine._expire_cards(home, 20)
    assert plays() is back_after_ten_minutes


def test_a_side_without_discipline_is_carded_more_often():
    home, away = make_squad("Home", 1), make_squad("Away", 2)
    for position, slot in list(home.lineup.starters.items()):
        attributes = replace(slot.player.attributes, discipline=20)
        home.lineup.set_starter(position, replace(slot.player, attributes=attributes))
    engine = MatchEngine(home, away, seed=1)
    engine.start()
    assert engine._card_chance(home) > 1.3 * engine._card_chance(away)


def test_nobody_is_sent_off_twice(engine):
    first, _ = card(engine, 5, RED)
    second, _ = card(engine, 15, RED)
    assert first is not second


@pytest.mark.parametrize("rolls, misses_a_match", [([YELLOW], False), ([RED], True), ([YELLOW, YELLOW], True)])
def test_only_a_red_costs_the_next_match(engine, rolls, misses_a_match):
    for minute, roll in zip((10, 20), rolls):
        engine._expire_cards(engine.home, minute)
        player, _ = card(engine, minute, roll)
    availability = TournamentAvailability()
    availability.record_match(engine.result)
    assert availability.is_sidelined("Home", player) is misses_a_match
    assert availability.matches_remaining("Home", player) == int(misses_a_match)


def test_the_cards_of_a_competition(engine):
    player, _ = card(engine, 33, RED)
    engine._minute = 80  # full time: this is about the one card
    engine.finish()
    availability = TournamentAvailability()
    availability.record_match(engine.result)

    [entry] = competition_json("Cup", TournamentReport("Cup", results=[engine.result]), availability, TeamRankingTracker())["cards"]
    assert entry.pop("match") in _MATCH_RESULTS
    assert entry == {
        "player": player.name, "team": "Home", "against": "Away", "minute": 33, "card": "red", "matches_left": 1,
    }
