"""Made-up squads for tests that need two complete, different teams but no
real player data."""

import random

from rugby_sim.engine.results import MatchResult
from rugby_sim.models.attributes import Attributes
from rugby_sim.models.player import Player
from rugby_sim.models.position import POSITION_PROFILES, Position
from rugby_sim.models.team import Team

BENCH_POSITIONS = (
    Position.HOOKER, Position.LOOSEHEAD_PROP, Position.TIGHTHEAD_PROP, Position.LOCK_1,
    Position.OPENSIDE_FLANKER, Position.SCRUM_HALF, Position.FLY_HALF, Position.OUTSIDE_CENTRE,
)


def make_player(name: str, position: Position, rng: random.Random, level: float = 66) -> Player:
    """Good at what the position needs, ordinary at everything else."""
    needed = POSITION_PROFILES[position]
    values = {key: int(max(20, min(97, rng.gauss(level if key in needed else 50, 9)))) for key in Attributes().as_dict()}
    return Player(name=name, nation="Test", natural_position=position, attributes=Attributes.from_dict(values))


def make_squad(name: str, seed: int, level: float = 66) -> Team:
    rng = random.Random(seed)
    team = Team(name=name, short_code=name[:3].upper())
    for position in Position:
        team.lineup.set_starter(position, make_player(f"{name} {position.value}", position, rng, level))
    for number, position in enumerate(BENCH_POSITIONS, start=16):
        team.lineup.add_bench(make_player(f"{name} {number} {position.value}", position, rng, level - 3))
    team.lineup.captain = team.lineup.starters[Position.FLY_HALF].player
    return team


def empty_result(home: str, away: str, **fields) -> MatchResult:
    """A match in which nothing happened, except what `fields` says. The
    teams have a name and nothing else."""
    return MatchResult(home=Team(home, home[:3].upper()), away=Team(away, away[:3].upper()), **fields)
