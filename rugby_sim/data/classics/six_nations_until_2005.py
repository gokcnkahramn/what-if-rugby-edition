"""One classic match of every Five Nations (1995 to 1999) and Six Nations (2000 to 2005)."""

from .objectives import (
    ClassicMatch, no_cards, player_points_at_least, player_tries_at_least, team_drop_goals_at_least,
    team_tries_at_least, total_points_at_least, win, win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="six_nations_tier_b_1995", tournament="six_nations", year=1995,
        display_name="1995 Five Nations, Round 3 (\"The Toony Flip\")",
        date="1995-02-18", home_code="SCO", home_name="Scotland",
        away_code="FRA", away_name="France",
        blurb=(
            "Gregor Townsend's no-look 'Toony flip' pass at Murrayfield set up "
            "Gavin Hastings for the winning try."
        ),
        real_score="Scotland 23-21 France",
        focus_team="home",
        objectives=[
            win("Scotland"),
            win_margin_at_least("Scotland", 3),
            no_cards("Scotland"),
            player_tries_at_least("Scotland", "Fullback", 1),
            total_points_at_least(50),  # real total: 44
        ],
        venue="murrayfield",
    ),
    ClassicMatch(
        id="six_nations_tier_b_1996", tournament="six_nations", year=1996,
        display_name="1996 Five Nations, Grand Slam Decider",
        date="1996-03-02", home_code="SCO", home_name="Scotland",
        away_code="ENG", away_name="England",
        blurb=(
            "England's Grand Slam bid was denied at Murrayfield - Scotland won "
            "the Calcutta Cup to spoil the party."
        ),
        real_score="Scotland 9-18 England",
        focus_team="away",
        objectives=[
            win("England"),
            win_margin_at_least("England", 5),
            no_cards("England"),
            team_tries_at_least("England", 2),
            total_points_at_least(30),  # real total: 27
        ],
        venue="murrayfield",
    ),
    ClassicMatch(
        id="six_nations_tier_b_1997", tournament="six_nations", year=1997,
        display_name="1997 Five Nations, Round 2",
        date="1997-03-01", home_code="ENG", home_name="England",
        away_code="FRA", away_name="France",
        blurb=(
            "England led 20-6 before collapsing at Twickenham - Christophe "
            "Lamaison scored 20 points as France went on to a Grand Slam."
        ),
        real_score="England 20-23 France",
        focus_team="away",
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            player_points_at_least("France", "Fly-half", 21),  # real: 20 (Lamaison)
            total_points_at_least(48),  # real total: 43
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_tier_b_1998", tournament="six_nations", year=1998,
        display_name="1998 Five Nations, Round 3",
        date="1998-02-21", home_code="ENG", home_name="England",
        away_code="WAL", away_name="Wales",
        blurb=(
            "The highest-scoring Five Nations match ever at the time, at "
            "Twickenham."
        ),
        real_score="England 60-26 Wales",
        focus_team="home",
        objectives=[
            win("England"),
            win_margin_at_least("England", 30),
            no_cards("England"),
            team_tries_at_least("England", 8),  # real: 8
            total_points_at_least(90),  # real total: 86
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_tier_b_1999", tournament="six_nations", year=1999,
        display_name="1999 Five Nations, Final Round (last-ever Five Nations match)",
        date="1999-04-11", home_code="ENG", home_name="England",
        away_code="WAL", away_name="Wales",
        blurb=(
            "Scott Gibbs' famous late try - converted by Neil Jenkins - denied "
            "England the Grand Slam at Wembley, in the last match the "
            "Five Nations ever played."
        ),
        real_score="England 31-32 Wales",
        focus_team="away",
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 3),
            no_cards("Wales"),
            player_tries_at_least("Wales", "Inside Centre", 1),
            total_points_at_least(65),  # real total: 63
        ],
        venue="wembley_stadium",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2000", tournament="six_nations", year=2000,
        display_name="2000 Six Nations, Final Round (first-ever Six Nations)",
        date="2000-04-02", home_code="SCO", home_name="Scotland",
        away_code="ENG", away_name="England",
        blurb=(
            "Scotland denied England's Grand Slam bid at Murrayfield, in the "
            "first-ever Six Nations Championship."
        ),
        real_score="Scotland 19-13 England",
        focus_team="home",
        objectives=[
            win("Scotland"),
            win_margin_at_least("Scotland", 5),
            no_cards("Scotland"),
            team_tries_at_least("Scotland", 2),  # real: 2
            total_points_at_least(35),  # real total: 32
        ],
        venue="murrayfield",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2001", tournament="six_nations", year=2001,
        display_name="2001 Six Nations, Rescheduled Finale",
        date="2001-10-20", home_code="IRE", home_name="Ireland",
        away_code="ENG", away_name="England",
        blurb=(
            "Played 8 months late due to the foot-and-mouth crisis - Keith "
            "Wood's try at Lansdowne Road denied England the Grand Slam."
        ),
        real_score="Ireland 20-14 England",
        focus_team="home",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 5),
            no_cards("Ireland"),
            player_tries_at_least("Ireland", "Hooker", 1),
            total_points_at_least(38),  # real total: 34
        ],
        venue="lansdowne_road",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2002", tournament="six_nations", year=2002,
        display_name="2002 Six Nations, Final Round",
        date="2002-04-06", home_code="FRA", home_name="France",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "France's first Six-Nations-era Grand Slam, sealed with a rout of "
            "Ireland at the Stade de France."
        ),
        real_score="France 44-5 Ireland",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 30),
            no_cards("France"),
            team_tries_at_least("France", 5),  # real: 5
            total_points_at_least(55),  # real total: 49
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2003", tournament="six_nations", year=2003,
        display_name="2003 Six Nations, Grand Slam Decider",
        date="2003-03-30", home_code="IRE", home_name="Ireland",
        away_code="ENG", away_name="England",
        blurb=(
            "England's Grand Slam, sealed at Lansdowne Road - Jonny Wilkinson "
            "kicked 3 drop goals among his points."
        ),
        real_score="Ireland 6-42 England",
        focus_team="away",
        objectives=[
            win("England"),
            win_margin_at_least("England", 25),
            no_cards("England"),
            team_drop_goals_at_least("England", 3),  # real: 3 (Wilkinson)
            total_points_at_least(50),  # real total: 48
        ],
        venue="lansdowne_road",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2004", tournament="six_nations", year=2004,
        display_name="2004 Six Nations, Final Round",
        date="2004-03-27", home_code="FRA", home_name="France",
        away_code="ENG", away_name="England",
        blurb=(
            "France's 2nd Grand Slam in 3 years, completed at the Stade de "
            "France against the reigning world champions."
        ),
        real_score="France 24-21 England",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            team_tries_at_least("France", 2),  # real: 2
            total_points_at_least(50),  # real total: 45
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_tier_b_2005", tournament="six_nations", year=2005,
        display_name="2005 Six Nations, Grand Slam Decider",
        date="2005-03-19", home_code="WAL", home_name="Wales",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Wales' first Grand Slam since 1978, completed at the Millennium "
            "Stadium."
        ),
        real_score="Wales 32-20 Ireland",
        focus_team="home",
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 10),
            no_cards("Wales"),
            team_tries_at_least("Wales", 3),  # real: 3
            total_points_at_least(55),  # real total: 52
        ],
        venue="millennium_stadium",
    ),
]
