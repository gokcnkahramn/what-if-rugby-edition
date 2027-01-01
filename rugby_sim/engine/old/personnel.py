"""Who is on the field in a match of the Old Engine: replacements, swaps and
injuries.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence

from ...models.player import Player
from ...models.position import Position
from ...models.team import SquadSlot, Team
from ..results import MatchResult
from ..rules.injuries import roll_injury, who_gets_hurt
from ..rules.match_day import MATCH_MINUTES, MAX_SUBSTITUTIONS
from ..rules.replacements import Coach, PlannedChange


P_INJURY_PER_DRIVE = 0.012
# How much more of them an exhausted side has.
INJURY_FATIGUE_MULTIPLIER = 1.5
# No side gets smaller than this by injuries.
FEWEST_ON_THE_FIELD = 10


class Personnel:
    """Part of `MatchEngine`: the players on the field and on the bench."""

    def _set_up_personnel(self, managed: Iterable[str]) -> None:
        self._active: Dict[str, Dict[Position, SquadSlot]] = {}
        self._bench: Dict[str, List[Player]] = {}
        self._coaches: Dict[str, Coach] = {}
        self._subs_used: Dict[str, int] = {self.home.name: 0, self.away.name: 0}
        self._decision_teams = set(managed)
        # True when the manager has left: his team decides and changes by itself.
        self.assistant_in_charge = False

    def active_lineup(self, team: Team) -> Dict[Position, SquadSlot]:
        """The team as it is now, for showing it. Includes who is off the
        field without a replacement (`is_off_field`)."""
        off = {position: slot for position, (slot, _) in self._off_field[team.name].items()}
        return {**self._active.get(team.name, {}), **off}

    def is_off_field(self, team: Team, position: Position) -> bool:
        """After a card, or hurt with nobody left on the bench."""
        return position in self._off_field[team.name]

    def back_at(self, team: Team, position: Position) -> Optional[float]:
        """The minute at which he may return: infinity for never, None if he is on the
        field."""
        return self._off_field[team.name].get(position, (None, None))[1]

    def bench_for(self, team: Team) -> List[Player]:
        return list(self._bench.get(team.name, []))

    def subs_used(self, team: Team) -> int:
        """How many of its `MAX_SUBSTITUTIONS` a team has made."""
        return self._subs_used[team.name]

    def apply_substitution(self, team: Team, position: Position, bench_player: Optional[Player] = None,
                            count_as_substitution: bool = True) -> bool:
        """The manager brings somebody on: `bench_player`, or whoever suits the
        position best. False if that isn't possible.

        `count_as_substitution`: False before kick-off, when a change is team
        selection and costs none of the replacements."""
        bench = self._bench.get(team.name)
        if not bench or (count_as_substitution and self._subs_used[team.name] >= MAX_SUBSTITUTIONS):
            return False
        if self.is_off_field(team, position):
            return False
        if bench_player is not None:
            if bench_player not in bench:
                return False
            replacement = bench_player
        else:
            replacement = max(bench, key=lambda p: p.rating_at(position))
        outgoing = self._active[team.name].get(position)
        bench.remove(replacement)
        if count_as_substitution:
            self._subs_used[team.name] += 1
        self._active[team.name][position] = SquadSlot(position=position, player=replacement)
        # Changing the line-up before kickoff is no event of the match.
        if count_as_substitution and self.result is not None:
            self.result.stats[team.name].substitutions += 1
            self._tell("substitution", team, replacement, position=position.value,
                       going_off=outgoing.player.name if outgoing else "(empty slot)")
        return True

    def plan_changes(self, team: Team, changes: Sequence[PlannedChange]) -> None:
        """The manager's plan, instead of the one he had before. The seats are those of the
        bench at kick-off."""
        self._coaches[team.name].plan(changes)

    def swap_positions(self, team: Team, position_a: Position, position_b: Position) -> bool:
        """Two players on the field change places. That costs no replacement. False
        if there is nobody in one of the positions."""
        if position_a == position_b:
            return False
        active = self._active.get(team.name, {})
        slot_a = active.get(position_a)
        slot_b = active.get(position_b)
        if slot_a is None or slot_b is None:
            return False
        player_a, player_b = slot_a.player, slot_b.player
        active[position_a] = SquadSlot(position=position_a, player=player_b)
        active[position_b] = SquadSlot(position=position_b, player=player_a)
        if self.result is not None:
            self._tell("swap", team, player_a, position=position_a.value, partner=player_b.name, to=position_b.value)
        return True

    def _maybe_personnel_change(self, minute: int, result: MatchResult) -> None:
        """After each drive: an injury, or fresh legs if the coach wants them."""
        for team in (self.home, self.away):
            if self.rng.random() < P_INJURY_PER_DRIVE * (1.0 + self._team_fatigue_factor(team) * INJURY_FATIGUE_MULTIPLIER):
                self._apply_injury(team, minute, result)
            else:
                self._bring_on_fresh_legs(team, minute, result)

    def _apply_injury(self, team: Team, minute: int, result: MatchResult) -> None:
        slots = list(self._active[team.name].items())
        if len(slots) <= FEWEST_ON_THE_FIELD:
            return
        position, slot = slots[who_gets_hurt([self.condition_for(slot.player) for _, slot in slots], self.rng)]
        injured, injury = slot.player, roll_injury(self.rng)
        result.stats[team.name].injuries += 1
        result.injured_players.append((team.name, injured))
        result.injury_details.append({
            "minute": minute, "team": team.name, "player": injured.name, "position": position.value, **injury._asdict(),
        })

        bench = self._bench[team.name]
        if bench and self._subs_used[team.name] < MAX_SUBSTITUTIONS:
            replacement = max(bench, key=lambda p: p.rating_at(position))
            self._replace(team, position, replacement, result)
            self._tell("injury", team, injured, position=position.value, injury=injury.type, coming_on=replacement.name)
        else:
            # Nobody left to come on: a player short for the rest of the match, as after a red card.
            self._carded[team.name].append(MATCH_MINUTES)
            self._sent_off_positions[team.name].append(position)
            self._leaves_the_field(team, position)
            self._tell("injury_without_cover", team, injured, position=position.value, injury=injury.type)

    def _replace(self, team: Team, position: Position, replacement: Player, result: MatchResult) -> None:
        """Uses up one of the replacements of the match."""
        self._bench[team.name].remove(replacement)
        self._subs_used[team.name] += 1
        self._active[team.name][position] = SquadSlot(position=position, player=replacement)
        result.stats[team.name].substitutions += 1

    def _bring_on_fresh_legs(self, team: Team, minute: int, result: MatchResult) -> None:
        bench, active = self._bench[team.name], self._active[team.name]
        is_managed = team.name in self._decision_teams and not self.assistant_in_charge
        while self._subs_used[team.name] < MAX_SUBSTITUTIONS:
            change = self._coaches[team.name].due(minute, bench, {
                position: (slot.player, self._form_adjusted(slot.player, slot.fit_rating) * self._stamina_factor(slot.player))
                for position, slot in active.items()
            }, is_managed)
            if change is None:
                return
            position, replacement = change
            outgoing = active[position].player
            self._replace(team, position, replacement, result)
            self._tell("substitution", team, replacement, position=position.value, going_off=outgoing.name)
