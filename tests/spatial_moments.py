"""Moments of a Spatial Engine match, set up by hand: a test says where the ball is and
who has it, and looks at what the engine makes of it."""

from rugby_sim.engine.spatial.phase import Phase, Stoppage
from rugby_sim.engine.spatial.pitch import x_at
from rugby_sim.engine.spatial.player_agent import PlayerAgent
from rugby_sim.engine.spatial.simulation import SpatialSimulation
from rugby_sim.models.position import Position
from tests.squads import make_squad


def make_match(seed: int = 5, **options) -> SpatialSimulation:
    """Home v Away, before kick-off."""
    return SpatialSimulation(make_squad("Home", 1), make_squad("Away", 2), seed=seed, **options)


def kicked_off(seed: int = 5, **options) -> SpatialSimulation:
    sim = make_match(seed, **options)
    sim.step()
    return sim


def agent(sim: SpatialSimulation, side: str, position: Position) -> PlayerAgent:
    return next(a for a in sim.state.playing(side) if a.position is position)


def carries_it(sim: SpatialSimulation, side: str, position: Position, metres: float, y: float = 35.0) -> PlayerAgent:
    """Somebody has the ball in open play, so many metres from his own line, and nobody
    is near him."""
    carrier = agent(sim, side, position)
    for i, other in enumerate(a for a in sim.state.agents if a is not carrier):
        other.stands_at((x_at(side, 3.0), 4.0 + 2 * i))
    carrier.stands_at((x_at(side, metres), y))
    sim.next.picks_up(carrier)
    return carrier


def comes_next(sim: SpatialSimulation, most_s: float = 60) -> Phase:
    """What everybody gets ready for at the next stoppage, or now if there is one."""
    for _ in range(round(most_s * 10)):
        if isinstance(sim.phase, Stoppage) or sim.finished:
            break
        sim.step()
    assert isinstance(sim.phase, Stoppage), f"no stoppage within {most_s} seconds, but {sim.phase}"
    return sim.phase.then


def play(sim: SpatialSimulation, seconds: float) -> None:
    for _ in range(round(seconds * 10)):
        sim.step()


def play_until(sim: SpatialSimulation, happened, most_s: float = 600) -> None:
    """`happened`: called after every step."""
    for _ in range(round(most_s * 10)):
        if happened():
            return
        sim.step()
    raise AssertionError(f"didn't happen within {most_s} seconds")


def told(sim: SpatialSimulation) -> list:
    """The kinds of everything the commentary has said."""
    return [event.kind for event in sim.story.events]
