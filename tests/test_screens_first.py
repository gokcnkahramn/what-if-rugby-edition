"""The first screens of every mode, in every size of the window."""

import pytest

pytest.importorskip("playwright.sync_api")

from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser

# Of all teams that can be chosen, the one with the longest word in its name. It needs the most room.
CHOOSE_THE_LONGEST = """() => {
  const longest = card => Math.max(...card.innerText.split(/\\s+/).map(word => word.length));
  [...document.querySelectorAll(".team-card")].sort((one, other) => longest(other) - longest(one))[0].click();
}"""
WON = {
    "six_nations": [{"year": "2025", "scoreline": "Ireland 17-10 Wales", "team": "Ireland", "wonAt": 1}],
    "draft_cup": [{"year": "2026", "scoreline": "30-10", "team": "Your draft XV", "wonAt": 2}],
}


def test_the_start_and_the_modes_for_one_match():
    with app_page(trophy_cabinet_v1=WON) as app:
        app.fits("start")
        assert app.page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--photo')").startswith('url("')
        assert app.page.locator(".shelf .won").count() == 2

        app.open("friendly", "teams")
        app.page.wait_for_selector(".best-men")
        app.fits("friendly, the teams")
        app.do("weather", "wet")
        app.do("engine", "spatial")
        assert app.page.locator('[data-do="weather"]:disabled').count() == 2, "it only rains on the Old Engine"
        app.fits("friendly on the Spatial Engine")

        app.open("exhibition", "teams")
        app.page.wait_for_selector(".best-men")
        app.fits("exhibition")

        app.open("draft", "draft-pool")
        app.do("ready", nth=1)
        app.page.wait_for_selector(".squad-card")
        app.fits("the pool of a draft")

        app.open("cup", "candidates")
        app.fits("Draft Cup, the candidates")

        app.open("trophies", "trophies")
        app.fits("trophies")
        app.page.locator(".cup.won").first.click()
        app.fits("what was won")


def test_classics_and_competitions():
    with app_page() as app:
        app.open("classics", "classics")
        for tab in ("rwc", "six_nations", "rugby_championship"):
            app.tab(tab)
            app.fits(f"classics, {tab}")
        app.do("most-stars", "5")
        app.fits("classics for five stars")

        app.open("tournament", "competitions")
        app.fits("competitions of countries")
        app.tab("club")
        app.fits("competitions of clubs")
        for code in ("top14", "champions_cup"):
            app.page.locator(f'.competition[data-code="{code}"]').click()
            app.page.wait_for_selector(".team-card")
            app.fits(code)
            app.tab("all")
            app.sees("competitions")
            app.tab("club")
        app.tab("own")
        app.sees("custom")
        for _ in range(12):
            app.do("more")
        app.do("set-format", "pool_knockout")
        app.fits("a tournament of sixteen teams")


def test_seasons():
    with app_page() as app:
        app.open("season", "season-team")
        app.page.wait_for_selector("#season-team .calendar > div")
        app.fits("season of a country")
        app.tab("club")
        app.page.wait_for_selector(".leagues button")
        app.fits("season of no club yet")
        for league in app.page.eval_on_selector_all(".leagues button", "all => all.map(one => one.dataset.value)"):
            app.page.locator(f'.leagues [data-value="{league}"]').click()
            app.page.evaluate(CHOOSE_THE_LONGEST)
            app.page.wait_for_selector(".year-row")
            app.fits(f"season of a club, {league}")
