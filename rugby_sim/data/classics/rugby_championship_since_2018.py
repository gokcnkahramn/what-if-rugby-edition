"""Classic matches of the Rugby Championship since 2018, one or two a year."""

from .objectives import (
    ClassicMatch, no_cards, player_points_at_least, team_tries_at_least, total_points_at_least, win,
    win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="rugby_championship_2018", tournament="rugby_championship", year=2018,
        display_name="2018 Rugby Championship, Mendoza",
        date="2018-08-25", home_code="ARG", home_name="Argentina",
        away_code="RSA", away_name="South Africa",
        blurb=(
            "Ended an 11-match, 3-year Pumas losing streak in the "
            "competition. Nicolas Sanchez scored 17 points."
        ),
        real_score="Argentina 32-19 South Africa",
        focus_team="home",
        objectives=[
            win("Argentina"),
            win_margin_at_least("Argentina", 10),
            no_cards("Argentina"),
            player_points_at_least("Argentina", "Fly-half", 18),  # real: 17
            total_points_at_least(55),  # real total: 51
        ],
        venue="estadio_malvinas_argentinas",
    ),
    ClassicMatch(
        id="rugby_championship_2018_salta", tournament="rugby_championship", year=2018,
        display_name="2018 Rugby Championship, Salta Comeback",
        date="2018-10-06", home_code="ARG", home_name="Argentina",
        away_code="AUS", away_name="Australia",
        blurb=(
            "Argentina led 31-7 in Salta before Australia scored five "
            "unanswered tries in what was called the Wallabies' biggest-"
            "ever comeback win, in the Rugby Championship's final round."
        ),
        real_score="Argentina 34-45 Australia",
        focus_team="away",
        objectives=[
            win("Australia"),
            win_margin_at_least("Australia", 15),  # real margin: 11
            no_cards("Australia"),
            team_tries_at_least("Australia", 7),  # real: 6
            total_points_at_least(85),  # real total: 79
        ],
        venue="estadio_padre_martearena",
    ),
    ClassicMatch(
        id="rugby_championship_2019", tournament="rugby_championship", year=2019,
        display_name="2019 Rugby Championship, Salta",
        date="2019-08-10", home_code="RSA", home_name="South Africa",
        away_code="ARG", away_name="Argentina",
        blurb=(
            "Handre Pollard scored 31 points as South Africa won their first "
            "Rugby Championship title since the competition's 2012 "
            "four-team expansion."
        ),
        real_score="South Africa 46-13 Argentina",
        focus_team="home",
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 25),
            no_cards("South Africa"),
            player_points_at_least("South Africa", "Fly-half", 32),  # real: 31
            total_points_at_least(62),  # real total: 59
        ],
        venue="estadio_padre_martearena",
    ),
    ClassicMatch(
        id="rugby_championship_2020", tournament="rugby_championship", year=2020,
        display_name="2020 Tri Nations, Sydney",
        date="2020-11-14", home_code="ARG", home_name="Argentina",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "Argentina's first-ever win over the All Blacks in 100 years of "
            "trying (30 previous losses since 1985), at Bankwest Stadium. "
            "Nicolas Sanchez scored all 25 points."
        ),
        real_score="Argentina 25-15 New Zealand",
        focus_team="home",
        objectives=[
            win("Argentina"),
            win_margin_at_least("Argentina", 5),
            no_cards("Argentina"),
            player_points_at_least("Argentina", "Fly-half", 26),  # real: 25 (Sanchez, all of it)
            total_points_at_least(45),  # real total: 40
        ],
        venue="bankwest_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_2021", tournament="rugby_championship", year=2021,
        display_name="2021 Rugby Championship, Townsville",
        date="2021-09-25", home_code="NZL", home_name="New Zealand",
        away_code="RSA", away_name="South Africa",
        blurb=(
            "A title decider in Townsville - all four teams still had a "
            "mathematical shot entering the round."
        ),
        real_score="New Zealand 19-17 South Africa",
        focus_team="home",
        objectives=[
            win("New Zealand"),
            win_margin_at_least("New Zealand", 3),
            no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 2),  # real: 2
            total_points_at_least(40),  # real total: 36
        ],
        venue="queensland_country_bank_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_2022", tournament="rugby_championship", year=2022,
        display_name="2022 Rugby Championship, Christchurch",
        date="2022-08-27", home_code="NZL", home_name="New Zealand",
        away_code="ARG", away_name="Argentina",
        blurb=(
            "Argentina's first-ever win over the All Blacks on New Zealand "
            "soil (only their second win over NZ overall). A late try from "
            "Juan Martin Gonzalez sealed it; Emiliano Boffelli kicked 6 "
            "penalties plus a conversion."
        ),
        real_score="New Zealand 18-25 Argentina",
        focus_team="away",
        objectives=[
            win("Argentina"),
            win_margin_at_least("Argentina", 5),
            no_cards("Argentina"),
            player_points_at_least("Argentina", "Fly-half", 20),  # Boffelli's haul was 20
            total_points_at_least(48),  # real total: 43
        ],
        venue="orangetheory_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_2023", tournament="rugby_championship", year=2023,
        display_name="2023 Rugby Championship, Melbourne",
        date="2023-07-29", home_code="AUS", home_name="Australia",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "New Zealand's 4th straight (20th overall) title - a dominant "
            "six-try rout at the MCG."
        ),
        real_score="Australia 7-38 New Zealand",
        focus_team="away",
        objectives=[
            win("New Zealand"),
            win_margin_at_least("New Zealand", 25),
            no_cards("New Zealand"),
            team_tries_at_least("New Zealand", 6),  # real: 6
            total_points_at_least(50),  # real total: 45
        ],
        venue="melbourne_cricket_ground",
    ),
    ClassicMatch(
        id="rugby_championship_2024", tournament="rugby_championship", year=2024,
        display_name="2024 Rugby Championship, Mbombela",
        date="2024-09-28", home_code="RSA", home_name="South Africa",
        away_code="ARG", away_name="Argentina",
        blurb=(
            "South Africa's first title since 2019 - seven tries, with "
            "Argentina reduced to 13 men after three cards."
        ),
        real_score="South Africa 48-7 Argentina",
        focus_team="home",
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 30),
            no_cards("South Africa"),
            team_tries_at_least("South Africa", 7),  # real: 7
            total_points_at_least(60),  # real total: 55
        ],
        venue="mbombela_stadium",
    ),
    ClassicMatch(
        id="rugby_championship_2025", tournament="rugby_championship", year=2025,
        display_name="2025 Rugby Championship, London",
        date="2025-10-04", home_code="RSA", home_name="South Africa",
        away_code="ARG", away_name="Argentina",
        blurb=(
            "A late Pumas try (Rodrigo Isgro) made it close, but South "
            "Africa won their 6th title at Twickenham - the first-ever Rugby "
            "Championship decided on points difference."
        ),
        real_score="South Africa 29-27 Argentina",
        focus_team="home",
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 3),
            no_cards("South Africa"),
            total_points_at_least(60),  # real total: 56
            team_tries_at_least("South Africa", 3),
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="rugby_championship_2025_argentina_nz", tournament="rugby_championship", year=2025,
        display_name="2025 Rugby Championship, Buenos Aires",
        date="2025-08-23", home_code="ARG", home_name="Argentina",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "Argentina's first-ever win over New Zealand on home soil, after "
            "16 previous attempts - Santiago Carreras kicked 13 points as "
            "Los Pumas held off a late All Blacks rally in Buenos Aires."
        ),
        real_score="Argentina 29-23 New Zealand",
        focus_team="home",
        objectives=[
            win("Argentina"),
            win_margin_at_least("Argentina", 8),  # real margin: 6
            no_cards("Argentina"),
            team_tries_at_least("Argentina", 3),  # real: 2
            total_points_at_least(55),  # real total: 52
        ],
        venue="velez_sarsfield",
    ),
    ClassicMatch(
        id="rugby_championship_2025_australia_rsa", tournament="rugby_championship", year=2025,
        display_name="2025 Rugby Championship, Ellis Park Shock",
        date="2025-08-16", home_code="RSA", home_name="South Africa",
        away_code="AUS", away_name="Australia",
        blurb=(
            "Australia trailed 22-0 after 29 minutes at Ellis Park but "
            "scored six straight tries to win - their first victory at the "
            "venue since 1963."
        ),
        real_score="South Africa 22-38 Australia",
        focus_team="away",
        objectives=[
            win("Australia"),
            win_margin_at_least("Australia", 18),  # real margin: 16
            no_cards("Australia"),
            team_tries_at_least("Australia", 7),  # real: 6
            total_points_at_least(65),  # real total: 60
        ],
        venue="ellis_park",
    ),
]
