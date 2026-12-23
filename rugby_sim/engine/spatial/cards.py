"""Yellow/red card system - Phase 6.95.

Mirrors the real team-level mechanism in `match_engine.py` (`_issue_card`,
~line 2901, rolled once per drive at ~line 2037): the real `discipline`
attribute drives the chance, a 12%-red-else-yellow split decides severity,
and a second yellow for the same player in the same match auto-escalates to
red (Law 19.2) via a per-team "already carded yellow" history set.

Unlike the team-level engine - which only ever models a card as a rating
penalty on the team as a whole, since it has no individual agents to
literally remove - this engine simulates 30 real agents, so a card here
means the carded `PlayerAgent` actually stops being selected/positioned on
the pitch for its duration (`PlayerAgent.sin_bin_until` / `.sent_off`), a
genuine player-down situation rather than a multiplier.
"""

from __future__ import annotations

import random
from typing import Optional

from .player_agent import PlayerAgent
from .player_states import PlayerState

# Where a carded agent is parked (just off the touchline) so it stops
# participating in play immediately rather than drifting around on its last
# pre-card target until the next decision tick happens to re-home it.
SIN_BIN_Y = -5.0

# match_engine.py rolls once per DRIVE; this engine has no drive concept, so
# the closest analogue is "once per ruck resolution" (see `ruck.py`), which
# happens far more often than a drive ends - the per-event chance is tuned
# down accordingly rather than copying match_engine's 0.015 base verbatim.
CARD_BASE_CHANCE = 0.012
CARD_RED_CHANCE = 0.12  # identical split to match_engine.py
YELLOW_SIN_BIN_SECONDS = 600.0  # 10 real minutes, same as match_engine.py's duration
# A dangerous/high tackle is foul play, not a random discipline lapse - it
# should draw a card at a much higher rate than the periodic per-ruck roll.
DANGEROUS_TACKLE_CARD_CHANCE_MULTIPLIER = 6.0


def discipline_card_chance(agent: PlayerAgent, base: float = CARD_BASE_CHANCE) -> float:
    discipline = agent.player.attributes.discipline
    # Same shape as match_engine.py's p_card formula: lower discipline -> higher chance.
    return base * max(0.3, min(2.0, 1.4 - discipline / 70.0))


def maybe_issue_card(
    agent: PlayerAgent,
    rng: random.Random,
    clock_seconds: float,
    yellow_history: set,
    base_chance: float = CARD_BASE_CHANCE,
) -> Optional[dict]:
    """Roll for a card against `agent`. Mutates `agent` and `yellow_history`
    in place and returns an event dict on a card, else None."""
    if not agent.is_active_at(clock_seconds):
        return None
    chance = discipline_card_chance(agent, base_chance)
    if rng.random() >= chance:
        return None
    is_red = rng.random() < CARD_RED_CHANCE
    escalated = False
    if not is_red and id(agent.player) in yellow_history:
        is_red = True
        escalated = True
    if is_red:
        agent.sent_off = True
        agent.sin_bin_until = None
    else:
        agent.sin_bin_until = clock_seconds + YELLOW_SIN_BIN_SECONDS
        yellow_history.add(id(agent.player))
    # Park the agent off the pitch immediately rather than leaving it to
    # drift toward whatever target it last held - it must stop participating
    # the instant the card is shown, not on the next decision tick.
    agent.state = PlayerState.HOLDING_POSITION
    agent.x = -10.0
    agent.y = SIN_BIN_Y
    agent.target = agent.pos()
    return {
        "clock": clock_seconds,
        "team": agent.team_side,
        "player": agent.player.name,
        "card_type": "red" if is_red else "yellow",
        "escalated_second_yellow": escalated,
    }
