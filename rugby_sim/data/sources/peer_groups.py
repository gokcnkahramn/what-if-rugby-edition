"""Whose numbers a player's numbers are compared with.

An international is ranked among the internationals of every union, a club
player among everybody in the same league. Ranking only within the own squad
would give the weakest All Black lock the lowest rating a lock can have and
make every union's average player look equally good.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Tuple

from ...models.position import Position
from .attribute_mapping import peer_evidence
from .club_registry import CLUBS_BY_CODE, LEAGUE_COMPETITION_IDS
from .kept_on_disk import kept_on_disk
from .match_history import SeasonForm, latest_season_with_players, players_in_season, squad_form
from .rugby_data_client import INTERNATIONAL_COMPETITIONS
from .union_registry import ALL_TEAM_IDS

# Fewer names than this can't fill a starting XV.
MIN_FIELDABLE_NAMES = 15

Squad = Dict[str, SeasonForm]
# position -> statistic -> the value of every player there, ascending
Peers = Dict[Position, Dict[str, List[float]]]


def union_form(short_code: str, season: str, allow_fallback: bool = True) -> Tuple[Squad, str]:
    """Everybody capped by a union in `season`, and the season that really is:
    a union without any match-day squad on record that year gets its latest
    year that has one."""
    team_id, dataset_name, _nation = ALL_TEAM_IDS[short_code]
    if team_id is None:
        return {}, season
    player_ids = players_in_season(team_id, season)
    if not player_ids and allow_fallback:
        latest = latest_season_with_players(team_id)
        if latest and latest != season:
            return union_form(short_code, latest, allow_fallback=False)
    return squad_form(player_ids, season, "teams", {dataset_name}, INTERNATIONAL_COMPETITIONS), season


def club_form(code: str, season: str, allow_fallback: bool = True) -> Tuple[Squad, str]:
    """The same for a club's league matches. A few clubs have match-day squads
    on record whose own match logs carry another team id (the Brumbies in
    2025), so a squad that can't fill a starting XV also falls back."""
    club = CLUBS_BY_CODE[code]
    team_ids = {club.dataset_team_id, club.alt_dataset_team_id or club.dataset_team_id}
    squad = squad_form(
        players_in_season(club.dataset_team_id, season), season,
        "team_ids", team_ids, LEAGUE_COMPETITION_IDS[club.league],
    )
    if len(squad) < MIN_FIELDABLE_NAMES and allow_fallback:
        latest = latest_season_with_players(club.dataset_team_id)
        if latest and latest != season:
            other, other_season = club_form(code, latest, allow_fallback=False)
            if len(other) > len(squad):
                return other, other_season
    return squad, season


@kept_on_disk
def international_peers(season: str) -> Peers:
    return _peers(union_form(code, season)[0] for code in ALL_TEAM_IDS)


@kept_on_disk
def league_peers(league: str, season: str) -> Peers:
    return _peers(club_form(code, season)[0] for code, club in CLUBS_BY_CODE.items() if club.league == league)


def _peers(squads: Iterable[Squad]) -> Peers:
    by_position: Dict[Position, list] = {}
    for squad in squads:
        for form in squad.values():
            by_position.setdefault(form.position, []).append((form.stats, form.matches))
    return {position: peer_evidence(players) for position, players in by_position.items()}
