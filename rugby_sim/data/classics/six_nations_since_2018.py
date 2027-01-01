"""Classic matches of the Six Nations since 2018, one or two a year."""

from .objectives import (
    ClassicMatch, no_cards, player_points_at_least, player_tries_at_least, team_drop_goals_at_least,
    team_tries_at_least, total_points_at_least, win, win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="six_nations_2018", tournament="six_nations", year=2018,
        display_name="2018 Six Nations, Final Round",
        date="2018-03-17", home_code="ENG", home_name="England",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Ireland's 3rd Grand Slam (after 1948 and 2009), sealed at "
            "Twickenham. Jacob Stockdale finished the campaign with a "
            "Six-Nations-era record 7 tries."
        ),
        real_score="England 15-24 Ireland",
        focus_team="away",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 5),
            no_cards("Ireland"),
            player_tries_at_least("Ireland", "Left Wing", 2),
            total_points_at_least(45),  # real total: 39
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_2018_calcutta", tournament="six_nations", year=2018,
        display_name="2018 Six Nations, Calcutta Cup",
        date="2018-02-24", home_code="SCO", home_name="Scotland",
        away_code="ENG", away_name="England",
        blurb=(
            "Scotland ended a 10-year wait to beat England, winning the "
            "Calcutta Cup at Murrayfield for the first time since 2008. "
            "Finn Russell was the catalyst, including a famous no-look pass "
            "that set up a try."
        ),
        real_score="Scotland 25-13 England",
        focus_team="home",
        objectives=[
            win("Scotland"),
            win_margin_at_least("Scotland", 15),  # real margin: 12
            no_cards("Scotland"),
            team_tries_at_least("Scotland", 3),  # real: 2
            total_points_at_least(45),  # real total: 38
        ],
        venue="murrayfield",
    ),
    ClassicMatch(
        id="six_nations_2019", tournament="six_nations", year=2019,
        display_name="2019 Six Nations, Final Round",
        date="2019-03-16", home_code="WAL", home_name="Wales",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Wales' 4th Six-Nations-era Grand Slam, completed at the "
            "Principality Stadium. Gareth Anscombe kicked 20 points."
        ),
        real_score="Wales 25-7 Ireland",
        focus_team="home",
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 10),
            no_cards("Wales"),
            player_points_at_least("Wales", "Fly-half", 22),  # real: 20
            total_points_at_least(35),  # real total: 32
        ],
        venue="principality_stadium",
    ),
    ClassicMatch(
        id="six_nations_2019_calcutta", tournament="six_nations", year=2019,
        display_name="2019 Six Nations, Calcutta Cup",
        date="2019-03-16", home_code="ENG", home_name="England",
        away_code="SCO", away_name="Scotland",
        blurb=(
            "One of the greatest comebacks in Six Nations history: Scotland "
            "trailed 31-0 early at Twickenham and fought all the way back, "
            "only for George Ford's last-minute try and conversion to deny "
            "them the outright win and force a 38-38 draw. NOTE on "
            "objectives: the real result was a draw, so (deliberately "
            "harder than reality, same convention as every other entry's "
            "thresholds) the base `win` objective here asks the player to "
            "go one better than history and win outright for Scotland, "
            "rather than just draw."
        ),
        real_score="England 38-38 Scotland",
        focus_team="away",
        objectives=[
            win("Scotland"),
            win_margin_at_least("Scotland", 3),  # real: a draw, no margin
            no_cards("Scotland"),
            team_tries_at_least("Scotland", 5),  # real: 4
            total_points_at_least(80),  # real total: 76
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_2020", tournament="six_nations", year=2020,
        display_name="2020 Six Nations, Pandemic-Delayed Finale",
        date="2020-10-31", home_code="ITA", home_name="Italy",
        away_code="ENG", away_name="England",
        blurb=(
            "Played 273 days after the tournament started, due to the "
            "pandemic. England won the title on points difference with this "
            "rout of Italy in Rome (France beat Ireland the same day)."
        ),
        real_score="Italy 5-34 England",
        focus_team="away",
        objectives=[
            win("England"),
            win_margin_at_least("England", 20),
            no_cards("England"),
            team_tries_at_least("England", 5),  # real: 5
            total_points_at_least(45),  # real total: 39
        ],
        venue="stadio_olimpico",
    ),
    ClassicMatch(
        id="six_nations_2021", tournament="six_nations", year=2021,
        display_name="2021 Six Nations, Final Round",
        date="2021-03-20", home_code="FRA", home_name="France",
        away_code="WAL", away_name="Wales",
        blurb=(
            "Brice Dulin's match-winning try after the 80th minute denied "
            "Wales a Grand Slam at the Stade de France - Wales still won the "
            "title on points, since Scotland beat France elsewhere that day."
        ),
        real_score="France 32-30 Wales",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            total_points_at_least(65),  # real total: 62
            team_tries_at_least("France", 4),  # real: 4
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_2022", tournament="six_nations", year=2022,
        display_name="2022 Six Nations, Final Round",
        date="2022-03-19", home_code="FRA", home_name="France",
        away_code="ENG", away_name="England",
        blurb=(
            "France's first Grand Slam since 2010 (10th overall), sealed at "
            "the Stade de France."
        ),
        real_score="France 25-13 England",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 10),
            no_cards("France"),
            team_tries_at_least("France", 3),  # real: 3
            total_points_at_least(42),  # real total: 38
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_2022_italy", tournament="six_nations", year=2022,
        display_name="2022 Six Nations, Cardiff Shock",
        date="2022-03-19", home_code="WAL", home_name="Wales",
        away_code="ITA", away_name="Italy",
        blurb=(
            "Edoardo Padovani's last-minute try, set up by an Ange Capuozzo "
            "break, gave Italy their first Six Nations win since 2015 - "
            "against Wales in Cardiff."
        ),
        real_score="Wales 21-22 Italy",
        focus_team="away",
        objectives=[
            win("Italy"),
            win_margin_at_least("Italy", 3),  # real margin: 1
            no_cards("Italy"),
            team_tries_at_least("Italy", 3),  # real: 2
            total_points_at_least(48),  # real total: 43
        ],
        venue="principality_stadium",
    ),
    ClassicMatch(
        id="six_nations_2023", tournament="six_nations", year=2023,
        display_name="2023 Six Nations, Final Round",
        date="2023-03-18", home_code="IRE", home_name="Ireland",
        away_code="ENG", away_name="England",
        blurb=(
            "Ireland's 4th Grand Slam, and first ever won on home soil in "
            "Dublin. England were reduced to 14 men after Freddie Steward's "
            "red card; Johnny Sexton became Six Nations' all-time leading "
            "points scorer in this match."
        ),
        real_score="Ireland 29-16 England",
        focus_team="home",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 10),
            no_cards("Ireland"),
            player_points_at_least("Ireland", "Fly-half", 14),  # Sexton's role
            total_points_at_least(50),  # real total: 45
        ],
        venue="aviva_stadium",
    ),
    ClassicMatch(
        id="six_nations_2024", tournament="six_nations", year=2024,
        display_name="2024 Six Nations, Final Round",
        date="2024-03-09", home_code="ENG", home_name="England",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Marcus Smith's injury-time drop goal - after Elliot Daly missed "
            "a long penalty - crushed Ireland's Grand Slam bid at Twickenham."
        ),
        real_score="England 23-22 Ireland",
        focus_team="home",
        objectives=[
            win("England"),
            win_margin_at_least("England", 3),
            no_cards("England"),
            team_drop_goals_at_least("England", 1),
            total_points_at_least(48),  # real total: 45
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_2024_italy", tournament="six_nations", year=2024,
        display_name="2024 Six Nations, Rome",
        date="2024-03-09", home_code="ITA", home_name="Italy",
        away_code="SCO", away_name="Scotland",
        blurb=(
            "Italy's first Six Nations win in two years, at the Stadio "
            "Olimpico - Louis Lynagh scored a try on his Italy debut."
        ),
        real_score="Italy 31-29 Scotland",
        focus_team="home",
        objectives=[
            win("Italy"),
            win_margin_at_least("Italy", 5),  # real margin: 2
            no_cards("Italy"),
            team_tries_at_least("Italy", 4),  # real: 4
            total_points_at_least(65),  # real total: 60
        ],
        venue="stadio_olimpico",
    ),
    ClassicMatch(
        id="six_nations_2025", tournament="six_nations", year=2025,
        display_name="2025 Six Nations, Final Round",
        date="2025-03-15", home_code="FRA", home_name="France",
        away_code="SCO", away_name="Scotland",
        blurb=(
            "Louis Bielle-Biarrey scored his then-record-breaking 8th try of "
            "the Championship (passing Jacob Stockdale's 7) as France won "
            "their first title since 2022."
        ),
        real_score="France 35-16 Scotland",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 15),
            no_cards("France"),
            player_tries_at_least("France", "Left Wing", 2),
            total_points_at_least(55),  # real total: 51
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_2025_twickenham", tournament="six_nations", year=2025,
        display_name="2025 Six Nations, Twickenham Thriller",
        date="2025-02-08", home_code="ENG", home_name="England",
        away_code="FRA", away_name="France",
        blurb=(
            "England trailed 25-19 inside the final six minutes before "
            "Elliot Daly's late try and Fin Smith's conversion - on Smith's "
            "first Test start at fly-half - won it, denying France's Grand "
            "Slam bid."
        ),
        real_score="England 26-25 France",
        focus_team="home",
        objectives=[
            win("England"),
            win_margin_at_least("England", 3),  # real margin: 1
            no_cards("England"),
            team_tries_at_least("England", 4),  # real: 3
            total_points_at_least(55),  # real total: 51
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="six_nations_2026", tournament="six_nations", year=2026,
        display_name="2026 Six Nations, Final Round",
        date="2026-03-14", home_code="FRA", home_name="France",
        away_code="ENG", away_name="England",
        blurb=(
            "A 13-try thriller at the Stade de France; Thomas Ramos kicked "
            "the title-winning penalty after the final hooter. Louis "
            "Bielle-Biarrey scored 4 tries in this match alone, finishing the "
            "championship with 9 (beating his own 2025 record of 8) - his "
            "10th consecutive Six Nations match scoring."
        ),
        real_score="France 48-46 England",
        focus_team="home",
        objectives=[
            win("France"),
            win_margin_at_least("France", 3),
            no_cards("France"),
            total_points_at_least(95),  # real total: 94
            player_tries_at_least("France", "Left Wing", 5),  # real: 4 (Bielle-Biarrey)
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="six_nations_2026_cardiff", tournament="six_nations", year=2026,
        display_name="2026 Six Nations, Cardiff Escape",
        date="2026-02-21", home_code="WAL", home_name="Wales",
        away_code="SCO", away_name="Scotland",
        blurb=(
            "Scotland trailed 23-12 with 22 minutes left in Cardiff before "
            "scoring 14 unanswered points - George Turner's 74th-minute try "
            "and Finn Russell's conversion completing the comeback and "
            "denying Wales a first Six Nations win since 2023."
        ),
        real_score="Wales 23-26 Scotland",
        focus_team="away",
        objectives=[
            win("Scotland"),
            win_margin_at_least("Scotland", 5),  # real margin: 3
            no_cards("Scotland"),
            team_tries_at_least("Scotland", 5),  # real: 4
            total_points_at_least(55),  # real total: 49
        ],
        venue="principality_stadium",
    ),
]
