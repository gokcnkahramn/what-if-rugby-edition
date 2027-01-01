"""Who did what: the statistics the Old Engine writes down while it plays."""

from __future__ import annotations

import math
from typing import Dict, List, NamedTuple, Optional, Tuple

from ...models.player import Player
from ...models.position import FORWARDS, Position
from ...models.team import SquadSlot, Team
from ..results import PlayerMatchStats
from ..rules.match_rating import ORDINARY
from ..rules.tactics import FAVORED_PLAYER_BOOST
from ..rules.workload import WORKLOAD, whole_side

# Per carry in a real match: tacklers who bring the carrier down (two of them
# often share a tackle), rucks that follow, passes before it.
TACKLES_PER_CARRY = whole_side("tackles_made") / whole_side("carries")
RUCKS_PER_CARRY = 0.77
# The sides measured play a little more through their backs than most: a
# neutral one passes less than they do.
PASSES_PER_CARRY = 0.9 * whole_side("passes") / whole_side("carries")
# How far a plan that goes through the forwards or the backs moves the passes,
# and how much more or less those players carry the ball.
SHAPE_MOVES_PASSES = 0.35
SHAPE_MOVES_CARRIES = 0.45
# A carry that beats somebody makes this many times the metres of one that doesn't.
BEATEN_GOES_FURTHER = 3.4
# What a side much better in attack than the other in defence gains by it.
EDGE_BEATS, EDGE_METRES = 0.6, 0.35

# What makes a player do more of something than his opposite number (a negative
# power: less), and how much it counts.
_BY_ABILITY: Dict[str, Tuple[Tuple[str, ...], float]] = {
    "carries": (("strength", "pace"), 1.0),
    "passes": (("passing",), 0.5),
    "kicks": (("kicking_game",), 1.5),
    "tackles_made": (("tackling", "fitness"), 1.0),
    "tackles_missed": (("tackling", "tackle_technique"), -1.5),
    "turnovers_won": (("tackle_technique", "game_intelligence"), 1.5),
    "knock_ons": (("handling", "composure"), -1.0),
    "penalties_conceded": (("discipline",), -1.0),
    "tries": (("strength", "pace"), 1.0),
}
GOOD_DAY = 1.2  # and how much every step of form does (`rules/form.py`)

# Half of a prop's penalties are given away at scrums (`_culprit`).
_PROPS = (Position.LOOSEHEAD_PROP, Position.TIGHTHEAD_PROP)

# Fields that `TeamMatchStats` calls something else than `PlayerMatchStats`.
_TEAM_FIELD = {"knock_ons": "handling_errors", "kicks": "kicks_attempted"}


class Carry(NamedTuple):
    """One carry, for the commentary."""
    carrier: Player
    tackler: Optional[Player]
    missed_by: Optional[Player]
    metres: int


