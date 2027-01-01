"""Classic Matches: looking around, one of them played, and the stars for it."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim import api_classic_matches  # noqa: E402
from tests.browser.session import app_page  # noqa: E402

pytestmark = pytest.mark.browser


@pytest.fixture(autouse=True)
def _no_stars_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(api_classic_matches, "_CLASSIC_PROGRESS_PATH", tmp_path / "progress.json")


def _middle(app) -> str:
    return app.text(".card.middle > b")


def test_the_cards_go_round_in_a_circle():
    with app_page() as app:
        app.open("classics", "classics")
        app.page.locator("#years button").first.click()
        first = _middle(app)
        app.page.keyboard.press("ArrowLeft")
        last = _middle(app)
        assert last != first
        app.page.locator('[data-do="step"][data-by="1"]').click()
        assert _middle(app) == first
        app.page.mouse.move(800, 300)
        app.page.mouse.wheel(0, 120)
        app.waits("name => document.querySelector('.card.middle > b').innerText.trim() !== name", first)


def test_a_classic_match_and_its_verdict():
    with app_page() as app:
        app.open("classics", "classics")
        app.go_on("squad")
        app.do("fill")
        app.go_on("pre-match")
        app.fits("line-ups of a classic match")
        app.go_on("match")
        app.to_the_report()
        app.go_on("verdict")
        app.page.wait_for_selector("#verdict .counted")
        app.fits("the verdict")
        assert app.page.locator("#verdict .objectives p").count() >= 3
        app.go_on("classics")
