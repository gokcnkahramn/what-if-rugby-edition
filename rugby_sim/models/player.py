from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional, Tuple

from .attributes import Attributes
from .position import POSITION_PROFILES, Position, likeness


@lru_cache(maxsize=None)
def person_key(name: str) -> str:
    """The same text for every spelling of one name: no accents, capitals,
    spaces or punctuation ("Tu'ipulotu" and "Tuipulotu" are one person)."""
    plain = unicodedata.normalize("NFKD", name).casefold()
    return "".join(ch for ch in plain if ch.isalnum())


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
    # His contract in a season with a club (`career/`): None outside of one, nations have no
    # contracts. He is free to go when no years are left. Pounds a year.
    contract_years_left: Optional[int] = None
    salary: Optional[float] = None
    # One player of a Premiership club is paid outside the salary cap (a real rule).
    is_marquee: bool = False
    # The day he played for this club for the last time ("20240608"), as far as the data goes.
    last_match: str = ""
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
    # Of a club player, whose `nation` is his club: the country he plays for, like "ENG", from
    # his club's Wikipedia page or `data/birth_dates`. None if neither has it.
    real_nation: Optional[str] = None
    # The country his club plays in, in the real data and not in a game.
    club_country: Optional[str] = None
    # Other positions he is just as much at home in, from the matches he played
    # there or because his source doesn't tell a pair apart (both locks).
    also_plays: Tuple[Position, ...] = ()

    @property
    def key(self) -> str:
        """Who this is, no matter which object it is: a player read from file
        again after a restart, or listed twice in one squad, has the same
        key. Use it (together with the team name) for anything that has to
        outlive a single match."""
        return person_key(self.name)

    @property
    def counts_for(self) -> Optional[str]:
        """Of a club player: the country he isn't a foreigner in. If his own isn't known, the
        one where he really plays comes closest."""
        return self.real_nation or self.club_country

    @property
    def positions(self) -> Tuple[Position, ...]:
        """Where he is at home, his usual position first."""
        return (self.natural_position, *self.also_plays)

    @property
    def best_rating(self) -> float:
        """How good he is in his usual position."""
        return self.rating_at(self.natural_position)

    def rating_at(self, position: Position) -> float:
        """How well he would play there, 0-100: his abilities weighted by what
        the position asks for, less whatever he hasn't learned if he isn't at
        home there."""
        profile = POSITION_PROFILES[position]
        ability = sum(getattr(self.attributes, name) * weight for name, weight in profile.items()) / sum(profile.values())
        return round(max(1.0, min(100.0, ability * self.familiarity(position))), 1)

    def familiarity(self, position: Position) -> float:
        """1 where he is at home. Elsewhere a versatile player makes up for a
        part of what he hasn't learned."""
        if position in self.positions:
            return 1.0
        learned = max(likeness(own, position) for own in self.positions)
        return learned + (1 - learned) * self.attributes.versatility / 200

    def sub_ratings(self, position: Position) -> dict:
        """What he brings to each part of the game when he plays there. The match
        engines go by this."""
        attrs = self.attributes
        fit = self.rating_at(position) / 100
        return {
            "attack": (attrs.pace + attrs.footwork + attrs.offload) / 3 * fit,
            "handling": attrs.handling * fit,
            "tackling": attrs.tackling * fit,
            "tackle_technique": attrs.tackle_technique * fit,
            "kicking": attrs.kicking_game * fit,
            "aerial": attrs.aerial * fit,
            "scrum": attrs.scrummaging * fit,
            "lineout": attrs.lineout_jumping * fit,
            "discipline": attrs.discipline,
        }

    def __repr__(self) -> str:
        era = f" '{self.era}" if self.era else ""
        return f"<Player {self.name}{era} ({self.nation}) nat={self.natural_position.value}>"
