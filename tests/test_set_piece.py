"""Scrums and lineouts of the Old Engine: how many there are, and that the
players who take part in them decide them."""

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.models import Attributes, Lineup, Player, Position, Team
from rugby_sim.models.position import CATEGORY_POSITION_GROUPS


def _team(name, attrs=None):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        player = p if attrs is None else Player(
            p.name, p.nation, p.natural_position,
            Attributes(**{**p.attributes.as_dict(), **attrs}),
        )
        lineup.set_starter(player.natural_position, player)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_as_many_scrums_and_lineouts_as_in_a_real_match():
    # Both sides together, in the Six Nations: 12 to 14 scrums, 28 lineouts.
    results = [MatchEngine(_team("Home"), _team("Away"), seed=seed).run() for seed in range(30)]
    scrums, lineouts = (
        sum(getattr(stats, name) for result in results for stats in result.stats.values()) / len(results)
        for name in ("scrums_contested", "lineouts_contested")
    )
    assert 10 <= scrums <= 17
    assert 24 <= lineouts <= 33


def test_a_much_stronger_scrum_concedes_far_fewer_scrum_penalties():
    # `scrums_won` itself turned out to be the WRONG metric to check this
    # with: the team with the put-in wins their own clean ball the large
    # majority of the time regardless of scrum strength (realistic - most
    # real scrums ARE won by the put-in side), so `scrums_won` barely moves
    # with it at all (verified: 801 vs 814 over 150 seeds each - no real
    # signal). Scrum dominance shows up in the penalties instead
    # (`scrum_chances` in `engine/rules/set_pieces.py`) - a much stronger
    # scrum should concede far FEWER scrum penalties, which is directly,
    # reliably measurable (verified: 14 vs 24 conceded over 60 seeds for
    # this exact attribute pair).
    strong_attrs = dict(scrummaging=95, strength=90)
    weak_attrs = dict(scrummaging=15, strength=15)

    def scrum_penalties_conceded(home_attrs, seeds=60):
        total = 0
        for seed in range(seeds):
            home = _team("Home", attrs=home_attrs)
            away = _team("Away")
            result = MatchEngine(home, away, seed=seed).run()
            total += sum(e.kind == "penalty" and e.team == "Home" and "at the scrum" in e.text for e in result.events)
        return total

    assert scrum_penalties_conceded(strong_attrs) < scrum_penalties_conceded(weak_attrs)


class _ConstFakeRng:
    """A deterministic stand-in for `random.Random` whose `.random()`
    always returns the same high value - high enough to miss every
    probability check in `_resolve_drive`/`_resolve_phase` (card, origin,
    try/penalty/turnover/error), so a drive resolved with this always
    takes the `"open_play"` origin branch and every phase "continues"
    (falls through to the `MAX_PHASES_PER_DRIVE`-exhausted "held up"
    ending) - deterministic, not reliant on finding a lucky seed."""

    def __init__(self, value=0.99):
        self.value = value

    def random(self):
        return self.value

    def choice(self, seq):
        return seq[0]

    def choices(self, population, weights=None, k=1):
        return [population[0]] * k


def test_open_play_origin_drive_never_touches_set_piece_stats():
    home, away = _team("Home"), _team("Away")
    engine = MatchEngine(home, away, seed=5)
    engine.start()
    result = engine.result
    engine.rng = _ConstFakeRng(0.99)

    engine._resolve_drive(home, away)

    assert result.stats["Home"].scrums_won == 0
    assert result.stats["Home"].lineouts_won == 0
    assert result.stats["Away"].scrums_won == 0
    assert result.stats["Away"].lineouts_won == 0


def test_jumpers_and_front_row_are_who_they_should_be():
    engine = MatchEngine(_team("Home"), _team("Away"), seed=1)
    engine.start()
    playing = {id(slot.player): position for position, slot in engine._active["Home"].items()}
    assert playing[id(engine._jumper(engine.home))] in CATEGORY_POSITION_GROUPS["lineout"]
    front_row = engine._front_row(engine.home)
    assert {playing[id(player)] for player in front_row} == {Position.LOOSEHEAD_PROP, Position.TIGHTHEAD_PROP}
    best, weakest = (player.attributes.scrummaging for player in front_row)
    assert best >= weakest
