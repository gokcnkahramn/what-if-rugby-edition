"""Matches in saves from before 2027 only have the sentences of their
commentary. The screens go by the kind of an event and the player in it, so
both are read out of those sentences once, when the save is opened.
"""

from __future__ import annotations

import re
from typing import Iterable

from .engine.commentary import CommentaryEvent
from .engine.results import MatchResult

# Part of the sentence -> kind (`engine/phrases.py`). The first that fits.
_KINDS = {
    "is shown a second yellow card": "second_yellow_card",
    "is shown a red card": "red_card",
    "is shown a yellow card": "yellow_card",
    "DROP GOAL!": "drop_goal",
    "steps the last defender": "try_wing",
    "cross-field kick": "try_cross_field",
    "grubbers it through": "try_grubber",
    "chips over": "try_chip",
    "snipes over": "try_snipe",
    "base of the scrum": "try_scrum",
    "driving maul": "try_maul",
    "plays advantage and goes over": "try_advantage",
    "TRY!": "try_back",
    "slots the conversion": "conversion",
    "conversion drifts wide": "conversion_missed",
    "kicks the penalty": "penalty_goal",
    "penalty attempt is off target": "penalty_missed",
    "Penalty against": "penalty",
    "play advantage": "advantage",
    "kick to the corner": "to_the_corner",
    "quick tap": "quick_tap",
    "opt for a scrum": "scrum_choice",
    "win the scrum against the head": "scrum_lost",
    "win the lineout": "lineout_lost",
    "forward pass": "forward_pass",
    "knock-on": "knock_on",
    "over the ball": "jackal",
    "holds firm": "held",
    "charged down": "charge_down",
    "territorial kick": "territorial_kick",
    "ubstitution:": "substitution",
    "Positional swap:": "swap",
    "Injury:": "injury",
}
_PLAYER = re.compile(r"^(?:TRY! |DROP GOAL! |Injury: )?(.+?) \(.+\)|- (.+) climbs above everyone")


def name_the_kinds(results: Iterable[MatchResult]) -> None:
    for event in (event for result in results for event in result.events):
        if not event.kind:
            _name_the_kind(event)


def _name_the_kind(event: CommentaryEvent) -> None:
    event.kind = next((kind for words, kind in _KINDS.items() if words in event.text), "")
    found = _PLAYER.search(event.text)
    if found and (event.kind.startswith("try_") or event.kind.endswith("_card") or event.kind == "lineout_lost"):
        event.player = found[1] or found[2]
