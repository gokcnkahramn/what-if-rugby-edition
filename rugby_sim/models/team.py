from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Dict, List, Optional

from .player import Player
from .position import Position, JERSEY_NUMBER


@dataclass(frozen=True)
class SquadSlot:
    """One shirt in the matchday 23: a position mapped to the player chosen
    for it. This is where the user builds the 'what if' lineup.

    A slot never changes: a substitution or a swap makes a new one. That is
    why the ratings below are worked out once, a match asks for them tens of
    thousands of times."""
    position: Position
    player: Player

    @property
    def jersey(self) -> int:
        return JERSEY_NUMBER.get(self.position, 0)

    @cached_property
    def fit_rating(self) -> float:
        return self.player.rating_at(self.position)

    @cached_property
    def sub_ratings(self) -> Dict[str, float]:
        """What this player brings per category, playing in this shirt."""
        return self.player.sub_ratings(self.position)

    def __repr__(self) -> str:
        return f"#{self.jersey} {self.position.value}: {self.player.name} (fit {self.fit_rating})"


@dataclass
class Lineup:
    """A full matchday squad: 15 starters + up to 8 replacements (6-2 or 5-3
    splits are both fine, bench slots don't need a fixed position)."""
    starters: Dict[Position, SquadSlot] = field(default_factory=dict)
    bench: List[Player] = field(default_factory=list)
    captain: Optional[Player] = None

    def set_starter(self, position: Position, player: Player) -> None:
        self.starters[position] = SquadSlot(position=position, player=player)

    def add_bench(self, player: Player) -> None:
        if len(self.bench) >= 8:
            raise ValueError("Bench is already full (8 replacements max).")
        self.bench.append(player)

    def matchday_squad(self) -> List[Player]:
        """Everyone named for the match: the starters, then the bench."""
        return [slot.player for slot in self.starters.values()] + list(self.bench)

    def validate(self) -> List[str]:
        """Return a list of problems (empty = fully legal matchday squad)."""
        problems = []
        missing = [p for p in Position if p not in self.starters]
        if missing:
            problems.append(
                "Missing starters for: " + ", ".join(p.value for p in missing)
            )
        named = {}
        for slot in self.starters.values():
            named.setdefault(slot.player.name, []).append(slot.position.value)
        for player in self.bench:
            named.setdefault(player.name, []).append("bench")
        for name, positions in named.items():
            if len(positions) > 1:
                problems.append(f"{name} is named in multiple positions: {positions}")
        if self.captain is None:
            problems.append("No captain assigned.")
        return problems

    def squad_quality_score(self) -> float:
        """How good the fifteen are on paper, 0 to 100, each in the position he plays.
        What a team has really achieved is in `tournament/rankings.py`."""
        slots = list(self.starters.values())
        if not slots:
            return 0.0
        return sum(slot.fit_rating for slot in slots) / len(slots)

    def pretty_print(self) -> str:
        lines = []
        for pos in Position:
            slot = self.starters.get(pos)
            if slot:
                lines.append(repr(slot))
            else:
                lines.append(f"#{JERSEY_NUMBER[pos]} {pos.value}: -- EMPTY --")
        if self.bench:
            lines.append("Bench: " + ", ".join(p.name for p in self.bench))
        if self.captain:
            lines.append(f"Captain: {self.captain.name}")
        return "\n".join(lines)


@dataclass
class Team:
    name: str
    short_code: str
    lineup: Lineup = field(default_factory=Lineup)

    def __repr__(self) -> str:
        return f"<Team {self.name} ({self.short_code})>"
