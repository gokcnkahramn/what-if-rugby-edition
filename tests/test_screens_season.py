"""A season on the page: whose it is, a club's transfer windows, the way through it, the next
one, and going on with it after the game was closed."""

import pytest

pytest.importorskip("playwright.sync_api")

from rugby_sim.api_season import SEASONS_OPEN  # noqa: E402
from rugby_sim.open_games import close_all  # noqa: E402
from rugby_sim.saves import list_saves  # noqa: E402
from tests.browser.session import app_page  # noqa: E402
from tests.small_season import MY_CLUB, MY_TEAM, new_season, small_world, start, to_my_next_match  # noqa: E402

pytestmark = pytest.mark.browser


@pytest.fixture(autouse=True)
def _a_small_league(monkeypatch):
    """Four clubs. Countries are the real ones."""
    small_world(monkeypatch)
    close_all()


def _choose_my_club(app, squad: str = "everybody") -> None:
    app.open("season", "season-team")
    app.tab("club")
    app.do("league", "premiership")
    app.page.locator(f'.team-card[data-team="{MY_CLUB}"]').click()
    app.do("year", "2025")
    app.do("set-squad", squad)
    app.go_on("hub")
    _sees_the_market(app)


def _sees_the_market(app) -> None:
    app.page.wait_for_selector("#market-table .player")


def _money(app) -> list:
    """What is left for transfers, and of the salary cap."""
    return app.texts(".budget .big-numbers b")


def _talks_to(app, table: str, nth: int = 0) -> str:
    row = app.page.locator(f"#{table} .player").nth(nth)
    name = row.locator("b").first.inner_text()
    row.click()
    app.page.wait_for_selector(".talks")
    return name


def _agrees(app, do: str = "offer") -> None:
    app.do(do)
    app.page.wait_for_selector(".talks", state="detached")


def _signs(app, nth: int = 0) -> str:
    """The name of a player from the market, who gets what he asks for."""
    name = _talks_to(app, "market-table", nth)
    _agrees(app)
    return name


def _plays_its_match(app) -> None:
    app.go_on("pre-match")
    app.go_on("match")
    app.to_the_report()
    app.page.locator("#continue:not([disabled])").click()
    app.page.wait_for_selector(".stage > #hub")


def _every_tab(app, name: str) -> None:
    for tab in app.page.eval_on_selector_all("#tabs [data-tab]:not([disabled])", "all => all.map(one => one.dataset.tab)"):
        app.tab(tab)
        app.fits(f"{name}, {tab}")
    app.tab("home")


def _session():
    return next(reversed(SEASONS_OPEN.games.values()))


# -- a club -----------------------------------------------------------------------------

def test_a_club_trades_and_the_money_follows():
    with app_page() as app:
        _choose_my_club(app, squad="yours")
        app.fits("the transfer window")
        at_first = _money(app)
        signed = _signs(app)
        assert signed in app.texts("#deals b") and _money(app)[1] != at_first[1]

        _talks_to(app, "own-squad", 3)
        app.fits("talking to one of my own")
        app.do("find-buyer")
        app.page.wait_for_selector(".talks", state="detached")
        assert "would pay" in app.text("#message")
        with_him = _money(app)
        app.do("sell")
        app.do("yes")
        app.waits("document.querySelectorAll('#deals b').length === 2")
        assert _money(app)[0] != with_him[0]

        gone = _talks_to(app, "own-squad", 5)
        app.do("let-go")
        app.do("yes")
        app.waits("document.querySelectorAll('#deals b').length === 3")
        assert app.texts("#deals b")[0] == gone and "29 players" in app.text("#hub .note")
        room = _money(app)[1]
        star = _talks_to(app, "own-squad", 2)
        _agrees(app, "marquee")  # his salary doesn't count
        assert _money(app)[1] != room and star in app.text(".budget")
        app.fits("the transfer window, after some moves")

        app.go_on("squad")
        app.do("fill")
        app.fits("who plays first")
        app.go_on("hub")
        app.page.wait_for_selector(".fixture")
        assert signed in [player.name for player in _session().squad]
        app.tab("transfers")
        assert {signed, gone} <= set(app.texts("#all-transfers .line > :first-child"))


