"""The seasons of a career, one after the other.

Each begins with a summer, in which the user puts his squad together. Nothing is played until
he says so (`begins`). When it is over there is a next one, as long as the board wants him,
his team still plays somewhere, and the data reaches.
"""

from __future__ import annotations

from dataclasses import replace
from typing import List, Optional, Sequence

from ..data.sources.auto_draft import auto_draft_lineup
from ..data.sources.club_registry import CLUBS_BY_CODE
from ..data.sources.club_strength import club_legacy_rating
from ..data.sources.union_registry import ALL_TEAM_IDS
from ..models.player import Player
from ..models.team import Team
from ..tournament.club_leagues import play_off_places
from ..tournament.season import SeasonSession
from ..tournament.season_plan import UP_AND_DOWN, LAST_YEAR, SeasonFixtureBlock, clubs_of, plan_for_a_club, plan_for_a_nation
from .ageing import grown_older
from .board import LOSES_HIS_JOB, Goal, goal_for
from .career import Career, News
from .countries import everybody_of, national_squad
from .history import PastSeason, look_back
from .market import SUMMER, Market, transfer_line
from .money import rounded, transfer_budget, worth
from .rivals import dealt_out, trade
from .up_and_down import FIRST, SECOND, places_next_year
from .whereabouts import STOPPED, Clubs

_ACADEMY_CONTRACT = 2  # years


# -- the first one ----------------------------------------------------------------------------

def first_season(code: str, team_kind: str, year: int, seed: Optional[int] = None, dealt_out_anew: bool = False) -> SeasonSession:
    """In its summer. `team_kind`: "club" | "nation". `dealt_out_anew`: every other club of its
    league has other players than really."""
    is_club = team_kind == "club"
    if code not in (CLUBS_BY_CODE if is_club else ALL_TEAM_IDS):
        raise ValueError(f"unknown {'club' if is_club else 'country'} {code}")
    name = CLUBS_BY_CODE[code].name if is_club else ALL_TEAM_IDS[code][2]
    blocks = plan_for_a_club(code, year) if is_club else plan_for_a_nation(code, year)
    if not any(name in block.team_names for block in blocks):
        raise ValueError(f"we know of no competition {name} played in {year}")
    career = Career() if seed is None else Career(luck=seed)
    session = SeasonSession(code, year, blocks, career, team_kind=team_kind, my_team=name, seed=seed, status=SUMMER)
    if not is_club:
        session.squad = national_squad(name, year)
        career.goal = _goal_of(session)
        return session
    clubs = Clubs(year, career.moved)
    session.squad = clubs.taken_over(name)
    if dealt_out_anew:
        career.moved = dealt_out(clubs, clubs.league_of[name], name, career.luck)
        clubs = other_clubs(session)
    for player in session.squad:  # nobody leaves before his new manager has seen him play
        player.contract_years_left = max(1, player.contract_years_left or 0)
    career.budget = transfer_budget(clubs.league_of[name], career.confidence)
    _window_opens(session, clubs)
    return session


def _window_opens(session: SeasonSession, clubs: Clubs) -> None:
    session.career.goal = _goal_of(session, clubs)
    session.market = Market.opened(SUMMER, CLUBS_BY_CODE[session.nation_code], session.squad, clubs, session.career, session.transfer_log)


def _goal_of(session: SeasonSession, clubs: Optional[Clubs] = None) -> Goal:
    """By the squad he has at the beginning of the summer."""
    if clubs is None:
        names = {name for block in session.blocks for name in block.team_names}
        return goal_for(session.blocks, session.my_team, {name: session.rankings.first_rating(name) for name in names})
    league = session.blocks[0]
    strengths = {name: _strength(name, clubs.squads[name]) for name in league.team_names if name != session.my_team}
    strengths[session.my_team] = _strength(session.my_team, session.squad)
    return goal_for(session.blocks, session.my_team, strengths, play_off_places(league.key, str(session.year), league.fixtures))


