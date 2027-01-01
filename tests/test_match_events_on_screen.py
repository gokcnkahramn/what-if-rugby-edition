"""The page goes by the kind of a line of the commentary, never by its words
(`web/js/match/event_kinds.js`, `formations.js`)."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.engine.phrases import PHRASES  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser

ZONES = ("home_tryline", "home_22", "midfield", "away_22", "away_tryline")


def _plan(end: float) -> dict:
    """1: through the forwards, blitz, kick a lot. -1: the opposite of all three."""
    return {"attack_shape": end, "defensive_style": end, "kick_tendency": end}


@pytest.fixture(scope="module")
def ask():
    """`ask(module, expression, value)`: what a module of the page makes of a value."""
    with app_page() as app:
        yield lambda module, expression, value: app.page.evaluate(
            f"async value => {{ const it = await import('/js/match/{module}.js'); return ({expression})(it, value); }}", value)


def _set_piece(ask, kind) -> list:
    return ask("event_kinds", "(it, kind) => it.setPieceOf(kind, 'home') || null", kind)


def test_the_picture_gives_the_ball_to_the_side_the_words_name(ask):
    named = 0
    for kind, sentences in PHRASES.items():
        words = " ".join(sentences)
        for sign, expected in (("crum to {other}", ["scrum", "away"]), ("against the head", ["scrum", "away"]),
                               ("ineout to {team}", ["lineout", "home"]), ("the lineout for {team}", ["lineout", "away"])):
            if sign in words:
                named += 1
                assert _set_piece(ask, kind) == expected, kind
                break
    assert named >= 5


def test_kicks_at_goal_are_counted(ask):
    kicks = {kind for kind in PHRASES if ask("event_kinds", "(it, kind) => kind in it.KICKS_AT_GOAL", kind)}
    assert kicks == {kind for kind in PHRASES if kind.startswith(("conversion", "penalty_goal", "penalty_missed", "drop_goal"))}
    told = [{"kind": kind, "team": "Red"} for kind in ("conversion", "conversion_missed", "drop_goal", "try_wing")] + [
        {"kind": "penalty_goal", "team": "Green"}]
    count = "(it, told) => it.kicksAtGoal(told, 'home', team => team === 'Red' ? 'home' : 'away')"
    assert ask("event_kinds", count, told) == {"made": 2, "tried": 3}


def test_a_knock_on_gives_the_other_side_the_ball(ask):
    assert ask("event_kinds", "(it, kind) => it.withTheBall(kind, 'home')", "knock_on") == "away"
    assert ask("event_kinds", "(it, kind) => it.withTheBall(kind, 'home')", "break") == "home"


def test_every_kind_can_be_drawn_anywhere_on_the_pitch(ask):
    events = [{"kind": kind, "zone": zone, "side": side} for kind in PHRASES for zone in ZONES for side in ("left", "middle", "right")]
    wrong = ask("formations", """(it, { events, plans }) => events.filter(event => plans.some(plan => ['home', 'away'].some(side => {
        const { home, away, ball } = it.formationFor(event, side, { home: plan, away: plan }), men = [...Object.values(home), ...Object.values(away)];
        return men.length !== 30 || !ball || men.some(([x, y]) => !(x >= 0 && x <= 120 && y >= 0 && y <= 70));
    })))""", {"events": events, "plans": [_plan(-1), _plan(0), _plan(1)]})
    assert not wrong


def test_the_picture_follows_the_tactics_of_both_sides(ask):
    def seen(attack, defence) -> dict:
        return ask("formations", """(it, { attack, defence }) => {
            const { home, away, ball: [x, y] } = it.formationFor({ kind: "break", zone: "midfield", side: "left" }, "home", { home: attack, away: defence });
            return { pod: home[6][1] - y, fullBack: x - home[15][0], line: away[12][0] - x, width: away[13][1] - y };
        }""", {"attack": attack, "defence": defence})

    wide, balanced, tight = (seen(_plan(end), _plan(end)) for end in (-1, 0, 1))
    assert wide["pod"] > balanced["pod"] > tight["pod"] > 0
    assert wide["fullBack"] < balanced["fullBack"]  # one of the line
    assert wide["line"] > balanced["line"] > tight["line"] > 0  # gives ground, or comes up
    assert wide["width"] > balanced["width"] > tight["width"] > 0
    # Everybody goes by the plan of his own side.
    other = seen(_plan(1), _plan(-1))
    assert (other["pod"], other["line"]) == (tight["pod"], wide["line"])
