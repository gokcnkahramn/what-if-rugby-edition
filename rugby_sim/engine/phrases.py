"""The words of the commentary, for both engines: several sentences for everything
that happens often.

{team} is the side the sentence is about, {player} one of its players; {other}
is the other side and {opponent} one of theirs.
"""

from __future__ import annotations

import random
from typing import Dict, Tuple

PHRASES: Dict[str, Tuple[str, ...]] = {
    # -- tries, by who scores them and how; {wing}: " down the left wing" or nothing
    "try_forward": (
        "TRY! {player} ({team}) crashes over from close range.",
        "TRY! {player} ({team}) burrows through two tacklers and grounds the ball.",
        "TRY! {player} ({team}) powers over the line, there is no stopping that.",
        "TRY! {player} ({team}) picks and goes, and goes again, and is over.",
    ),
    "try_back": (
        "TRY! {player} ({team}) crosses the whitewash{wing} after a well-worked move.",
        "TRY! {player} ({team}) takes the final pass{wing} and slides over.",
        "TRY! {player} ({team}) finds the gap{wing} and dots down.",
        "TRY! {player} ({team}) finishes a sweeping move{wing}.",
        "TRY! {player} ({team}) dummies, steps inside and scores.",
    ),
    "try_long": (
        "TRY! {player} ({team}) breaks from deep{wing} and nobody catches up. What a run!",
        "TRY! {player} ({team}) picks off a loose pass and races all the way to the line!",
        "TRY! {player} ({team}) counter-attacks{wing} and beats the cover for pace!",
    ),
    "try_snipe": (
        "TRY! {player} ({team}) sniffs out a gap and snipes over from close range.",
        "TRY! {player} ({team}) snipes over while the defence is waiting for the pass.",
    ),
    "try_wing": (
        "TRY! {player} ({team}) steps the last defender and goes over in the corner - a brilliant individual finish.",
        "TRY! {player} ({team}) beats the full-back on the outside and dives for the corner.",
    ),
    "try_cross_field": (
        "TRY! {player} ({team}) gathers a raking cross-field kick from {kicker} and dives in at the corner.",
        "TRY! {player} ({team}) climbs highest for a cross-field kick by {kicker} and touches down.",
    ),
    "try_grubber": (
        "TRY! {kicker} grubbers it through the defensive line and {player} ({team}) wins the race to touch down.",
        "TRY! {player} ({team}) gets a hand to a perfectly weighted grubber by {kicker}.",
    ),
    "try_chip": (
        "TRY! {kicker} chips over the onrushing defence and {player} ({team}) regathers in space to score.",
        "TRY! {player} ({team}) runs on to the bounce of a clever chip by {kicker}.",
    ),
    "try_scrum": (
        "TRY! {player} ({team}) picks up from the base of the scrum and drives over - a real number 8's try.",
        "TRY! The scrum moves forward, {player} ({team}) picks up and reaches the line.",
    ),
    "try_maul": (
        "TRY! {player} ({team}) peels off the back of a driving maul to finish it.",
        "TRY! {player} ({team}) comes up with the ball after the whole pack has driven the maul over.",
    ),
    "try_advantage": (
        "TRY! {player} ({team}) goes over under advantage - no need to bring it back for the penalty.",
        "TRY! With a penalty coming anyway, {player} ({team}) has a go and scores.",
    ),
    # -- kicks at goal
    "conversion": (
        "{player} slots the conversion.",
        "{player} adds the two points.",
        "The conversion by {player} is good.",
        "{player} converts, straight through the middle.",
    ),
    "conversion_missed": (
        "{player}'s conversion drifts wide.",
        "{player} hooks the conversion past the near post.",
        "No extra points: the conversion by {player} falls short of the bar.",
    ),
    "penalty_goal": (
        "{player} kicks the penalty.",
        "{player} makes no mistake from the tee: three points.",
        "Three more for {team} from the boot of {player}.",
        "{player} knocks it over.",
    ),
    "penalty_missed": (
        "{player}'s penalty attempt is off target.",
        "{player} pushes the penalty wide of the right-hand post.",
        "The penalty by {player} comes back off the upright and is cleared.",
    ),
    "drop_goal": (
        "DROP GOAL! {player} ({team}) drops a goal.",
        "DROP GOAL! {player} ({team}) sits back in the pocket and bangs it over.",
    ),
    "drop_goal_missed": (
        "{player} has a go at a drop goal, but it slides past the posts.",
        "{player} sits back in the pocket for {team} and gets under it: the drop goal is short.",
    ),
    # -- penalties
    "penalty": (
        "Penalty against {team} {reason}. {player} is the culprit.",
        "Penalty against {team} {reason}, given away by {player}.",
        "{player} is penalised {reason}. Penalty to {other}.",
        "The whistle goes: {team} are caught {reason}. {player} walks away shaking the head.",
    ),
    "penalty_to_touch": (  # nothing to decide: too far out for a shot at goal
        "Penalty against {team} {reason}. {other} find touch and win ground.",
        "{player} is penalised {reason}, and {other} kick the penalty up the touchline.",
        "{team} give away a cheap one {reason}. {opponent} finds a good touch for {other}.",
    ),
    "to_the_corner": (
        "{team} kick to the corner instead of taking the points.",
        "No shot at goal: {team} kick to the corner and want more than three.",
    ),
    "to_touch": (
        "{team} find touch and win ground.",
        "{player} kicks the penalty up the touchline.",
    ),
    "quick_tap": (
        "{team} take a quick tap penalty and keep the ball alive instead of kicking.",
    ),
    "scrum_choice": (
        "{team} opt for a scrum instead of the kick - a clean, dominant put-in.",
    ),
    "scrum_choice_lost": (
        "{other} opt for a scrum instead of the kick, but {team} win it against the head{how}.",
    ),
    "advantage": (
        "{team} play advantage and keep the ball - no penalty needed.",
        "The referee's arm is out, but {team} make the ground anyway and play goes on.",
        "{other} infringe, {team} use the advantage and it is soon over.",
        "Advantage {team}. They keep it alive and the referee is happy with that.",
    ),
    # -- mistakes
    "knock_on": (
        "{team} lose the ball - knock-on by {player}, scrum to {other}.",
        "{player} spills it in contact. Knock-on, scrum to {other}.",
        "The pass was on, the hands were not: knock-on by {player}.",
        "Knock-on by {player} with support outside. Scrum to {other}.",
        "The ball squirts forward from {player}. {other} have the scrum.",
        "{player} takes an eye off the ball and drops it. Scrum to {other}.",
    ),
    "loose_ball": (  # a knock-on, but the other side plays on
        "Knock-on by {player}. {other} pick it up and play on.",
        "{player} drops it, and {other} are on the loose ball in a flash.",
        "The ball goes to ground from {player}. Advantage {other}, and they run it.",
        "{player} loses the ball in the tackle, and {other} counter-attack.",
    ),
    "forward_pass": (
        "{team} lose the ball - forward pass by {player}, scrum to {other}.",
        "The pass by {player} is well forward. Scrum to {other}.",
        "Called back for a forward pass by {player}. Scrum to {other}.",
    ),
    # -- the ball changes hands
    "jackal": (
        "{player} jackals over the ball - turnover won at the breakdown against {other}.",
        "{player} gets over the ball and won't be moved. Turnover {team}!",
        "Too slow at the ruck from {other}, and {player} rips the ball away.",
    ),
    "scrum_lost": (
        "{team} win the scrum against the head{how}.",
        "What a shove! {team} win the scrum against the head{how}.",
    ),
    "lineout_lost": (
        "{player} climbs above everyone and steals the lineout for {team}.",
        "The throw by {other} is read, and {player} takes the lineout for {team}.",
        "Crooked timing in the {other} lineout: {player} picks the ball out of the air.",
    ),
    "held": (
        "{team} work through the phases but {other}'s defence holds firm.",
        "Phase after phase from {team}, and {other} don't give a metre.",
        "{team} run out of ideas, and {other} get the ball back.",
        "{other} hold the carrier up. That's a maul, and the ball is theirs.",
    ),
    # -- kicks from hand
    "territorial_kick": (
        "{player} pins {other} back with a smart territorial kick.",
        "{player} finds grass behind {other} - a fine territorial kick.",
        "A long kick by {player} turns {other} around.",
        "{player} kicks deep, and {other} have to start again from their own end.",
    ),
    "charge_down": (
        "{player}'s box kick is charged down - loose ball recovered by {other}.",
        "{player} takes too long, the kick is charged down and {other} pounce on it.",
    ),
    "kick_in_play": (
        "{player} and {opponent} trade kicks. Nobody wants to blink first.",
        "{player} puts up a high ball, {opponent} takes it safely.",
        "{player} kicks long, {opponent} fields it and starts to run.",
        "Box kick by {player}, contested in the air, and {opponent} comes down with it.",
    ),
    "kick_regained": (  # {player} has it, {opponent} of the same side has kicked it
        "{opponent} puts it up, and {player} wins it back for {team}.",
        "A contestable kick by {opponent}, and {player} comes down with it. {team} have the ball again.",
    ),
    "kick_into_touch": (  # {team} is the side that has the lineout
        "{opponent} clears the lines. Lineout to {team}.",
        "{opponent} kicks to touch, and {team} have the throw.",
    ),
    "into_touch": (  # with the ball in hand
        "{player} is bundled into touch. Lineout to {other}.",
        "{opponent} drives {player} over the touchline, and {other} have the throw.",
        "{player} runs out of room on the touchline. Lineout to {other}.",
    ),
    # -- good work in between
    "break": (
        "Line break! {player} is through for {metres} metres.",
        "{player} beats the first man and makes {metres} metres before the cover gets across.",
        "{opponent} misses the tackle and {player} is away for {metres} metres.",
        "{player} finds space and makes {metres} metres.",
    ),
    "big_tackle": (
        "{player} hits {opponent} hard and drives the carrier back.",
        "Thumping tackle by {player} on {opponent}.",
        "{player} chops {opponent} down at the ankles.",
    ),
    "maul": (
        "{team} win the lineout, set the maul and drive it forward.",
        "Good lineout ball for {team}, and the maul rumbles on.",
    ),
    "many_phases": (
        "{team} keep the ball for {phases} phases without finding a way through.",
        "{phases} patient phases from {team}, but {other} stay in line.",
    ),
    # -- people
    "yellow_card": (
        "{player} ({team}) is shown a yellow card.",
        "Yellow card! {player} ({team}) has ten minutes to think about that one.",
    ),
    "red_card": (
        "{player} ({team}) is shown a red card.",
    ),
    "second_yellow_card": (
        "{player} ({team}) is shown a second yellow card - RED CARD.",
    ),
    "substitution": (
        "Substitution: {player} replaces {going_off} ({team}, {position}).",
    ),
    "swap": (
        "Positional swap: {player} and {partner} swap ({position} <-> {to}) for {team}.",
    ),
    "injury": (
        "Injury: {player} ({team}) goes off at {position} with a {injury} - {coming_on} comes on.",
    ),
    "injury_without_cover": (
        "Injury: {player} ({team}) goes off at {position} with a {injury} - no replacements left, "
        "{team} continue a player short.",
    ),
}

