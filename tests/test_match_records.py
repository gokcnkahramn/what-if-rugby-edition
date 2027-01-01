"""A match somebody has left comes back as it was, on both engines: another time it is played
up to the same moment, with the same decisions."""

import pickle
from dataclasses import replace

import pytest

from rugby_sim.match_sessions import ENGINES, create_session
from rugby_sim.match_sessions.as_json import session_json
from rugby_sim.match_sessions.record import bring_back, record_of
from rugby_sim.models import Position
from rugby_sim.webapp_state import _register
from tests.app_client import play_to
from tests.squads import make_squad


@pytest.fixture(params=ENGINES)
def engine(request):
    return request.param


def _new_match(**how):
    """Every time out of other objects, as after the game was closed."""
    home, away, others = make_squad("Harbour", 1), make_squad("Valley", 2), make_squad("Reserves", 3)
    reserves = others.lineup.matchday_squad()
    for team in (home, away, others):
        _register(team.lineup.matchday_squad())
    return create_session(home=home, away=away, managed_sides=["home"], reserves={"home": reserves}, **how)


def _after_a_restart(match):
    return bring_back(pickle.loads(pickle.dumps(record_of(match))), _new_match)


def _what_is_seen(match):
    """Ids are given out anew, and the picture has nothing else in it that could be told apart."""
    def without_ids(value):
        if isinstance(value, dict):
            return {key: without_ids(one) for key, one in value.items() if key not in ("id", "captain", "player", "paused")}
        return [without_ids(one) for one in value] if isinstance(value, list) else value
    return without_ids(session_json(match))


def _decide_all_kinds_of_things(match):
    """Before kick-off and later on."""
    bench = match.sheet("home").bench
    match.substitute("home", Position.HOOKER, bench[0].player)
    match.call_up("home", bench[3].player, match.sheet("home").reserves[5].player)
    match.swap("home", Position.LEFT_WING, Position.RIGHT_WING)
    match.set_tactics("home", {"kick_style": "box_kick", "kick_tendency": "kick_heavy", "favored_player": match.sheet("home").bench[1].player.name})
    match.plan_changes("home", [(match.sheet("home").bench[2].player, Position.TIGHTHEAD_PROP, 52)])
    match.kick_off()
    play_to(match, 12, penalties="touch", step=2)
    match.substitute("home", Position.FULLBACK, match.sheet("home").bench[6].player)
    match.swap("home", Position.BLINDSIDE_FLANKER, Position.OPENSIDE_FLANKER)
    play_to(match, 17, penalties="touch", step=2)
    match.set_tactics("home", {"kick_style": "chip"})


def test_a_match_comes_back_as_it_was_left(engine):
    match = _new_match(engine=engine, seed=11)
    _decide_all_kinds_of_things(match)
    play_to(match, 27, penalties="touch", step=2)
    match.pause()
    again = _after_a_restart(match)
    assert again is not match and again.id == match.id and not again.begins_again
    assert again.paused and again.minute == match.minute
    assert _what_is_seen(again) == _what_is_seen(match)
    # And it is the same one from there on.
    steps = match.game.steps * 5 // 4
    for one in (match, again):
        while one.game.steps < steps:
            if one.pending_penalty:
                one.decide_penalty("touch")
            one.game.play_to(steps)
    assert _what_is_seen(again) == _what_is_seen(match)


def test_a_line_up_comes_back_before_the_match(engine):
    match = _new_match(engine=engine, seed=4)
    match.pick("home")
    match.swap("home", Position.LEFT_WING, Position.FULLBACK)
    match.choose_engine("old")
    again = _after_a_restart(match)
    assert not again.kicked_off and not again.paused and again.engine == "old"
    assert _what_is_seen(again) == _what_is_seen(match)


def test_what_is_left_to_the_assistant_is_played_to_the_end(engine):
    match = _new_match(engine=engine, seed=5)
    match.kick_off()
    play_to(match, 60, penalties="touch", step=2)
    match.simulate_to_the_end()
    again = _after_a_restart(match)  # the game was closed in the same moment
    while not match.finished:
        match.watch_for(1000)
    assert again.finished and not again.paused
    assert [line.text for line in again.events] == [line.text for line in match.events]


def test_a_moment_that_is_shown_again_is_over_when_the_match_comes_back(engine):
    """Somebody who only watches the moments sees what the engine has played before."""
    match = _new_match(engine=engine, seed=8)
    match.kick_off()
    match.set_view("moments")
    for _ in range(150):
        match.watch_for(0.5)
        if match.pending_penalty:
            match.decide_penalty("posts" if match.pending_penalty.can_go_for_posts else "touch")
        if match.paused:
            match.resume()
    again = _after_a_restart(match)
    assert not again.begins_again and again.view == "moments"
    assert again.game.moment == match.game.moment


def test_a_match_the_engine_plays_otherwise_by_now_begins_again(engine, caplog):
    match = _new_match(engine=engine, seed=6)
    match.kick_off()
    play_to(match, 5, penalties="touch", step=2)
    record = record_of(match)
    again = bring_back(replace(record, left_at=record.left_at._replace(standing=("something else",))), _new_match)
    assert again.begins_again and not again.kicked_off and again.id == match.id
    assert session_json(again)["begins_again"] and "has to begin again" in caplog.text
