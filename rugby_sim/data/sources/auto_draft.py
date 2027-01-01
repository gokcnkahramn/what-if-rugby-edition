"""Picks a matchday squad out of a pool of players, the way a coach would:
everybody where he is of most use to the team (`auto_draft_lineup`), or at
random for the rivals in Draft Cup (`random_draft_lineup`)."""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple

import numpy as np

from ...models.player import Player
from ...models.position import Position
from ...models.team import Lineup, SquadSlot, Team
from .position_mapping import BACK_ROW, CENTRES, LOCKS, WINGS, Positions

# How much a player's currently-recovered condition (0-100, from
# `tournament/tiredness.py`'s short-rest tracking) takes off his rating
# here. The same 0.7-1.0 as a tired player loses in a match
# (`engine/old/stamina.py`), so a fresh player who is slightly worse can get
# the shirt of a tired one.
CONDITION_MIN_FACTOR = 0.7
CONDITION_MAX_FACTOR = 1.0

# The shirts 16 to 23. A whole front row has to sit there: without it scrums
# are uncontested after an injury.
_BENCH: Tuple[Positions, ...] = (
    (Position.HOOKER,), (Position.LOOSEHEAD_PROP,), (Position.TIGHTHEAD_PROP,), LOCKS, BACK_ROW,
    (Position.SCRUM_HALF,), (Position.FLY_HALF,), CENTRES + WINGS + (Position.FULLBACK,),
)


def _condition_factor(player: Player, condition: Optional[Dict[int, float]]) -> float:
    if not condition:
        return 1.0
    share = max(0.0, min(100.0, condition.get(id(player), 100.0))) / 100.0
    return CONDITION_MIN_FACTOR + (CONDITION_MAX_FACTOR - CONDITION_MIN_FACTOR) * share


def _each_person_once(pool: List[Player]) -> List[Player]:
    """A pool of several seasons holds the same person more than once: the
    better one counts."""
    best: Dict[str, Player] = {}
    for player in pool:
        known = best.get(player.key)
        if known is None or player.best_rating > known.best_rating:
            best[player.key] = player
    return list(best.values())


def _most_worth(worth: np.ndarray) -> List[int]:
    """The column for each row that makes the total the highest, no column
    twice (the Hungarian method). Needs at least as many columns as rows."""
    rows, columns = worth.shape
    cost = np.zeros((rows + 1, columns + 1))
    cost[1:, 1:] = -worth
    row_price, column_price = np.zeros(rows + 1), np.zeros(columns + 1)
    row_of = np.zeros(columns + 1, dtype=int)  # 0: nobody has this column yet
    for row in range(1, rows + 1):
        row_of[0], column = row, 0
        least, came_from = np.full(columns + 1, np.inf), np.zeros(columns + 1, dtype=int)
        done = np.zeros(columns + 1, dtype=bool)
        while row_of[column]:
            done[column] = True
            current = row_of[column]
            extra = cost[current] - row_price[current] - column_price
            better = ~done & (extra < least)
            least[better], came_from[better] = extra[better], column
            following = int(np.argmin(np.where(done, np.inf, least)))
            step = least[following]
            row_price[row_of[done]] += step
            column_price[done] -= step
            least[~done] -= step
            column = following
        while column:
            row_of[column] = row_of[came_from[column]]
            column = came_from[column]
    chosen = [0] * rows
    for column in np.flatnonzero(row_of[1:]) + 1:
        chosen[row_of[column] - 1] = int(column) - 1
    return chosen


