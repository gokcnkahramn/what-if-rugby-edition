"""What a manager reads between two matches, the latest first.

Nothing of it is saved: what happened in the summer is in the career, and the rest can be
told from the results.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Iterator, List, NamedTuple, Optional, Tuple

from ..engine.results import MatchResult
from ..tournament.availability import INJURY_LAYOFF_MATCHES, RED_CARD_SUSPENSION_MATCHES
from .money import rounded

if TYPE_CHECKING:
    from ..tournament.season import SeasonSession


class Message(NamedTuple):
    day: str  # YYYYMMDD, "" in the summer before the season
    kind: str  # "board" | "summer" | "deal" | "match" | "out" | "back" | "title"
    title: str
    words: str = ""
    team: Optional[str] = None  # whose crest goes with it
    code: Optional[str] = None  # the competition whose logo does
    match: Optional[MatchResult] = None  # that it is about


def inbox(session: SeasonSession) -> List[Message]:
    told = [*_from_the_board(session), *_of_the_summer(session), *_own_deals(session), *_of_the_matches(session), *_titles(session)]
    return sorted(told, key=lambda message: message.day)[::-1]


# -- before the season ------------------------------------------------------------------------

def _from_the_board(session: SeasonSession) -> Iterator[Message]:
    career = session.career
    if career.goal:
        money = f" You have £{rounded(career.budget):,} for transfers." if session.team_kind == "club" and career.window else ""
        yield Message("", "board", career.goal.words, f"The goal of the board.{money}", session.my_team)


def _of_the_summer(session: SeasonSession) -> Iterator[Message]:
    for item in session.career.news:
        yield Message("", "summer", item.title, item.words, item.club)


def _own_deals(session: SeasonSession) -> Iterator[Message]:
    me = session.my_team
    for deal in session.transfer_log:
        name, came_from, went_to = deal["player_name"], deal["from_club"], deal["to_club"]
        if went_to == me:
            stays, years = came_from == me, deal["years"]
            until = f" for {'another ' if stays else ''}{'year' if years == 1 else f'{years} years'}" if years == 1 or not stays else f" for {years} more years"
            yield Message("", "deal", f"{name} {'stays' if stays else 'signs'}{until}",
                          f"{'' if stays else f'He comes from {came_from}. ' if came_from else 'He had no club. '}He earns £{deal['salary']:,} a year.", came_from or me)
        elif came_from == me:
            yield Message("", "deal", f"{name} {f'goes to {went_to}' if went_to else 'leaves the club'}",
                          f"They pay £{deal['fee']:,}." if went_to and deal["fee"] else "", went_to or me)


# -- the matches ---------------------------------------------------------------------------------

def _of_the_matches(session: SeasonSession) -> Iterator[Message]:
    """The result of every one, who is out after it, and who is back."""
    me, back_after = session.my_team, {}
    played = [(part, result) for part in session.parts for result in part.results if me in (result.home.name, result.away.name)]
    played.sort(key=lambda one: one[1].date or "")
    for number, (part, result) in enumerate(played):
        day = result.date or ""
        yield from (Message(day, "back", f"{name} is fit again", "He can play in your next match.", me) for name in back_after.pop(number, ()))
        for name, matches, why in _who_is_out(result, me):
            back_after.setdefault(number + matches, []).append(name)
            yield Message(day, "out", f"{name} misses {'the next match' if matches == 1 else f'{matches} matches'}", why, me, match=result)
        yield _result_message(result, me, part.block.display_name, part.block.code)


def _result_message(result: MatchResult, me: str, competition: str, code: str) -> Message:
    at_home = result.home.name == me
    other, score = result.away.name if at_home else result.home.name, (result.score_home, result.score_away)
    ours, theirs = score if at_home else score[::-1]
    how = "Draw" if result.winner is None else "Win" if result.winner.name == me else "Defeat"
    best = max((one for one in result.player_stats if one.team == me), key=lambda one: one.rating10, default=None)
    words = f"{competition}. " + (f"{best.player.name} was your best player ({best.rating10:.1f})." if best else "")
    return Message(result.date or "", "match", f"{how} against {other}, {ours}–{theirs}", words, other, code, result)


def _who_is_out(result: MatchResult, me: str) -> Iterator[Tuple[str, int, str]]:
    """(name, so many matches, why) of the user's players. See `TournamentAvailability.record_match`."""
    for i, (team, player) in enumerate(result.injured_players):
        detail: Dict = result.injury_details[i] if i < len(result.injury_details) else {}
        matches = detail.get("layoff_matches", INJURY_LAYOFF_MATCHES)
        if team == me and matches > 0:
            yield player.name, matches, f"{str(detail.get('type', 'injury')).capitalize()}."
    for team, player, card in result.carded_players:
        if team == me and card == "red":
            yield player.name, RED_CARD_SUSPENSION_MATCHES, "Suspended after his red card."


def _titles(session: SeasonSession) -> Iterator[Message]:
    for part in session.parts:
        if part.winner:
            day, name = part.results[-1].date or "", part.block.display_name.removeprefix("The ")
            mine = part.winner == session.my_team
            yield Message(day, "title", f"You have won the {name}!" if mine else f"{part.winner} won the {name}", "", part.winner, part.block.code)
