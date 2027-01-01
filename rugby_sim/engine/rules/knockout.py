"""A knockout match that is level after 80 minutes, in both engines: extra time,
played to its end whatever happens, then sudden death, then a kicking
competition."""

from __future__ import annotations

import random
from typing import Dict, Tuple

from ...models.player import Player

EXTRA_TIME_MINUTES = 20
# The next score wins. The laws set no limit for that, but a simulation needs one.
SUDDEN_DEATH_CAP_MINUTES = 20
# Kicks per side in the kicking competition, and how many more there can be.
KICK_COMPETITION_ROUNDS = 5
KICK_COMPETITION_SAFETY_CAP = 50


def kicking_competition(kickers: Dict[str, Player], rng: random.Random) -> Tuple[str, dict]:
    """Five kicks for each side from the 22, in turns, and then one more each
    until one of them misses. `kickers`: the two sides, home first, and who
    kicks for them. Returns the winner, and kicks per side with who began, for
    `MatchResult.shootout_detail`."""
    home, away = kickers
    order = [home, away] if rng.random() < 0.5 else [away, home]
    taken = dict.fromkeys(order, 0)
    made = dict.fromkeys(order, 0)

    for number in range(KICK_COMPETITION_ROUNDS + KICK_COMPETITION_SAFETY_CAP):
        if number >= KICK_COMPETITION_ROUNDS and made[home] != made[away]:
            break
        for name in order:
            chance = 0.5 + (kickers[name].attributes.goal_kicking - 50) / 150
            taken[name] += 1
            made[name] += rng.random() < max(0.15, min(0.95, chance))

    winner = rng.choice(order) if made[home] == made[away] else max(order, key=made.get)
    detail = {side: {"taken": taken[name], "made": made[name]} for side, name in (("home", home), ("away", away))}
    return winner, {**detail, "first_kicker": "home" if order[0] == home else "away"}
