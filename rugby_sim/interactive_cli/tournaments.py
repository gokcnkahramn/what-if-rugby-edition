"""Whole tournaments: with a real fixture list, the World Cup of 2027, those of the past, or one
of the user's own."""

from __future__ import annotations

import random
from functools import partial
from typing import Callable, Dict, Iterable, List, Optional

from ..models import Player
from ..tournament import ALL_TEAMS_2027, POOLS_2027, CustomTournament, Tournament, TournamentReport, list_tournaments, load_real_fixtures
from .asking import ask, ask_number, ask_seed, choose
from .squads import PAST_COMPETITIONS, THIS_SEASON, PastCompetition, draft_team, players_for

ONE_FIFTEEN = "The same fifteen for every match"
A_NEW_FIFTEEN = "The best fifteen for each match, without those who are hurt or suspended"

FORMATS = {
    "Everybody plays everybody": "round_robin",
    "Everybody plays everybody, home and away": "round_robin_home_away",
    "Pools, then a knockout": "pool_knockout",
}


def play_a_real_tournament() -> None:
    menu: Dict[str, Callable[[], None]] = {
        **{key.replace("_", " ").title(): partial(_with_real_fixtures, key) for key in list_tournaments()},
        "Rugby World Cup 2027": _world_cup_2027,
        **{f"{past.name} of the past": partial(_of_the_past, past) for past in PAST_COMPETITIONS},
    }
    menu[choose("Which tournament?", list(menu))]()


def play_a_custom_tournament() -> None:
    names: List[str] = []
    for number in range(1, max(2, ask_number("How many teams", 4)) + 1):
        name = ask(f"Name of team {number}", f"Team {number}")
        names.append(f"{name} {number}" if name in names else name)
    if _in_random_order():
        random.shuffle(names)
    taking_part = _taking_part(names)
    kind = FORMATS[choose("How do they play?", list(FORMATS))]
    pools = ask_number("How many pools", 2) if kind == "pool_knockout" else 2
    CustomTournament(format=kind, **taking_part).run(pool_count=pools, seed=ask_seed()).print_report()


def _with_real_fixtures(key: str) -> None:
    season = ask("Season", THIS_SEASON)
    fixtures = load_real_fixtures(key, season)
    if not fixtures:
        print("There are no fixtures of that season.")
        return
    names = sorted({team for match in fixtures for team in (match.home, match.away)})
    _play(partial(Tournament.run_real, tournament_key=key, season=season), names)


def _world_cup_2027() -> None:
    for pool, teams in POOLS_2027.items():
        print(f"  Pool {pool}: {', '.join(teams)}")
    order = "random" if _in_random_order() else "specific"
    _play(partial(Tournament.run_world_cup_2027, fixture_mode=order), ALL_TEAMS_2027)


def _of_the_past(past: PastCompetition) -> None:
    year = choose("Which year?", past.years)
    squads = past.squads(year)
    _play(partial(past.replay, year=year), squads, squads)


def _play(run: Callable[..., TournamentReport], names: Iterable[str], squads: Optional[Dict[str, List[Player]]] = None) -> None:
    tournament = Tournament(**_taking_part(names, squads))
    run(tournament, seed=ask_seed()).print_report()


def _taking_part(names: Iterable[str], squads: Optional[Dict[str, List[Player]]] = None) -> Dict[str, dict]:
    """`teams` or `squads` of a `Tournament`. The argument `squads`: where they are known."""
    if choose("Who plays for the teams?", [ONE_FIFTEEN, A_NEW_FIFTEEN]) == ONE_FIFTEEN:
        return {"teams": {name: draft_team(name, squads and squads[name]) for name in names}}
    return {"squads": squads or {name: players_for(name) for name in names}}


def _in_random_order() -> bool:
    return choose("Order of the fixtures", ["As listed", "Random"]) == "Random"
