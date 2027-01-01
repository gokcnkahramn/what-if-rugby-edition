"""A match that somebody watches and manages is the same thing on both engines: the same
commands, the same data. Every test here runs on each of them."""

import json

import pytest

from rugby_sim.engine.moments import moment_of
from rugby_sim.match_sessions import ENGINES, Refused, create_session
from rugby_sim.match_sessions.as_json import session_json
from rugby_sim.webapp_state import _register
from tests.squads import make_squad

HOME, AWAY = make_squad("Harbour", 1), make_squad("Valley", 2)
_register(HOME.lineup.matchday_squad() + AWAY.lineup.matchday_squad())
A_LONG_TIME = 100_000  # seconds before the screen, more than any match takes


@pytest.fixture(params=ENGINES)
def engine(request):
    return request.param


def _match(engine, seed=3, managed=("home",), **more):
    return create_session(engine, HOME, AWAY, seed=seed, managed_sides=managed, **more)


def _kicked_off(engine, **more):
    match = _match(engine, **more)
    match.kick_off()  # the test moves the clock itself
    return match


def _play_until(match, reached, step=2.0, decide="touch"):
    """Watches for `step` seconds at a time, and answers every penalty."""
    for _ in range(20_000):
        if reached(match):
            return match
        if match.pending_penalty:
            match.decide_penalty(decide)
        elif match.paused:
            match.resume()
        match.watch_for(step)
        if match.finished:
            break
    assert reached(match), f"not reached by full time (minute {match.minute})"
    return match


def test_before_kick_off_there_is_a_line_up_and_nothing_else(engine):
    state = session_json(_match(engine))
    assert (state["kicked_off"], state["minute"], state["events"], state["score"]) == (False, 0, [], {"home": 0, "away": 0})
    for side in ("home", "away"):
        assert len(state[side]["lineup"]) == 15 and len(state[side]["bench"]) == 8
        assert all(p["condition"] == 100 for p in state[side]["lineup"] + state[side]["bench"])


def test_the_story_and_the_score_go_together(engine):
    match = _kicked_off(engine, managed=())
    told = 0
    while not match.finished and match.minute < 30:
        match.watch_for(1.0)
        events = match.events
        assert told <= len(events) <= told + 6  # line by line, not a quarter of an hour at once
        told = len(events)
        last = events[-1] if events else None
        assert match.score == ((last.score_home, last.score_away) if last else (0, 0))
    assert told > 5


def test_nothing_happens_during_a_pause(engine):
    match = _kicked_off(engine, managed=())
    match.watch_for(20)
    match.pause()
    before = json.dumps(session_json(match))
    match.watch_for(60)
    assert json.dumps(session_json(match)) == before
    match.resume()
    match.watch_for(60)
    assert json.dumps(session_json(match)) != before


def test_only_the_four_speeds(engine):
    match = _match(engine)
    match.set_speed(8)
    assert match.speed == 8
    with pytest.raises(Refused):
        match.set_speed(100)


def test_a_change_of_the_line_up_before_the_match_costs_nothing(engine):
    match = _match(engine)
    on, off = match.sheet("home").bench[0], next(p for p in match.sheet("home").lineup if p.position.value == "Hooker")
    match.substitute("home", off.position, on.player)
    sheet = match.sheet("home")
    assert next(p for p in sheet.lineup if p.position is off.position).player is on.player
    assert off.player in [p.player for p in sheet.bench] and sheet.subs_used == 0


def test_a_replacement_comes_on(engine):
    match = _kicked_off(engine)
    _play_until(match, lambda m: m.minute >= 10)
    sheet = match.sheet("home")
    on, off = sheet.bench[0].player, sheet.lineup[1]
    match.substitute("home", off.position, on)
    _play_until(match, lambda m: any(p.player is on for p in m.sheet("home").lineup))
    assert match.sheet("home").subs_used == 1
    with pytest.raises(Refused, match="bench"):
        match.substitute("home", off.position, on)


def test_a_match_can_be_stopped_at_any_moment_to_change_something(engine):
    """Whatever is wanted during a pause counts from the next stoppage on, and nothing that
    had been shown before is any different."""
    match = _kicked_off(engine)
    for changes, minute in enumerate((7, 26, 47, 63), start=1):
        _play_until(match, lambda m: m.minute >= minute and not m.pending_penalty, step=0.7)
        match.pause()
        told, score = [line.text for line in match.events], match.score
        sheet = match.sheet("home")
        off = next(p for p in sheet.lineup if not p.off and p.player in HOME.lineup.matchday_squad()[:15])
        match.substitute("home", off.position, sheet.bench[0].player)
        style = "blitz" if changes % 2 else "drift"
        match.set_tactics("home", {"defensive_style": style})
        match.watch_for(60)
        assert match.score == score and match.minute < minute + 6
        assert {line.kind for line in match.events[len(told):]} <= {"substitution"}  # if the ball is dead, he comes on at once

        _play_until(match, lambda m: next(p for p in m.sheet("home").lineup if p.position is off.position).player is sheet.bench[0].player)
        assert [line.text for line in match.events[:len(told)]] == told
        assert match.tactics["home"] == {"defensive_style": style} and match.sheet("home").subs_used >= changes


def test_two_players_change_places(engine):
    match = _match(engine)
    by_position = {p.position.value: p for p in match.sheet("home").lineup}
    ten, fifteen = by_position["Fly-half"], by_position["Fullback"]
    match.swap("home", ten.position, fifteen.position)
    now = {p.position.value: p.player for p in match.sheet("home").lineup}
    assert (now["Fly-half"], now["Fullback"]) == (fifteen.player, ten.player)
    with pytest.raises(Refused):
        match.swap("home", ten.position, ten.position)


