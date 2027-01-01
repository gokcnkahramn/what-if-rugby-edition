"""Domestic leagues and the two European cups.

Every match of the regular season is a real one. Who gets into the knockout stage and who
wins it follows from this season's own table. Only the shape of that stage is the real one:
how many teams, how many of them wait for its second round, and when it is played.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, NamedTuple, Optional, Tuple

from ..data.sources import challenge_cup_pools, champions_cup_pools
from ..data.sources.club_registry import CLUBS_BY_CODE, LEAGUE_DISPLAY_NAMES
from .dates import days_after, days_between, years_after
from .fixtures import Fixture
from .formats import required, teams_in
from .home_grown import HOME_COUNTRY, home_grown_averages, take_points_away
from .pool_seeding import _european_cup_tiered_seeding
from .club_fixtures import load_real_club_fixtures
from .real_fixtures import RealFixture
from .rounds import has_a_final, rounds_of, split_regular_season_and_playoffs
from .stages import Matches, Stages
from .standings import Standings

if TYPE_CHECKING:
    from .tournament import Tournament

CUP_POOLS: Dict[str, Dict[str, Dict[str, List[str]]]] = {
    "champions_cup": champions_cup_pools.CHAMPIONS_CUP_POOLS,
    "challenge_cup": challenge_cup_pools.CHALLENGE_CUP_POOLS,
}
QUALIFY_PER_POOL = {"champions_cup": champions_cup_pools.QUALIFY_PER_POOL, "challenge_cup": challenge_cup_pools.QUALIFY_PER_POOL}
LATEST_CUP_RULES = "2025"  # for the years after it

# The pools of a cup end in January and its knockout stage begins in April.
LONG_BREAK = 40
# Days from the last match of the pools to the round of 16, and from there on.
USUAL_CUP_CALENDAR = (75, 7, 21, 21)


class KnockoutShape(NamedTuple):
    teams: int
    byes: int  # so many of the best wait for the second round
    rounds: Tuple[Tuple[str, int], ...]  # the day and the number of matches of every round


def club_competition(
    t: Tournament, league: str, season: str, seed: Optional[int] = None,
    fixtures: Optional[List[RealFixture]] = None, pools: Optional[Dict[str, List[str]]] = None,
) -> Matches:
    """`fixtures` and `pools` (of a cup): if they aren't the real ones of `season`."""
    fixtures = required(fixtures or load_real_club_fixtures(league, season), league, season)
    clubs = teams_in(fixtures)
    t.club_code_by_name = {entry.name: code for code, entry in CLUBS_BY_CODE.items() if entry.name in clubs}
    pools = pools or CUP_POOLS.get(league, {}).get(season)
    if pools:
        return _cup(t, league, season, seed, fixtures, pools)
    return _league(t, league, season, seed, fixtures)


def _name(league: str, season: str) -> str:
    return f"{LEAGUE_DISPLAY_NAMES[league]} {season} (real fixtures, simulated)"


# -- a league ---------------------------------------------------------------------------

def _league(t: Tournament, league: str, season: str, seed: Optional[int], fixtures: List[RealFixture]) -> Matches:
    regular, playoffs = split_regular_season_and_playoffs(fixtures)
    stages, has_a_quota = Stages(t, seed), league in HOME_COUNTRY
    t.current_standings = table = Standings(teams_in(fixtures))

    def count(result) -> None:
        table.add_result(result)
        if has_a_quota:
            t.current_qualification = home_grown_averages(stages.results, league)

    yield from stages.real_list(regular, f"{LEAGUE_DISPLAY_NAMES[league]} - Matchday", count)
    if has_a_quota:  # for home-grown players, and points are lost with too few of them
        newcomers = {entry.name for entry in CLUBS_BY_CODE.values() if entry.first_season == season}
        t.current_qualification = home_grown_averages(stages.results, league, newcomers)
        take_points_away(t.current_qualification, table)
    champion = None
    shape = _play_offs(league, season, regular, playoffs)
    if shape:
        best = [row.team for row in table.table()][:shape.teams]
        champion = yield from _knockout(stages, best, shape)
    return stages.report(_name(league, season), standings=table, champion=champion, qualification_report=t.current_qualification)


def _play_offs(league: str, season: str, regular: List[RealFixture], playoffs: List[List[RealFixture]]) -> Optional[KnockoutShape]:
    """A season that isn't over in reality borrows the shape of the one before."""
    return _shape_of(playoffs if has_a_final(playoffs) else borrow_playoff_shape(league, season), after=regular[-1].date)


def play_off_places(league: str, season: str, fixtures: List[RealFixture]) -> int:
    """How many clubs get into them."""
    shape = _play_offs(league, season, *split_regular_season_and_playoffs(fixtures))
    return shape.teams if shape else 0


def borrow_playoff_shape(league_key: str, season: str, max_lookback: int = 6) -> List[List[RealFixture]]:
    """The playoffs of the last season before this one that had some with a final. The fixtures
    of a league are known long before its playoffs, and formats change from year to year, so
    the latest one is the best guess. Only who meets whom by rank is taken from it, no team.
    Empty if there is none."""
    for back in range(1, max_lookback + 1):
        _, playoffs = split_regular_season_and_playoffs(load_real_club_fixtures(league_key, str(int(season) - back)))
        if has_a_final(playoffs):
            return playoffs
    return []


