"""A name is only ever shown as text. The players of this season are called something that
would run as a script if a page took it for HTML."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.match_sessions import ENGINES  # noqa: E402
from tests import small_season  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser

SCRIPT = "<img src=x onerror=window.hacked=1>"


@pytest.fixture
def _names_with_scripts(monkeypatch):
    make_pool = small_season.make_pool

    def make_pool_with_scripts(name, size_per_position=2):
        pool = make_pool(name, size_per_position)
        for player in pool:
            player.name = f"{player.name}{SCRIPT}"
            player.nation = f"Test{SCRIPT}"
        return pool

    small_season.small_world(monkeypatch, pool=make_pool_with_scripts)
    monkeypatch.setattr(small_season, "make_pool", make_pool_with_scripts)


def _check(app, where: str) -> None:
    app.page.wait_for_timeout(100)
    assert app.page.locator("img[src=x]").count() == 0, f"a name became HTML: {where}"
    assert app.page.evaluate("window.hacked") is None, where


@pytest.mark.usefixtures("_names_with_scripts")
@pytest.mark.parametrize("engine", ENGINES)
def test_names_stay_text(engine):
    small_season.start(small_season.new_season(engine=engine))
    with app_page(engine) as app:
        app.open("season", "season-team")
        app.tab("saved")
        app.page.wait_for_selector(".saved-games")
        _check(app, "saved seasons")
        app.do("go-on")
        app.go_on("pre-match")
        _check(app, "line-ups")

        app.go_on("match")
        app.play_until(lambda match: match.minute >= 20)
        app.waits("parseInt(document.querySelector('.scoreboard .clock').innerText) >= 20")
        _check(app, "live match")
        app.do("team-tab", "tactics")
        app.do("words-tab", "numbers")
        _check(app, "tactics and numbers")

        app.to_the_report()
        _check(app, "report")
        app.go_on("hub")
        for tab in app.page.eval_on_selector_all("#tabs [data-tab]:not([disabled])", "all => all.map(one => one.dataset.tab)"):
            app.tab(tab)
            _check(app, f"the season, {tab}")
        app.tab("market")
        for table in ("market-table", "own-squad"):
            app.page.locator(f"#{table} .player").first.click()
            app.page.wait_for_selector(".talks")
            _check(app, f"talking to somebody of {table}")
            app.do("close-window")
