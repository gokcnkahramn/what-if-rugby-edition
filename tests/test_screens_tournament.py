"""A tournament on the page: chosen, played, left and found again."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.saves import list_saves  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser


def _six_nations(app, team: str, squad: str = "everybody") -> None:
    """From the menu to where the button starts it."""
    app.open("tournament", "competitions")
    app.page.locator('.competition[data-code="six_nations"]').click()
    app.page.locator(".year-choice button", has_text="2026").click()
    app.page.locator(f'.team-card[data-team="{team}"]').click()
    app.do("set-squad", squad)


def _every_tab(app, name: str) -> None:
    for tab in app.page.eval_on_selector_all("#tabs [data-tab]:not([disabled])", "all => all.map(one => one.dataset.tab)"):
        app.tab(tab)
        app.fits(f"{name}, {tab}")


def _plays_its_match(app) -> None:
    app.go_on("pre-match")
    app.go_on("match")
    app.to_the_report()
    app.go_on("hub")


def test_a_tournament_with_my_own_squad():
    with app_page() as app:
        _six_nations(app, "Ireland", squad="yours")
        app.fits("the edition")
        app.go_on("squad")
        app.do("fill")
        app.go_on("hub")
        assert "Round 1 of 5" in app.text(".fixture .occasion") and "Ireland" in app.text(".fixture .sides")
        app.fits("before the first match")
        for _ in range(2):
            _plays_its_match(app)
        assert "Round 3 of 5" in app.text(".fixture .occasion")
        _every_tab(app, "after two matches")
        app.tab("results")
        app.do("open-report")
        app.sees("report")
        app.go_on("hub")


def test_a_tournament_goes_on_after_a_reload_and_can_be_deleted():
    with app_page() as app:
        _six_nations(app, "Wales")
        app.go_on("hub")
        app.go_on("pre-match")
        app.go_on("match")
        app.play_until(lambda match: match.minute >= 5)
        app.page.reload()
        app.sees("start")
        app.fits("the start with a tournament that waits")
        app.page.locator(".next-match .continue").click()
        app.sees("match")
        app.to_the_report()
        app.go_on("hub")
        assert "Round 2 of 5" in app.text(".fixture .occasion")

        app.page.reload()
        app.open("tournament", "competitions")
        app.tab("saved")
        app.page.wait_for_selector(".saved-games")
        assert "Wales" in app.text(".saved-games")
        app.do("go-on")
        app.sees("hub")
        app.do("others")
        app.tab("saved")
        app.do("delete")
        app.do("yes")
        app.waits("!document.querySelector('.saved-games')?.innerText.includes('Wales')")
        assert not list_saves()


def test_a_world_cup_only_to_watch():
    with app_page() as app:
        app.open("tournament", "competitions")
        app.page.locator('.competition[data-code="world_cup"]').click()
        app.page.locator(".year-choice button", has_text="2019").click()
        app.do("watch")
        app.go_on("hub")
        assert app.page.locator(".the-end").count() == 1
        _every_tab(app, "a World Cup that is over")


def test_a_tournament_of_my_own_to_its_end():
    with app_page() as app:
        app.open("tournament", "competitions")
        app.tab("own")
        app.sees("custom")
        while app.page.locator(".custom-team").count() > 3:
            app.do("fewer")
        app.go_on("squad")
        app.do("fill")
        app.go_on("hub")
        while "To the match" in app.text("#continue"):
            _plays_its_match(app)
        app.fits("the end of a tournament of my own")
        assert app.page.locator(".the-end").count() == 1


def test_an_error_of_the_server_leads_back_to_the_choice():
    with app_page() as app:
        _six_nations(app, "Italy")
        app.page.route("**/api/tournament/start", lambda route: route.fulfill(status=400, json={"error": "No referee."}))
        app.page.locator("#continue").click()
        app.page.wait_for_selector("#message:not([hidden])")
        assert "No referee." in app.text("#message") and app.page.locator("#edition").count() == 1
        assert app.page.locator("#working").is_hidden()
        app.problems.clear()  # the browser itself notes every answer that is an error
        app.page.unroute("**/api/tournament/start")
        app.go_on("hub")