def _shape_of(playoffs: List[List[RealFixture]], after: str) -> Optional[KnockoutShape]:
    """`after`: the day of the last match before them. Those of an earlier season are moved to
    the same time of this one."""
    if not playoffs:
        return None
    everybody, rounds = teams_in([fixture for matches in playoffs for fixture in matches]), []
    for matches in playoffs:
        years = max(int(after[:4]) - int(matches[0].date[:4]), 0)
        day = next(day for day in (years_after(matches[0].date, years + more) for more in range(3)) if day > after)
        after = day if days_between(after, day) <= LONG_BREAK else days_after(after, 7)
        rounds.append((after, len(matches)))
    return KnockoutShape(len(everybody), len(everybody) - len(teams_in(playoffs[0])), tuple(rounds))


# -- a European cup ---------------------------------------------------------------------

def _cup(t: Tournament, cup: str, season: str, seed: Optional[int], fixtures: List[RealFixture], pools: Dict[str, List[str]]) -> Matches:
    in_pools, later = _split_at_the_long_break(fixtures)
    pool_of = {team: name for name, teams in pools.items() for team in teams}
    matches = [one for one in in_pools if pool_of.get(one.home, one.home) == pool_of.get(one.away, one.away)]
    stages = Stages(t, seed)
    t.current_pools = tables = {name: Standings(sorted(teams)) for name, teams in pools.items()}
    yield from stages.real_list(
        matches, f"{LEAGUE_DISPLAY_NAMES[cup]} - Matchday", lambda result: tables[pool_of[result.home.name]].add_result(result))

    per_pool = QUALIFY_PER_POOL[cup].get(season, QUALIFY_PER_POOL[cup][LATEST_CUP_RULES])
    # Part of the Challenge Cup's last 16 come over from the Champions Cup. Its own next best
    # stand in for them.
    places = challenge_cup_pools.BRACKET_SIZE if cup == "challenge_cup" else per_pool * len(pools)
    best = _european_cup_tiered_seeding(tables, per_pool, total_needed=min(places, len(pool_of)))
    champion = yield from _knockout(stages, best, _bracket_for(len(best), matches[-1].date, later))
    return stages.report(_name(cup, season), pools=tables, champion=champion)


def _split_at_the_long_break(fixtures: List[RealFixture]) -> Tuple[List[RealFixture], List[List[RealFixture]]]:
    """The matches before it, and the rounds after it. Two clubs of one pool can meet again in
    the knockout stage, so the names don't tell which is which."""
    rounds = rounds_of(fixtures)
    breaks = [days_between(before[-1].date, after[0].date) for before, after in zip(rounds, rounds[1:])]
    cut = breaks.index(max(breaks)) + 1 if breaks and max(breaks) > LONG_BREAK else len(rounds)
    return [fixture for matches in rounds[:cut] for fixture in matches], rounds[cut:]


def _bracket_for(teams: int, last_day: str, real_rounds: List[List[RealFixture]]) -> KnockoutShape:
    """Every round has half the matches of the one before, the best get byes if the number of
    teams doesn't come out even."""
    size, sizes = 1, []
    while size < teams:
        sizes.insert(0, size)
        size *= 2
    days = [matches[0].date for matches in real_rounds]
    if len(days) != len(sizes):
        days = []
        for after in USUAL_CUP_CALENDAR[-len(sizes):]:
            days.append(days_after(days[-1] if days else last_day, after))
    return KnockoutShape(teams, size - teams, tuple(zip(days, sizes)))


# -- the knockout stage of either ---------------------------------------------------------

def _knockout(stages: Stages, seeded: List[str], shape: KnockoutShape):
    """`seeded`: everybody in it, the best first. In every round the best that is left plays the
    worst, at home. Returns the champion."""
    place = {team: i for i, team in enumerate(seeded)}
    waiting, still_in, beaten = seeded[:shape.byes], seeded[shape.byes:], []
    for number, (day, matches) in enumerate(shape.rounds, start=1):
        is_final = number == len(shape.rounds)  # a match for the third place is left out
        still_in = still_in + (waiting if number == 2 else [])
        # Super Rugby lets the best of the beaten ones play on, to get four from three matches.
        places = 2 if is_final else 2 * matches
        still_in = sorted(still_in + sorted(beaten, key=place.get)[:max(places - len(still_in), 0)], key=place.get)
        pairs = list(zip(still_in, reversed(still_in)))[:len(still_in) // 2]
        stages.tournament.current_stage = stage = _playoff_stage(number, len(shape.rounds), len(pairs))
        results = yield from stages.knockout_round([Fixture(home, away, number, stage) for home, away in pairs], date=day, at_home=True)
        still_in = [result.winner.name for result in results]
        beaten = [team for pair in pairs for team in pair if team not in still_in]
    return still_in[0]


def _playoff_stage(number: int, rounds: int, matches: int) -> str:
    """The name of a round. How far it is from the final isn't enough to tell: the
    Top 14 has two rounds of two matches before it, first the barrage without the
    two best teams, then the semi-finals."""
    if number == rounds:
        return "Final"
    if number == rounds - 1 and matches == 2:
        return "Semi-final"
    return {8: "Round of 16", 4: "Quarter-final", 3: "Quarter-final", 2: "Barrage"}.get(matches, f"Playoff round {number}")
