"""Totals over a whole competition: per team, per player, a "Team of the
Tournament" and a Player of the Tournament.

`report` only needs `.results` and `.bracket`; `TournamentReport` is not
imported because `tournament.py` calls this module.

Both awards go by the average of a player's match ratings, 1 to 10. They say
what he has done, not how good he is, so a prop can win them as well.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from ..models.player import Player
from ..models.position import JERSEY_NUMBER, Position

# Only someone who started in one of these can be Player of the Tournament.
LATE_STAGES = ("semi-final", "final")

# (team name, `Player.key`): who somebody is, not which object. After a
# restart the same player is a new object.
PlayerId = Tuple[str, str]


def _qualifying_starts_threshold(matches_started_values: List[int]) -> int:
    """A minimum-starts bar before someone can be picked for an award,
    sized RELATIVE to the competition's own longest run rather than a flat
    constant. A flat minimum (e.g. "3 starts") would disqualify every
    candidate in a short tournament (a Rugby Championship-era 3-match
    season) while still letting a 2-start outlier through in a long
    chained Season (user-reported: a Tier 2 scrum-half with 2 starts and
    one huge game topped a whole real season's Player of the Season pick,
    purely from small-sample variance - the same statistical bias real
    sports awards guard against with a minimum-appearances rule). Half of
    the most anyone actually started, rounded up, floor 1, adapts to both:
    ~3 of 5 Six Nations rounds, or ~8 of 15 in a long Season."""
    if not matches_started_values:
        return 1
    return max(1, -(-max(matches_started_values) // 2))  # ceil division


def _restrict_to_qualifiers(pool: list) -> list:
    """Filters `pool` (any list of objects with `.matches_started`) down to
    those meeting `_qualifying_starts_threshold`, falling back to the full
    pool if that would leave nobody - same "never a dead end" convention
    `has_late_knockout_stage`'s own eligible/fallback pattern already uses
    just below."""
    if not pool:
        return pool
    threshold = _qualifying_starts_threshold([s.matches_started for s in pool])
    eligible = [s for s in pool if s.matches_started >= threshold]
    return eligible or pool


@dataclass
class TeamTournamentStats:
    team: str
    played: int = 0
    tries: int = 0
    conversions: int = 0
    penalty_goals: int = 0
    drop_goals: int = 0
    turnovers_won: int = 0
    handling_errors: int = 0
    penalties_conceded: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    injuries: int = 0
    substitutions: int = 0
    _territory_pct_sum: float = 0.0

    @property
    def avg_territory_pct(self) -> float:
        return round(self._territory_pct_sum / self.played, 1) if self.played else 0.0


@dataclass
class PlayerTournamentStats:
    """`primary_position` is the first position they started in, their
    natural one if they only came on as a substitute."""
    player: Player
    team: str
    primary_position: Position
    matches_started: int = 0
    minutes: float = 0
    tries: int = 0
    conversions: int = 0
    penalty_goals: int = 0
    drop_goals: int = 0
    played_late_stage: bool = False
    # The 1-10 rating of every match they did something in.
    _rating10_sum: float = 0.0
    matches_rated: int = 0

    @property
    def points(self) -> int:
        return self.tries * 5 + self.conversions * 2 + self.penalty_goals * 3 + self.drop_goals * 3

    @property
    def rating(self) -> float:
        """The average of his match ratings, 0 without one."""
        return self._rating10_sum / self.matches_rated if self.matches_rated else 0.0

    @property
    def average_rating10(self) -> Optional[float]:
        """The same for the screen."""
        return round(self.rating, 1) if self.matches_rated else None


def _late_rounds(report) -> list:
    return [rnd for rnd in report.bracket or [] if rnd.stage.lower() in LATE_STAGES]


def _late_stage_starters(report) -> Set[PlayerId]:
    return {
        (team.name, slot.player.key)
        for rnd in _late_rounds(report) for result in rnd.results
        for team in (result.home, result.away) for slot in team.lineup.starters.values()
    }


def has_late_knockout_stage(report) -> bool:
    return bool(_late_rounds(report))


def aggregate_team_stats(report) -> Dict[str, TeamTournamentStats]:
    out: Dict[str, TeamTournamentStats] = {}
    for result in report.results:
        for team in (result.home, result.away):
            s = result.stats.get(team.name)
            if s is None:
                continue
            agg = out.setdefault(team.name, TeamTournamentStats(team=team.name))
            agg.played += 1
            agg.tries += s.tries
            agg.conversions += s.conversions
            agg.penalty_goals += s.penalty_goals
            agg.drop_goals += s.drop_goals
            agg.turnovers_won += s.turnovers_won
            agg.handling_errors += s.handling_errors
            agg.penalties_conceded += s.penalties_conceded
            agg.yellow_cards += s.yellow_cards
            agg.red_cards += s.red_cards
            agg.injuries += s.injuries
            agg.substitutions += s.substitutions
            agg._territory_pct_sum += s.territory_pct
    return out


def aggregate_player_stats(report) -> Dict[PlayerId, PlayerTournamentStats]:
    late_stage_starters = _late_stage_starters(report)
    totals: Dict[PlayerId, PlayerTournamentStats] = {}

    def line_of(team_name: str, player: Player) -> PlayerTournamentStats:
        new = PlayerTournamentStats(player, team_name, player.natural_position)
        return totals.setdefault((team_name, player.key), new)

    for result in report.results:
        for team in (result.home, result.away):
            for position, slot in team.lineup.starters.items():
                s = line_of(team.name, slot.player)
                if not s.matches_started:
                    s.primary_position = position
                s.matches_started += 1
                s.played_late_stage = (team.name, slot.player.key) in late_stage_starters
        for ps in result.player_stats:
            s = line_of(ps.team, ps.player)
            s.minutes += ps.minutes
            s.tries += ps.tries
            s.conversions += ps.conversions
            s.penalty_goals += ps.penalty_goals
            s.drop_goals += ps.drop_goals
            s._rating10_sum += ps.rating10
            s.matches_rated += 1
    return totals


def pick_team_of_tournament(
    player_stats: Dict[PlayerId, PlayerTournamentStats],
) -> Dict[Position, PlayerTournamentStats]:
    """The best rated player of every position, across every team in the
    tournament - one each at their own primary (started) position, never
    double-booking the same real person into two slots."""
    by_position: Dict[Position, List[PlayerTournamentStats]] = {}
    for s in player_stats.values():
        if s.matches_started == 0:
            continue
        by_position.setdefault(s.primary_position, []).append(s)

    chosen: Dict[Position, PlayerTournamentStats] = {}
    used_keys = set()
    for position in JERSEY_NUMBER:  # canonical 1-15 order
        qualifiers = _restrict_to_qualifiers(by_position.get(position, []))
        pool = sorted(qualifiers, key=lambda s: s.rating, reverse=True)
        for candidate in pool:
            key = (candidate.team, candidate.player.key)
            if key in used_keys:
                continue
            chosen[position] = candidate
            used_keys.add(key)
            break
    return chosen


def pick_player_of_tournament(
    player_stats: Dict[PlayerId, PlayerTournamentStats],
    report,
) -> Optional[PlayerTournamentStats]:
    """The best rated player of all - restricted to players
    who started at least one semi-final/final if the tournament actually
    has a knockout stage that deep (a round-robin-only competition, e.g.
    Six Nations, has no such restriction - there's no "semi-final" to have
    played in), and to players who started a real minimum share of matches
    (see `_restrict_to_qualifiers`) so a 1-2 start outlier can never win
    purely off small-sample variance."""
    pool = [s for s in player_stats.values() if s.matches_started > 0]
    if not pool:
        return None
    pool = _restrict_to_qualifiers(pool)
    if has_late_knockout_stage(report):
        eligible = [s for s in pool if s.played_late_stage]
        if eligible:
            pool = eligible
    return max(pool, key=lambda s: s.rating)


def top_scorers(player_stats: Dict[PlayerId, PlayerTournamentStats], count: int = 15) -> List[PlayerTournamentStats]:
    return sorted((s for s in player_stats.values() if s.points), key=lambda s: s.points, reverse=True)[:count]


def top_rated(player_stats: Dict[PlayerId, PlayerTournamentStats], count: int = 15) -> List[PlayerTournamentStats]:
    """The best average match ratings, of those who have played enough of the matches."""
    rated = _restrict_to_qualifiers([s for s in player_stats.values() if s.matches_rated])
    return sorted(rated, key=lambda s: s.rating, reverse=True)[:count]


def attach_tournament_awards(report):
    """Mutates and returns `report`, filling `team_stats`/`player_stats`/
    `team_of_tournament`/`player_of_tournament` - called once at the end
    of every `Tournament.run_*` method."""
    report.team_stats = aggregate_team_stats(report)
    report.player_stats_aggregate = aggregate_player_stats(report)
    report.team_of_tournament = pick_team_of_tournament(report.player_stats_aggregate)
    report.player_of_tournament = pick_player_of_tournament(report.player_stats_aggregate, report)
    return report
