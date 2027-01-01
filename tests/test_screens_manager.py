"""What a manager works with, on the page: the profile of a player, the report about the other
side, the plan of the changes, the reserves, and the own squad between two matches."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.match_sessions import ENGINES  # noqa: E402
from rugby_sim.match_sessions.scouting import scouting_json  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser


def test_all_about_a_player():
    with app_page() as app:
        app.quick_match()
        name = app.texts("#pre-match .player .name")[9]
        app.page.locator("#pre-match .player .info-button").nth(9).click()
        app.page.wait_for_selector("#window .abilities")
        assert app.text("#window h2") == name and "Fly-half" in app.text(".window-head")
        assert "Kicks at goal" in app.text("#window .abilities") and app.page.locator("#window .marker").count() == 15
        app.fits("a profile")
        app.page.keyboard.press("Escape")
        app.page.wait_for_selector("#window .abilities", state="detached")
        assert not app.page.locator("#pre-match .selected").count()  # the click was not meant for his row


def test_the_report_says_which_tactics_pay():
    with app_page() as app:
        app.quick_match()
        app.page.wait_for_selector(".scouts")
        pays = scouting_json(app.match, "home")["tactics"]
        marked = app.page.eval_on_selector_all(
            '#pre-match .segments button:has(.up):not([data-value=""])', "all => all.map(one => [one.dataset.do.replace('choose-', ''), one.dataset.value])")
        assert marked and all(pays[axis]["pays"][choice] > 0 for axis, choice in marked)
        axis, choice = marked[0]
        app.do(f"choose-{axis}", choice)
        app.waits("([axis, choice]) => document.querySelector(`[data-do=\"choose-${axis}\"][data-value=\"${choice}\"]`).ariaPressed === 'true'", [axis, choice])
        assert app.match.tactics["home"] == {axis: choice}


@pytest.mark.parametrize("engine", ENGINES)
def test_a_planned_change_is_made(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.do("show-plans", "changes")
        app.do("plan-for-me")
        app.page.wait_for_selector('[data-do="plan-nothing"]:not([disabled])')
        assert len(app.match.setup.plans["home"]) >= 6
        app.do("plan-nothing")
        app.page.wait_for_selector('[data-do="plan-nothing"][disabled]')

        job = app.page.locator('[data-change="plan-job"]').first
        comes_on, position = job.get_attribute("aria-label").replace(" comes on for", ""), job.locator("option").nth(1).get_attribute("value")
        job.select_option(index=1)
        app.page.locator('[data-change="plan-minute"]:not([disabled])').select_option("30")
        app.waits("document.querySelector('[data-change=\"plan-minute\"]:not([disabled])')?.value === '30'")
        app.fits("a plan of changes")

        app.go_on("match")
        app.play_until(lambda match: match.minute >= 36)
        on_the_field = {listed.position.value: listed.player.name for listed in app.match.sheet("home").lineup}
        assert on_the_field[position] == comes_on
        app.do("team-tab", "changes")
        app.waits("name => !document.querySelector(`[data-change=\"plan-job\"][aria-label^=\"${name}\"]`)", comes_on)  # he isn't on the bench any more
        app.fits("live, the plan of changes")


def test_a_squad_with_reserves_through_two_matches():
    with app_page() as app:
        app.open("tournament", "competitions")
        app.tab("own")
        while app.page.locator(".custom-team").count() > 3:
            app.do("fewer")
        app.go_on("squad")
        app.do("place-list", "reserves")
        app.do("fill")
        app.waits("/Reserves [1-9]\\d* of 15/.test(document.querySelector('#squad').innerText)")
        app.fits("a squad with reserves")
        app.go_on("hub")

        app.tab("squad")
        app.fits("my squad before the first match")
        assert int(app.text("#hub .panel header .note").split()[0]) >= 23 + 8  # more than one page of reserves isn't sure
        row = app.page.locator("#own-squad .player").nth(3)
        name = row.locator("b").first.inner_text()
        row.click()
        app.waits("name => document.querySelector('#own-man .who-he-is b')?.innerText === name", name)

        # One of the reserves gets the last seat on the bench, and he keeps it.
        app.go_on("pre-match")
        app.do("show-below", "reserves")
        app.fits("the reserves")
        rows = app.page.locator("#pre-match .line-up .player")
        reserve = rows.nth(16).locator(".name").inner_text()
        rows.nth(16).click()
        app.do("show-below", "bench")
        rows.nth(22).click()
        app.waits("name => document.querySelectorAll('#pre-match .line-up .player .name')[22].innerText === name", reserve)
        app.go_on("match")
        app.to_the_report()
        app.go_on("hub")
        app.tab("squad")
        app.fits("my squad after the first match")
        app.go_on("pre-match")
        assert app.texts("#pre-match .line-up .player .name")[22] == reserve
        app.do("pick-for-me")  # the assistant has somebody better
        app.waits("name => document.querySelectorAll('#pre-match .line-up .player .name')[22].innerText !== name", reserve)
