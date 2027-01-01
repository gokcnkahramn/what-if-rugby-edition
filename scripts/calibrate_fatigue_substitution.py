"""What are fresh legs worth? The same match twice, once with a replacement for the
most tired player of the home side in minute 65, on both engines and with stronger
tiredness as well.

What tiredness takes away is the same for both engines (`rules/fatigue.py`). How fast
somebody tires is their own (`old/stamina.py`, `spatial/movement.py`), but whoever
plays all 80 minutes should end about as tired in both.

Run: `python scripts/calibrate_fatigue_substitution.py [old|spatial|both]` (a few minutes)
"""

from __future__ import annotations

import math
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.sources.auto_draft import auto_draft_team  # noqa: E402
from rugby_sim.data.sources.pool_builder import build_union_pool  # noqa: E402
from rugby_sim.engine.match_engine import MatchEngine  # noqa: E402
from rugby_sim.engine.old import stamina  # noqa: E402
from rugby_sim.engine.rules import fatigue  # noqa: E402
from rugby_sim.engine.spatial import movement  # noqa: E402
from rugby_sim.engine.spatial.simulation import SpatialSimulation  # noqa: E402

MINUTE = 65
MATCHES = {"old": 400, "spatial": 60}
WORKERS = 6
# What to compare: (what condition 0 leaves of a player, how many times as fast he tires).
SETTINGS = {"now": (fatigue.STAMINA_MIN_FACTOR, 1.0), "tiredness counts more": (0.55, 1.0),
            "they tire faster": (fatigue.STAMINA_MIN_FACTOR, 1.4)}


# -- one match on each engine: the margin of the home side, and the condition at the end
#    of those who played all of it

def _old(home, away, seed: int, fresh_legs: bool) -> tuple:
    def replaces_the_most_tired(engine, minute) -> None:
        if fresh_legs:
            on_field = engine.active_lineup(home)
            engine.apply_substitution(home, min(on_field, key=lambda p: engine.condition_for(on_field[p].player)))

    engine = MatchEngine(home, away, seed=seed)
    result = engine.run_interactive([MINUTE], replaces_the_most_tired)
    whole = [engine.condition_for(ps.player) for ps in result.player_stats if ps.minutes >= 80]
    return result.score_home - result.score_away, st.mean(whole)


def _spatial(home, away, seed: int, fresh_legs: bool) -> tuple:
    sim = SpatialSimulation(home, away, seed=seed)
    while sim.state.minutes < MINUTE:
        sim.step()
    if fresh_legs and sim.personnel.bench["home"]:
        tired = min(sim.state.playing("home"), key=lambda agent: agent.stamina)
        best = max(sim.personnel.bench["home"], key=lambda player: player.rating_at(tired.position))
        sim.personnel.substitute("home", tired.position, best)
    sim.play_to_the_end()
    return sim.state.lead("home"), st.mean(agent.stamina for agent in sim.state.agents if agent.came_on_at == 0)


_ENGINES = {"old": _old, "spatial": _spatial}


def _pair(job: tuple) -> tuple:
    engine, setting, home, away, seed = job
    fatigue.STAMINA_MIN_FACTOR, faster = SETTINGS[setting]
    stamina.STAMINA_DECAY_PER_MINUTE = _OLD_RATE * faster
    movement.TIRES_PER_METRE = _SPATIAL_RATE * faster
    without, condition = _ENGINES[engine](home, away, seed, fresh_legs=False)
    with_them, _ = _ENGINES[engine](home, away, seed, fresh_legs=True)
    return with_them - without, condition


_OLD_RATE, _SPATIAL_RATE = stamina.STAMINA_DECAY_PER_MINUTE, movement.TIRES_PER_METRE


def compare(engine: str, home, away) -> None:
    print(f"\n{engine} engine, {MATCHES[engine]} matches each:")
    with ProcessPoolExecutor(WORKERS) as pool:
        for setting in SETTINGS:
            jobs = [(engine, setting, home, away, seed) for seed in range(MATCHES[engine])]
            gained, condition = zip(*pool.map(_pair, jobs, chunksize=4))
            error = st.stdev(gained) / math.sqrt(len(gained))
            print(f"  {setting:22s} fresh legs are worth {st.mean(gained):+5.2f} ±{error:.2f} points, "
                  f"condition after 80 minutes {st.mean(condition):.0f}")


def main() -> None:
    asked_for = sys.argv[1] if len(sys.argv) > 1 else "old"
    home, away = (auto_draft_team(name, build_union_pool(code), short_code=code)
                  for name, code in (("Italy", "ITA"), ("Wales", "WAL")))
    for engine in _ENGINES if asked_for == "both" else (asked_for,):
        compare(engine, home, away)


if __name__ == "__main__":
    main()
