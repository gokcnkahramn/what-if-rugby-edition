"""JSON-safe serialization of a `SpatialMatchState` - Phase 1 data shape only.

Not wired to any API route yet (that's Phase 6's job, once there's an actual
SVG/visual renderer to feed). This just fixes the wire shape early so later
phases don't have to redesign it from scratch.
"""

from __future__ import annotations

from .match_state import SpatialMatchState
from .player_agent import PlayerAgent


def _agent_json(agent: PlayerAgent, state: SpatialMatchState) -> dict:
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
        # UI parity with the Old Engine's own marker (`p.natural_fit` in
        # `liveTeamPitchHtml`) - the player's 0-100 ability rating at the
        # position they're CURRENTLY fulfilling (same `Player.rating_at`
        # either engine already shares), not their in-match performance.
        "natural_fit": round(agent.player.rating_at(agent.position), 1),
        # Added for match-day form parity with the old engine's
        # `formArrowHtml` indicator - rolled once per player at kickoff,
        # see `player_agent.form_level`/`simulation.py`'s `_player_form`.
        "form_level": agent.form_level,
        # Momentum (see MOMENTUM_* in `match_engine.py`) - this agent's own
        # live momentum PLUS their team's shared momentum, same -2..2 scale
        # and smiley-badge treatment as `form_level`, but event-driven and
        # decaying rather than rolled once (see `SpatialMatchState.momentum_level_for`).
        "momentum_level": state.momentum_level_for(agent),
        "state": agent.state,
        "target": list(agent.target) if agent.target is not None else None,
        # Phase 7.5: True while this agent's walk-off/walk-on substitution
        # animation is still playing out (see `sub_animation_until`).
        "substituting": agent.sub_animation_until is not None,
        # Phase 7.6: True while this agent is part of an in-progress try
        # celebration (see `celebration_until`).
        "celebrating": agent.celebration_until is not None,
        # User-reported gap: the lineout jump/catch moment had no visual cue
        # at all (see `lineout_jump_until`'s own comment) - True for the one
        # randomly-picked jumper per side, for the whole formation window.
        "jumping": agent.lineout_jump_until is not None,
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
        "agents": [_agent_json(a, state) for a in state.agents],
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
