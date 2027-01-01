"""Classic matches of the World Cups since 2011."""

from .objectives import (
    ClassicMatch, no_cards, team_tries_at_least, total_points_at_least, win, win_margin_at_least,
)

MATCHES = [
    ClassicMatch(
        id="rwc_2011_pool", tournament="rwc", year=2011,
        display_name="2011 Rugby World Cup Pool Match",
        date="2011-10-01", home_code="TGA", home_name="Tonga",
        away_code="FRA", away_name="France",
        blurb=(
            "One of the tournament's biggest shocks: Tonga beat top-ranked "
            "France in Wellington, who still scraped through to the "
            "quarter-finals on a losing bonus point from a late try."
        ),
        real_score="Tonga 19-14 France",
        focus_team="home",
        objectives=[
            win("Tonga"),
            win_margin_at_least("Tonga", 5),
            no_cards("Tonga"),
            team_tries_at_least("Tonga", 2),  # real: 2
            total_points_at_least(35),  # real total: 33
        ],
        venue="wellington_regional_stadium",
    ),
    ClassicMatch(
        id="rwc_2011_pool_ire_aus", tournament="rwc", year=2011,
        display_name="2011 Rugby World Cup Pool Match",
        date="2011-09-17", home_code="IRE", home_name="Ireland",
        away_code="AUS", away_name="Australia",
        blurb=(
            "Ireland's win over Australia at Eden Park was the tournament's "
            "first big shock, defying the form book and costing Australia "
            "top spot in their pool."
        ),
        real_score="Ireland 15-6 Australia",
        focus_team="home",
        objectives=[
            win("Ireland"),
            win_margin_at_least("Ireland", 5),
            no_cards("Ireland"),
            team_tries_at_least("Ireland", 1),
            total_points_at_least(25),  # real total: 21
        ],
        venue="eden_park",
    ),
    ClassicMatch(
        id="rwc_2011_qf", tournament="rwc", year=2011,
        display_name="2011 Rugby World Cup Quarter-Final",
        date="2011-10-08", home_code="WAL", home_name="Wales",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Ranked among the tournament's best games - Wales took control "
            "late to beat Ireland in Wellington and reach their first "
            "World Cup semi-final since 1987."
        ),
        real_score="Wales 22-10 Ireland",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("Wales"),
            win_margin_at_least("Wales", 5),  # real margin: 12
            no_cards("Wales"),
            team_tries_at_least("Wales", 3),
            total_points_at_least(35),  # real total: 32
        ],
        venue="wellington_regional_stadium",
    ),
    ClassicMatch(
        id="rwc_2015_pool", tournament="rwc", year=2015,
        display_name="2015 Rugby World Cup Pool Match (\"The Brighton Miracle\")",
        date="2015-09-19", home_code="JPN", home_name="Japan",
        away_code="RSA", away_name="South Africa",
        blurb=(
            "Widely considered the greatest upset in Rugby World Cup history. "
            "Karne Hesketh's last-minute try won it for Japan in Brighton."
        ),
        real_score="Japan 34-32 South Africa",
        focus_team="home",
        objectives=[
            win("Japan"),
            win_margin_at_least("Japan", 3),
            no_cards("Japan"),
            team_tries_at_least("Japan", 5),  # real: 5
            total_points_at_least(70),  # real total: 66
        ],
        venue="brighton_community_stadium",
    ),
    ClassicMatch(
        id="rwc_2015_qf", tournament="rwc", year=2015,
        display_name="2015 Rugby World Cup Quarter-Final",
        date="2015-10-17", home_code="RSA", home_name="South Africa",
        away_code="WAL", away_name="Wales",
        blurb=(
            "South Africa's 'great escape' at Twickenham - Fourie du Preez's "
            "75th-minute try snatched a win from Wales, who had led late on."
        ),
        real_score="South Africa 23-19 Wales",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 3),
            no_cards("South Africa"),
            team_tries_at_least("South Africa", 2),
            total_points_at_least(45),  # real total: 42
        ],
        venue="twickenham",
    ),
    ClassicMatch(
        id="rwc_2019_pool", tournament="rwc", year=2019,
        display_name="2019 Rugby World Cup Pool Match",
        date="2019-09-28", home_code="JPN", home_name="Japan",
        away_code="IRE", away_name="Ireland",
        blurb=(
            "Host nation Japan, 40/1 underdogs, stunned world no.1-ranked "
            "Ireland in Shizuoka - their second shock win over a tier-one "
            "nation in two World Cups (after 2015's South Africa)."
        ),
        real_score="Japan 19-12 Ireland",
        focus_team="home",
        objectives=[
            win("Japan"),
            win_margin_at_least("Japan", 5),
            no_cards("Japan"),
            team_tries_at_least("Japan", 3),  # real: 2
            total_points_at_least(35),  # real total: 31
        ],
        venue="shizuoka_stadium_ecopa",
    ),
    ClassicMatch(
        id="rwc_2019_sf", tournament="rwc", year=2019,
        display_name="2019 Rugby World Cup Semi-Final",
        date="2019-10-26", home_code="ENG", home_name="England",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "A comprehensive England win over the All Blacks in Yokohama, "
            "forcing 16 turnovers - made more dramatic in hindsight by "
            "England's shock final loss to South Africa the following week."
        ),
        real_score="England 19-7 New Zealand",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("England"),
            win_margin_at_least("England", 5),  # real margin: 12
            no_cards("England"),
            team_tries_at_least("England", 3),  # real: 2
            total_points_at_least(30),  # real total: 26
        ],
        venue="yokohama_stadium",
    ),
    ClassicMatch(
        id="rwc_2023_final", tournament="rwc", year=2023,
        display_name="2023 Rugby World Cup Final",
        date="2023-10-28", home_code="RSA", home_name="South Africa",
        away_code="NZL", away_name="New Zealand",
        blurb=(
            "The closest Rugby World Cup final ever, in Paris - South "
            "Africa's 4th title."
        ),
        real_score="South Africa 12-11 New Zealand",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 3),
            no_cards("South Africa"),
            team_tries_at_least("South Africa", 1),  # real: 1
            total_points_at_least(25),  # real total: 23
        ],
        venue="stade_de_france",
    ),
    ClassicMatch(
        id="rwc_2023_pool_fij_aus", tournament="rwc", year=2023,
        display_name="2023 Rugby World Cup Pool Match",
        date="2023-09-17", home_code="FIJ", home_name="Fiji",
        away_code="AUS", away_name="Australia",
        blurb=(
            "Fiji's first win over Australia since 1954, in Saint-Etienne - "
            "the Wallabies' first-ever World Cup pool-stage loss to Fiji, "
            "and a result that helped set up Fiji's own historic quarter-"
            "final run."
        ),
        real_score="Fiji 22-15 Australia",
        focus_team="home",
        objectives=[
            win("Fiji"),
            win_margin_at_least("Fiji", 5),
            no_cards("Fiji"),
            team_tries_at_least("Fiji", 3),  # real: 2
            total_points_at_least(40),  # real total: 37
        ],
        venue="stade_geoffroy_guichard",
    ),
    ClassicMatch(
        id="rwc_2023_qf", tournament="rwc", year=2023,
        display_name="2023 Rugby World Cup Quarter-Final",
        date="2023-10-15", home_code="RSA", home_name="South Africa",
        away_code="FRA", away_name="France",
        blurb=(
            "A seven-try thriller at the Stade de France - the defending "
            "champions edged the hosts late to reach the semi-finals, in a "
            "match widely called the best of the tournament's knockout "
            "weekend."
        ),
        real_score="South Africa 29-28 France",
        focus_team="home",
        must_have_winner=True,
        objectives=[
            win("South Africa"),
            win_margin_at_least("South Africa", 3),
            no_cards("South Africa"),
            team_tries_at_least("South Africa", 4),
            total_points_at_least(60),  # real total: 57
        ],
        venue="stade_de_france",
    ),
]
