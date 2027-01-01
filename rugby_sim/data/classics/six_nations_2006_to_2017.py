"""One classic match of every Six Nations from 2006 to 2017."""

from .objectives import (
    ClassicMatch, no_cards, player_tries_at_least, team_drop_goals_at_least, team_tries_at_least,
    total_points_at_least, win, win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="six_nations_tier_b_2006", tournament="six_nations", year=2006,
        display_name="2006 Six Nations, Opening Round Shock",
        date="2006-02-05", home_code="SCO", home_name="Scotland",
        away_code="FRA", away_name="France",
        blurb=(
            "A shock Murrayfield upset - France were tournament favourites "
            "and Grand Slam contenders."
        ),
        real_score="Scotland 20-16 France",
        focus_team="home",
        objectives=[
            win("Scotland"),
            win_margin_at_least("Scotland", 3),
            no_cards("Scotland"),
            team_tries_at_least("Scotland", 2),  # real: 2
            total_points_at_least(40),  # real total: 36
        ],
        venue="murrayfield",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2007", tournament="six_nations", year=2007,
        display_name="2007 Six Nations, Historic Croke Park Test",
        date="2007-02-11", home_code="IRE", home_name="Ireland",
        away_code="FRA", away_name="France",
        blurb=(
            "The first-ever rugby Test at Croke Park - Vincent Clerc's "
            "79th-minute try won it for France."
        ),
        real_score="Ireland 17-20 France",
        focus_team="away",
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            player_tries_at_least("France", "Right Wing", 1),
            total_points_at_least(40),  # real total: 37
        ],
        venue="croke_park",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2008", tournament="six_nations", year=2008,
        display_name="2008 Six Nations, Grand Slam Decider",
        date="2008-03-15", home_code="WAL", home_name="Wales",
        away_code="FRA", away_name="France",
        blurb=(
            "Wales' 2nd Grand Slam in 4 years, in front of a record "
            "75,000-strong Millennium Stadium crowd."
        ),
        real_score="Wales 29-12 France",
        focus_team="home",
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 15),
            no_cards("Wales"),
            team_tries_at_least("Wales", 3),  # real: 3
            total_points_at_least(45),  # real total: 41
        ],
        venue="millennium_stadium",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2009", tournament="six_nations", year=2009,
        display_name="2009 Six Nations, Grand Slam Decider",
        date="2009-03-21", home_code="WAL", home_name="Wales",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Ronan O'Gara's late drop goal won Ireland's first Grand Slam in "
            "61 years at the Millennium Stadium."
        ),
        real_score="Wales 15-17 Ireland",
        focus_team="away",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 3),
            no_cards("Ireland"),
            team_drop_goals_at_least("Ireland", 1),  # real: 1 (O'Gara's winner)
            total_points_at_least(38),  # real total: 32
        ],
        venue="millennium_stadium",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2010", tournament="six_nations", year=2010,
        display_name="2010 Six Nations, Grand Slam Decider",
        date="2010-03-20", home_code="FRA", home_name="France",
        away_code="ENG", away_name="England",
        blurb=(
            "France's first Grand Slam since 2004, sealed at the Stade de "
            "France."
        ),
        real_score="France 12-10 England",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            total_points_at_least(28),  # real total: 22
            team_tries_at_least("France", 1),
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2011", tournament="six_nations", year=2011,
        display_name="2011 Six Nations, Round 4 Shock",
        date="2011-03-12", home_code="ITA", home_name="Italy",
        away_code="FRA", away_name="France",
        blurb=(
            "Italy's first-ever Six Nations win over France, the defending "
            "champions, in Rome."
        ),
        real_score="Italy 22-21 France",
        focus_team="home",
        objectives=[
            win("Italy"),
            win_margin_at_least("Italy", 3),
            no_cards("Italy"),
            team_tries_at_least("Italy", 2),  # real: 2
            total_points_at_least(48),  # real total: 43
        ],
        venue="stadio_olimpico",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2012", tournament="six_nations", year=2012,
        display_name="2012 Six Nations, Grand Slam Decider",
        date="2012-03-17", home_code="WAL", home_name="Wales",
        away_code="FRA", away_name="France",
        blurb=(
            "Wales' 3rd Grand Slam in 8 years, sealed at the Millennium "
            "Stadium."
        ),
        real_score="Wales 16-9 France",
        focus_team="home",
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 5),
            no_cards("Wales"),
            total_points_at_least(30),  # real total: 25
            team_tries_at_least("Wales", 1),
        ],
        venue="millennium_stadium",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2013", tournament="six_nations", year=2013,
        display_name="2013 Six Nations, Final Round",
        date="2013-03-16", home_code="WAL", home_name="Wales",
        away_code="ENG", away_name="England",
        blurb=(
            "Wales' biggest-ever win over England, denying England the Grand "
            "Slam at the Millennium Stadium."
        ),
        real_score="Wales 30-3 England",
        focus_team="home",
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 20),
            no_cards("Wales"),
            team_tries_at_least("Wales", 3),  # real: 3
            total_points_at_least(40),  # real total: 33
        ],
        venue="millennium_stadium",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2014", tournament="six_nations", year=2014,
        display_name="2014 Six Nations, Final Round (O'Driscoll's Farewell)",
        date="2014-03-15", home_code="FRA", home_name="France",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Ireland's title-deciding win at the Stade de France - Brian "
            "O'Driscoll's farewell Test."
        ),
        real_score="France 20-22 Ireland",
        focus_team="away",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 3),
            no_cards("Ireland"),
            player_tries_at_least("Ireland", "Outside Centre", 1),
            total_points_at_least(48),  # real total: 42
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2015", tournament="six_nations", year=2015,
        display_name="2015 Six Nations, \"Super Saturday\" Final Round",
        date="2015-03-21", home_code="ENG", home_name="England",
        away_code="FRA", away_name="France",
        blurb=(
            "A 221-point, 27-try final-round day across the whole "
            "Championship - Ireland won the title without playing that "
            "afternoon."
        ),
        real_score="England 55-35 France",
        focus_team="home",
        objectives=[
            win("England"),
            win_margin_at_least("England", 15),
            no_cards("England"),
            team_tries_at_least("England", 8),  # real: 8
            total_points_at_least(100),  # real total: 90
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2016", tournament="six_nations", year=2016,
        display_name="2016 Six Nations, Grand Slam Decider",
        date="2016-03-19", home_code="FRA", home_name="France",
        away_code="ENG", away_name="England",
        blurb=(
            "England's first Grand Slam since 2003, sealed at the Stade de "
            "France in Eddie Jones' first title as head coach."
        ),
        real_score="France 21-31 England",
        focus_team="away",
        objectives=[
            win("England"),
            win_margin_at_least("England", 5),
            no_cards("England"),
            team_tries_at_least("England", 3),  # real: 3
            total_points_at_least(55),  # real total: 52
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2017", tournament="six_nations", year=2017,
        display_name="2017 Six Nations, Final Round",
        date="2017-03-18", home_code="IRE", home_name="Ireland",
        away_code="ENG", away_name="England",
        blurb=(
            "Ireland ended England's world-record 18-match winning run in "
            "Dublin."
        ),
        real_score="Ireland 13-9 England",
        focus_team="home",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 3),
            no_cards("Ireland"),
            team_tries_at_least("Ireland", 1),  # real: 1
            total_points_at_least(28),  # real total: 22
        ],
        venue="aviva_stadium",
    ),
]
