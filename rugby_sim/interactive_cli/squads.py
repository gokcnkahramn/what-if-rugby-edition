"""Puts a team together: where its players come from, and who of them plays."""

from __future__ import annotations

from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

from ..data.legends import get_all_legends
from ..data.national_teams import POOLS
from ..data.sources.auto_draft import auto_draft_lineup
from ..data.sources.historical_rugby_championship import AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS, get_rugby_championship_year_data
from ..data.sources.historical_rwc import AVAILABLE_RWC_YEARS, get_rwc_year_data
from ..data.sources.historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS, get_six_nations_year_data
from ..data.sources.union_registry import NATION_DISPLAY, NATION_TO_CODE
from ..data.squad_repository import load_team, save_team
from ..models import Lineup, Player, Position, Team
from ..tournament import Tournament, TournamentReport
from .asking import ask, choose, yes

THIS_SEASON = "2026"
# What a mixed team can have besides countries: nobody gets these players by choosing a country.
LEGENDS, PAST_SQUAD = "LEG", "HIST"

ONE_COUNTRY = "The players of one country"
ANY_PLAYERS = "Any players, from as many countries, years and legends as you like"
FROM_A_FILE = "A team you saved before"
THE_BEST = "The best fifteen"
MY_CHOICE = "You pick every position"


class PastCompetition(NamedTuple):
    name: str
    years: List[int]
    squads: Callable[[int], Dict[str, List[Player]]]
    replay: Callable[..., TournamentReport]


PAST_COMPETITIONS = [
    PastCompetition("Rugby World Cup", AVAILABLE_RWC_YEARS, lambda year: get_rwc_year_data(year)[1], Tournament.run_historical_world_cup),
    PastCompetition("Six Nations", AVAILABLE_SIX_NATIONS_YEARS, get_six_nations_year_data, Tournament.run_historical_six_nations),
    PastCompetition(
        "Rugby Championship or Tri Nations", AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS,
        lambda year: get_rugby_championship_year_data(year)[0], Tournament.run_historical_rugby_championship,
    ),
]


def draft_team(name: str = "", players: Optional[List[Player]] = None) -> Team:
    """`name`: of a side in a fixture list, without one the user names the team. `players`: its
    squad, where that is known."""
    print(f"\n=== {name or 'A new team'} ===")
    if players is not None:
        return _team(name, players)
    how = choose("Who can play for this team?", [ONE_COUNTRY, ANY_PLAYERS, FROM_A_FILE])
    if how == FROM_A_FILE:
        return _from_a_file(name)
    players, country = _one_country(name) if how == ONE_COUNTRY else (_any_players(), "Team")
    name = name or ask("Team name", country)
    team = _team(name, players)
    if yes("Save this team in a file for the next time?"):
        save_team(team, ask("Name of the file", f"{name}.json"))
    return team


def players_for(name: str) -> List[Player]:
    """Everybody a team can pick from, for a new fifteen before every match."""
    print(f"\n=== {name} ===")
    return _one_country(name)[0] if choose("Who can play for this team?", [ONE_COUNTRY, ANY_PLAYERS]) == ONE_COUNTRY else _any_players()


def _team(name: str, players: List[Player]) -> Team:
    return Team(name=name, short_code=name[:3].upper(), lineup=_line_up(players))


def _from_a_file(name: str) -> Team:
    while True:
        file = ask("Path of the file")
        try:
            team = load_team(file)
        except (OSError, KeyError, ValueError) as problem:
            print(f"  That didn't work: {problem}")
            continue
        team.name = name or team.name
        return team


def _one_country(name: str) -> Tuple[List[Player], str]:
    """With the name of the country. `name`: the one to suggest, if it is one."""
    print("\n" + ", ".join(f"{code} {NATION_DISPLAY.get(code, '')}".strip() for code in sorted(POOLS)))
    while True:
        code = ask("Country", NATION_TO_CODE.get(name, "")).upper()
        if code not in POOLS:
            print(f"  There is no country '{code}'.")
            continue
        players = _country_in_a_season(code)
        if len(players) >= len(Position):
            return players, NATION_DISPLAY.get(code, code)


def _country_in_a_season(code: str) -> List[Player]:
    season = ask("  Season", THIS_SEASON)
    players = POOLS[code](season=season)
    print(f"  {len(players)} players of {code} in {season}.")
    return players


def _any_players() -> List[Player]:
    print(f"\n{', '.join(sorted(POOLS))}, {LEGENDS} (Hall of Fame), {PAST_SQUAD} (a squad of a past tournament)")
    players: List[Player] = []
    while True:
        code = ask("Add players (blank = enough)").upper()
        if code == LEGENDS:
            players += get_all_legends()
        elif code == PAST_SQUAD:
            players += _past_squad()
        elif code in POOLS:
            players += _country_in_a_season(code)
        elif code:
            print(f"  There is nothing called '{code}'.")
        elif len(players) >= len(Position):
            return players
        print(f"  {len(players)} players to choose from, a team needs {len(Position)}.")


def _past_squad() -> List[Player]:
    past = choose("  Which competition?", PAST_COMPETITIONS, lambda one: one.name)
    squads = past.squads(choose("  Which year?", past.years))
    return squads[choose("  Which team?", sorted(squads))]


def _line_up(players: List[Player]) -> Lineup:
    """With a bench in any case, so that there is somebody to bring on."""
    lineup = Lineup()
    if choose("Who plays?", [THE_BEST, MY_CHOICE]) == MY_CHOICE:
        for position in Position:
            named = {player.key for player in lineup.matchday_squad()}
            left = [player for player in players if player.key not in named]
            if left:
                lineup.set_starter(position, _pick(position, left))
        lineup.captain = choose("Captain", lineup.matchday_squad(), lambda player: player.name)
    return auto_draft_lineup(players, keep=lineup)


def _pick(position: Position, players: List[Player], shown: int = 8) -> Player:
    """One of the best for this position, or anybody by his name."""
    def describe(player: Optional[Player]) -> str:
        if player is None:
            return "somebody else, by name"
        return f"{player.name} ({player.nation} {player.era or ''}) - {player.rating_at(position)} here, plays {player.natural_position.value}"

    print(f"\n-- {position.value} --")
    best = sorted(players, key=lambda player: player.rating_at(position), reverse=True)
    picked = choose("Number", [*best[:shown], None], describe)
    while picked is None:
        name = ask("  Part of the name").lower()
        picked = choose("  Number", [*[player for player in best if name in player.name.lower()][:3 * shown], None], describe)
    return picked
