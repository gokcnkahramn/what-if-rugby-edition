"""What single players of the Old Engine do by themselves: a better one does it
more often, it is told under his name and it counts for him."""

from dataclasses import replace

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.rules.zones import Side, Zone
from rugby_sim.models.position import Position as P

from squads import make_squad

NO_PLAN = {"attack_shape": "balanced", "defensive_style": "balanced", "kick_tendency": "balanced"}
BLITZ, DRIFT = ({**NO_PLAN, "defensive_style": style} for style in ("blitz", "drift"))


def started(position=None, abilities=(), value=50, home_plan=NO_PLAN, away_plan=NO_PLAN, level=66):
    """A match in which Home attacks on the left, close to the line. `value`
    is what its player at `position` has of these abilities."""
    home = make_squad("Home", 1, level)
    if position:
        player = home.lineup.starters[position].player
        attributes = replace(player.attributes, **dict.fromkeys(abilities, value))
        home.lineup.set_starter(position, replace(player, attributes=attributes))
    engine = MatchEngine(home, make_squad("Away", 2), seed=1, tactics={"Home": home_plan, "Away": away_plan})
    engine.start()
    engine._zone, engine._side = Zone.AWAY_TRYLINE, Side.LEFT
    return engine


def breaks(engine, zone="attacking_tryline"):
    return {b.told_as: b for b in engine._individual_breaks(engine.home, engine.away, zone)}


@pytest.mark.parametrize("kind, position, abilities", [
    ("try_snipe", P.SCRUM_HALF, ("pace", "game_intelligence")),
    ("try_wing", P.LEFT_WING, ("footwork", "pace")),
    ("try_cross_field", P.FLY_HALF, ("kicking_game", "game_intelligence")),
    ("try_cross_field", P.RIGHT_WING, ("aerial", "pace")),
    ("try_grubber", P.SCRUM_HALF, ("kicking_game", "game_intelligence")),
    ("try_grubber", P.LEFT_WING, ("pace", "footwork")),
])
def test_the_better_player_gets_through_more_often(kind, position, abilities):
    ordinary, good, best = (breaks(started(position, abilities, value))[kind].chance for value in (55, 75, 95))
    assert ordinary <= good <= best and ordinary < best


def test_a_chip_needs_the_room_behind_a_line_that_rushes_up():
    assert "try_chip" in breaks(started(away_plan=BLITZ), "attacking_22")
    assert "try_chip" not in breaks(started(), "attacking_22")
    assert "try_chip" not in breaks(started(away_plan=BLITZ), "attacking_tryline")


def test_a_drift_defence_stops_the_runner_rather_than_the_kick_over_it():
    before, after = breaks(started(level=80)), breaks(started(level=80, away_plan=DRIFT))
    left = {kind: after[kind].chance / before[kind].chance for kind in ("try_snipe", "try_wing", "try_cross_field")}
    assert left["try_snipe"] == pytest.approx(left["try_wing"])
    assert left["try_snipe"] < left["try_cross_field"] < 1


@pytest.mark.parametrize("style, kind", [("grubber", "try_grubber"), ("cross_field", "try_cross_field")])
def test_the_kick_that_the_manager_likes_is_tried_more_often(style, kind):
    usual, likes_it = (breaks(started(level=80, home_plan={**NO_PLAN, "kick_style": s})) for s in ("auto", style))
    assert likes_it[kind].chance > 1.4 * usual[kind].chance
    assert likes_it["try_snipe"].chance == usual["try_snipe"].chance


@pytest.mark.parametrize("position, kind", [(P.NUMBER_8, "try_scrum"), (P.HOOKER, "try_maul")])
def test_a_strong_forward_drives_over_more_often(position, kind):
    def tries(value):
        engine = started(position, ("strength", "game_intelligence"), value)
        return sum(engine._close_to_the_line(engine.home, position, kind, 0.2) == "try" for _ in range(400))

    assert tries(95) > 1.5 * tries(50)


def test_only_a_good_openside_flanker_steals_balls_of_his_own():
    ordinary, good, best = (
        engine._fetcher_chance(engine.home)
        for engine in (started(P.OPENSIDE_FLANKER, ("tackle_technique", "game_intelligence"), v) for v in (45, 75, 95))
    )
    assert 0 == ordinary < good <= best


def test_half_backs_who_kick_well_kick_for_ground_more_often():
    def kicks(value):
        engine = started(P.FLY_HALF, ("kicking_game",), value)
        engine._zone = Zone.HOME_22
        return sum(engine._kick_for_territory(engine.home, engine.away, "own_22") is not None for _ in range(400))

    assert kicks(95) > 1.2 * kicks(50)


@pytest.fixture(scope="module")
def matches():
    """Between two strong sides that rush up."""
    home, away = make_squad("Home", 1, 80), make_squad("Away", 2, 80)
    tactics = {"Home": BLITZ, "Away": BLITZ}
    return [MatchEngine(home, away, seed=seed, tactics=tactics).run() for seed in range(150)]


@pytest.mark.parametrize("kind, who", [
    ("try_snipe", {P.SCRUM_HALF}), ("try_scrum", {P.NUMBER_8}), ("try_maul", {P.HOOKER}),
    *((kind, {P.LEFT_WING, P.RIGHT_WING}) for kind in ("try_wing", "try_cross_field", "try_grubber", "try_chip")),
    *((kind, {P.SCRUM_HALF, P.FLY_HALF}) for kind in ("territorial_kick", "charge_down")),
])
def test_it_happens_and_is_told_about_the_right_player(matches, kind, who):
    events = [(result, event) for result in matches for event in result.events if event.kind == kind]
    assert events
    for result, event in events:
        [his] = [ps for ps in result.player_stats if (ps.team, ps.player.name) == (event.team, event.player)]
        assert his.position in who
        assert his.tries > 0 or not kind.startswith("try")
        assert event.player in event.text
