"""A draft and a Draft Cup, from the first pick to the matches."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.match_sessions import MatchSession  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser


def test_a_draft_up_to_the_match():
    with app_page() as app:
        app.open("draft", "draft-pool")
        app.do("ready", nth=1)
        app.page.wait_for_selector(".squad-card")
        app.go_on("draft-pick")
        app.do("begin")
        for picked in range(1, 24):
            app.page.locator("#pool-table .player").first.click()
            app.waits("""count => document.querySelector('#draft-protect')
                || document.querySelector('.picks').querySelectorAll('b').length === count""", picked)
            if picked == 9:
                app.fits("the draft")
        app.sees("draft-protect")
        app.page.locator("#their-players .player").nth(1).click()
        app.page.locator("#own-players .player").first.click()
        app.fits("protect and take")
        for number in range(3):
            if not app.page.locator("#own-players .selected").count():
                app.page.locator("#own-players .player:not(.cannot)").first.click()
            app.page.locator("#continue").click()
            app.waits("round => document.querySelector('#squad') || document.querySelectorAll('#own-players .selected').length === 0", number)
        app.sees("squad")
        app.fits("the squad out of a draft")
        app.go_on("pre-match")
        assert app.match.setup.away.name == "Computer XV"


def test_a_draft_cup_and_the_way_back_into_it(monkeypatch):
    monkeypatch.setattr(MatchSession, "score", (50, 0))  # whatever happens
    with app_page() as app:
        app.open("cup", "candidates")
        for number in range(1, 24):
            assert app.page.locator(".candidate").count() == 5
            app.page.locator(".candidate").nth(number % 5).click()
            app.waits("""count => document.querySelector('#crests')
                || document.querySelectorAll('#squad-so-far .picks b').length === count""", number)
        app.sees("crests")
        app.page.locator(".crest-choice").nth(2).click()
        app.fits("the crests")
        app.go_on("series")
        app.fits("the four opponents")

        app.go_on("pre-match")
        names = app.texts("#pre-match .player .name")
        app.page.locator("#pre-match .player").nth(1).click()
        app.page.locator("#pre-match .player").nth(15).click()
        app.waits("name => document.querySelectorAll('#pre-match .player .name')[1].innerText.trim() === name", names[15])
        app.do("choose-defensive_style", "blitz")
        app.waits("document.querySelector('[data-do=\"choose-defensive_style\"][data-value=\"blitz\"]').ariaPressed === 'true'")
        app.do("show-plans", "changes")
        app.do("plan-for-me")
        app.page.wait_for_selector('[data-do="plan-nothing"]:not([disabled])')
        first = app.match.setup
        app.go_on("match")
        app.to_the_report()
        app.go_on("series")
        app.fits("after the first match")
        assert "50–0" in app.text("#series")

        app.page.reload()
        app.sees("start")
        app.open("cup", "series")
        assert "50–0" in app.text("#series")

        # The side goes on as it was left: line-up, tactics and plan.
        app.go_on("pre-match")
        assert app.texts("#pre-match .player .name")[:2] == [names[0], names[15]]
        second = app.match.setup
        assert second is not first and second.tactics["home"] == {"defensive_style": "blitz"} and second.plans["home"] == first.plans["home"]
