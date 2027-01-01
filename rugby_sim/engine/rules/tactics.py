"""What a manager can choose, before and during a match of either engine. When a
choice pays is in `matchups.py`.
"""

from __future__ import annotations

from typing import Dict

# Each axis goes from -1 to 1. "balanced" is a choice as well: what nobody
# chooses follows from the line-up (`matchups.natural_plan`).
TACTIC_CHOICES: Dict[str, Dict[str, float]] = {
    "attack_shape": {"forward_heavy": 0.8, "balanced": 0.0, "backs_heavy": -0.8},
    "defensive_style": {"blitz": 0.8, "balanced": 0.0, "drift": -0.8},
    "kick_tendency": {"kick_heavy": 0.8, "balanced": 0.0, "ball_in_hand": -0.8},
}

# The kick a manager likes best ("kick_style"): it is tried this many times as often
# as usual, and the others less. It takes the same players and the same room behind
# the defence as ever. For drop goals there is a rule of its own (`goal_kicks.py`).
KICK_STYLE_CHOICES = ("grubber", "chip", "cross_field", "box_kick", "drop_goal")
KICK_STYLE_BOOST, OTHER_KICKS = 1.6, 0.75

# The one player a manager wants to see on the ball: he carries it this many
# times as often as he would by himself, and scores more for it.
FAVORED_PLAYER_BOOST = 1.8

# What a side can do with a penalty. "posts" only within reach. "scrum" is in
# the laws for penalties (20.4), though no longer for free kicks.
PENALTY_CHOICES = ("posts", "touch", "quick_tap", "scrum")