def _strength(club: str, squad: List[Player]) -> float:
    """Of a club with its best team, as the match engines see it."""
    code = next(code for code, entry in CLUBS_BY_CODE.items() if entry.name == club)
    return club_legacy_rating(code, Team(club, code, auto_draft_lineup(squad)))


# -- its summer ----------------------------------------------------------------------------------

def market_of(session: SeasonSession) -> Market:
    """The window that is open, also after the game was closed in between."""
    if session.market is None:
        if session.career.window is None:
            raise ValueError("No transfer window is open.")
        club = CLUBS_BY_CODE[session.nation_code]
        session.market = Market(club, session.squad, other_clubs(session), session.career, session.transfer_log)
    return session.market


def other_clubs(session: SeasonSession) -> Clubs:
    """As they are now."""
    return Clubs(session.year, session.career.moved, session.my_team, [player.key for player in session.squad], session.career.places)


def call_ups(session: SeasonSession) -> List[Player]:
    """Everybody a country can pick, and whoever is in its squad already."""
    there = {player.key: player for player in session.squad}
    return [*there.values(), *(player for player in everybody_of(session.nation_code, session.year) if player.key not in there)]


def begins(session: SeasonSession, squad: Sequence[Player] = ()) -> None:
    """The summer is over. `squad`: who a country takes, if it isn't the one it has. A club has
    what its window has left it with."""
    if session.team_kind != "club":
        session.squad = list(squad) or session.squad
        return
    market = market_of(session)
    problem = market.problem()
    if problem:
        raise ValueError(problem)
    market.close()
    _the_others_trade(session, market)
    session.market = None


def _the_others_trade(session: SeasonSession, market: Market) -> None:
    """Who really left the user's club was gone before he came, or hasn't gone in this game."""
    career, clubs = session.career, market.clubs
    really = [move for move in clubs.really_moved([market.league]) if move[1] != session.my_team]
    made_up = trade(clubs, session.my_team, career.luck)
    career.moved.update({move.player.key: move.to_club for move in made_up})
    for player, from_club, to_club, fee in [*((*move, 0) for move in really), *made_up]:
        if market.league in (clubs.league_of.get(from_club), clubs.league_of.get(to_club)):
            session.transfer_log.append(transfer_line(player, from_club, to_club, fee))


# -- the next one ----------------------------------------------------------------------------------

def why_it_ends(session: SeasonSession, past: PastSeason) -> Optional[str]:
    """Why there is no season after this one, which is over. None if there is one."""
    if past.confidence <= LOSES_HIS_JOB:
        return "The board has lost its faith in you and looks for somebody else."
    if session.year >= LAST_YEAR:
        return f"{LAST_YEAR} is the last season of this game."
    if not any(session.my_team in block.team_names for block in _next_plan(session, _places_after(session))):
        return f"Nobody knows the matches of {session.my_team} in {session.year + 1}."
    return None


def next_season(old: SeasonSession) -> SeasonSession:
    """In its summer, with the id of `old`."""
    past = look_back(old)
    reason = why_it_ends(old, past)
    if reason:
        raise ValueError(reason)
    career = replace(
        old.career, past=[*old.career.past, past], confidence=past.confidence, moved=dict(old.career.moved), window=None, news=[],
        ranking={**old.career.ranking, **old.rankings.ratings}, luck=old.career.luck + 1,
    )
    session = SeasonSession(
        old.nation_code, old.year + 1, [], career, team_kind=old.team_kind, my_team=old.my_team, save_id=old.save_id, status=SUMMER,
        seed=None if old.seed is None else old.seed + 1,
        engine=old.engine, tactics=old.tactics, favored_player=old.favored_player, sheet=old.sheet,
    )
    (_club_goes_on if old.team_kind == "club" else _country_goes_on)(old, session)
    return session


def _country_goes_on(old: SeasonSession, session: SeasonSession) -> None:
    """With the squad of that year, or what is left of the one the user has picked himself."""
    name, year = session.my_team, session.year
    session.blocks = plan_for_a_nation(session.nation_code, year)
    session.squad = national_squad(name, year)
    if {player.key for player in old.squad} != {player.key for player in national_squad(name, old.year)}:
        now = {player.key: player for player in [*everybody_of(session.nation_code, year), *session.squad]}
        session.squad = [one for player in old.squad if (one := now.get(player.key) or grown_older(player, old.year, year))]
    session.career.goal = _goal_of(session)