def test_tactics_are_kept_and_shown(engine):
    match = _match(engine)
    choices = {"attack_shape": "backs_heavy", "kick_style": "box_kick", "favored_player": HOME.lineup.matchday_squad()[0].name}
    match.set_tactics("home", choices)
    assert session_json(match)["home"]["tactics"] == choices
    match.set_tactics("home", {})
    assert session_json(match)["home"]["tactics"] == {}


def test_a_penalty_of_the_managed_side_waits_for_its_decision(engine):
    match = _kicked_off(engine)
    for _ in range(4000):
        match.watch_for(2.0)
        if match.paused:
            match.resume()
        if match.pending_penalty:
            break
    waiting = session_json(match)["pending_penalty"]
    assert waiting["side"] == "home" and set(waiting["choices"]) >= {"touch", "scrum", "quick_tap"}
    lines, minute = len(match.events), match.minute
    match.resume()
    match.watch_for(60)
    assert (len(match.events), match.minute) == (lines, minute)
    with pytest.raises(Refused):
        match.decide_penalty("dance")
    match.decide_penalty("touch")
    match.watch_for(60)
    assert match.pending_penalty is None or len(match.events) > lines


def test_the_match_stops_when_somebody_of_the_managed_side_is_out(engine):
    for seed in range(40):
        match = _kicked_off(engine, seed=seed)
        for _ in range(20_000):
            match.watch_for(8.0)
            if match.pending_penalty:
                match.decide_penalty("touch")
            if match.attention and match.attention["kind"] == "half_time":
                match.resume()
            if match.attention or match.finished:
                break
        if match.attention:
            break
    assert match.paused and match.attention["side"] == "home" and match.attention["kind"] in ("injury", "red_card")
    assert match.events[-1].player == match.attention["player"]
    match.resume()
    assert match.attention is None and not match.paused


def test_the_next_moment_is_a_moment(engine):
    match = _kicked_off(engine, managed=())
    for _ in range(3):
        before = len(match.events)
        match.go_to_next_moment()
        match.watch_for(A_LONG_TIME)
        assert match.paused and len(match.events) > before and moment_of(match.events[-1].kind)


def test_key_moments_take_a_part_of_the_time(engine):
    def seconds(view):
        match = _kicked_off(engine, managed=())
        match.set_view(view)
        watched = 0
        while not match.finished:
            match.watch_for(5.0)
            match.resume()
            watched += 5
        return watched, [e.kind for e in match.events]
    full, everything = seconds("full")
    short, also_everything = seconds("moments")
    assert short < full / 2 and everything == also_everything


def test_the_rest_can_be_left_to_the_assistant(engine):
    match = _kicked_off(engine)
    _play_until(match, lambda m: m.minute >= 5)
    match.simulate_to_the_end()
    while not match.finished:
        match.watch_for(1.0)
    assert match.pending_penalty is None and match.minute >= 80
    assert match.sheet("home").subs_used > 0
    result = match.result()
    assert match.score == (result.score_home, result.score_away) and len(result.player_stats) >= 30
    for command in (match.pause, lambda: match.set_tactics("home", {}), lambda: match.decide_penalty("touch")):
        with pytest.raises(Refused):
            command()


def test_the_engine_can_be_chosen_until_kick_off(engine):
    match = _match(engine)
    on, off = match.sheet("home").bench[2].player, match.sheet("home").lineup[2]
    match.set_tactics("home", {"defensive_style": "blitz"})
    match.substitute("home", off.position, on)
    before = session_json(match)
    other = next(name for name in ENGINES if name != engine)
    match.choose_engine(other)
    assert session_json(match) == {**before, "engine": other}  # even everybody's form
    match.kick_off()
    after = session_json(match)
    assert next(p for p in after["home"]["lineup"] if p["position"] == off.position.value)["name"] == on.name
    assert [p["form"] for p in after["home"]["bench"]] == [p["form"] for p in before["home"]["bench"]]
    with pytest.raises(Refused):
        match.choose_engine(engine)


def test_the_match_stops_at_half_time_for_a_manager(engine):
    match = _kicked_off(engine)
    _play_until(match, lambda m: m.attention and m.attention["kind"] == "half_time", step=8.0)
    assert match.paused and match.minute == 40


def test_a_change_before_the_match_is_for_this_match_only(engine):
    match = _match(engine)
    match.substitute("home", match.sheet("home").lineup[4].position, match.sheet("home").bench[4].player)
    assert match.setup.home.lineup.starters != HOME.lineup.starters
    assert [p.player for p in _match(engine).sheet("home").lineup] == [s.player for s in HOME.lineup.starters.values()]


def _shape(value):
    """The keys of the data without its values."""
    if isinstance(value, dict):
        return {key: _shape(v) for key, v in value.items()}
    return [_shape(value[0])] if isinstance(value, list) and value else None


def test_both_engines_give_the_same_data():
    shapes = []
    for engine in ENGINES:
        match = _kicked_off(engine, managed=())
        _play_until(match, lambda m: m.minute >= 25)
        state = session_json(match)
        json.dumps(state)
        shape = _shape({key: state[key] for key in state if key not in ("picture", "events")})
        shape["events"] = sorted(state["events"][0])
        shapes.append(shape)
    assert shapes[0] == shapes[1]
