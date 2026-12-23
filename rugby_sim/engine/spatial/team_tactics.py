"""Tactical-stance system - Phase 2 placeholder, extended Phase 7.

Mirrors `match_engine.py`'s own real 3-axis tactics system (`TACTIC_CHOICES`:
attack_shape/defensive_style/kick_tendency, each resolved to a [-1,1] float,
plus `KICK_STYLE_CHOICES` and a "favored player" weight boost) rather than
inventing a new tactics vocabulary - same labels, same axis meaning, applied
to this engine's own per-tick decision points (`utility_ai.py`'s lane
width/press depth, `passing.py`'s target bias, `kicking.py`'s kick
frequency) instead of `match_engine.py`'s own team-rating formulas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

# Identical axis/choice labels and values to match_engine.py's TACTIC_CHOICES -
# a chosen value REPLACES this engine's own attribute-derived default for
# that axis, same "explicit choice overrides derived behaviour" semantics.
TACTIC_CHOICES: Dict[str, Dict[str, float]] = {
    "attack_shape": {"forward_heavy": 0.8, "balanced": 0.0, "backs_heavy": -0.8},
    "defensive_style": {"blitz": 0.8, "balanced": 0.0, "drift": -0.8},
    "kick_tendency": {"kick_heavy": 0.8, "balanced": 0.0, "ball_in_hand": -0.8},
}

# Same kick-type label set as match_engine.py's KICK_STYLE_CHOICES. NOTE: this
# engine's `kicking.py` only implements ONE kick type (a territorial box/
# clearance kick) - there is no per-style kick selection to boost here, unlike
# the team-level engine's multi-type kick model. The label is still accepted
# and stored (so a future kick-type expansion has a slot to read from without
# another plumbing pass), but today only `kick_tendency` has a real effect
# (via `kicking.py`'s `should_consider_kick` frequency scaling).
KICK_STYLE_CHOICES = ("grubber", "chip", "cross_field", "box_kick")

# Comparable in spirit to match_engine.py's FAVORED_PLAYER_WEIGHT_BOOST (a
# bounded, additive nudge, not a guarantee) - applied in `passing.py`'s
# pass-target scoring when the named player is a legal candidate.
FAVORED_PLAYER_SCORE_BONUS = 6.0


@dataclass
class TacticalStance:
    name: str = "balanced"
    attacking_width: float = 1.0  # multiplier on how wide backs spread off the carrier
    defensive_line_depth_m: float = 8.0  # how far defenders sit off their own try line when not pressing

    # Phase 7: the real 3-axis system, each already resolved to its [-1,1]
    # float (see `TACTIC_CHOICES`) rather than stored as a label - decision
    # points read the float directly, same as `match_engine.py`'s own
    # resolved-axis reads.
    attack_shape: float = 0.0
    defensive_style: float = 0.0
    kick_tendency: float = 0.0
    kick_style: str = "auto"
    favored_player: Optional[str] = None  # a player's name, or None


def default_stance() -> TacticalStance:
    return TacticalStance()


def build_stance(choices: Optional[Dict[str, Optional[str]]] = None) -> TacticalStance:
    """Build a `TacticalStance` from a `match_engine.py`-shaped choices dict,
    e.g. `{"attack_shape": "forward_heavy", "kick_style": "box_kick",
    "favored_player": "J. Smith"}`. Unset/unknown axes keep the neutral 0.0
    default (equivalent to match_engine.py's "leave the axis unset" case -
    this engine has no attribute-derived per-axis default to fall back to,
    so "unset" and "balanced" both mean 0.0 here)."""
    stance = default_stance()
    if not choices:
        return stance
    for axis, choice_map in TACTIC_CHOICES.items():
        choice = choices.get(axis)
        if choice in choice_map:
            setattr(stance, axis, choice_map[choice])
    kick_style = choices.get("kick_style")
    if kick_style in KICK_STYLE_CHOICES:
        stance.kick_style = kick_style
    favored = choices.get("favored_player")
    if favored:
        stance.favored_player = favored
    return stance


def stance_dict(stance: TacticalStance) -> dict:
    return dict(stance.__dict__)
