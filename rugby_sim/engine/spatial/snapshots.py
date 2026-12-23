"""JSON-safe serialization of a `SpatialMatchState` - Phase 1 data shape only.

Not wired to any API route yet (that's Phase 6's job, once there's an actual
SVG/visual renderer to feed). This just fixes the wire shape early so later
phases don't have to redesign it from scratch.
"""

from __future__ import annotations

from .match_state import SpatialMatchState
from .player_agent import PlayerAgent


def _agent_json(agent: PlayerAgent) -> dict:
    return {
        "player_name": agent.player.name,
        "position": agent.position.value,
        "team_side": agent.team_side,
        "x": round(agent.x, 3),
        "y": round(agent.y, 3),
        "vx": round(agent.vx, 3),
        "vy": round(agent.vy, 3),
        "heading_deg": round(agent.heading_deg, 1),
        "max_speed_ms": round(agent.max_speed_ms, 2),
        "stamina": round(agent.stamina, 1),
        "condition": round(agent.condition, 1),
        "state": agent.state,
        "target": list(agent.target) if agent.target is not None else None,
        # Phase 7.5: True while this agent's walk-off/walk-on substitution
        # animation is still playing out (see `sub_animation_until`).
        "substituting": agent.sub_animation_until is not None,
        # Phase 7.6: True while this agent is part of an in-progress try
        # celebration (see `celebration_until`).
        "celebrating": agent.celebration_until is not None,
    }


def match_state_to_json(state: SpatialMatchState) -> dict:
    return {
        "home_name": state.home_name,
        "away_name": state.away_name,
        "clock_seconds": round(state.clock_seconds, 3),
        "score_home": state.score_home,
        "score_away": state.score_away,
        "possession": state.possession,
        "field_position_x": round(state.field_position_x, 2),
        "attacking_team": state.attacking_team,
        "phase_of_play": state.phase_of_play.value,
        "cards": list(state.cards),
        "injuries": list(state.injuries),
        "substitutions": list(state.substitutions),
        "weather": state.weather,
        "team_tactics": dict(state.team_tactics),
        "referee_name": state.referee.name,
        "referee_decisions": list(state.referee_decisions),
        "post_try_pending": state.post_try_pending,
        "agents": [_agent_json(a) for a in state.agents],
        "ball": {
            "x": round(state.ball.x, 3),
            "y": round(state.ball.y, 3),
            "vx": round(state.ball.vx, 3),
            "vy": round(state.ball.vy, 3),
            "owner_team": state.ball.owner_team,
            "carrier": state.ball.carrier.player.name if state.ball.carrier else None,
            "flight_state": state.ball.flight_state.value,
            "phase_of_play": state.ball.phase_of_play,
        },
    }
