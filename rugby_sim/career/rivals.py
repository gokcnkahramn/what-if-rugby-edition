"""The transfers of the clubs the user doesn't manage, among themselves.

Where the data goes on, the real transfers of a summer are in the squads already. A few more
come on top: a club looks for somebody better where it is weakest, and keeps to the salary
cap and to the limit of foreign players like everybody else.
"""

from __future__ import annotations

import random
from typing import Dict, List, NamedTuple, Optional

from ..data.sources.club_registry import CLUBS_BY_CODE
from ..models.player import Player
from ..models.position import Position
from .money import buy_out_fee, cap_room, worth
from .quotas import foreigners, has_room_for
from .whereabouts import Clubs

_SIGNINGS = (0, 0, 1, 1, 2)  # of a club in one summer
_NOT_MUCH_BETTER = 6  # than the club itself: nobody of that kind would come
_FREE_TO_GO = 0.85  # so often somebody is signed whose contract is over

_CODE_OF = {club.name: code for code, club in CLUBS_BY_CODE.items()}
_SECOND_TEAMS = {club.name for club in CLUBS_BY_CODE.values() if club.first_team}


class Move(NamedTuple):
    player: Player
    from_club: str
    to_club: str
    fee: int


def trade(clubs: Clubs, my_club: str, seed: object) -> List[Move]:
    """Changes `clubs`."""
    chance, moves = random.Random(f"{seed} {clubs.year}"), []
    names = [name for name in clubs.squads if name != my_club and name not in _SECOND_TEAMS]
    chance.shuffle(names)
    market = [player for player in clubs.on_the_market() if player.key not in clubs.wanted_to_come]
    for name in names:
        for _ in range(chance.choice(_SIGNINGS)):
            move = _looks_for_somebody(clubs, name, market, chance)
            if move:
                moves.append(move)
                market.remove(move.player)
    return moves


def _weakest_position(squad: List[Player]) -> Position:
    """Where its second best man is the worst."""
    def second_best(position: Position) -> float:
        ratings = sorted((player.best_rating for player in squad if position in player.positions), reverse=True)
        return ratings[1] if len(ratings) > 1 else 0.0
    return min(Position, key=second_best)


def _looks_for_somebody(clubs: Clubs, name: str, market: List[Player], chance: random.Random) -> Optional[Move]:
    squad, league, code = clubs.squads[name], clubs.league_of[name], _CODE_OF[name]
    position, room, most = _weakest_position(squad), cap_room(squad, league), clubs.levels[name] + _NOT_MUCH_BETTER
    is_free, had = chance.random() < _FREE_TO_GO, foreigners(squad, code)
    there = max((player.best_rating for player in squad if position in player.positions), default=0.0)
    possible = [
        player for player in market
        if position in player.positions and there - 3 < player.best_rating < most and player.nation != name
        and (not player.contract_years_left) == is_free and worth(player, league) <= room and has_room_for(player, squad, code, had)
    ]
    if not possible:
        return None
    player = chance.choice(sorted(possible, key=lambda player: -player.best_rating)[:5])
    move = Move(player, player.nation, name, buy_out_fee(player))
    clubs.leaves(player.key)
    player.nation, player.salary, player.contract_years_left = name, worth(player, league), 2
    squad.append(player)
    return move


def dealt_out(clubs: Clubs, league: str, my_club: str, seed: object) -> Dict[str, str]:
    """Every player of this league at another club, by `Player.key`. Each club gets as many of
    a position as the others."""
    chance = random.Random(f"{seed} dealt out")
    names = [name for name, its_league in clubs.league_of.items() if its_league == league and name != my_club]
    chance.shuffle(names)
    players = {player.key: player for name in names for player in clubs.squads[name]}
    by_position = sorted(players.values(), key=lambda player: (list(Position).index(player.natural_position), chance.random()))
    return {player.key: names[i % len(names)] for i, player in enumerate(by_position)}
