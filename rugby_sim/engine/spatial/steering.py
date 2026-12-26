"""Shared steering helpers - Phase 2.

Extracted from the seek-style pattern already validated standalone in
`rugby_sim/engine/spatial_prototype.py`. Kept deliberately simple (seek +
arrive only) - richer steering (separation, pursuit, obstacle avoidance) is
a later-phase refinement, not required for Phase 2's AI-picks-a-target loop.
"""

from __future__ import annotations

import math
from typing import Tuple


def seek(x: float, y: float, target: Tuple[float, float], max_speed: float) -> Tuple[float, float]:
    """Velocity (vx, vy) that drives straight toward `target` at `max_speed`.

    Returns (0, 0) if already essentially at the target (avoids div-by-zero
    and jittery heading at the destination).
    """
    tx, ty = target
    dx, dy = tx - x, ty - y
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return 0.0, 0.0
    return (dx / dist) * max_speed, (dy / dist) * max_speed


def arrive(x: float, y: float, target: Tuple[float, float], max_speed: float, slow_radius: float = 3.0) -> Tuple[float, float]:
    """Like `seek`, but linearly decelerates within `slow_radius` metres of the target."""
    tx, ty = target
    dx, dy = tx - x, ty - y
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return 0.0, 0.0
    speed = max_speed if dist > slow_radius else max_speed * (dist / slow_radius)
    return (dx / dist) * speed, (dy / dist) * speed


def separation(agent_x: float, agent_y: float, others: list, radius: float = 4.0, strength: float = 7.0) -> Tuple[float, float]:
    """A small repulsion vector pushing `agent` away from nearby `others`.

    `others` is a list of (x, y) tuples (already filtered to the relevant
    team/exclude-self, and - per round 4's fix - excluding the legitimate
    carrier/presser pair, by the caller). Added on top of a seek/arrive
    velocity to guarantee real minimum spacing even when two agents are
    independently steered toward nearby or identical targets (e.g. a crowded
    support line) - target-spacing alone (see `utility_ai.py`'s per-position
    lane/depth offsets) reduces but does not guarantee this, since targets
    can still coincide transiently while agents are converging toward them.

    Round 4: the linear `(radius - dist) / radius` falloff used in rounds 2-3
    was too weak at close range to break up a dense, already-overlapping
    cluster (agents sitting almost on top of each other only felt a push
    barely above zero). Switched to an inverse-distance falloff
    (`1/dist - 1/radius`), which grows sharply as `dist` approaches zero
    (clamped with a `dist` floor so it can't divide by ~0) while still
    tapering smoothly to zero at `radius`, same as before.
    """
    fx = fy = 0.0
    radius_sq = radius * radius
    for ox, oy in others:
        dx, dy = agent_x - ox, agent_y - oy
        dist_sq = dx * dx + dy * dy
        # Cheap squared-distance reject before the expensive sqrt below -
        # with a 4.0m/1.2m radius against ~30 agents spread over a full
        # pitch, most pairs are out of range most of the time, so this
        # skips the sqrt call for the common case without changing the
        # result for any in-range pair (same math.hypot value as before).
        if 0.0 < dist_sq < radius_sq:
            dist = math.hypot(dx, dy)
            safe_dist = max(dist, 0.3)
            push = (1.0 / safe_dist - 1.0 / radius) * strength
            fx += (dx / dist) * push
            fy += (dy / dist) * push
    return fx, fy


def heading_from_velocity(vx: float, vy: float, fallback_deg: float = 0.0) -> float:
    if abs(vx) < 1e-9 and abs(vy) < 1e-9:
        return fallback_deg
    return math.degrees(math.atan2(vy, vx))
