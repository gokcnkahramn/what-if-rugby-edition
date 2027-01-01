"""The photos of the grounds: whose they are, and that they may be shown."""

import re

import pytest
from PIL import Image

from rugby_sim.data.sources.background_image import FOLDER, HOME_GROUNDS, STADIUM_PHOTOS, large_grounds_in
from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.data.sources.union_registry import NATION_TO_CODE
from rugby_sim.data.sources.venues import VENUES
from rugby_sim.tournament.world_cup_2027 import HOST_NATION
from tests.browser.session import app_page

# What Commons calls the licences under which a photo may be shown with its author's name.
FREE = re.compile(r"CC0|Public domain|Copyrighted free use|CC BY(-SA)? [1-4]\.0( [a-z]{2})?")


def test_every_team_has_a_photo_of_its_ground():
    assert set(HOME_GROUNDS) == {*NATION_TO_CODE.values(), *CLUBS_BY_CODE} - {"LIO", "PAC"}, "two sides that only ever travelled"
    assert sum(len(photo.home_of) for photo in STADIUM_PHOTOS.values()) == len(HOME_GROUNDS), "a team with two homes"


@pytest.mark.parametrize("key", STADIUM_PHOTOS)
def test_the_photo_of(key):
    photo = STADIUM_PHOTOS[key]
    assert FREE.fullmatch(photo.license) and photo.author and photo.caption.count(", ") >= 1
    with Image.open(FOLDER / f"{key}.jpg") as picture:
        assert picture.width > picture.height and picture.width >= (1280 if photo.large else 480)


def test_every_host_of_a_world_cup_has_a_large_ground():
    assert all(large_grounds_in(host) for host in HOST_NATION.values())


@pytest.mark.browser
def test_the_page_knows_the_ground_of_every_match():
    pytest.importorskip("playwright.sync_api")
    with app_page() as app:
        homes, venues, met = app.page.evaluate("""async ([teams, venues]) => {
          const { groundFor, groundOf, stadiumFor } = await import("/js/core/pictures.js");
          const meet = host => Array.from({ length: 500 }, () => groundFor("England", "France", host));
          return [teams.map(groundOf), venues.map(stadiumFor), ["England", "France", null].map(meet)];
        }""", [[*NATION_TO_CODE, *(club.name for club in CLUBS_BY_CODE.values())], list(VENUES)])
    assert all(venues)
    assert set(homes) - {None} == {key for key, photo in STADIUM_PHOTOS.items() if photo.home_of}
    in_england, in_france, on_neutral_ground = map(set, met)
    assert (in_england, in_france) == ({"twickenham"}, {"stade_de_france"})
    assert len(on_neutral_ground) > 20 and not on_neutral_ground & (in_england | in_france)
    assert all(STADIUM_PHOTOS[key].large for key in on_neutral_ground)


@pytest.mark.browser
def test_a_match_on_neutral_ground_stays_where_it_is():
    pytest.importorskip("playwright.sync_api")
    with app_page() as app:
        def photo():
            return app.page.evaluate("document.documentElement.style.getPropertyValue('--photo')")

        app.open("friendly", "teams")
        app.waits("document.querySelectorAll('.best-men').length === 2")
        at_home = photo()
        app.do("ground", "neutral")
        neutral = photo()
        assert neutral != at_home
        app.do("manager", "computer")  # nobody has to pick a squad
        app.go_on("pre-match")
        assert photo() == neutral
