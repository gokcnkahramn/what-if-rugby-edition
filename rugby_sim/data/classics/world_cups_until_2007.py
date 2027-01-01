"""Classic matches of the World Cups from 1995 to 2007."""

from .objectives import (
    ClassicMatch, no_cards, player_tries_at_least, team_drop_goals_at_least, team_tries_at_least,
    total_points_at_least, win, win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="rwc_1995_final", tournament="rwc", year=1995,
        display_name="1995 Rugby World Cup Final",
        date="1995-06-24", home_code="RSA", home_name="South Africa",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "The 'Mandela final' at Ellis Park - Nelson Mandela presented the "
            "trophy to Francois Pienaar wearing a Springbok jersey. Decided in "
            "extra time by Joel Stransky's drop goal."
        ),
        real_score="South Africa 15-12 New Zealand (after extra time)",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 3),
            no_cards("South Africa"),
            team_drop_goals_at_least("South Africa", 2),  # real: 1 (Stransky's winner)
            total_points_at_least(30),  # real total: 27
        ],
        venue="ellis_park",
    ),
    ClassicMatch(
        id="rwc_1995_sf", tournament="rwc", year=1995,
        display_name="1995 Rugby World Cup Semi-Final",
        date="1995-06-18", home_code="NZL", home_name="New Zealand",
        away_code="ENG", away_name="England",
        blurb=(
            "Jonah Lomu's defining, world-rugby-changing performance at "
            "Newlands, Cape Town - 4 tries, including the iconic run over "
            "Mike Catt. Zinzan Brooke added a long-range drop goal in the "
            "same match."
        ),
        real_score="New Zealand 45-29 England",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("New Zealand"),
            win_margin_at_least("New Zealand", 10),  # real margin: 16
            no_cards("New Zealand"),
            player_tries_at_least("New Zealand", "Left Wing", 5),  # real: 4 (Lomu)
            total_points_at_least(80),  # real total: 74
        ],
        venue="newlands",
    ),
    ClassicMatch(
        id="rwc_1999_sf", tournament="rwc", year=1999,
        display_name="1999 Rugby World Cup Semi-Final",
        date="1999-06-24", home_code="AUS", home_name="Australia",
        away_code="RSA", away_name="South Africa",
        blurb=(
            "Jannie de Beer's late penalty forced extra time at 18-18; "
            "Stephen Larkham - who kicked only two drop goals in a 102-Test "
            "career - sent Australia to the final with his."
        ),
        real_score="Australia 27-21 South Africa (after extra time)",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("Australia"),
            win_margin_at_least("Australia", 5),
            no_cards("Australia"),
            team_drop_goals_at_least("Australia", 1),
            total_points_at_least(50),  # real total: 48
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="rwc_1999_sf_fra_nz", tournament="rwc", year=1999,
        display_name="1999 Rugby World Cup Semi-Final (France's Great Escape)",
        date="1999-10-31", home_code="FRA", home_name="France",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "Widely regarded as one of the biggest upsets, and one of the "
            "best games, in World Cup history - France came back from well "
            "behind (reportedly around 24-10 down) to stun the All Blacks "
            "at Twickenham."
        ),
        real_score="France 43-31 New Zealand",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("France"),
            win_margin_at_least("France", 8),  # real margin: 12
            no_cards("France"),
            team_tries_at_least("France", 5),  # real: 4
            total_points_at_least(75),  # real total: 74
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="rwc_2003_final", tournament="rwc", year=2003,
        display_name="2003 Rugby World Cup Final",
        date="2003-11-22", home_code="AUS", home_name="Australia",
        away_code="ENG", away_name="England",
        blurb=(
            "Jonny Wilkinson's drop goal in the final minute of extra time in "
            "Sydney - one of the most iconic moments in World Cup history."
        ),
        real_score="Australia 17-20 England (after extra time)",
        focus_team="away",
        must_have_winner=True,
        objectives=[
            win("England"),
            win_margin_at_least("England", 3),
            no_cards("England"),
            team_drop_goals_at_least("England", 2),  # real: 1 (Wilkinson's winner)
            total_points_at_least(40),  # real total: 37
        ],
        venue="stadium_australia",
    ),
    ClassicMatch(
        id="rwc_2003_sf", tournament="rwc", year=2003,
        display_name="2003 Rugby World Cup Semi-Final",
        date="2003-11-15", home_code="AUS", home_name="Australia",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "The defending champions upset the All Blacks at Telstra "
            "Stadium, Sydney, to become the first team to reach back-to-back "
            "World Cup finals."
        ),
        real_score="Australia 22-10 New Zealand",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("Australia"),
            win_margin_at_least("Australia", 5),  # real margin: 12
            no_cards("Australia"),
            team_tries_at_least("Australia", 3),
            total_points_at_least(35),  # real total: 32
        ],
        venue="stadium_australia",
    ),
    ClassicMatch(
        id="rwc_2007_pool_arg_fra", tournament="rwc", year=2007,
        display_name="2007 Rugby World Cup Pool Match (Opening Shock)",
        date="2007-09-07", home_code="ARG", home_name="Argentina",
        away_code="FRA", away_name="France",
        blurb=(
            "Argentina beat host nation France in the tournament's opening "
            "match at the Stade de France - only the second time a World "
            "Cup host had lost its opener (after England in 1991)."
        ),
        real_score="Argentina 17-12 France",
        focus_team="home",
        objectives=[
            win("Argentina"),
            win_margin_at_least("Argentina", 5),
            no_cards("Argentina"),
            team_tries_at_least("Argentina", 2),  # real: 1 (Corleto)
            total_points_at_least(32),  # real total: 29
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="rwc_2007_pool_fij_wal", tournament="rwc", year=2007,
        display_name="2007 Rugby World Cup Pool Match (Nantes Thriller)",
        date="2007-09-29", home_code="FIJ", home_name="Fiji",
        away_code="WAL", away_name="Wales",
        blurb=(
            "One of the tournament's biggest pool-stage upsets - Fiji blew a "
            "25-3 lead but still held on to eliminate Wales at the Stade de "
            "la Beaujoire, Nantes, reaching the quarter-finals for the first "
            "time in 20 years."
        ),
        real_score="Fiji 38-34 Wales",
        focus_team="home",
        objectives=[
            win("Fiji"),
            win_margin_at_least("Fiji", 3),
            no_cards("Fiji"),
            team_tries_at_least("Fiji", 5),  # real: 5
            total_points_at_least(75),  # real total: 72
        ],
        venue="stade_de_la_beaujoire",
    ),
    ClassicMatch(
        id="rwc_2007_qf", tournament="rwc", year=2007,
        display_name="2007 Rugby World Cup Quarter-Final",
        date="2007-10-06", home_code="FRA", home_name="France",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "One of the biggest shocks in World Cup history - host nation "
            "France eliminated the tournament favourites in Cardiff."
        ),
        real_score="France 20-18 New Zealand",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            team_tries_at_least("France", 3),  # real: 2
            total_points_at_least(40),  # real total: 38
        ],
        venue="millennium_stadium",
    ),
    ClassicMatch(
        id="rwc_2007_sf", tournament="rwc", year=2007,
        display_name="2007 Rugby World Cup Semi-Final",
        date="2007-10-13", home_code="ENG", home_name="England",
        away_code="FRA", away_name="France",
        blurb=(
            "A tight, drama-filled semi-final in Paris - Jonny Wilkinson's "
            "late penalty and drop goal sent defending champions England "
            "through to the final."
        ),
        real_score="England 14-9 France",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("England"),
            win_margin_at_least("England", 5),
            no_cards("England"),
            team_drop_goals_at_least("England", 1),
            total_points_at_least(28),  # real total: 23
        ],
        venue="stade_de_france",
    ),
]
