from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CommentaryEvent:
    minute: int
    team: str
    text: str
    score_home: int
    score_away: int
    # Which zone the ball was in when this event happened - "home_tryline"/
    # "home_22"/"midfield"/"away_22"/"away_tryline" (see `match_engine.Zone`)
    # - real, simulated-state-derived, not fabricated after the fact.
    # `None` only for a `CommentaryEvent` built before the zone model
    # existed (there are none left in this codebase) or by some future
    # caller that genuinely doesn't track it.
    zone: Optional[str] = None
    # Which side of the pitch play was notionally on - "left"/"middle"/
    # "right" (see `match_engine.Side`) - same real, derived-not-fabricated
    # convention as `zone`. Used by the frontend's pitch-diagram
    # visualization to place wingers plausibly.
    side: Optional[str] = None
    # Frontend pitch-visualization follow-up: each side's REAL, live
    # [-1, 1] tactical tendency at the exact moment this event happened -
    # `_attack_shape_tendency`/`_defensive_style`/`_kick_tendency`, same
    # values the engine's own probability formulas already read (either
    # attribute-derived from the current lineup, or a manager's own chosen
    # override - see `MatchEngine.update_tactics`). Captured per-event
    # (not just once per match) because a manager can change a team's
    # tactics mid-match - a snapshot frozen at kickoff would silently go
    # stale the moment that happens. Used by the frontend to shape the 2D
    # formation diagram around each team's REAL chosen/derived identity
    # instead of one fixed generic shape - never fabricated, a direct
    # read of the same live state the engine itself just acted on.
    home_attack_shape: Optional[float] = None
    home_defensive_style: Optional[float] = None
    home_kick_tendency: Optional[float] = None
    away_attack_shape: Optional[float] = None
    away_defensive_style: Optional[float] = None
    away_kick_tendency: Optional[float] = None
    # Real, already-simulated per-phase detail for the drive that ended in
    # this event (see `MatchEngine._resolve_phase`/`_drive_phases`) - one
    # dict per "continue"/"turnover" phase that happened BEFORE this
    # drive's decisive outcome, in order. Pure observability: every field
    # here (carrier/tackler name+position, metres, zone/side at that
    # phase, a `kind` tag) is a direct read of a value the engine already
    # computed for its own stats/commentary - no new roll, no new
    # probability, added purely so a frontend can animate the real
    # phase-by-phase passing/contact that already happens inside a drive,
    # not just its final outcome. Empty for a drive with zero completed
    # phases (e.g. an immediate scrum/lineout/card outcome).
    phases: List[Dict[str, Any]] = field(default_factory=list)

    def __str__(self) -> str:
        return f"[{self.minute:>2}'] {self.text}  ({self.score_home}-{self.score_away})"
