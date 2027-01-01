"""Tries, kicks at goal and what a team does with a penalty in the Old Engine."""

from __future__ import annotations

from typing import Optional

from ...models.player import Player
from ...models.position import FORWARDS, Position
from ...models.team import Team
from ..rules.goal_kicks import DROP_GOAL_POINTS, drops_it_over, tries_a_drop_goal
from ..rules.zones import Side, Zone


# How often a side takes a shot at goal with a penalty, if its kicker is an
# ordinary one: close to the line it would rather have the try. And how much
# easier the kick is from there.
SHOT_AT_GOAL = {"attacking_tryline": 0.45, "attacking_22": 0.65, "midfield": 0.55}
_TOO_FAR_OUT = ("own_22", "own_tryline")
ZONE_PEN_PROB_ADJUST = {
    "attacking_tryline": 0.15,
    "attacking_22": 0.10,
    "midfield": 0.0,
}

# From this minute on nobody turns down three points that level the match or win it.
LATE_GAME_TIE_MINUTE = 60
LATE_GAME_TIE_MAX_DEFICIT = 3

# In front of the posts a phase of this engine stands for so many rucks.
RUCKS_IN_A_PHASE = 3

NEAR_WING = 1.2
_DOWN_THE_WING = {Side.LEFT: " down the left wing", Side.RIGHT: " down the right wing"}


