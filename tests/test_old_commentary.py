"""Matches from before the events had a kind still show their tries, cards and
kicks at goal (`rugby_sim/old_commentary.py`)."""

import pytest

from rugby_sim.engine.commentary import CommentaryEvent
from rugby_sim.engine.phrases import PHRASES
from rugby_sim.engine.results import MatchResult
from rugby_sim.old_commentary import _KINDS, name_the_kinds

from squads import make_squad


@pytest.mark.parametrize("text, kind, player", [
    ("TRY! Tommy Freeman (Northampton Saints) steps the last defender and goes over in the corner.", "try_wing", "Tommy Freeman"),
    ("TRY! Marcus Smith (Harlequins) crosses the whitewash down the right wing after a well-worked move.", "try_back", "Marcus Smith"),
    ("Jamie Benson (Harlequins) is shown a yellow card.", "yellow_card", "Jamie Benson"),
    ("Jamie Benson (Harlequins) is shown a second yellow card - RED CARD.", "second_yellow_card", "Jamie Benson"),
    ("Bath win the lineout - Josh Kemeny climbs above everyone - overthrow/steal from Sale.", "lineout_lost", "Josh Kemeny"),
    ("Jamie Benson slots the conversion.", "conversion", None),
    ("Bath lose the ball - knock-on, scrum to Harlequins.", "knock_on", None),
    ("Tactical substitution: A Smith replaces B Jones (Bath, Hooker).", "substitution", None),
    ("Half-time: 10-3.", "", None),
])
def test_the_kind_and_the_player_come_from_the_sentence(text, kind, player):
    event = CommentaryEvent(minute=1, team="Bath", text=text, score_home=0, score_away=0)
    name_the_kinds([MatchResult(home=make_squad("Bath", 1), away=make_squad("Sale", 2), events=[event])])
    assert (event.kind, event.player) == (kind, player)


def test_they_are_the_kinds_of_today():
    assert set(_KINDS.values()) <= set(PHRASES)
