"""Leaving a game in any mode and coming back to it: the first screen has the last one, and
"Saved games" has all of them."""

import re

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.match_sessions import ENGINES  # noqa: E402
from rugby_sim.open_games import close_all  # noqa: E402
from rugby_sim.saves import list_saves  # noqa: E402
from rugby_sim.tournament.season_plan import LAST_YEAR  # noqa: E402
from tests.browser.session import app_page  # noqa: E402
from tests.small_season import MY_TEAM, new_season, play_to_the_end, small_world, start, to_my_next_match  # noqa: E402

pytestmark = pytest.mark.browser


def _line_up(match) -> list:
    return [man.player.name for man in match.sheet("home").lineup]


@pytest.mark.parametrize("engine", ENGINES)
def test_a_match_goes_on_after_the_program_was_closed(engine):
    with app_page(engine) as app:
        app.quick_match()
        app.go_on("match")
        app.play_until(lambda match: match.minute >= 12)
        left = app.match
        left.save()
        close_all()
        app.page.reload()
        app.sees("start")
        app.fits("the start with a match that waits")
        app.page.locator(".next-match .continue").click()
        app.sees("match")
        again = app.match
        assert again is not left and again.minute >= 12 and again.engine == engine
        assert again.score == left.score and _line_up(again) == _line_up(left)
        app.to_the_report()
        app.page.reload()
        app.sees("start")
        assert app.page.locator('[data-do="quick-match"]').count() == 1  # nothing waits any more


def test_every_mode_is_in_the_list(monkeypatch):
    small_world(monkeypatch)
    with app_page() as app:
        app.quick_match()
        app.go_on("match")
        app.play_until(lambda match: match.minute >= 30)
        app.match.save()
        app.open("cup", "candidates")
        app.page.locator(".candidate").first.click()
        app.waits("document.querySelectorAll('#squad-so-far .picks b').length === 1")
        over, waits = new_season(year=LAST_YEAR), new_season()  # any other year would go on with the next one
        start(over)
        play_to_the_end(over)
        season = start(waits)
        to_my_next_match(waits)

        app.open("saved", "saved-games")
        app.fits("the saved games")
        listed = app.text(".saved-games")
        assert "1 match played" in listed and "1 of 23 players picked" in listed and re.search(r"\d+–\d+ .*, 3\d'", listed)
        app.tab("over")
        assert app.texts(".saved-games .game b") == [f"{MY_TEAM} {LAST_YEAR}"]
        app.do("delete")
        app.do("yes")
        app.page.wait_for_selector(".saved-games .empty")
        assert [save["id"] for save in list_saves("season")] == [season]

        app.tab("open")
        app.page.locator(f'.saved-games [data-do="go-on"][data-id="{season}"]').click()
        app.sees("hub")
        app.open("saved", "saved-games")
        app.page.locator(f'.saved-games [data-do="go-on"][data-id="{list_saves("match")[0]["id"]}"]').click()
        app.sees("match")
