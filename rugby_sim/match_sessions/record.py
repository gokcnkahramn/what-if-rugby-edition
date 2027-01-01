"""What it takes to bring a match back that somebody has left in the middle of it.

An engine plays the same match again if the same is decided at the same moments. So a record
has neither players nor a pitch in it, only what was decided, and how far the match had got
then.
"""

from __future__ import annotations

import functools
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Dict, NamedTuple, Optional, Tuple

from ..models.player import Player
from .sheet import SIDES

if TYPE_CHECKING:
    from .game import Moment
    from .session import MatchSession

logger = logging.getLogger(__name__)


class Somebody(NamedTuple):
    """A player, who is another object when the match comes back."""

    key: str


class Decision(NamedTuple):
    at: Moment
    what: str  # the method of the match
    told: tuple  # what it was called with


def decision(method: Callable[..., None]) -> Callable[..., None]:
    """For everything a match has to be told again when it is brought back."""

    @functools.wraps(method)
    def decide(match: MatchSession, *told) -> None:
        at = match.game.moment
        method(match, *told)
        match.decisions.append(Decision(at, method.__name__, _by_key(told)))

    return decide


def _by_key(told):
    if isinstance(told, Player):
        return Somebody(told.key)
    if isinstance(told, (tuple, list)):
        return tuple(_by_key(one) for one in told)
    return dict(told) if isinstance(told, dict) else told


def _with_players(told, squad: Dict[str, Player]):
    if isinstance(told, Somebody):
        return squad[told.key]
    return tuple(_with_players(one, squad) for one in told) if isinstance(told, tuple) else told


@dataclass(frozen=True)
class Record:
    match_id: str
    teams: Tuple[str, str]
    engine: str
    seed: int
    decisions: Tuple[Decision, ...]
    left_at: Moment
    # How it was watched.
    attention: Optional[dict]
    speed: int
    view: str


def record_of(match: MatchSession) -> Record:
    with match.lock:
        setup = match.setup
        return Record(match.id, (setup.home.name, setup.away.name), match.engine, setup.seed, tuple(match.decisions),
                      match.game.moment, match.attention, match.speed, match.view)


def bring_back(record: Record, new_match: Callable[..., MatchSession]) -> MatchSession:
    """`new_match(engine=, seed=, match_id=)` makes the match as it was at first. An update of
    the game may have changed the engine. The old match can't be had any more then, and it
    `begins_again`."""
    how = {"engine": record.engine, "seed": record.seed, "match_id": record.match_id}
    match = new_match(**how)
    try:
        _play_again(match, record)
    except Exception as e:  # whatever it is, the match can still be played from the beginning
        logger.warning("[match] %s v %s has to begin again: %r", *record.teams, e)
        match = new_match(**how)
        match.begins_again = True
    match.set_speed(record.speed)
    match.set_view(record.view)
    return match


def _play_again(match: MatchSession, record: Record) -> None:
    squads = {side: {player.key: player for player in match.setup.squad(side)} for side in SIDES}
    for at, what, told in record.decisions:
        _go_to(match, at)
        # Whoever names a player names his side first.
        squad = squads[told[0]] if told and told[0] in SIDES else {}
        getattr(match, what)(*_with_players(told, squad))
    if match.to_the_end:
        while not match.finished:
            match.game.rush()
    else:
        _go_to(match, record.left_at)
    match.paused, match.attention = match.kicked_off and not match.finished, record.attention


def _go_to(match: MatchSession, moment: Moment) -> None:
    match.game.play_to(moment.steps)
    if match.game.moment != moment:
        raise ValueError(f"it stood at {moment} and not at {match.game.moment}")
