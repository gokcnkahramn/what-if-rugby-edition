"""One classic match of every Tri Nations (1997 to 2011) and Rugby Championship (2012 to 2017).
For 1996 the line-ups of no such match could be found."""

from .objectives import (
    ClassicMatch, no_cards, team_tries_at_least, total_points_at_least, win, win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="rugby_championship_tb_1997", tournament="rugby_championship", year=1997,
        display_name="1997 Tri Nations Series, Pretoria",
        date="1997-08-09", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="A 90-point, 13-try thriller at Loftus Versfeld.",
        real_score="New Zealand 55-35 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 15), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(95),  # real total: 90
        ],
        venue="loftus_versfeld",
    ),
    ClassicMatch(
        id="rugby_championship_tb_1998", tournament="rugby_championship", year=1998,
        display_name="1998 Tri Nations Series, Durban",
        date="1998-08-15", home_code="RSA", home_name="South Africa",
        away_code="NZL", away_name="New Zealand",
        blurb="South Africa's first-ever Tri Nations title, won with this narrow home win.",
        real_score="South Africa 24-23 New Zealand",
        focus_team="home",
        objectives=[
            win("South Africa"), win_margin_at_least("South Africa", 3), no_cards("South Africa"),
            team_tries_at_least("South Africa", 3),
            total_points_at_least(55),  # real total: 47
        ],
        venue="kings_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_1999", tournament="rugby_championship", year=1999,
        display_name="1999 Tri Nations Series, Sydney",
        date="1999-08-28", home_code="AUS", home_name="Australia",
        away_code="NZL", away_name="New Zealand",
        blurb="Australia routed New Zealand in Sydney, though the All Blacks still won the title overall.",
        real_score="Australia 28-7 New Zealand",
        focus_team="home",
        objectives=[
            win("Australia"), win_margin_at_least("Australia", 15), no_cards("Australia"),
            team_tries_at_least("Australia", 3),
            team_tries_at_least("Australia", 4),
        ],
        venue="stadium_australia",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2000", tournament="rugby_championship", year=2000,
        display_name="2000 Tri Nations Series, Sydney (\"The Greatest Test\")",
        date="2000-07-15", home_code="NZL", home_name="New Zealand",
        away_code="AUS", away_name="Australia",
        blurb=(
            "Played in front of a world-record rugby union crowd of 109,874 at "
            "Stadium Australia; Jonah Lomu's late try sealed it - often called "
            "the greatest test match ever played."
        ),
        real_score="New Zealand 39-35 Australia",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 3), no_cards("New Zealand"),
            total_points_at_least(80),  # real total: 74
            team_tries_at_least("New Zealand", 6),
        ],
        venue="stadium_australia",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2001", tournament="rugby_championship", year=2001,
        display_name="2001 Tri Nations Series, Sydney",
        date="2001-09-01", home_code="AUS", home_name="Australia",
        away_code="NZL", away_name="New Zealand",
        blurb="Toutai Kefu's last-gasp try won it - also John Eales' final Test.",
        real_score="Australia 29-26 New Zealand",
        focus_team="home",
        objectives=[
            win("Australia"), win_margin_at_least("Australia", 3), no_cards("Australia"),
            team_tries_at_least("Australia", 3),
            total_points_at_least(60),  # real total: 55
        ],
        venue="stadium_australia",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2002", tournament="rugby_championship", year=2002,
        display_name="2002 Tri Nations Series, Durban",
        date="2002-08-10", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="A title-clinching bonus-point win for New Zealand in Durban.",
        real_score="New Zealand 30-23 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 5), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            team_tries_at_least("New Zealand", 4),
        ],
        venue="kings_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2003", tournament="rugby_championship", year=2003,
        display_name="2003 Tri Nations Series, Auckland",
        date="2003-08-16", home_code="NZL", home_name="New Zealand",
        away_code="AUS", away_name="Australia",
        blurb="A title decider at Eden Park - New Zealand finished the tournament unbeaten.",
        real_score="New Zealand 21-17 Australia",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 3), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(45),  # real total: 38
        ],
        venue="eden_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2004", tournament="rugby_championship", year=2004,
        display_name="2004 Tri Nations Series, Durban",
        date="2004-08-21", home_code="RSA", home_name="South Africa",
        away_code="AUS", away_name="Australia",
        blurb="South Africa's 2nd title, completed with a comeback from 7-3 down at Kings Park.",
        real_score="South Africa 23-19 Australia",
        focus_team="home",
        objectives=[
            win("South Africa"), win_margin_at_least("South Africa", 3), no_cards("South Africa"),
            team_tries_at_least("South Africa", 3),
            total_points_at_least(48),  # real total: 42
        ],
        venue="kings_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2005", tournament="rugby_championship", year=2005,
        display_name="2005 Tri Nations Series, Dunedin",
        date="2005-08-27", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="A late Keven Mealamu try sealed it for New Zealand in Dunedin.",
        real_score="New Zealand 31-27 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 3), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(65),  # real total: 58
        ],
        venue="carisbrook",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2006", tournament="rugby_championship", year=2006,
        display_name="2006 Tri Nations Series, Auckland",
        date="2006-08-19", home_code="NZL", home_name="New Zealand",
        away_code="AUS", away_name="Australia",
        blurb="Two late tries clinched the title for New Zealand at Eden Park.",
        real_score="New Zealand 34-27 Australia",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 5), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            team_tries_at_least("New Zealand", 4),
        ],
        venue="eden_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2007", tournament="rugby_championship", year=2007,
        display_name="2007 Tri Nations Series, Auckland",
        date="2007-07-21", home_code="NZL", home_name="New Zealand",
        away_code="AUS", away_name="Australia",
        blurb="Dan Carter kicked 7 penalties at Eden Park.",
        real_score="New Zealand 26-12 Australia",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 10), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(42),  # real total: 38
        ],
        venue="eden_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2008", tournament="rugby_championship", year=2008,
        display_name="2008 Tri Nations Series, Dunedin",
        date="2008-07-12", home_code="RSA", home_name="South Africa",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "South Africa's first-ever win at Carisbrook, playing 10 minutes "
            "with 14 men, ending New Zealand's 30-match home win streak."
        ),
        real_score="South Africa 30-28 New Zealand",
        focus_team="home",
        objectives=[
            win("South Africa"), win_margin_at_least("South Africa", 3), no_cards("South Africa"),
            team_tries_at_least("South Africa", 3),
            total_points_at_least(62),  # real total: 58
        ],
        venue="carisbrook",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2009", tournament="rugby_championship", year=2009,
        display_name="2009 Tri Nations Series, Hamilton",
        date="2009-09-12", home_code="RSA", home_name="South Africa",
        away_code="NZL", away_name="New Zealand",
        blurb="South Africa's first title since 2004, with Jean de Villiers' intercept try.",
        real_score="South Africa 32-29 New Zealand",
        focus_team="home",
        objectives=[
            win("South Africa"), win_margin_at_least("South Africa", 3), no_cards("South Africa"),
            team_tries_at_least("South Africa", 3),
            total_points_at_least(65),  # real total: 61
        ],
        venue="waikato_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2010", tournament="rugby_championship", year=2010,
        display_name="2010 Tri Nations Series, Johannesburg",
        date="2010-08-21", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="A comeback win at Soccer City that spoiled John Smit's 100th cap.",
        real_score="New Zealand 29-22 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 5), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(56),  # real total: 51
        ],
        venue="fnb_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2011", tournament="rugby_championship", year=2011,
        display_name="2011 Tri Nations Series, Brisbane (Final Tri Nations Match)",
        date="2011-08-27", home_code="AUS", home_name="Australia",
        away_code="NZL", away_name="New Zealand",
        blurb="Kurtley Beale's late try won the final-ever Tri Nations match at Suncorp Stadium.",
        real_score="Australia 25-20 New Zealand",
        focus_team="home",
        objectives=[
            win("Australia"), win_margin_at_least("Australia", 5), no_cards("Australia"),
            team_tries_at_least("Australia", 3),
            total_points_at_least(50),  # real total: 45
        ],
        venue="suncorp_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2012", tournament="rugby_championship", year=2012,
        display_name="2012 Rugby Championship, Johannesburg",
        date="2012-10-06", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="New Zealand finished the inaugural 4-team Rugby Championship unbeaten with this rout.",
        real_score="South Africa 16-32 New Zealand",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 10), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            team_tries_at_least("New Zealand", 4),
        ],
        venue="fnb_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2013", tournament="rugby_championship", year=2013,
        display_name="2013 Rugby Championship, Johannesburg",
        date="2013-10-05", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="A classic 5-try title decider at Ellis Park, sealed by Beauden Barrett.",
        real_score="New Zealand 38-27 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 5), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(70),  # real total: 65
        ],
        venue="ellis_park",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2014", tournament="rugby_championship", year=2014,
        display_name="2014 Rugby Championship, La Plata",
        date="2014-09-27", home_code="NZL", home_name="New Zealand",
        away_code="ARG", away_name="Argentina",
        blurb="A title-clinching bonus-point win for New Zealand in La Plata.",
        real_score="New Zealand 34-13 Argentina",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 15), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            team_tries_at_least("New Zealand", 4),
        ],
        venue="estadio_ciudad_de_la_plata",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2015", tournament="rugby_championship", year=2015,
        display_name="2015 Rugby Championship, Sydney",
        date="2015-08-08", home_code="AUS", home_name="Australia",
        away_code="NZL", away_name="New Zealand",
        blurb="Nic White sealed it, ending New Zealand's 3-year grip on the title.",
        real_score="Australia 27-19 New Zealand",
        focus_team="home",
        objectives=[
            win("Australia"), win_margin_at_least("Australia", 5), no_cards("Australia"),
            team_tries_at_least("Australia", 3),
            total_points_at_least(50),  # real total: 46
        ],
        venue="stadium_australia",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2016", tournament="rugby_championship", year=2016,
        display_name="2016 Rugby Championship, Round 5",
        date="2016-09-10", home_code="AUS", home_name="Australia",
        away_code="RSA", away_name="South Africa",
        blurb=(
            "Ended a 6-Test Australian losing streak against South Africa, "
            "in a year New Zealand went on to win the overall title unbeaten."
        ),
        real_score="Australia 23-17 South Africa",
        focus_team="home",
        objectives=[
            win("Australia"), win_margin_at_least("Australia", 5), no_cards("Australia"),
            team_tries_at_least("Australia", 3),
            total_points_at_least(45),  # real total: 40
        ],
        venue="suncorp_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_tb_2017", tournament="rugby_championship", year=2017,
        display_name="2017 Rugby Championship, Cape Town",
        date="2017-10-07", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb="New Zealand's 15th title, secured at Newlands while finishing the competition unbeaten.",
        real_score="New Zealand 25-24 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"), win_margin_at_least("New Zealand", 3), no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 3),
            total_points_at_least(55),  # real total: 49
        ],
        venue="newlands",
    ),
]