# What everybody is told. {score}: home first.
ANNOUNCEMENTS: Dict[str, str] = {
    "half_time": "Half-time: {score}.",
    "extra_time": "Full time: scores level at {score} - the match goes to extra time.",
    "sudden_death": "Extra time ends level at {score} - sudden death: next score wins.",
    "kicking_competition": "Kicking competition: {team} win it {made}.",
}

# What a penalty is given for.
OFFENCES: Dict[str, Tuple[str, ...]] = {
    "scrum": ("at the scrum",),
    "defence": ("for offside", "for offside", "for not rolling away", "for hands in the ruck", "for a high tackle",
                "for coming in from the side"),
    "attack": ("for not releasing the ball", "for not releasing the ball", "for sealing off", "for obstruction"),
}


class Narrator:
    """Finds the words, and not the same ones twice in a row."""

    def __init__(self, rng: random.Random):
        self._rng = rng
        self._last_said: Dict[str, str] = {}  # kind of event -> its last sentence

    def says(self, kind: str, **who_and_what: object) -> str:
        sentences = [s for s in PHRASES[kind] if s != self._last_said.get(kind)] or PHRASES[kind]
        self._last_said[kind] = self._rng.choice(sentences)
        return self._last_said[kind].format(**who_and_what)

    def offence(self, committed_in: str) -> str:
        """What a penalty is given for: one of `OFFENCES`."""
        return self._rng.choice(OFFENCES[committed_in])
