"""Which players and which pictures there are for the pages."""

import pytest

from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.webapp_state import app
from tests.app_client import get


def _names(players) -> list:
    return [player["name"] for player in players]


# -- players ------------------------------------------------------------------------------

def test_every_country_has_a_name_and_players():
    unions = {union["code"]: union["name"] for union in get("/api/unions")}
    assert unions["IRE"] == "Ireland" and unions["LIO"] == "British & Irish Lions"
    pool = get("/api/pool/IRE", season="2025")
    assert len(pool) >= 23 and {player["nation"] for player in pool} == {"Ireland"}
    assert {"id", "name", "natural_position", "positions", "natural_fit"} <= pool[0].keys()
    assert "unknown code" in get("/api/pool/XYZ", status=404)["error"]


def test_a_player_and_all_that_is_known_about_him():
    listed = get("/api/pool/IRE", season="2025")[0]
    known = get(f"/api/player/{listed['id']}")
    assert listed.items() <= known.items()
    assert len(known["fits"]) == 15 and len(known["abilities"]) == 24
    assert max(known["fits"]) >= known["natural_fit"] and all(1 <= value <= 100 for value in known["abilities"].values())
    assert get("/api/player/0", status=404)["error"]


def test_a_country_only_offers_the_seasons_it_has_figures_for():
    assert get("/api/union/IRE/seasons")["years"] == ["2022", "2023", "2024", "2025", "2026"]
    for union in get("/api/unions"):
        years = get(f"/api/union/{union['code']}/seasons")["years"]
        assert years and years == sorted(years)


def test_clubs_are_listed_by_league():
    leagues = {league["key"]: league for league in get("/api/clubs")["leagues"]}
    assert sum(len(league["clubs"]) for league in leagues.values()) == len(CLUBS_BY_CODE)
    premiership = leagues["premiership"]
    assert premiership["name"] and _names(premiership["clubs"]) == sorted(_names(premiership["clubs"]))
    assert len(get("/api/club_pool/BAT", season="2025")) >= 23
    assert "unknown code" in get("/api/club_pool/XYZ", status=404)["error"]


@pytest.mark.parametrize("tournament, year, team, somebody", [
    ("rwc", 1995, "New Zealand", "Jonah Lomu"),
    ("six_nations", 2003, "Ireland", "Brian O'Driscoll"),
    ("rugby_championship", 2005, "Australia", "George Gregan"),
])
def test_squads_of_the_past(tournament, year, team, somebody):
    assert year in get(f"/api/past/{tournament}/years")["years"]
    assert somebody in _names(get(f"/api/past/{tournament}/{year}")["squads"][team])
    assert get(f"/api/past/{tournament}/1901", status=404)["error"]
    get("/api/past/tiddlywinks/years", status=404)


def test_the_great_ones():
    assert len(get("/api/legends")) > 100
    years = get("/api/dream_team/years")["years"]
    for year in years:
        assert len(get(f"/api/dream_team/{year}")) == 15
    assert get("/api/dream_team/1999", status=404)["error"]


# -- pictures ---------------------------------------------------------------------------------

def _is_there(addresses) -> None:
    page = app.test_client()
    missing = [address for address in addresses if page.get(address).status_code != 200]
    assert not missing


def test_crests_and_shirts():
    known = get("/api/logos")
    _is_there(known["logos"].values())
    countries, clubs = {union["code"] for union in get("/api/unions")}, set(CLUBS_BY_CODE)
    assert not (countries | clubs) - set(known["logos"]) and not (countries | clubs) - set(known["colors"])
    assert known["name_to_code"]["Ireland"] == "IRE" and known["name_to_code"][CLUBS_BY_CODE["BAT"].name] == "BAT"
    # Shirts with stripes, hoops and the like, of countries and of clubs.
    assert set(known["patterns"]) & countries and set(known["patterns"]) & clubs
    assert set(known["away_colors"]) <= countries | clubs and set(known["clubs"]) == clubs
    # A club that was in two leagues has two codes and the same shirts.
    for top14, pro_d2 in (("BRV", "BRP"), ("OYO", "OYP"), ("VAN", "VNP")):
        assert all(known[field][top14] == known[field][pro_d2] for field in ("colors", "away_colors", "patterns"))


@pytest.mark.parametrize("address, field, at_least", [
    ("/api/competition_logos", "logos", 20), ("/api/trophy_images", "images", 10), ("/api/pitch_ad_boards", "boards", 10),
])
def test_logos_trophies_and_boards_of_the_competitions(address, field, at_least):
    pictures = get(address)[field]
    assert len(pictures) >= at_least
    _is_there(pictures.values())


def test_every_competition_has_its_logo():
    logos = get("/api/competition_logos")["logos"]
    missing = {competition["code"] for competition in get("/api/tournament/competitions")} - set(logos)
    assert not missing


def test_every_photo_of_a_stadium_names_its_author():
    photos = get("/api/backgrounds")["backgrounds"].values()
    assert len(photos) >= 10
    _is_there(photo["url"] for photo in photos)
    assert all(photo["caption"] and photo["license"] and photo["author"] for photo in photos)
