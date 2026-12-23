"""Throwaway vertical-slice check for SPATIOTEMPORAL.md's spatial engine idea.

NOT wired into the app and NOT part of the real engine contract. Scope is
deliberately tiny, per the user's request to "check how it goes" before
committing to the full Phase 1: two agents (one ball carrier, one defender),
one open-play phase, steering (seek/arrive) + a single tackle resolution.

Run directly: `python -m rugby_sim.engine.spatial_prototype`
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass
class Agent:
    name: str
    x: float
    y: float
    speed: float  # m/s, top speed
    vx: float = 0.0
    vy: float = 0.0

    def pos(self) -> tuple[float, float]:
        return (self.x, self.y)

    def steer_seek(self, target: tuple[float, float], dt: float) -> None:
        """Reynolds-style seek: accelerate straight at the target, capped at top speed."""
        tx, ty = target
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if dist < 1e-6:
            self.vx = self.vy = 0.0
            return
        self.vx, self.vy = (dx / dist) * self.speed, (dy / dist) * self.speed
        self.x += self.vx * dt
        self.y += self.vy * dt


def distance(a: Agent, b: Agent) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def resolve_tackle(carrier: Agent, defender: Agent, carrier_power: float, tackler_power: float, rng: random.Random) -> str:
    """A single tackle resolution: logistic-ish coin flip on relative power, with noise."""
    diff = tackler_power - carrier_power
    break_chance = 1.0 / (1.0 + math.exp(diff / 10.0))
    roll = rng.random()
    if roll < break_chance:
        return "broken_tackle"
    return "tackled"


def run_one_phase(seed: int = 0, dt: float = 0.1, max_seconds: float = 8.0, tackle_range: float = 1.0):
    rng = random.Random(seed)

    carrier = Agent(name="Carrier", x=10.0, y=25.0, speed=7.0)
    defender = Agent(name="Defender", x=40.0, y=25.0, speed=6.5)

    try_line_x = 100.0
    t = 0.0
    log: list[dict] = []
    outcome = None

    while t < max_seconds:
        carrier.steer_seek((try_line_x, carrier.y), dt)
        defender.steer_seek(carrier.pos(), dt)
        t += dt

        log.append({
            "t": round(t, 2),
            "carrier": (round(carrier.x, 2), round(carrier.y, 2)),
            "defender": (round(defender.x, 2), round(defender.y, 2)),
            "gap": round(distance(carrier, defender), 2),
        })

        if carrier.x >= try_line_x:
            outcome = "try_scored"
            break

        if distance(carrier, defender) <= tackle_range:
            result = resolve_tackle(carrier, defender, carrier_power=55.0, tackler_power=60.0, rng=rng)
            outcome = result
            break

    if outcome is None:
        outcome = "phase_timed_out"

    return {"outcome": outcome, "ticks": len(log), "final_t": round(t, 2), "log": log}


def main():
    result = run_one_phase()
    print(f"Outcome: {result['outcome']} after {result['ticks']} ticks ({result['final_t']}s)")
    print("Last 5 ticks:")
    for row in result["log"][-5:]:
        print(f"  t={row['t']:>5} carrier={row['carrier']} defender={row['defender']} gap={row['gap']}")


if __name__ == "__main__":
    main()