def test_somebody_who_is_offered_too_little_says_what_he_wants():
    with app_page() as app:
        _choose_my_club(app)
        name = _talks_to(app, "market-table", 4)
        app.fits("talking to a player")
        app.page.locator("#offer").evaluate("one => { one.value = one.min; one.dispatchEvent(new Event('input', { bubbles: true })); }")
        app.do("offer")
        app.waits("document.querySelector('#offer-words').innerText.includes('He wants')")
        app.fits("he wants more")
        _agrees(app, "agree")
        assert name in app.texts("#deals b") and f"{name} signs for 2 years" in app.text("#message")


def test_the_market_can_be_searched_and_sorted():
    with app_page() as app:
        _choose_my_club(app)
        everybody = app.text("#found")
        app.page.locator('[data-change="filter"][data-name="position"]').select_option("Hooker")
        assert set(app.texts("#market-table .player > :first-child")) == {"HK"} and app.text("#found") != everybody
        app.page.locator('[data-change="filter"][data-name="from"]').select_option("club")
        assert set(app.texts("#market-table .player > :nth-child(4)")) == {"none"}
        app.page.locator('[data-input="search"]').fill("nobody is called that")
        assert "on the market" in app.text("#market-table") or "fits into" in app.text("#market-table")
        app.page.locator('[data-input="search"]').fill("")
        app.page.locator('[data-change="filter"][data-name="from"]').select_option("")
        app.page.locator('[data-change="filter"][data-name="position"]').select_option("")
        app.page.locator('#market-table [data-do="sort"][data-by="name"]').click()
        names = app.texts("#market-table .player b")
        assert names == sorted(names) and len(names) > 10
        app.page.locator('#market-table [data-do="sort"][data-by="name"]').click()
        assert app.texts("#market-table .player b") != names


def test_a_club_season_to_its_end_and_into_the_next_one():
    with app_page() as app:
        _choose_my_club(app)
        app.tab("home")
        app.fits("home in the summer")
        app.go_on("hub")
        _sees_the_market(app)
        app.go_on("hub")
        app.page.wait_for_selector(".fixture")
        assert MY_TEAM in app.text(".fixture .sides")
        app.fits("before the first match")
        windows = 0
        while not app.page.locator(".the-end .own").count():
            if app.page.locator("#market-table").count():
                windows += 1
                _sees_the_market(app)
                app.fits("the window in the middle of a season")
                app.tab("home")
                assert "transfer window is open" in app.text(".the-end")
                app.go_on("hub")
                signed = _signs(app)
                app.page.locator("#continue").click()
                app.page.wait_for_selector(".fixture")
            else:
                _plays_its_match(app)
        assert windows == 1 and signed in [player.name for player in _session().squad]
        _every_tab(app, "a season that is over")

        over = [player.name for player in _session().squad if player.contract_years_left == 1]
        app.page.locator("#continue").click()
        app.waits("document.querySelector('.bar-title').innerText.includes('Season 2026, summer')")
        app.fits("home in the second summer")
        app.tab("career")
        assert "2025" in app.text("#seasons")
        app.tab("market")
        _sees_the_market(app)
        app.do("renew-all")
        app.do("yes")
        app.waits("!document.querySelector('[data-do=\"renew-all\"]')")
        assert set(over) == {deal["player_name"] for deal in _session().transfer_log if deal["from_club"] == deal["to_club"]}
        app.go_on("hub")
        app.page.wait_for_selector(".fixture")
        assert _session().year == 2026 and {*over, signed} <= {player.name for player in _session().squad}


