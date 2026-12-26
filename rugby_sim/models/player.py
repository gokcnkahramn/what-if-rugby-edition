from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .attributes import Attributes
from .position import Position, POSITION_PROFILES


@dataclass
class Player:
    name: str
    nation: str
    natural_position: Position
    attributes: Attributes = field(default_factory=Attributes)
    era: Optional[str] = None  # e.g. "1997" or "2008" for historical snapshots
    notes: str = ""
    data_source: str = "manual"  # "rugbydata" | "wikipedia" | "manual" (provenance)
    caps: Optional[int] = None  # real international caps, when known (historical/Wikipedia pulls)
    # Season-mode club transfer window (see `tournament/transfers.py`): both
    # None for a non-club player (nations have no contracts/salaries).
    # `contract_years_left`: 0 means free agent, 1-3 means under contract.
    contract_years_left: Optional[int] = None
    salary: Optional[float] = None  # club's own league currency, heuristic (see transfers.py)
    # Premiership-only real mechanic: this player's salary is excluded from
    # their squad's salary cap entirely (real PRL "Marquee Player" rule) - an
    # explicit user/AI choice, never automatic (see `transfers.effective_cap_spent`).
    is_marquee: bool = False
    # Real current CLUB, when actually known (confirmed live: a national
    # team's own Wikipedia "Current squad" template has a `club=` field
    # alongside each player's name/position - see `wikipedia_squad.py`).
    # `nation` already does double duty as "whichever squad this Player was
    # drafted from" for a domestic CLUB pool (see `club_pool_builder.py`'s
    # own "club identity carried in `nation`" note) - `club` is for the
    # OTHER, more common case: a NATIONAL-team player whose real current
    # club is also known, so a display (e.g. Player of the Match) can show
    # both instead of only ever one. None whenever this wasn't captured -
    # never guessed/invented.
    club: Optional[str] = None
    # This player's REAL nationality (a rugby-union flag code, e.g. "ENG"/
    # "FRA"/"RSA"), for CLUB-pool players specifically - distinct from
    # `nation` above, which for a club-pool player already holds the CLUB's
    # own name, not a country (see `club_pool_builder.py`'s own note on
    # that). Sourced from that player's own club's current Wikipedia squad
    # listing (`{{RU squad player|NAT|...}}}` - the same flag convention
    # `uncapped_pool.py` already reads elsewhere in this project), matched
    # by name (`club_pool_builder._club_squad_nationalities`/`_match_real_nation`)
    # - `None` whenever that player couldn't be confidently matched to a row
    # on their club's squad page (a real, disclosed gap - never guessed;
    # confirmed live match rate ~76-84% for Premiership/Top 14/URC/Currie
    # Cup, 0% for Japan Rugby League One). Exists so Season mode's
    # cross-league transfer quotas (`tournament/transfers.py`'s
    # `FOREIGN_LIMIT_BY_HOME_FLAG`) can apply real nationality-based rules
    # without repurposing `nation`'s existing club-identity meaning, which
    # several frontend screens already display as-is.
    real_nation: Optional[str] = None

    def rating_at(self, position: Position) -> float:
        """0-100 'fit' rating for playing this player at `position`.

        The weighted attribute score is the baseline. If the position is not
        the player's natural one, we apply a penalty scaled by how different
        the position is and softened by the player's versatility - this is
        what lets a "what if Lomu plays fullback" experiment feel earned
        rather than just free-rolled.
        """
        profile = POSITION_PROFILES[position]
        total_weight = sum(profile.values())
        attrs = self.attributes.as_dict()
        raw = sum(attrs.get(attr, 50) * w for attr, w in profile.items())
        base_score = raw / total_weight if total_weight else 50.0

        if position == self.natural_position:
            return round(min(100.0, base_score), 1)

        penalty_factor = self._out_of_position_penalty(position)
        adjusted = base_score * penalty_factor
        return round(max(1.0, min(100.0, adjusted)), 1)

    def _out_of_position_penalty(self, position: Position) -> float:
        """Multiplier in (0, 1] applied when playing out of position."""
        from .position import FORWARDS, BACKS

        same_unit = (
            (position in FORWARDS) == (self.natural_position in FORWARDS)
        )
        # Baseline unfamiliarity penalty: harsher crossing forward/back line.
        base_penalty = 0.90 if same_unit else 0.72

        versatility_bonus = (self.attributes.versatility - 50) / 100 * 0.25
        factor = base_penalty + versatility_bonus
        return max(0.4, min(1.0, factor))

    def sub_ratings(self, position: Position) -> dict:
        """Per-category contribution, used by the match engine."""
        attrs = self.attributes
        fit = self.rating_at(position) / 100
        return {
            "scrum": attrs.scrummaging * fit,
            "lineout": attrs.lineout_jumping * fit,
            "lineout_throw": attrs.lineout_throwing * fit,
            "tackling": attrs.tackling * fit,
            "attack": (attrs.pace + attrs.footwork + attrs.offload) / 3 * fit,
            "kicking": attrs.kicking_game * fit,
            "goal_kicking": attrs.goal_kicking * fit,
            "handling": attrs.handling * fit,
            "discipline": attrs.discipline,
            "aerial": attrs.aerial * fit,
            # Added when a real bug was found (match-engine-depth Phase 12):
            # `MatchEngine._resolve_drive`'s breakdown-turnover formula has
            # read "tackle_technique" via this same dict since it was
            # written (see `MATCH_ENGINE_MODEL.md`), but this key never
            # existed here - every lookup silently fell back to the
            # generic default (50) for every player, so the formula's
            # "defense's tackle_technique" term never actually varied with
            # real player attributes at all. "positioning" is added at the
            # same time for the new defensive-organization feature
            # (`_defensive_style`), which needs it for the same reason.
            "tackle_technique": attrs.tackle_technique * fit,
            "positioning": attrs.positioning * fit,
        }

    def __repr__(self) -> str:
        era = f" '{self.era}" if self.era else ""
        return f"<Player {self.name}{era} ({self.nation}) nat={self.natural_position.value}>"
