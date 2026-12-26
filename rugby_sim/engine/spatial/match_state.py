"""Whole-match spatial state - Phase 1 skeleton only."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

from .ball import Ball
from .player_agent import agent_momentum_level, decay_momentum_level
from .player_agent import PlayerAgent
from .referee import Referee


class PhaseOfPlay(str, Enum):
    PRE_KICKOFF = "pre_kickoff"
    OPEN_PLAY = "open_play"
    RUCK = "ruck"
    MAUL = "maul"
    SCRUM = "scrum"
    LINEOUT = "lineout"
    KICK_IN_FLIGHT = "kick_in_flight"
    STOPPAGE = "stoppage"


@dataclass
class SpatialMatchState:
    home_name: str
    away_name: str

    clock_seconds: float = 0.0
    score_home: int = 0
    score_away: int = 0

    possession: Optional[str] = None  # "home" | "away" | None
    field_position_x: float = 0.0
    attacking_team: Optional[str] = None
    phase_of_play: PhaseOfPlay = PhaseOfPlay.PRE_KICKOFF
    # Phase 3 placeholder: clock_seconds at which the current RUCK began, so
    # `SpatialSimulation.step()` can auto-resolve it after a fixed duration
    # instead of freezing play forever. Phase 4 replaces this with a real
    # contested-ruck outcome (turnover chance, ruck speed, jackal, etc.).
    ruck_started_at: Optional[float] = None
    # Phase 4 movement-realism fix: the small set of agents (a few per side)
    # actually running to and clustering at the ruck point while it's being
    # contested, so the whole field doesn't go motionless during a ruck. Reset
    # to an empty list once the ruck resolves.
    ruck_joiner_ids: List[int] = field(default_factory=list)
    ruck_point: Optional[tuple] = None

    # Phase 5: scrum (triggered by a ruck's rare "infringement" roll).
    scrum_started_at: Optional[float] = None
    scrum_point: Optional[tuple] = None
    scrum_put_in_side: Optional[str] = None

    # Phase 5: lineout (triggered by the carrier going out of bounds).
    lineout_started_at: Optional[float] = None
    lineout_point: Optional[tuple] = None
    lineout_throwing_side: Optional[str] = None

    # Phase 5: maul (a tackle that resolves to "maul_formed" instead of going
    # to ground). Resolved in short "drive" ticks rather than one timer.
    maul_started_at: Optional[float] = None
    maul_last_drive_at: Optional[float] = None
    maul_drive_ticks_done: int = 0
    maul_point: Optional[tuple] = None
    maul_attacking_side: Optional[str] = None
    # Added in the recent rules-compliance pass: consecutive "held" (no-gain)
    # drive ticks - a maul that keeps genuinely gaining ground is allowed to
    # keep going; only a
    # stalled one (no progress for several ticks running) is ruled a
    # turnover. Reset to 0 on any "gained" tick.
    maul_consecutive_held_ticks: int = 0

    # Phase 5: a tactical box/clearance kick in flight.
    kick_started_at: Optional[float] = None
    kick_start_point: Optional[tuple] = None
    kick_landing_point: Optional[tuple] = None
    kick_kicking_side: Optional[str] = None
    # Added alongside the kick_style wiring: the kicking side's `kick_style` tactic at the
    # moment this kick was struck - carried from `_execute_kick` through to
    # `_resolve_kick`'s fallback attribute contest so the style can keep
    # biasing recovery odds after the ball's already in flight.
    kick_style: Optional[str] = None
    # Phase 5.5: once the ball reaches its landing point it goes "loose" for
    # a short contest window instead of resolving instantly - chasers (who
    # have been steering toward the landing point the whole flight, see
    # `_execute_kick`) need a little more time to actually arrive, rather
    # than the first version's recovering agent being snapped straight onto
    # the landing coordinates at the exact instant the fixed flight timer expired.
    kick_ball_landed: bool = False

    # Phase 6 backlog #7: a pass is no longer an instant teleport - the ball
    # briefly travels from the passer's position (at throw time) to the
    # receiver's position (also captured at throw time - real passes aren't
    # re-aimed mid-flight) over `pass_duration_s`, much shorter than a kick's
    # flight. `pass_receiver` is tracked by identity so `_resolve_pass` can
    # hand the ball to whichever agent object was targeted even though other
    # state (positions) has moved on since the throw.
    pass_started_at: Optional[float] = None
    pass_start_point: Optional[tuple] = None
    pass_end_point: Optional[tuple] = None
    pass_duration_s: Optional[float] = None
    pass_receiver: Optional[PlayerAgent] = None
    pass_passer_side: Optional[str] = None

    # Phase 8 deep-calibration R3: a pressured carrier now makes a genuine
    # pass/no-pass DECISION roughly once per `PASS_DECISION_INTERVAL_S` (see
    # passing.py), not an independent coin-flip every single 1/15s tick - the
    # old per-tick model compounded into a near-certain pass within ~1s of
    # any pressure, producing ~2300-2400 passes/80-min match (real rugby:
    # ~150-350) and starving the ruck/tackle chain of any real chance to
    # develop. `None` means "no decision pending in this pressure episode
    # yet" - reset back to `None` the instant the carrier drops out of
    # pressure range, so the next pressure episode always gets a fresh look.
    pass_decision_at: Optional[float] = None

    # Phase 8 R4 diagnostic: event-log analysis found 86.7% of all passes in
    # an 80-minute match came from just 21 (of 81) possession sequences, each
    # one a small 4-5-player clique (invariably the tight forwards cluster
    # right after a ruck exit) lobbing the ball back and forth - e.g.
    # Mitchell->George->Mitchell->Cole->Mitchell - because the closest
    # pressing defender stays just outside the ~4.5m pass-pressure range
    # without ever closing the last bit of distance to tackle range, so the
    # carrier-pass-decide loop just keeps resetting against the same couple
    # of nearby teammates forever. `last_passer_name`/`last_pass_time` let
    # `select_pass_target` refuse an immediate pass BACK to whoever just
    # passed you the ball (see `PASS_BACK_COOLDOWN_S`), forcing the ball to
    # either reach a genuinely different teammate or go to ground instead of
    # orbiting the same 2-3 players indefinitely.
    last_passer_name: Optional[str] = None
    last_pass_time: Optional[float] = None

    cards: List[dict] = field(default_factory=list)
    injuries: List[dict] = field(default_factory=list)
    substitutions: List[dict] = field(default_factory=list)
    # Phase 7.5: active walk-off/walk-on animations, one dict per in-flight
    # substitution - `SpatialSimulation._step_substitution_animations` reads
    # and finalizes these every tick, same recurring-timer shape as every
    # other timed mechanic in this file (ruck/lineout/maul/kick/pass above).
    # Kept as plain dicts (not a dataclass) since nothing outside this engine
    # needs to construct one - consistent with how `cards`/`substitutions`/
    # `referee_decisions` are already modeled as plain dicts.
    substitution_animations: List[dict] = field(default_factory=list)
    # Phase 7.6: active try-celebration windows, one dict per scored try -
    # `SpatialSimulation._step_celebrations` reads and finalizes these every
    # tick, same recurring-timer shape as `substitution_animations` above.
    celebration_events: List[dict] = field(default_factory=list)
    # Phase 7.6 fix round: holds the scoring side + try y-position while a
    # celebration plays out, so the conversion attempt and kickoff-equivalent
    # restart are deliberately deferred until the celebration window ends
    # (celebrate -> opponent resets -> THEN kick), instead of all three
    # happening in the same tick as the try itself.
    post_try_pending: Optional[dict] = None
    weather: str = "clear"
    team_tactics: Dict[str, dict] = field(default_factory=dict)
    referee_decisions: List[dict] = field(default_factory=list)

    # Phase 6.95: per-team set of `id(player)` already shown a yellow card
    # this match, so a second yellow for the same player auto-escalates to
    # red (Law 19.2) - mirrors `MatchEngine._yellow_history`.
    yellow_history: Dict[str, set] = field(default_factory=lambda: {"home": set(), "away": set()})

    # Team-wide momentum (see MOMENTUM_* in `match_engine.py`) - mirrors the
    # Old Engine's `MatchEngine._team_momentum`/`_team_momentum_decay_at`,
    # just keyed "home"/"away" instead of by team name.
    team_momentum: Dict[str, int] = field(default_factory=lambda: {"home": 0, "away": 0})
    team_momentum_decay_at: Dict[str, float] = field(default_factory=lambda: {"home": 0.0, "away": 0.0})

    agents: List[PlayerAgent] = field(default_factory=list)
    ball: Ball = field(default_factory=Ball)
    # Phase 6.96: present from kickoff (assigned a real name in
    # `SpatialSimulation._build_initial_state`), not created lazily on the
    # first foul. "TBD" here is only a dataclass-default placeholder.
    referee: Referee = field(default_factory=lambda: Referee(name="TBD"))

    def agents_for(self, team_side: str) -> List[PlayerAgent]:
        """All squad members of `team_side`, including any currently sin-binned
        or sent off. Most callers want `active_agents_for` instead - this is
        kept for the few places that genuinely mean "the whole 15", e.g. pre-kickoff
        setup and full-roster serialization."""
        return [a for a in self.agents if a.team_side == team_side]

    def active_agents_for(self, team_side: str) -> List[PlayerAgent]:
        """`agents_for`, filtered to agents currently eligible to play - i.e.
        excluding anyone sent off, or still serving a sin-bin, at the current
        clock time (Phase 6.95). Nearly every gameplay call site (ruck
        joiners, defensive line, receiver pools, overlap counting, kickers,
        chasers, the per-tick decision loop) means this, not the raw 15."""
        return [a for a in self.agents_for(team_side) if a.is_active_at(self.clock_seconds)]

    def team_momentum_level(self, team_side: str) -> int:
        """Applies any pending decay to `team_side`'s momentum (in place)
        and returns its current value - mirrors
        `MatchEngine._team_momentum_level`."""
        current, decay_at = decay_momentum_level(
            self.team_momentum[team_side], self.team_momentum_decay_at[team_side], self.clock_seconds,
        )
        self.team_momentum[team_side] = current
        self.team_momentum_decay_at[team_side] = decay_at
        return current

    def bump_team_momentum(self, team_side: str, delta: int) -> None:
        current = self.team_momentum_level(team_side)  # applies pending decay first
        self.team_momentum[team_side] = max(-2, min(2, current + delta))

    def momentum_level_for(self, agent: PlayerAgent) -> int:
        """`agent`'s own live momentum PLUS their team's shared momentum,
        combined and bounded -2..2 - mirrors `MatchEngine.momentum_level_for`,
        exposed for the UI's smiley badge alongside `form_level`."""
        own = agent_momentum_level(agent, self.clock_seconds)
        team = self.team_momentum_level(agent.team_side)
        return max(-2, min(2, own + team))
