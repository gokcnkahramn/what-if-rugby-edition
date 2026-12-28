"""Per-player spatial agent - Phase 1 skeleton only (no AI decisions yet)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Tuple

from rugby_sim.models.player import Player
from rugby_sim.models.position import Position

from rugby_sim.engine.match_engine import (
    MOMENTUM_DECAY_WINDOW_MINUTES,
    MOMENTUM_RATING_DELTA,
    PLAYER_FORM_RATING_DELTA,
)

# Momentum (Phase 4 of the momentum/rating plan) - same cross-engine
# single-source-of-truth precedent as `PLAYER_FORM_RATING_DELTA` above.
# `clock_seconds` here is real match-time seconds (not minutes, unlike the
# Old Engine's `self._minute`), so the decay window is converted once here.
MOMENTUM_DECAY_WINDOW_S = MOMENTUM_DECAY_WINDOW_MINUTES * 60.0

from .constants import DEFAULT_MAX_SPEED_MS, MAX_MAX_SPEED_MS, MIN_MAX_SPEED_MS

# Fatigue -> speed curve (see `effective_max_speed_ms`). Pulled out as named
# constants (mirrors `match_engine.py`'s `STAMINA_MIN_FACTOR`) so the
# fatigue-impact calibration pass can tune them without touching the method
# body - see `scripts/calibrate_fatigue_substitution.py`.
STAMINA_SPEED_FLOOR_FACTOR = 0.7  # top speed at stamina=0
STAMINA_SPEED_FACTOR_SPAN = 0.3  # 1.0 - STAMINA_SPEED_FLOOR_FACTOR, at stamina=100

# Tried (this project's fatigue-impact calibration pass): also having
# `form_adjusted` below soften skill-contest values by stamina, not just
# movement speed, mirroring `match_engine.py`'s `live_rating_for`. Reverted -
# a real, measured snowball risk: tired defenders get skill-penalized, which
# makes them concede more and have to defend/chase even more, which tires
# them further - at a severity that showed any statistically detectable
# substitution effect (skill floor ~0.3-0.5), real test matches produced
# 100+ point/106-point-margin blowouts (vs. this project's normal ~40-70
# point-total range), an unacceptable realism regression. See
# `scripts/calibrate_fatigue_substitution.py`'s history/this pass's report
# for the full measurement. Left unimplemented pending a design that avoids
# the feedback loop (e.g. damping the effect's compounding across a drive),
# not a calibration-only fix.

# Explicit, individually-unique support/defensive-line offsets per position.
# NOTE: these must NOT be derived from the raw kickoff-formation y-coordinate
# (see `formations.py`) - several positions share the same starting y there
# (e.g. Hooker/Number 8/Scrum-half/Fly-half/Fullback are all y=35), which
# collapsed their lane_offset to the same value and caused multiple agents to
# converge onto the identical support/defensive target point. Lateral values
# fan backs wide (realistic attacking width); depth values stagger each
# position's distance from the ball along the direction of play so agents
# supporting/defending at the same width don't also stack into one column.
LANE_OFFSET_BY_POSITION: dict = {
    "Loosehead Prop": -8.0, "Hooker": -2.0, "Tighthead Prop": 8.0,
    "Lock (4)": -4.0, "Lock (5)": 4.0,
    "Blindside Flanker": -12.0, "Openside Flanker": 12.0, "Number 8": 2.0,
    "Scrum-half": -1.0, "Fly-half": 1.0,
    "Left Wing": -30.0, "Inside Centre": -15.0, "Outside Centre": 15.0, "Right Wing": 30.0,
    "Fullback": 0.0,
}
DEPTH_OFFSET_BY_POSITION: dict = {
    "Loosehead Prop": 1.0, "Hooker": 2.0, "Tighthead Prop": 1.0,
    "Lock (4)": 3.0, "Lock (5)": 3.0,
    "Blindside Flanker": 2.0, "Openside Flanker": 2.0, "Number 8": 4.0,
    "Scrum-half": 0.0, "Fly-half": 3.0,
    "Left Wing": 9.0, "Inside Centre": 6.0, "Outside Centre": 6.0, "Right Wing": 9.0,
    "Fullback": 12.0,
}


def form_adjusted(agent: "PlayerAgent", raw_value: float) -> float:
    """Applies this agent's rolled per-match form (`agent.form_level`,
    `PLAYER_FORM_LEVELS`) to a single skill-attribute value at the moment
    it's read for a performance roll - mirrors `match_engine.py`'s own
    `_form_adjusted`. Clamped to the same [1, 100] band every
    `Attributes` field already lives in. Call this on the SPECIFIC
    attribute(s)/derived skill value feeding a contest, never on a
    selection comparison (who gets picked to act stays on the real,
    unmodified attribute)."""
    return max(1.0, min(
        100.0,
        raw_value + agent.form_level * PLAYER_FORM_RATING_DELTA + agent.momentum_level * MOMENTUM_RATING_DELTA,
    ))


def decay_momentum_level(current: int, decay_at: float, clock_seconds: float, window: float = MOMENTUM_DECAY_WINDOW_S) -> Tuple[int, float]:
    """Shared decay math for both per-agent and team-wide momentum (mirrors
    `MatchEngine._decay_momentum` exactly, just in match-clock seconds
    instead of minutes) - unconditional, clock-based drain toward 0 every
    `window` seconds, regardless of events. This is the anti-snowball
    mechanism: see `MOMENTUM_*` in `match_engine.py` for the full
    reasoning."""
    while clock_seconds >= decay_at and current != 0:
        current += 1 if current < 0 else -1
        decay_at += window
    if clock_seconds >= decay_at:
        decay_at = clock_seconds + window
    return current, decay_at


def agent_momentum_level(agent: "PlayerAgent", clock_seconds: float) -> int:
    """Applies any pending decay to `agent`'s own momentum (in place) and
    returns its current value."""
    current, decay_at = decay_momentum_level(agent.momentum_level, agent.momentum_decay_at_s, clock_seconds)
    agent.momentum_level = current
    agent.momentum_decay_at_s = decay_at
    return current


def bump_agent_momentum(agent: "PlayerAgent", delta: int, clock_seconds: float) -> None:
    """A single trigger event moves this agent's own momentum by exactly
    one tier, clamped at +-2 (see MOMENTUM_LEVELS in `match_engine.py`)."""
    current = agent_momentum_level(agent, clock_seconds)  # applies pending decay first
    agent.momentum_level = max(-2, min(2, current + delta))


def derive_max_speed_ms(player: Player) -> float:
    """Map the 0-100 `pace` attribute onto a physically plausible top speed.

    Falls back to DEFAULT_MAX_SPEED_MS if the player has no attributes object
    (shouldn't happen for a real Player, but keeps this function total).
    """
    pace = getattr(player.attributes, "pace", None)
    if pace is None:
        return DEFAULT_MAX_SPEED_MS
    pace = max(0, min(100, pace))
    span = MAX_MAX_SPEED_MS - MIN_MAX_SPEED_MS
    return MIN_MAX_SPEED_MS + (pace / 100.0) * span


@dataclass
class PlayerAgent:
    """One of the 30 individually-simulated players on the pitch.

    Wraps an existing `Player` model object rather than duplicating its
    attributes - `player`/`position`/`team_side` are the stable identity;
    everything else here is live simulation state that changes every tick.
    """

    player: Player
    position: Position  # tactical role this agent is currently fulfilling
    team_side: str  # "home" | "away"

    x: float = 0.0
    y: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    ax: float = 0.0
    ay: float = 0.0
    heading_deg: float = 0.0  # 0 = facing +x (attacking direction for "home")

    max_speed_ms: float = DEFAULT_MAX_SPEED_MS
    stamina: float = 100.0  # 0-100, depletes with high-intensity movement (Phase 2+)
    condition: float = 100.0  # 0-100, current match fitness (mirrors existing engine's notion)

    # Phase 1: agents don't decide anything yet, they just hold formation.
    state: str = "holding_position"
    target: Optional[Tuple[float, float]] = None

    individual_stats: dict = field(default_factory=dict)

    # Each position's signed lateral ("lane") and depth offset (metres),
    # from the explicit `LANE_OFFSET_BY_POSITION`/`DEPTH_OFFSET_BY_POSITION`
    # maps above - individually unique per position, used by the Phase 2
    # utility AI to keep each agent's support/defensive-line target
    # individually spaced on BOTH axes instead of agents converging onto a
    # shared point or stacking into a single-file column.
    lane_offset: float = 0.0
    depth_offset: float = 0.0

    # Per-match form level, rolled once by `SpatialSimulation.__init__` for
    # every player (starters AND bench) - see `match_engine.PLAYER_FORM_LEVELS`
    # (imported directly, same cross-engine precedent as `PENALTY_CHOICES` in
    # `simulation.py`, so both engines share one source of truth for this).
    # 0 = an ordinary day (the most common roll). Read by `form_adjusted`
    # below at every skill-contest call site; never mutates `player.attributes`
    # itself and is never used to decide WHICH player acts (kicker/jumper/etc
    # selection always reads the real unmodified attribute).
    form_level: int = 0

    # Momentum (see MOMENTUM_* in `match_engine.py`, `agent_momentum_level`/
    # `bump_agent_momentum` above) - unlike form, event-driven and decays
    # over the match rather than being rolled once. `momentum_decay_at_s`
    # is the next `clock_seconds` this agent's momentum is due to drain 1
    # tier toward 0; both default to 0 and self-heal on first read (see
    # `decay_momentum_level`'s own docstring).
    momentum_level: int = 0
    momentum_decay_at_s: float = 0.0

    # Round-4 fix: the carrier's advance target used to re-read its OWN
    # current y every tick (`target = (try_line_x, agent.y)`), so any small
    # y-nudge from the separation force was immediately adopted as the new
    # target instead of being corrected back - those nudges compounded over
    # many ticks into a 90-degree drift toward a corner near the try line.
    # Anchoring y once (the first tick this agent becomes the ball carrier)
    # gives `arrive()` something stable to steer back toward, so separation
    # can still nudge the carrier without that nudge becoming permanent.
    carry_anchor_y: Optional[float] = None

    # Phase 3: ticks remaining before this agent may attempt another tackle
    # resolution. Without this, a defender that just failed a tackle (broken
    # tackle) and is still within contact range would re-resolve a brand new
    # tackle attempt on the very next tick (15 times a second) instead of a
    # single discrete attempt - this cooldown makes each attempt a distinct
    # event, closer to how a real missed tackle briefly takes a defender out
    # of the contest.
    tackle_cooldown_ticks: int = 0

    # Phase 3 placeholder: ticks of immunity from a new tackle resolution
    # right after this agent resumes as carrier out of a resolved ruck.
    # Without this, the recycled carrier is still standing at essentially
    # the same spot as the defender who just tackled it, and the very next
    # decision/resolution pass immediately re-tackles it - collapsing many
    # 3-second placeholder rucks back-to-back into what looks like (and
    # functionally is) one long freeze. A real ruck has defenders retreat
    # onside before re-engaging; this is a crude stand-in for that gap until
    # Phase 4 models it properly.
    post_ruck_immunity_ticks: int = 0

    # Phase 4.5: ticks remaining during which the exit receiver off a
    # resolved ruck favors lateral+backward movement (like a scrum-half
    # distributing off the back of a ruck) instead of immediately driving
    # straight upfield into a still-stacked defensive line. `post_ruck_open_side`
    # (+1/-1) records which lateral direction had fewer defenders at the
    # moment the ruck resolved, so the distribute move actually goes toward
    # space rather than a fixed/arbitrary side.
    post_ruck_distribute_ticks: int = 0
    post_ruck_open_side: int = 1

    # Phase 6.95: card state. Unlike `MatchEngine` (team-level, no individual
    # agents - a card there is just a rating-multiplier penalty on the whole
    # team), this engine simulates individual players, so a card here means
    # the agent itself stops being selected/moved for its duration.
    sent_off: bool = False
    sin_bin_until: Optional[float] = None  # clock_seconds when a yellow expires; None if not currently sin-binned

    # Phase 7.5: while a substitution's walk-off/walk-on animation plays, the
    # two agents involved (outgoing and incoming) are parked out of normal
    # gameplay decisions - mirrors the sent-off/sin-bin exclusion above but
    # is temporary and resolves on its own once `sub_animation_until` passes
    # (see `SpatialSimulation._step_substitution_animations`), rather than
    # needing an explicit re-activation call.
    sub_animation_until: Optional[float] = None

    # Phase 7.6: while a try celebration plays, the scorer + nearby teammates
    # briefly converge/pause near the try point - same temporary exclusion
    # shape as `sub_animation_until` above, resolves on its own once the
    # window passes (see `SpatialSimulation._step_celebrations`).
    celebration_until: Optional[float] = None

    # User-reported gap: the lineout formation itself was a real single-file
    # line (see `SpatialSimulation._lineout_formation_targets`), but the
    # actual jump/catch moment was pure backend probability with nothing
    # shown for it - the ball just appeared with the new carrier. Picks one
    # random forward per side (`SpatialSimulation._start_lineout`) to flag
    # as "currently jumping" for the whole formation window, purely a
    # presentation cue (NOT hooked into `is_active_at` like the two windows
    # above - a jumping forward is still a normal, selectable part of the
    # line, not excluded from anything) - same self-expiring `*_until`
    # timestamp shape as `sub_animation_until`/`celebration_until`.
    lineout_jump_until: Optional[float] = None

    # Phase 8 deep calibration R6: a defender within tackle-contact range no
    # longer commits to a contact attempt on every single tick it stays that
    # close (that binary trigger is what R5's separation-force fix exposed as
    # an unrealistic near-certain-tackle-every-phase problem) - instead, a
    # genuine contact attempt is a PROBABILISTIC decision re-rolled roughly
    # once per `CONTACT_DECISION_INTERVAL_S` (see `utility_ai.py`), not every
    # tick at 15Hz (which would silently compound a small per-tick chance
    # into near-certainty, the same tick-rate trap Phase 6.9's open-lane fix
    # and Phase 8 R3's pass-decision fix both had to correct for). `None`
    # means "no decision pending yet, roll on first contact-range tick".
    contact_decision_at: Optional[float] = None

    # Injuries: a permanent, rest-of-match exclusion like `sent_off` above,
    # but deliberately a separate field rather than reusing `sent_off` -
    # that one carries card-specific semantics (a disciplinary act, reported
    # and adapted differently from an injury) even though the removal effect
    # on `is_active_at`/`active_agents_for` is identical.
    injured: bool = False

    def is_active_at(self, clock_seconds: float) -> bool:
        if self.sent_off:
            return False
        if self.injured:
            return False
        if self.sin_bin_until is not None and clock_seconds < self.sin_bin_until:
            return False
        if self.sub_animation_until is not None and clock_seconds < self.sub_animation_until:
            return False
        if self.celebration_until is not None and clock_seconds < self.celebration_until:
            return False
        return True

    @classmethod
    def from_player(
        cls,
        player: Player,
        position: Position,
        team_side: str,
        x: float,
        y: float,
        form_level: int = 0,
        momentum_level: int = 0,
        clock_seconds: float = 0.0,
    ) -> "PlayerAgent":
        # `momentum_decay_at_s` must be set to a real FUTURE clock time here,
        # not left at the dataclass default of 0.0 - otherwise the very first
        # `agent_momentum_level()` read (e.g. the pre-match JSON payload, at
        # `clock_seconds=0.0`) sees `clock_seconds >= decay_at` immediately
        # true and decays the freshly-rolled value by a tier before anyone
        # ever sees it. `clock_seconds` (match-clock seconds this agent
        # actually enters play - 0.0 at kickoff, the real clock for a
        # mid-match substitute) anchors the decay window to when the roll
        # should actually start aging, not always to kickoff.
        return cls(
            player=player,
            position=position,
            team_side=team_side,
            x=x,
            y=y,
            max_speed_ms=derive_max_speed_ms(player),
            lane_offset=LANE_OFFSET_BY_POSITION.get(position.value, 0.0),
            depth_offset=DEPTH_OFFSET_BY_POSITION.get(position.value, 0.0),
            form_level=form_level,
            momentum_level=momentum_level,
            momentum_decay_at_s=clock_seconds + MOMENTUM_DECAY_WINDOW_S,
        )

    def pos(self) -> Tuple[float, float]:
        return (self.x, self.y)

    def effective_max_speed_ms(self) -> float:
        """Max speed scaled down by fatigue - simple Phase 2 placeholder.

        A fully gassed player (stamina=0) still moves at 70% of top speed
        rather than stopping dead; real fatigue-vs-performance curves are a
        later calibration concern (Phase 8).
        """
        stamina_factor = STAMINA_SPEED_FLOOR_FACTOR + STAMINA_SPEED_FACTOR_SPAN * max(
            0.0, min(100.0, self.stamina)
        ) / 100.0
        return self.max_speed_ms * stamina_factor
