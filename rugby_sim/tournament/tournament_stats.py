"""Tournament-wide awards: aggregated team/player stats across every match
played, a "Team of the Tournament" (best performer per starting slot), and
a Player of the Tournament.

Deliberately takes a loosely-typed `report` (duck-typed: `.results` and
`.bracket`) rather than importing `TournamentReport` from `tournament.py`,
since `tournament.py` calls into this module to fill those fields in -
importing the other way round would be circular.

The "performance score" a player gets per match they started is a
heuristic, not a real advanced-stats model (the engine doesn't track
per-player tackles/metres/etc. - only who scored): `rating_at(position)`
(their quality at the slot they were actually picked in) plus a bonus for
anything they personally scored that match. This means a prop who starts
every match and does their job well still ranks on their real quality,
while a back who racks up tries gets rewarded for actually producing -
reasonably fair across forwards and backs, unlike a pure points-scored
ranking (which would never pick a single prop or lock).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..models.player import Player
from ..models.position import JERSEY_NUMBER, Position

# How much one match's personal points total nudges the performance score,
# relative to the player's own quality rating at the position they started
# in. Tuned so a big scoring game matters, without making a fly-half who
# nabbed a couple of penalties automatically outrank a dominant lock.
POINTS_SCORE_WEIGHT = 2.0

# Stages that count as "played deep into the tournament" for Player of the
# Tournament eligibility - see `pick_player_of_tournament`.
LATE_STAGES = ("semi-final", "final")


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
    player: Player
    team: str
    primary_position: Optional[Position] = None
    matches_started: int = 0
    tries: int = 0
    conversions: int = 0
    penalty_goals: int = 0
    played_late_stage: bool = False
    _performance_sum: float = 0.0
    # Real per-match 1-10 rating (`PlayerMatchStats.rating10`), separate from
    # the static-ability-based `average_performance` above. Only ever
    # incremented for a match that actually produced `PlayerMatchStats` -
    # today that's every Old Engine match; a Spatial Engine match's
    # `MatchResult.player_stats` is empty (no per-player rating system there
    # yet), so `matches_rated` stays below `matches_started` rather than
    # crashing or silently mixing in a fabricated number.
    _rating10_sum: float = 0.0
    matches_rated: int = 0

    @property
    def points(self) -> int:
        return self.tries * 5 + self.conversions * 2 + self.penalty_goals * 3

    @property
    def average_performance(self) -> float:
        return round(self._performance_sum / self.matches_started, 1) if self.matches_started else 0.0

    @property
    def average_rating10(self) -> Optional[float]:
        """None (not just 0.0) when no rated match exists yet, so a caller
        can render "not available" instead of a misleading zero."""
        return round(self._rating10_sum / self.matches_rated, 1) if self.matches_rated else None


def _late_stage_player_keys(report) -> set:
    keys = set()
    for rnd in (getattr(report, "bracket", None) or []):
        if rnd.stage not in LATE_STAGES:
            continue
        for result in rnd.results:
            for team in (result.home, result.away):
                for slot in team.lineup.starters.values():
                    keys.add((team.name, id(slot.player)))
    return keys


def has_late_knockout_stage(report) -> bool:
    return any(rnd.stage in LATE_STAGES for rnd in (getattr(report, "bracket", None) or []))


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


def aggregate_player_stats(report) -> Dict[Tuple[str, int], PlayerTournamentStats]:
    late_stage_keys = _late_stage_player_keys(report)
    out: Dict[Tuple[str, int], PlayerTournamentStats] = {}

    for result in report.results:
        for team in (result.home, result.away):
            team_name = team.name
            scoring_by_key = {
                (ps.team, id(ps.player)): ps for ps in result.player_stats if ps.team == team_name
            }
            for position, slot in team.lineup.starters.items():
                player = slot.player
                key = (team_name, id(player))
                agg = out.get(key)
                if agg is None:
                    agg = PlayerTournamentStats(player=player, team=team_name, primary_position=position)
                    out[key] = agg
                agg.matches_started += 1
                ps = scoring_by_key.get(key)
                match_points = 0
                if ps is not None:
                    agg.tries += ps.tries
                    agg.conversions += ps.conversions
                    agg.penalty_goals += ps.penalty_goals
                    match_points = ps.points
                    agg._rating10_sum += ps.rating10
                    agg.matches_rated += 1
                agg._performance_sum += player.rating_at(position) + match_points * POINTS_SCORE_WEIGHT
                if key in late_stage_keys:
                    agg.played_late_stage = True
    return out


def pick_team_of_tournament(
    player_stats: Dict[Tuple[str, int], PlayerTournamentStats],
) -> Dict[Position, PlayerTournamentStats]:
    """Best average-performance player per starting slot, across every team
    in the tournament - one each at their own primary (started) position,
    never double-booking the same real person into two slots."""
    by_position: Dict[Position, List[PlayerTournamentStats]] = {}
    for s in player_stats.values():
        if s.matches_started == 0 or s.primary_position is None:
            continue
        by_position.setdefault(s.primary_position, []).append(s)

    chosen: Dict[Position, PlayerTournamentStats] = {}
    used_keys = set()
    for position in JERSEY_NUMBER:  # canonical 1-15 order
        qualifiers = _restrict_to_qualifiers(by_position.get(position, []))
        pool = sorted(qualifiers, key=lambda s: s.average_performance, reverse=True)
        for candidate in pool:
            key = (candidate.team, id(candidate.player))
            if key in used_keys:
                continue
            chosen[position] = candidate
            used_keys.add(key)
            break
    return chosen


def pick_player_of_tournament(
    player_stats: Dict[Tuple[str, int], PlayerTournamentStats],
    report,
) -> Optional[PlayerTournamentStats]:
    """The single best average-performance player - restricted to players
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
    return max(pool, key=lambda s: s.average_performance)


def attach_tournament_awards(report):
    """Mutates and returns `report`, filling `team_stats`/`player_stats`/
    `team_of_tournament`/`player_of_tournament` - called once at the end
    of every `Tournament.run_*` method."""
    report.team_stats = aggregate_team_stats(report)
    report.player_stats_aggregate = aggregate_player_stats(report)
    report.team_of_tournament = pick_team_of_tournament(report.player_stats_aggregate)
    report.player_of_tournament = pick_player_of_tournament(report.player_stats_aggregate, report)
    return report