class BoxScore:
    """Part of `MatchEngine`: credits players and teams, and rates the players."""

    def match_rating_for(self, team: Team, player: Player) -> float:
        """How he has played so far, 1 to 10. Built from what he did in this
        match only, never from his abilities."""
        ps = self._player_stats.get((team.name, id(player)))
        return ps.rating10 if ps is not None else ORDINARY

    def _current_score_diff_for(self, team: Team) -> int:
        if self.result is None:
            return 0
        lead = self.result.score_home - self.result.score_away
        return lead if team is self.home else -lead

    def _sync_score_diff_to_player_stats(self) -> None:
        """Called with every change of the score."""
        lead = self._current_score_diff_for(self.home)
        for (team_name, _pid), ps in self._player_stats.items():
            ps.team_score_diff = lead if team_name == self.home.name else -lead

    def _credit(self, team: Team, player: Player, **increments) -> None:
        # Keyed by the team as well: two sides picked from the same pool can
        # both have the very same Player object.
        key = (team.name, id(player))
        ps = self._player_stats.get(key)
        if ps is None:
            ps = PlayerMatchStats(player=player, team=team.name, team_score_diff=self._current_score_diff_for(team))
            self._player_stats[key] = ps
        for field_name, amount in increments.items():
            setattr(ps, field_name, getattr(ps, field_name) + amount)

    def _note(self, team: Team, player: Player, **increments) -> None:
        """`_credit`, and the same for his team."""
        self._credit(team, player, **increments)
        stats = self.result.stats[team.name]
        for field_name, amount in increments.items():
            name = _TEAM_FIELD.get(field_name, field_name)
            setattr(stats, name, getattr(stats, name) + amount)

    def _note_minutes(self, minutes: int) -> None:
        for team in (self.home, self.away):
            for position, slot in self._active[team.name].items():
                self._credit(team, slot.player, minutes=minutes)
                self._player_stats[team.name, id(slot.player)].position = position

    def _compute_player_of_the_match(self) -> Optional[Player]:
        if not self._player_stats:
            return None
        return max(self._player_stats.values(), key=lambda ps: ps.rating10).player

    # -- who does it ----------------------------------------------------------

    def _worker(self, team: Team, statistic: str) -> SquadSlot:
        """Somebody on the field who does this, drawn by his position's share
        of it and by how good he is at it. Uses the dice of the routine play,
        so nothing that counts for the result may depend on it."""
        return self._routine_rng.choices(*self._shares_of(team, statistic))[0]

    def _shares_of(self, team: Team, statistic: str) -> Tuple[List[SquadSlot], List[float]]:
        """The players on the field and how often each of them does this."""
        key = (team.name, statistic)
        if key not in self._shares:
            slots = list(self._active[team.name].values())
            others = self._active[(self.away if team is self.home else self.home).name]
            shares = [_share(slot, others.get(slot.position), statistic, self.form_level_for(slot.player)) for slot in slots]
            if statistic in ("carries", "tries"):
                shares = [share * self._sees_more_ball(team, slot) for slot, share in zip(slots, shares)]
            self._shares[key] = slots, shares
        return self._shares[key]

    def _sees_more_ball(self, team: Team, slot: SquadSlot) -> float:
        """What the plan and the manager's favourite do to his share of it."""
        shape = self._attack_shape_tendency(team) * (1 if slot.position in FORWARDS else -1)
        favourite = slot.player.name == self._favored_players.get(team.name)
        return (1 + shape * SHAPE_MOVES_CARRIES) * (FAVORED_PLAYER_BOOST if favourite else 1)

    def _culprit(self, team: Team, committed_in: str) -> Player:
        """Who gives a penalty away: at a scrum mostly the weaker prop."""
        front_row = self._front_row(team) if committed_in == "scrum" else []
        if front_row:
            return front_row[-1] if self._routine_rng.random() < 0.7 else front_row[0]
        return self._worker(team, "penalties_conceded").player

    def _slot_of(self, team: Team, player: Optional[Player]) -> Optional[SquadSlot]:
        """Where he plays right now, None if he is not on the field."""
        return next((slot for slot in self._active[team.name].values() if slot.player is player), None)

    def _about(self, average: float) -> int:
        """One of the two whole numbers next to it, `average` on average."""
        return int(average) + (self._routine_rng.random() < average % 1)

    def _few_or_many(self, average: float) -> int:
        """Also `average` on average, but often nothing and now and then far
        more: passes in a row, phases in a row."""
        return int(self._routine_rng.expovariate(math.log(1 + 1 / average)))

    # -- one carry ------------------------------------------------------------

    def _carry(self, attacking: Team, defending: Team, edge: float, carrier: Optional[SquadSlot] = None,
               tackler: Optional[Player] = None, ends_in: str = "ruck") -> Carry:
        """The passes before a carry, the ground it makes and the tackles that
        stop it, all written down. `edge` is -1 to 1: how far the attack is
        better than the defence. It ends in a "ruck", a "ruck_lost" or a "try"."""
        rng = self._routine_rng
        carrier = carrier or self._worker(attacking, "carries")
        usual = WORKLOAD[carrier.position]
        beats = usual.defenders_beaten / usual.carries
        beaten = rng.random() < beats * (1 + edge * EDGE_BEATS)
        average = usual.metres_gained / usual.carries / (1 + beats * (BEATEN_GOES_FURTHER - 1))
        average *= (BEATEN_GOES_FURTHER if beaten else 1) * (1 + edge * EDGE_METRES)
        metres = self._about(rng.expovariate(1 / average))
        self._note(attacking, carrier.player, carries=1, metres_gained=metres, defenders_beaten=int(beaten))
        missed_by = self._worker(defending, "tackles_missed").player if beaten else None
        if missed_by:
            self._note(defending, missed_by, tackles_missed=1)

        tacklers = [] if ends_in == "try" else [
            self._worker(defending, "tackles_made").player for _ in range(self._about(TACKLES_PER_CARRY))
        ]
        if tackler and tacklers:
            tacklers[0] = tackler
        for player in tacklers:
            self._note(defending, player, tackles_made=1)

        shape = self._attack_shape_tendency(attacking)
        passes = self._few_or_many(PASSES_PER_CARRY * (1 - shape * SHAPE_MOVES_PASSES))
        for _ in range(passes):
            self._note(attacking, self._worker(attacking, "passes").player, passes=1)
        if ends_in == "ruck":
            self.result.stats[attacking.name].rucks_won += self._about(RUCKS_PER_CARRY)
        return Carry(carrier.player, tacklers[0] if tacklers else None, missed_by, metres)

    def _carry_over_the_line(self, team: Team, conceded: Team, scorer: Player) -> None:
        self._carry(team, conceded, 0.0, self._slot_of(team, scorer), ends_in="try")

    def _credit_phase_continue(self, attacking: Team, defending: Team, edge: float) -> None:
        """A phase of a drive after which the attack still has the ball. Who
        carries and tackles tires a little by it, so they are drawn with the
        match's own dice."""
        carrier = self.rng.choices(*self._shares_of(attacking, "carries"))[0]
        tackler = self.rng.choices(*self._shares_of(defending, "tackles_made"))[0].player
        self._apply_phase_involvement_stamina(carrier.player)
        self._apply_phase_involvement_stamina(tackler)
        self._carry(attacking, defending, edge, carrier, tackler)

    # -- the ball changes hands -----------------------------------------------

    def _lose_the_ball(self, side: Team, other: Team, dropped_by: Optional[Player] = None,
                       won_by: Optional[Player] = None) -> None:
        """A turnover, for the statistics."""
        if dropped_by is not None:
            self._note(side, dropped_by, knock_ons=1)
        if won_by is not None:
            self._credit(other, won_by, turnovers_won=1)
        self.result.stats[side.name].turnovers_conceded += 1
        self.result.stats[other.name].turnovers_won += 1

    def _lose_the_ruck(self, side: Team, other: Team, edge: float, winner: Player) -> None:
        """A carry after which `winner` takes the ball away."""
        self._carry(side, other, edge, ends_in="ruck_lost")
        self._lose_the_ball(side, other, won_by=winner)
        self.result.stats[side.name].rucks_lost += 1

    def _record_defensive_intervention(self, defending: Team, zone_rel: str) -> None:
        """See `MatchResult.defensive_zone_interventions`: only for a ball the
        defence really won, not for one the attack dropped."""
        team_zones = self.result.defensive_zone_interventions.setdefault(defending.name, {})
        team_zones[zone_rel] = team_zones.get(zone_rel, 0) + 1


def _share(slot: SquadSlot, opposite: Optional[SquadSlot], statistic: str, form: int) -> float:
    """How often he does it: like others in his position, more if he is better
    at it than his opposite number, and more on a good day."""
    abilities, power = _BY_ABILITY[statistic]
    usual = getattr(WORKLOAD[slot.position], statistic) + 0.01  # nobody never does it
    if statistic == "penalties_conceded" and slot.position in _PROPS:
        usual /= 2
    usual *= GOOD_DAY ** (form if power > 0 else -form)
    if opposite is None:
        return usual
    his, theirs = (sum(getattr(s.player.attributes, name) for name in abilities) for s in (slot, opposite))
    return usual * min(2.0, max(0.5, his / theirs)) ** power