class Scoring:
    """Part of `MatchEngine`: points and penalty decisions."""

    def _pick_try_scorer(self, team: Team) -> Player:
        """By how often his position scores, how good he is at it, and on
        which side of the pitch the ball is: the wing over there gets it more."""
        slots, shares = self._shares_of(team, "tries")
        near_wing = {Side.LEFT: Position.LEFT_WING, Side.RIGHT: Position.RIGHT_WING}.get(self._side)
        return self.rng.choices(
            slots, [share * (NEAR_WING if slot.position is near_wing else 1) for slot, share in zip(slots, shares)])[0].player

    def _score_try(self, team: Team, scorer: Optional[Player] = None, told_as: str = "",
                   kicker: Optional[Player] = None) -> None:
        """A try and its conversion. `scorer`, `told_as` (a kind of
        `phrases.py`) and `kicker` say how it came about; without them somebody
        finishes a team move."""
        conceded = self.away if team is self.home else self.home
        scorer = scorer or self._pick_try_scorer(team)
        self.result.stats[team.name].tries += 1
        self._credit(team, scorer, tries=1)
        self._carry_over_the_line(team, conceded, scorer)
        # One step of momentum each way, whoever scored.
        self._bump_team_momentum(team, +1)
        self._bump_team_momentum(conceded, -1)
        self._tell(told_as or self._kind_of_try(team, scorer), team, scorer, points=5,
                   wing=_DOWN_THE_WING.get(self._side, ""), kicker=kicker.name if kicker else "")
        self._convert(team)

    def _kind_of_try(self, team: Team, scorer: Player) -> str:
        if self._zone_relative_to(team) in ("own_tryline", "own_22", "midfield"):
            return "try_long"
        position = next((p for p, slot in self._active[team.name].items() if slot.player is scorer), None)
        return "try_forward" if position in FORWARDS else "try_back"

    def _convert(self, team: Team) -> None:
        kicker = self._best_kicker(team)
        chance = self._clamp(0.35 + self._form_adjusted(kicker, kicker.attributes.goal_kicking) / 150, 0.15, 0.95)
        good = self.rng.random() < chance
        if good:
            self._note(team, kicker, conversions=1)
            self._tell("conversion", team, kicker, points=2)
        else:
            self._credit(team, kicker, goal_kicks_missed=1)
            self._tell("conversion_missed", team, kicker)
        self._bump_player_momentum(kicker, +1 if good else -1)

    def _score_penalty_chance(self, awarded: Team, against: Team, committed_in: str) -> None:
        """`against` gives a penalty away: at the "scrum", or as the "defence"
        or the "attack" in open play."""
        # One step of momentum with every third penalty.
        self._whistled[against.name] += 1
        if self._whistled[against.name] % 3 == 0:
            self._bump_team_momentum(against, -1)
        culprit = self._culprit(against, committed_in)
        self._note(against, culprit, penalties_conceded=1)
        self._tell("penalty", against, culprit, reason=self._narrator.offence(committed_in))

        zone = self._zone_relative_to(awarded)
        if awarded.name in self._decision_teams and not self.assistant_in_charge:
            # The match waits for the manager: `resolve_pending_decision`.
            self._pending_penalty = {
                "team": awarded.name, "minute": self._minute, "zone": zone, "can_go_for_posts": zone not in _TOO_FAR_OUT,
            }
        else:
            self._apply_penalty_decision(awarded, zone)

    def _apply_penalty_decision(self, awarded: Team, zone: str, choice: Optional[str] = None) -> None:
        """What `awarded` does with its penalty: one of `PENALTY_CHOICES`, or
        what suits it best if nobody chooses."""
        kicker = self._best_kicker(awarded)
        if choice == "quick_tap":
            self._tell("quick_tap", awarded)
            self._give_ball_to(awarded, "open")
        elif choice == "scrum":
            self._scrum_instead_of_the_kick(awarded)
        elif zone not in _TOO_FAR_OUT and (choice == "posts" or choice != "touch" and self._takes_the_points(awarded, zone, kicker)):
            self._kick_at_goal(awarded, zone, kicker)
        else:
            self._kick_from_hand(awarded, kicker)
            self._tell("to_touch" if zone in _TOO_FAR_OUT else "to_the_corner", awarded, kicker)
            self._kick_to_touch(awarded)

    def _takes_the_points(self, team: Team, zone: str, kicker: Player) -> bool:
        """The better the kicker and the closer the posts, the more often.
        Late in a match nobody turns down three points that would level it or
        win it."""
        skill = self._form_adjusted(kicker, kicker.attributes.goal_kicking)
        wants_to = self.rng.random() < SHOT_AT_GOAL[zone] + (skill - 60) / 100
        behind = -self._current_score_diff_for(team)
        if self._minute >= LATE_GAME_TIE_MINUTE and 0 < behind <= LATE_GAME_TIE_MAX_DEFICIT:
            return True
        return wants_to

    def _kick_at_goal(self, team: Team, zone: str, kicker: Player) -> None:
        skill = self._form_adjusted(kicker, kicker.attributes.goal_kicking)
        good = self.rng.random() < self._clamp(0.55 + skill / 200 + ZONE_PEN_PROB_ADJUST[zone], 0.15, 0.97)
        if good:
            self._note(team, kicker, penalty_goals=1)
            self._tell("penalty_goal", team, kicker, points=3)
        else:
            self._credit(team, kicker, goal_kicks_missed=1)
            self._tell("penalty_missed", team, kicker)
            self._drop_out_to(team)
        self._bump_player_momentum(kicker, +1 if good else -1)

    def _drop_out_to(self, team: Team) -> None:
        """A drop-out from the 22 brings the ball back to the side that has just missed."""
        self._zone = Zone.MIDFIELD
        self._give_ball_to(team, "open")

    def _drop_goal_chance(self, team: Team, zone: str) -> float:
        if zone != "attacking_22":
            return 0.0
        liked = self._kick_style_preference.get(team.name) == "drop_goal"
        return RUCKS_IN_A_PHASE * tries_a_drop_goal(self._minute, self._current_score_diff_for(team), liked)

    def _drop_goal(self, team: Team, how: float) -> str:
        """`how`, 0 to 1, says how well he hits it: the lower the better."""
        kicker = self._player_at(team, Position.FLY_HALF) or self._best_kicker(team)
        good = how < drops_it_over(self._skill(kicker, "goal_kicking", "composure"))
        self._bump_player_momentum(kicker, +1 if good else -1)
        if good:
            self._note(team, kicker, drop_goals=1)
            self._tell("drop_goal", team, kicker, points=DROP_GOAL_POINTS)
        else:
            self._tell("drop_goal_missed", team, kicker)
            self._drop_out_to(team)
        return "drop_goal"

    def _scrum_instead_of_the_kick(self, awarded: Team) -> None:
        """Law 20.4. The ball stays alive, so nothing is scored here. Another
        penalty at this scrum is played on as a won ball: the attack had the
        choice a moment ago."""
        other = self.away if awarded is self.home else self.home
        if self._contest_scrum(awarded, other, self.rng) in ("won", "penalty_won"):
            self._tell("scrum_choice", awarded)
            self._give_ball_to(awarded, "open")
        else:
            self._tell("scrum_choice_lost", other, how=self._against_the_head(awarded, other))
            self._give_ball_to(other, "open")

    def resolve_pending_decision(self, choice: str) -> None:
        """The manager's choice for the pending penalty ("auto" leaves it to
        the team), and then the rest of what follows every drive."""
        if self._pending_penalty is None or self.result is None:
            return
        pending = self._pending_penalty
        self._pending_penalty = None
        attacking = self.home if pending["team"] == self.home.name else self.away
        self._apply_penalty_decision(attacking, pending["zone"], choice)
        self._restart_after_points()
        self._before_the_next_drive()
