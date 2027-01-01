"""One phase of a possession of the Old Engine."""

from __future__ import annotations

from ...models.position import Position
from ...models.team import SquadSlot, Team
from .drives import Drive

# With a penalty coming, the attack plays on for so many phases. It is over
# when the other side gets the ball; whoever keeps it has had the advantage.
ADVANTAGE_WINDOW_PHASES = 2

# Of the balls that go forward: how many are passes, and after how many the
# other side has the ball already and plays on. The rest means a scrum.
FORWARD_PASS, PLAYED_ON = 0.15, 0.20


class Phases:
    """Part of `MatchEngine`: what happens in a single phase."""

    def _resolve_phase(self, drive: Drive, number: int) -> str:
        """Returns "continue" as long as the attack has the ball, otherwise
        how the possession ended."""
        attacking, defending = drive.attacking, drive.defending
        self._advance_zone(attacking, defending, drive.edge)
        self._advance_side()
        zone = self._zone_relative_to(attacking)
        try_chance = self._try_chance(defending, drive.edge, number, zone)

        def goes_over(*how) -> str:
            self._score_try(attacking, *how)
            return "try"

        ways_to_end = [
            (try_chance, lambda _: goes_over()),
            *((b.chance, lambda _, b=b: goes_over(b.scorer, b.told_as, b.kicker))
              for b in self._individual_breaks(attacking, defending, zone)),
            (self._drop_goal_chance(attacking, zone), lambda how: self._drop_goal(attacking, how)),
            (drive.penalty_by_defence, lambda _: self._advantage(drive, try_chance)),
            (drive.fetcher, lambda _: self._ball_stolen(drive, self._active[defending.name][Position.OPENSIDE_FLANKER])),
            (drive.ruck_lost, lambda _: self._ball_stolen(drive, self.rng.choices(*self._shares_of(defending, "turnovers_won"))[0])),
            (drive.penalty_by_attack, lambda _: self._penalty(defending, attacking, "attack")),
            (self._error_chance(drive), lambda how: self._handling_error(attacking, defending, how)),
        ]
        roll = self.rng.random()
        for chance, happens in ways_to_end:
            if roll < chance:
                return happens(roll / chance)
            roll -= chance

        kick = self._kick_for_territory(attacking, defending, zone)
        if kick is not None:
            return kick
        # No line of commentary, but a phase for the statistics.
        self._credit_phase_continue(attacking, defending, drive.edge)
        return "continue"

    def _error_chance(self, drive: Drive) -> float:
        chance = self._clamp(0.16 - (drive.handling - 60) / 1000, 0.04, 0.35)
        return self._clamp(chance + 0.05, 0.04, 0.45) if self.weather == "wet" else chance

    def _penalty(self, awarded: Team, against: Team, committed_in: str) -> str:
        self._score_penalty_chance(awarded, against, committed_in)
        return "penalty"

    def _advantage(self, drive: Drive, try_chance: float) -> str:
        """The defence gives a penalty away, but the attack goes on first."""
        attacking, defending = drive.attacking, drive.defending
        for _ in range(ADVANTAGE_WINDOW_PHASES):
            if self.rng.random() < try_chance:
                self._score_try(attacking, told_as="try_advantage")
                return "try"
            if self.rng.random() < drive.ruck_lost + drive.fetcher + drive.penalty_by_attack:
                return self._penalty(attacking, defending, "defence")
        last = self.result.events[-1] if self.result.events else None
        if last is None or (last.kind, last.minute) != ("advantage", self._minute):  # once in a drive
            self._tell("advantage", attacking)
        return "continue"

    def _ball_stolen(self, drive: Drive, thief: SquadSlot) -> str:
        """The defence takes the ball away at a ruck."""
        player = thief.player
        self._lose_the_ruck(drive.attacking, drive.defending, drive.edge, player)
        self._apply_phase_involvement_stamina(player)
        self._bump_player_momentum(player, +1)
        self._record_defensive_intervention(drive.defending, self._zone_relative_to(drive.attacking))
        self._tell("jackal", drive.defending, player)
        return "turnover"

    def _handling_error(self, attacking: Team, defending: Team, how: float) -> str:
        """The ball goes forward. `how`, 0 to 1, says in which way."""
        kind = "forward_pass" if how < FORWARD_PASS else "loose_ball" if how < FORWARD_PASS + PLAYED_ON else "knock_on"
        player = self._worker(attacking, "passes" if kind == "forward_pass" else "knock_ons").player
        self._lose_the_ball(attacking, defending, dropped_by=player)
        self._tell(kind, attacking, player)
        return "loose_ball" if kind == "loose_ball" else "error"