def test_away_from_home_on_the_spatial_engine_everything_reaches_my_own_team():
    session = new_season(engine="spatial")
    session_id = start(session)
    to_my_next_match(session)  # the second match is away
    with app_page("spatial") as app:
        app.page.locator(".next-match .continue").click()  # the first screen has it, too
        app.sees("hub")
        assert app.texts(".fixture .sides b")[1:] == [MY_TEAM]
        app.go_on("pre-match")
        assert tuple(app.match.setup.managed_sides) == ("away",)
        app.do("choose-defensive_style", "blitz")
        app.waits("document.querySelector('[data-do=\"choose-defensive_style\"][data-value=\"blitz\"]').ariaPressed === 'true'")
        assert app.match.tactics["away"]["defensive_style"] == "blitz" != app.match.tactics["home"].get("defensive_style")
        app.go_on("match")
        app.play_until(lambda match: match.minute >= 3)
        app.fits("live, away from home")
        app.to_the_report()
        assert SEASONS_OPEN.games[session_id].match is app.match


# -- a country -----------------------------------------------------------------------------

def _competition(app) -> str:
    """Of the next match."""
    return app.text(".fixture .occasion p span").split(",")[0]


def test_a_country_picks_who_goes_along():
    with app_page() as app:
        app.open("season", "season-team")
        app.page.locator('.team-card[data-team="SCO"]').click()
        app.do("year", "2025")
        app.do("set-squad", "yours")
        app.do("set-guests", "dream_team")
        app.go_on("squad")
        app.do("fill")
        app.waits("!document.querySelector('#continue').disabled")
        app.fits("who goes along")
        app.tab("home")
        app.fits("the summer of a country")
        app.go_on("squad")
        app.go_on("hub")
        app.page.wait_for_selector(".fixture")
        assert len(_session().squad) == 38 and {player.nation for player in _session().squad} > {"Scotland"}


def test_a_country_plays_one_competition_after_the_other():
    with app_page() as app:
        app.open("season", "season-team")
        app.page.locator('.team-card[data-team="SCO"]').click()
        app.do("year", "2025")
        app.do("set-squad", "everybody")
        app.do("set-guests", "nobody")
        app.fits("the season of a country")
        app.go_on("hub")
        first = _competition(app)
        while _competition(app) == first:
            _plays_its_match(app)
        _every_tab(app, "in the second competition")
        app.tab("overview")
        app.page.locator('.calendar [data-do="look-at"]').first.click()  # back at the first one
        app.waits("name => document.querySelector('.bar-title b').innerText === name", first)
        assert app.page.locator(".the-end").count() == 1
        app.fits("a competition that is over")


# -- closing the game and coming back ---------------------------------------------------------

def test_a_summer_goes_on_after_the_game_was_closed():
    with app_page() as app:
        _choose_my_club(app)
        signed = _signs(app)
        close_all()
        app.page.reload()
        app.sees("start")
        assert f"{MY_TEAM} 2025 Before the season" in app.text(".next-match .occasion")
        app.fits("the start with a summer that waits")
        app.page.locator(".next-match .continue").click()
        app.sees("hub")
        app.tab("market")
        _sees_the_market(app)
        assert signed in app.texts("#deals b") and signed in app.texts("#own-squad .player b")


def test_a_season_goes_on_after_the_game_was_closed():
    session = new_season()
    start(session)
    to_my_next_match(session)
    close_all()
    with app_page() as app:
        app.fits("the start with a season that waits")
        app.open("season", "season-team")
        app.tab("saved")
        assert "1 match played" in app.text(".saved-games")
        app.do("go-on")
        app.sees("hub")
        _plays_its_match(app)
        app.do("others")
        app.sees("season-team")


def test_many_saved_seasons_are_shown_page_by_page_and_can_be_deleted():
    years = [year for year in range(2021, 2026) for _ in range(5)]
    for year in years:
        start(new_season(year=year))
    with app_page() as app:
        app.open("season", "season-team")
        app.tab("saved")
        app.fits("the saved seasons")
        seen = app.texts(".saved-games .game b")
        while app.page.locator(".saved-games .pager button:last-child:not([disabled])").count():
            app.page.locator(".saved-games .pager button:last-child").click()
            seen += app.texts(".saved-games .game b")
        assert sorted(seen) == [f"{MY_TEAM} {year}" for year in years]

        app.do("delete")
        app.do("yes")
        app.waits("document.querySelector('#tabs').innerText.includes('(24)')")
        assert len(list_saves("season")) == 24
