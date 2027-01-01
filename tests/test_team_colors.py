"""What every team wears at home and on other grounds."""

import re

import pytest

from rugby_sim.data.sources.club_away_colors import CLUB_AWAY_COLORS
from rugby_sim.data.sources.club_colors import CLUB_COLORS
from rugby_sim.data.sources.club_kit_patterns import CLUB_KIT_PATTERNS
from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.data.sources.team_away_colors import TEAM_AWAY_COLORS
from rugby_sim.data.sources.team_colors import TEAM_COLORS
from rugby_sim.data.sources.team_kit_patterns import TEAM_KIT_PATTERNS
from rugby_sim.data.sources.union_registry import UNION_REGISTRY
from tests.browser.session import app_page

HOME = {**TEAM_COLORS, **CLUB_COLORS}
AWAY = {**TEAM_AWAY_COLORS, **CLUB_AWAY_COLORS}
# Sides for one tour or one match. They have one shirt, and the others change.
INVITED = {"BAR", "LIO", "PAC"}


def test_every_team_has_a_shirt_and_another_one_for_other_grounds():
    countries = {union.code for union in UNION_REGISTRY}
    assert set(TEAM_AWAY_COLORS) == countries and set(CLUB_AWAY_COLORS) == set(CLUBS_BY_CODE)
    assert countries | INVITED <= set(TEAM_COLORS) and set(CLUBS_BY_CODE) <= set(CLUB_COLORS)
    assert not [color for color in {*HOME.values(), *AWAY.values()} if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color)]
    assert not [code for code, color in AWAY.items() if color.upper() == HOME[code].upper()]


def test_no_pattern_has_the_color_of_the_shirt_it_is_on():
    hidden = [
        (code, side) for code, kit in {**TEAM_KIT_PATTERNS, **CLUB_KIT_PATTERNS}.items()
        for side, shirt in (("home", HOME[code]), ("away", AWAY.get(code, HOME[code])))
        if kit[side]["type"] != "duz" and kit[side]["colors"][0].upper() == shirt.upper()
    ]
    assert not hidden


# The hosts, the visitors and which of their two shirts each side puts on.
WORN = [
    ("ENG", "IRE", "own", "own"), ("NZL", "RSA", "own", "own"), ("IRE", "NZL", "own", "own"),  # a country only changes if it has to
    ("SCO", "FRA", "own", "away"), ("SCO", "NZL", "own", "away"), ("WAL", "TGA", "own", "away"),  # blue and blue, blue and black, red and red
    ("WAL", "IRE", "own", "away"), ("RSA", "WAL", "own", "away"),  # one man in twelve can't tell red from green
    ("TLS", "LEI", "own", "away"), ("CRU", "BLU", "own", "away"),  # a club always does
    ("WAL", "LIO", "away", "own"), ("NZL", "BAR", "away", "own"),  # for those who have only one shirt the hosts change
    ("CON", "OYO", "away", "away"),  # red and black: nothing for the green ones
]


@pytest.mark.browser
def test_nobody_looks_like_the_hosts():
    """And everybody always wears one of his own two shirts."""
    pytest.importorskip("playwright.sync_api")
    with app_page() as app:
        worn, clashes, invented = app.page.evaluate("""async ([pairs, leagues]) => {
          const { dress } = await import("/js/components/kit.js"), { lookAlike } = await import("/js/components/colors.js"), { kitOf } = await import("/js/core/pictures.js");
          const wear = (home, away) => { dress(home, away); return ["home", "away"].map(side => document.querySelector(`#kit-${side} path`).getAttribute("fill")); };
          const isOf = (team, color) => [false, true].some(away => kitOf(team, away).color === color);
          const matches = leagues.flatMap(codes => codes.flatMap(home => codes.filter(away => away !== home).map(away => [home, away, ...wear(home, away)])));
          return [pairs.map(pair => wear(...pair)), matches.filter(([, , one, two]) => lookAlike(one, two)),
                  matches.filter(([home, away, one, two]) => !isOf(home, one) || !isOf(away, two))];
        }""", [[pair[:2] for pair in WORN], [[*sorted(TEAM_AWAY_COLORS), *sorted(INVITED)], sorted(CLUB_AWAY_COLORS)]])
    shirt = {"own": HOME, "away": AWAY}
    assert worn == [[shirt[at_home][hosts], shirt[away][visitors]] for hosts, visitors, at_home, away in WORN]
    assert not clashes and not invented
