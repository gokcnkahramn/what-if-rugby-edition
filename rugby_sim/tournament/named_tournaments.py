"""The competitions of the national teams: who plays in them, and in which months.

The match log of rugbydata gives most matches the id of no competition, or a general one (of
about 18 matches of the Six Nations 2026, two had the right id). So a tournament is known by its
teams and its months, and `real_fixtures.py` looks for the matches that fit both. Nothing proves
that this is right: compare the number of matches with the real one when you add a season.

World Cups aren't here. Their months and teams are also those of the Rugby Championship, so they
have a draw and squads of their own (`world_cup_2027.py`, `historical_replays.py`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

SIX_NATIONS = {"England", "France", "Ireland", "Scotland", "Wales", "Italy"}
RUGBY_CHAMPIONSHIP = {"New Zealand", "Australia", "South Africa", "Argentina"}
BEST_TWELVE = SIX_NATIONS | RUGBY_CHAMPIONSHIP | {"Japan", "Fiji"}

# Matches between two countries that belong to none of the others: tours, and single tests.
TEST_MATCHES = "international_test_matches"


@dataclass
class TournamentTemplate:
    name: str
    teams: Set[str]   # as the log spells them, "Usa" for example
    months: Set[str]  # "01" to "12", they needn't be in a row


TOURNAMENTS: Dict[str, TournamentTemplate] = {
    "six_nations": TournamentTemplate("Six Nations", SIX_NATIONS, {"01", "02", "03"}),
    "rugby_championship": TournamentTemplate("The Rugby Championship", RUGBY_CHAMPIONSHIP, {"08", "09", "10"}),
    "autumn_nations_series": TournamentTemplate("Autumn Nations Series", BEST_TWELVE, {"11"}),
    # New in 2026, in place of the autumn series: three rounds between north and south in July,
    # three in November, and a weekend of finals. Not in the log yet, so it comes from Wikipedia
    # (`nations_championship_2026.py`) until it is.
    "nations_championship": TournamentTemplate("Nations Championship", BEST_TWELVE, {"07", "11"}),
    # The log has no matches of 2022 and 2026.
    "pacific_nations_cup": TournamentTemplate(
        "Pacific Nations Cup", {"Fiji", "Japan", "Samoa", "Tonga", "Canada", "Usa"}, {"08", "09"}),
    # Two pools of four and a weekend of finals. Eight of these ten a year, because the last
    # one goes down.
    "rugby_europe_championship": TournamentTemplate(
        "Rugby Europe Championship",
        {"Belgium", "Georgia", "Germany", "Netherlands", "Poland", "Portugal", "Romania", "Russia", "Spain", "Switzerland"},
        {"01", "02", "03"}),
    TEST_MATCHES: TournamentTemplate("International Test Matches", set(), set()),
}

# Years without the tournament, though its teams met in its months. In 2026 New Zealand toured
# South Africa instead. In 2023 the Pacific teams only warmed up for the World Cup.
NOT_HELD = {("rugby_championship", "2026"), ("pacific_nations_cup", "2023")}
# The Rugby Championship of a World Cup year is over before August, and nobody toured.
OTHER_MONTHS: Dict[Tuple[str, str], Set[str]] = {("rugby_championship", "2023"): {"07"}, ("nations_championship", "2023"): set()}
# (home, away, date) of matches that were played but are missing in the log.
NOT_IN_THE_LOG = {("rugby_championship", "2025"): [("New Zealand", "South Africa", "20250913")]}


def list_tournaments() -> List[str]:
    return list(TOURNAMENTS)