def auto_draft_lineup(
    pool: List[Player], bench_size: int = 8, condition: Optional[Dict[int, float]] = None, keep: Optional[Lineup] = None,
) -> Lineup:
    """The XV with the highest total rating, then a bench that covers every
    part of the team. A pool that is too small leaves shirts empty.

    `condition`: optional `{id(player): 0-100}`; whoever isn't in it is fresh.
    `keep`: whoever has a shirt in it stays in that shirt, the others are
    picked around him."""
    keep = keep or Lineup()
    lineup = Lineup(starters=dict(keep.starters), captain=keep.captain)
    named = {player.key for player in keep.matchday_squad()}
    players = [player for player in _each_person_once(pool) if player.key not in named]
    # One row per position, one column per player.
    worth = np.array([[p.rating_at(position) * _condition_factor(p, condition) for p in players] for position in Position])
    row = {position: i for i, position in enumerate(Position)}
    free = np.ones(len(players), dtype=bool)
    shirts = [position for position in Position if position not in lineup.starters]
    missing = max(0, len(shirts) - len(players))
    for position, chosen in zip(shirts, _most_worth(np.pad(worth[[row[p] for p in shirts]], ((0, 0), (0, missing))))):
        if chosen < len(players):
            lineup.set_starter(position, players[chosen])
            free[chosen] = False

    seats = _seated(keep.bench, _BENCH[:bench_size])
    for seat in _BENCH[:bench_size]:
        if seat not in seats and free.any():
            chosen = int(np.where(free, worth[[row[position] for position in seat]].max(axis=0), -1).argmax())
            seats[seat] = players[chosen]
            free[chosen] = False
    lineup.bench = [seats[seat] for seat in _BENCH[:bench_size] if seat in seats]
    lineup.captain = lineup.captain or leader(lineup.starters)
    return lineup


def _seated(bench: List[Player], seats: Tuple[Positions, ...]) -> Dict[Positions, Player]:
    """Each of them in the first free seat he can cover, or in the last one."""
    seated: Dict[Positions, Player] = {}
    for player in bench:
        free = [seat for seat in seats if seat not in seated]
        if free:
            seated[next((seat for seat in free if set(seat) & set(player.positions)), free[-1])] = player
    return seated


def random_draft_lineup(
    pool: List[Player], bench_size: int = 8, rng: Optional[random.Random] = None, choices: int = 1,
) -> Lineup:
    """For every place the best out of so many `choices` who are at home there, whoever they
    are: a FIFA-Ultimate-Team-style draft for the rivals in Draft Cup."""
    rng = rng or random.Random()
    lineup, taken = Lineup(), set()
    at_home: Dict[Position, List[Player]] = {position: [] for position in Position}
    for player in pool:
        for position in player.positions:
            at_home[position].append(player)

    def anybody_for(seat: Positions) -> Optional[Player]:
        for candidates in ([p for position in seat for p in at_home[position]], pool):
            # Enough to find a free one even in a pool of many seasons.
            free = [player for player in rng.sample(candidates, min(len(candidates), 500)) if player.key not in taken]
            if free:
                best = max(free[:choices], key=lambda player: max(map(player.rating_at, seat)))
                taken.add(best.key)
                return best
        return None

    for position in Position:
        player = anybody_for((position,))
        if player:
            lineup.set_starter(position, player)
    for seat in _BENCH[:bench_size]:
        player = anybody_for(seat)
        if player:
            lineup.add_bench(player)
    lineup.captain = leader(lineup.starters)
    return lineup


def leader(starters: Dict[Position, SquadSlot]) -> Optional[Player]:
    """The captain, if nobody has chosen one."""
    return max((slot.player for slot in starters.values()), key=lambda p: p.attributes.leadership, default=None)


def auto_draft_team(
    name: str, pool: List[Player], short_code: Optional[str] = None,
    condition: Optional[Dict[int, float]] = None,
) -> Team:
    lineup = auto_draft_lineup(pool, condition=condition)
    return Team(name=name, short_code=short_code or name[:3].upper(), lineup=lineup)


def random_draft_team(
    name: str, pool: List[Player], short_code: Optional[str] = None,
    rng: Optional[random.Random] = None, choices: int = 1,
) -> Team:
    lineup = random_draft_lineup(pool, rng=rng, choices=choices)
    return Team(name=name, short_code=short_code or name[:3].upper(), lineup=lineup)
