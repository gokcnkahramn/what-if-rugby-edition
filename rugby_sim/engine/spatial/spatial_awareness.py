"""Phase 6.9 - lightweight tactical/spatial-awareness heuristics.

Cheap O(agents) approximations (see SPATIOTEMPORAL.md's Phase 6.9 research
section for citations/rationale) of two ideas from sports-analytics
literature, scoped deliberately for pure-Python / 30 agents / 15-20Hz - a
full continuous pitch-control field (Martens/Dick/Brefeld 2021-style) would
be far too expensive to compute every tick here, so both heuristics below
are cheap, explainable, O(n)-per-evaluation stand-ins instead:

- open-space-ahead detection: a narrow forward-facing cone/lookahead scan
  (a discretized, far cheaper stand-in for a full pitch-control field).
- overlap/numerical-advantage detection: adapted from StatsBomb's "more
  teammates than opponents inside a zone" attacking-overload concept,
  computed on this tick's live agent positions instead of tracking data.

Both feed into existing decision points (`passing.py`'s pass-trigger chance,
pass-target scoring, and `utility_ai.py`'s support-shape width) as new
scored inputs - not a new decision paradigm.
"""

from __future__ import annotations

import math
from typing import List

from .player_agent import PlayerAgent

OPEN_LANE_HALF_ANGLE_DEG = 25.0
OPEN_LANE_LOOKAHEAD_M = 18.0
OVERLAP_ZONE_DEPTH_M = 20.0
OVERLAP_ZONE_WIDTH_M = 24.0


def _attack_direction(team_side: str) -> int:
    return 1 if team_side == "home" else -1


def lane_openness(carrier: PlayerAgent, opponents: List[PlayerAgent]) -> float:
    """1.0 = nothing ahead in the lookahead cone, lower = an opponent is
    close and directly in the way. O(len(opponents)), no grid/field."""
    direction = _attack_direction(carrier.team_side)
    half_angle = math.radians(OPEN_LANE_HALF_ANGLE_DEG)
    best_closeness = 0.0  # 0 = nobody intruding, 1 = someone right on top of the carrier
    for opp in opponents:
        dx = (opp.x - carrier.x) * direction  # positive = ahead, along attack direction
        if dx <= 0 or dx > OPEN_LANE_LOOKAHEAD_M:
            continue
        dy = opp.y - carrier.y
        angle = math.atan2(abs(dy), dx)
        if angle > half_angle:
            continue
        dist = math.hypot(dx, dy)
        closeness = max(0.0, 1.0 - dist / OPEN_LANE_LOOKAHEAD_M)
        best_closeness = max(best_closeness, closeness)
    return 1.0 - best_closeness


def overlap_side(carrier: PlayerAgent, attackers: List[PlayerAgent], defenders: List[PlayerAgent]) -> int:
    """+1 if the attacking side has a genuine numerical edge in the zone
    ahead-and-above the ball, -1 if ahead-and-below, 0 if no edge either way.

    Adapts StatsBomb's "more teammates than opponents inside a zone" overload
    concept (their blog "Identifying Attacking Overloads..."): counts agents
    in a corridor ahead of the ball, split into above/below halves relative
    to the carrier's y. Attacking teammates BEHIND the ball (along the attack
    direction) are excluded - same exclusion StatsBomb applies, and
    consistent with this engine's own forward-pass legality rule (a
    teammate behind the ball can't legally receive it anyway).
    """
    direction = _attack_direction(carrier.team_side)

    def _in_zone(agent: PlayerAgent) -> bool:
        dx = (agent.x - carrier.x) * direction
        return -2.0 <= dx <= OVERLAP_ZONE_DEPTH_M and abs(agent.y - carrier.y) <= OVERLAP_ZONE_WIDTH_M / 2

    above_attackers = sum(1 for a in attackers if a is not carrier and _in_zone(a) and a.y >= carrier.y)
    below_attackers = sum(1 for a in attackers if a is not carrier and _in_zone(a) and a.y < carrier.y)
    above_defenders = sum(1 for d in defenders if _in_zone(d) and d.y >= carrier.y)
    below_defenders = sum(1 for d in defenders if _in_zone(d) and d.y < carrier.y)

    above_edge = above_attackers - above_defenders
    below_edge = below_attackers - below_defenders

    if above_edge <= 0 and below_edge <= 0:
        return 0
    return 1 if above_edge >= below_edge else -1


def decision_quality(agent: PlayerAgent) -> float:
    """0..1, derived from the real `game_intelligence` attribute (1-100).

    Scales how reliably an individual agent reads the openness/overlap
    signals above - used as noise (openness) and as a per-tick recognition
    probability (shape-holding width) elsewhere, both via the simulation's
    own seeded RNG so determinism is preserved.
    """
    gi = getattr(agent.player.attributes, "game_intelligence", 50)
    return max(0.0, min(1.0, gi / 100.0))
