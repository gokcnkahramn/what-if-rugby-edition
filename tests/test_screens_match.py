"""The three screens of a match, line-ups, live and report, on both engines, and all a
manager can do there."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.match_sessions import ENGINES  # noqa: E402
from rugby_sim.models.position import Position  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("engine", ENGINES)
def test_a_match_from_the_line_ups_to_the_report(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.fits("line-ups")

        # A starter and a replacement change places, which costs nothing yet.
        names = app.texts("#pre-match .player .name")
        app.page.locator("#pre-match .player").nth(1).click()
        app.page.locator("#pre-match .player").nth(15).click()
        app.waits("name => document.querySelectorAll('#pre-match .player .name')[1].innerText.trim() === name", names[15])
        app.do("choose-defensive_style", "blitz")
        app.waits("document.querySelector('[data-do=\"choose-defensive_style\"][data-value=\"blitz\"]').ariaPressed === 'true'")
        assert app.match.tactics["home"]["defensive_style"] == "blitz"

        app.go_on("match")
        app.play_until(lambda match: match.minute >= 12, then_pause=True)  # a penalty would lay its window over the tactics
        app.waits("parseInt(document.querySelector('.scoreboard .clock').innerText) >= 12")
        app.fits("live")
        app.do("team-tab", "tactics")
        assert app.page.locator('[data-do="choose-defensive_style"][data-value="blitz"]').get_attribute("aria-pressed") == "true"
        app.do("choose-kick_tendency", "kick_heavy")
        app.waits("document.querySelector('[data-do=\"choose-kick_tendency\"][data-value=\"kick_heavy\"]').ariaPressed === 'true'")
        assert app.match.tactics["home"].items() >= {"defensive_style": "blitz", "kick_tendency": "kick_heavy"}.items()
        app.fits("live, the tactics")

        app.to_the_report()
        app.fits("report")
        assert app.text(".scoreboard .points").replace(" ", "").startswith(str(app.match.score[0]))
        assert app.page.locator('#tabs [data-tab="line-up"]').is_disabled()  # after kick-off it is part of the match
        app.tab("match")
        app.sees("match")


@pytest.mark.parametrize("engine", ENGINES)
def test_a_replacement_during_the_match(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.go_on("match")
        app.page.locator("#continue", has_text="Pause").click()
        app.page.locator("#continue", has_text="Play on").wait_for()
        rows = app.page.locator("#my-team .player")
        comes_on = rows.nth(20).get_attribute("title").split(",")[0]
        rows.nth(8).click()  # the scrum-half
        rows.nth(20).click()
        he_is_on = "document.querySelectorAll('#my-team .player')[8].title.startsWith(name)"
        app.waits(f"name => document.querySelector('#my-team .leaving') || {he_is_on}", comes_on)  # at once if the ball is dead
        app.page.locator("#continue").click()
        app.play_until(lambda match: match.sheet("home").at(Position.SCRUM_HALF).player.name == comes_on)
        app.waits(f"name => {he_is_on}", comes_on)
        assert "1 of 8 used" in app.text("#my-team .divider")


def test_the_name_on_the_pitch_is_never_cut_off_at_its_edge():
    with app_page("old") as app:
        app.quick_match()
        app.go_on("match")
        app.page.wait_for_selector(".pitch .on-pitch")
        assert app.page.evaluate("""async () => {
          const { at } = await import("/js/components/pitch.js"), man = document.querySelector(".pitch .on-pitch");
          const name = man.appendChild(document.createElement("span")), pitch = man.parentElement.getBoundingClientRect();
          name.textContent = "van der Westhuizen";
          return [2, 60, 118].map(x => {
            man.style.cssText = at(x, 35) + ";transition: none";
            const { left, right } = name.getBoundingClientRect();
            return left >= pitch.left && right <= pitch.right;
          });
        }""") == [True, True, True]


@pytest.mark.parametrize("engine", ENGINES)
def test_a_penalty_asks_what_to_do_and_then_the_match_goes_on(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.go_on("match")
        app.play_until(lambda match: match.pending_penalty)
        app.page.wait_for_selector('[data-do="decide"]')
        assert app.page.locator("#continue").is_disabled()
        app.fits("a penalty")
        minute = app.match.minute
        app.page.keyboard.press("2")  # the number in front of a choice
        app.waits("!document.querySelector('[data-do=\"decide\"]')")
        app.play_until(lambda match: match.minute > minute)


@pytest.mark.parametrize("engine", ENGINES)
def test_the_match_stops_when_one_of_mine_is_out_and_at_half_time(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.go_on("match")
        app.play_until(lambda match: match.attention)
        app.page.locator("#continue", has_text="Play on").wait_for()
        assert "then play on" in app.text("#tabs .hint")
        app.page.locator("#continue").click()
        app.waits("!document.querySelector('#tabs .hint').innerText.includes('then play on')")


@pytest.mark.parametrize("engine", ENGINES)
def test_a_match_waits_until_somebody_comes_back(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.go_on("match")
        app.play_until(lambda match: match.minute >= 5)
        app.open("home", "start")
        app.fits("the start with a match that waits")
        minute = app.match.minute
        app.page.reload()
        app.do("go-on")
        app.sees("match")
        assert int(app.text(".scoreboard .clock").rstrip("'")) - minute <= 2


def test_who_has_scored_and_who_has_just_come_on_stand_out_on_the_pitch():
    with app_page("spatial") as app:
        app.quick_match()
        app.go_on("match")
        for what in ("celebrating", "changing"):
            app.play_until(lambda match: any(getattr(man, what) and man.agent.on_field for man in match.game._frame().players), then_pause=True)
            app.waits(f"document.querySelector('.on-pitch.{what}')")
            app.page.locator("#continue", has_text="Play on").click()
            app.page.locator("#continue", has_text="Pause").wait_for()  # the server knows it as well


def test_key_moments_one_after_the_other():
    with app_page("spatial") as app:
        app.quick_match()
        app.go_on("match")
        app.do("view", "moments")
        app.waits("document.querySelector('[data-do=\"view\"][data-value=\"moments\"]').ariaPressed === 'true'")
        app.do("speed", "8")
        told = len(app.match.events)
        app.do("next-moment")
        app.waits("document.querySelector('#continue').innerText.includes('Play on')")
        assert len(app.match.events) > told and app.match.view == "moments"


def test_with_two_computer_teams_there_is_nothing_to_manage():
    with app_page() as app:
        app.open("exhibition", "teams")
        app.do("manager", "computer", nth=0)
        app.go_on("pre-match")
        assert app.match.setup.managed_sides == ()
        app.go_on("match")
        assert "a manager of their own" in app.text("#tabs .hint")
        assert not app.page.locator('#my-team [data-do="choose-man"], #my-team [data-do="team-tab"]').count()
        app.to_the_report()


def test_two_managers_at_one_computer():
    with app_page() as app:
        app.open("friendly", "teams")
        app.page.wait_for_selector(".best-men")
        app.page.locator('[data-side="away"] [data-do="manager"][data-value="you"]').click()
        for _ in ("home", "away"):
            app.go_on("squad")
            app.do("fill")
            app.waits("!document.querySelector('#continue').disabled")
        app.go_on("pre-match")
        app.page.locator(".scoreboard .side-button").nth(1).click()
        app.do("choose-attack_shape", "backs_heavy")
        app.waits("document.querySelector('[data-do=\"choose-attack_shape\"][data-value=\"backs_heavy\"]').ariaPressed === 'true'")
        assert app.match.tactics["away"]["attack_shape"] == "backs_heavy" and not app.match.tactics.get("home")


def test_a_problem_on_the_server_is_told_and_nothing_is_lost():
    with app_page() as app:
        app.page.route("**/api/match_session", lambda route: route.fulfill(status=500, json={"error": "The bus broke down."}))
        app.do("quick-match")
        app.page.wait_for_selector("#message:not([hidden])")
        assert "The bus broke down." in app.text("#message")
        app.problems.clear()  # the browser itself notes every answer that is an error
        app.page.unroute("**/api/match_session")
        app.quick_match()