def _club_goes_on(old: SeasonSession, session: SeasonSession) -> None:
    career, name, mine = session.career, session.my_team, [player.key for player in old.squad]
    clubs = Clubs(session.year, career.moved, name, mine, career.places)
    places = _places_after(old, clubs)
    if places != career.places:
        career.places = places
        clubs = Clubs(session.year, career.moved, name, mine, places)
    session.blocks = _next_plan(old, places)
    league = clubs.league_of[name]
    session.squad = _a_year_later(old, clubs, career)
    session.squad += _from_the_academy(clubs, league, career)
    career.news += _who_went_up_and_down(old, session)
    career.budget = transfer_budget(league, career.confidence, old.career.budget)
    _window_opens(session, clubs)


def _a_year_later(old: SeasonSession, clubs: Clubs, career: Career) -> List[Player]:
    """The user's players, each with a year less in his contract."""
    squad, stopped = [], []
    for player in old.squad:
        now = clubs.as_in_the_data(player.key) if clubs.is_in_the_data(player.key) else grown_older(player, old.year, clubs.year)
        if now is None:
            career.moved[player.key] = STOPPED
            stopped.append(player.name)
            continue
        squad.append(replace(now, nation=player.nation, salary=player.salary, is_marquee=player.is_marquee,
                             contract_years_left=max(0, (player.contract_years_left or 0) - 1)))
    if stopped:
        career.news.append(_news_of(stopped, "has retired", "have retired", old.my_team))
    return squad


def _from_the_academy(clubs: Clubs, league: str, career: Career) -> List[Player]:
    """Their first contract is a cheap one."""
    squad = [replace(player, contract_years_left=_ACADEMY_CONTRACT, salary=rounded(worth(player, league) / 2)) for player in clubs.academy]
    if squad:
        career.news.append(_news_of([player.name for player in squad], "joins from your academy", "join from your academy", squad[0].nation))
    return squad


def _news_of(names: List[str], one: str, many: str, club: str) -> News:
    """Two fit into the title."""
    if len(names) > 2:
        return News(f"{len(names)} players {many}", f"{', '.join(names)}.", club)
    return News(f"{' and '.join(names)} {one if len(names) == 1 else many}", "", club)


# -- who plays where next year ------------------------------------------------------------------------

def _league_table(session: SeasonSession) -> List[str]:
    """Of the user's own league, the best first."""
    report = session.parts[0].report
    return [row.team for row in report.standings.table()] if report.standings else []


def _places_after(old: SeasonSession, clubs: Optional[Clubs] = None) -> dict:
    """`clubs`: of the next year, for when nobody really went up or down."""
    table = _league_table(old) if old.team_kind == "club" else []
    if not table:
        return old.career.places
    return places_next_year(
        old.blocks[0].key, old.year, table, old.parts[0].report.champion, old.my_team, old.career.places, clubs.levels if clubs else {})


def _next_plan(old: SeasonSession, places: dict) -> List[SeasonFixtureBlock]:
    if old.team_kind != "club":
        return plan_for_a_nation(old.nation_code, old.year + 1)
    return plan_for_a_club(old.nation_code, old.year + 1, _league_table(old), places)


def _who_went_up_and_down(old: SeasonSession, session: SeasonSession) -> List[News]:
    """Nobody cares about it in the other leagues."""
    if old.blocks[0].key not in UP_AND_DOWN:
        return []
    news = []
    for league, words in ((FIRST, "goes up to the Top 14"), (SECOND, "goes down to the Pro D2")):
        was_there, before, now = (set(clubs_of(one, season.year, season.career.places))
                                  for one, season in ((UP_AND_DOWN[league], old), (league, old), (league, session)))
        news += [News(f"{club} {words}", "", club) for club in sorted((now - before) & was_there)]
    return news
