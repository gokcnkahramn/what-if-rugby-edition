"""The user's own fixture in a tournament or a season, on either engine.

Both modes stop at every fixture of the user's team (see `tournament/pausable.py`). This
module opens that match for the browser, remembers what the user has decided for the next
one, and hands the finished result back to the competition.
"""

from __future__ import annotations

from functools import partial
from typing import Callable, Optional

from .engine.results import MatchResult
from .kept_match import next_match
from .match_sessions import MatchSession, create_session, keep
from .match_sessions.sheet import SIDES
from .models.team import Lineup
from .tournament.matchday_team import MatchdayTeam
from .tournament.pausable import PausableSession


def user_fixture_hook(session: PausableSession, before_stop: Callable[[], None] = lambda: None) -> Callable[..., MatchResult]:
    """The `pause_hook` a `Tournament` calls when it reaches the user's own fixture.
    `before_stop` runs right before control goes to the user, with the match open."""

    def play(home: MatchdayTeam, away: MatchdayTeam, seed: Optional[int], **setup) -> MatchResult:
        sides = dict(zip(SIDES, (home, away)))
        mine = next(side for side, one in sides.items() if one.team.name == session.my_team)
        proposed = sides[mine].team.lineup
        new_match = partial(
            create_session, home=home.team, away=away.team, managed_sides=[mine],
            tactics={mine: {**(session.tactics or {}), "favored_player": _favourite(session, proposed)}},
            initial_condition={**home.condition, **away.condition}, plans={mine: session.sheet.plan},
            reserves={mine: sides[mine].reserves},
            absent={side: one.absent for side, one in sides.items()}, **setup,
        )
        session.match = match = next_match(session.save_id, len(session.all_results), new_match, engine=session.engine, seed=seed)
        before_stop()
        session.stop_for_user("paused")
        _remember(session, match, mine, proposed)
        return match.result()

    return play


def _favourite(session: PausableSession, lineup: Lineup) -> Optional[str]:
    """Nobody while he isn't in the team."""
    named = [player.name for player in lineup.matchday_squad()]
    return session.favored_player if session.favored_player in named else None


def _remember(session: PausableSession, match: MatchSession, side: str, proposed: Lineup) -> None:
    """For the next match."""
    tactics = dict(match.tactics[side])
    favourite = tactics.pop("favored_player", None)
    if favourite != _favourite(session, proposed):
        session.favored_player = favourite
    session.engine, session.tactics = match.engine, tactics
    session.sheet.learn(proposed, match.setup.team(side).lineup)
    session.sheet.plan = match.setup.plans[side]


def finish_user_fixture(session: PausableSession) -> Optional[str]:
    """The competition takes the finished match and runs on to its next stop. Returns what is
    wrong if there is nothing to take yet, otherwise None."""
    if session.status != "paused" or session.match is None:
        return f"there is no match waiting to be finished (status: {session.status})"
    if not session.match.finished:
        return "your match hasn't finished yet - play it to full time first"
    session.match.is_done_with()
    session.match = None
    session.continue_to_next_stop()
    return None


def user_fixture_json(session: PausableSession) -> Optional[dict]:
    """The fixture the user has to play now, None at any other stop. `match` is the id of its
    match session. `at_home`: the name of the side that really is, None on neutral ground."""
    if session.match is None:
        return None
    keep(session.match)  # it may have waited while many others were played
    setup = session.match.setup
    return {
        "home": setup.home.name, "away": setup.away.name, "at_home": setup.home_advantage_for,
        "match": session.match.id, "kicked_off": session.match.kicked_off,
    }
