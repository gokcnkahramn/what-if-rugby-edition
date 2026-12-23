"""Per-player spatial agent - Phase 1 skeleton only (no AI decisions yet)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Tuple

from rugby_sim.models.player import Player
from rugby_sim.models.position import Position

from .constants import DEFAULT_MAX_SPEED_MS, MAX_MAX_SPEED_MS, MIN_MAX_SPEED_MS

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

    def is_active_at(self, clock_seconds: float) -> bool:
        if self.sent_off:
            return False
        if self.sin_bin_until is not None and clock_seconds < self.sin_bin_until:
            return False
        if self.sub_animation_until is not None and clock_seconds < self.sub_animation_until:
            return False
        if self.celebration_until is not None and clock_seconds < self.celebration_until:
            return False
        return True

    @classmethod
    def from_player(cls, player: Player, position: Position, team_side: str, x: float, y: float) -> "PlayerAgent":
        return cls(
            player=player,
            position=position,
            team_side=team_side,
            x=x,
            y=y,
            max_speed_ms=derive_max_speed_ms(player),
            lane_offset=LANE_OFFSET_BY_POSITION.get(position.value, 0.0),
            depth_offset=DEPTH_OFFSET_BY_POSITION.get(position.value, 0.0),
        )

    def pos(self) -> Tuple[float, float]:
        return (self.x, self.y)

    def effective_max_speed_ms(self) -> float:
        """Max speed scaled down by fatigue - simple Phase 2 placeholder.

        A fully gassed player (stamina=0) still moves at 70% of top speed
        rather than stopping dead; real fatigue-vs-performance curves are a
        later calibration concern (Phase 8).
        """
        stamina_factor = 0.7 + 0.3 * max(0.0, min(100.0, self.stamina)) / 100.0
        return self.max_speed_ms * stamina_factor
