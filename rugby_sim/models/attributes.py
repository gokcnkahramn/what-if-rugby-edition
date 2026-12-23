"""Player attribute model.

All attributes are on a 1-100 scale, roughly comparable to a FIFA/NFL-style
rating so that custom and historical players can be scouted consistently.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, fields

_BARE_DEFAULT = {"versatility": 40}
_DEFAULT_VALUE = 50


@dataclass
class Attributes:
    # Physical
    pace: int = 50
    acceleration: int = 50
    strength: int = 50
    fitness: int = 50
    agility: int = 50

    # Contact / defense
    tackling: int = 50
    tackle_technique: int = 50
    aerial: int = 50  # high-ball / restart contests

    # Set piece
    scrummaging: int = 50
    lineout_jumping: int = 50
    lineout_throwing: int = 50

    # Skill
    handling: int = 50
    passing: int = 50
    offload: int = 50
    footwork: int = 50
    kicking_game: int = 50  # tactical / territorial kicking
    goal_kicking: int = 50
    place_kicking_range: int = 50

    # Mental
    game_intelligence: int = 50
    positioning: int = 50
    leadership: int = 50
    discipline: int = 50  # lower -> more prone to penalties/cards
    composure: int = 50

    # Versatility: how well the player adapts when played out of position.
    # 100 = seamless adaptation, 0 = relies entirely on natural position.
    versatility: int = 40

    def clamp(self) -> "Attributes":
        """Return a copy with all values clamped to [1, 100]."""
        data = {}
        for f in fields(self):
            v = getattr(self, f.name)
            data[f.name] = max(1, min(100, int(v)))
        return Attributes(**data)

    def as_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: dict) -> "Attributes":
        known = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered).clamp()

    def fill_missing_from_overall(
        self, overall: int, seed_key: str, damping: float = 1.0
    ) -> "Attributes":
        """Any field still sitting at this dataclass's bare, never-set
        default (50, or 40 for `versatility`) is backfilled from a known
        `overall` rating instead of silently staying a flat, artificial
        default - a data source that only populates some fields (a hand-
        curated Hall-of-Fame entry, a single-scalar EA rating, a generic
        position archetype) should not leave the rest at a value that was
        never actually sourced or decided, especially for consumers (like
        the spatial engine) that read individual fields directly rather
        than an aggregated rating.

        `damping` (1.0 = old behaviour, fill straight at `overall`; 0.0 =
        no backfill at all, stays at the bare default) blends the fill
        target toward the bare default instead of `overall` itself:
        `target = bare_default + damping * (overall - bare_default)`. This
        exists because filling EVERY unset field at the full `overall`
        value - even when `overall` itself is a sensibly-diluted,
        position-weighted rating rather than a cherry-picked strength -
        still makes a player uniformly that strong across 10+ fields that
        were never actually scouted, which empirically overcorrects (see
        `legends.py`'s `_backfill_from_known_rating` docstring: an
        undamped full-`overall` fill flipped the Legends-vs-Dream-Team
        spatial blowout to the opposite extreme, ~92-173). A damped fill
        keeps a real player's believable unevenness - most unscouted
        fields realistically sit closer to average than to a star's peak
        rating - while still closing most of the flat-50 gap that
        confuses consumers reading individual fields in isolation. The
        per-field jitter range scales down with `damping` too (so a small
        damping doesn't get swamped by a fixed +/-7 noise term), and
        remains deterministic per (seed_key, field name) via a hashed
        local RNG - never Python's global random state - so the SAME
        player/field always derives the SAME value given the same inputs
        (this project's determinism convention). This is an ESTIMATE, not
        sourced data - callers should keep their own provenance notes
        honest about it.
        """
        data = self.as_dict()
        jitter_span = max(1, round(7 * damping))
        for name, value in data.items():
            bare = _BARE_DEFAULT.get(name, _DEFAULT_VALUE)
            if value != bare:
                continue  # already has a real, sourced (or deliberately set) value
            digest = hashlib.sha256(f"{seed_key}:{name}".encode("utf-8")).hexdigest()
            jitter = random.Random(int(digest[:16], 16)).randint(-jitter_span, jitter_span)
            target = bare + damping * (overall - bare)
            data[name] = round(target) + jitter
        return Attributes.from_dict(data)
