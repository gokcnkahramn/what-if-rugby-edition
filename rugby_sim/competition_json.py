"""A competition for the browser, as far as it has got: a tournament, one competition of a
season, or a whole season."""

from __future__ import annotations

from typing import Collection, Dict, List, Optional, Tuple

from .data.sources.union_registry import NATION_DISPLAY, NON_RANKED_CODES
from .engine.results import MatchResult
from .models import Player
from .tournament.availability import TournamentAvailability
from .tournament.competitions import AnyTournament
from .tournament.rankings import WR_RANKING_SEED, TeamRankingTracker
from .tournament.report import BracketRound, TournamentReport
from .tournament.standings import Standings
from .tournament.tournament_stats import (
    PlayerTournamentStats, TeamTournamentStats, attach_tournament_awards, top_rated, top_scorers,
)
from .webapp_state import _register_match

# Sides for one tour or one match. They are in no world ranking.
_NOT_RANKED = {NATION_DISPLAY.get(code) for code in NON_RANKED_CODES}
EVERY_UNION = (set(NATION_DISPLAY.values()) | set(WR_RANKING_SEED)) - _NOT_RANKED
LISTED = 40  # so many players in the list of the best scorers, and of the best rated


def competition_json(name: str, report: TournamentReport, availability: TournamentAvailability, rankings: TeamRankingTracker,
                     *, stage: Optional[str] = None, ranked: Collection[str] = (),
                     absences_from: Optional[List[MatchResult]] = None) -> dict:
    """`stage`: where it is now. `ranked`: whose place in the world ranking is shown, nobody
    for clubs. `absences_from`: the matches whose injuries and cards are listed, if they
    aren't the competition's own."""
    matches = report.results if absences_from is None else absences_from
    best = report.player_of_tournament
    return {
        "name": name,
        "stage": stage and short_stage(stage),
        "champion": report.champion,
        "standings": report.standings and _table(report.standings),
        "pools": report.pools and {name: _table(standings) for name, standings in report.pools.items()},
        "bracket": [_round(round_) for round_ in report.bracket],
        "results": [match_json(result) for result in report.results],
        "quota": [_quota(row) for row in report.qualification_report.values()],
        "teams": [_team(stats) for stats in report.team_stats.values()],
        "scorers": [_player(stats) for stats in top_scorers(report.player_stats_aggregate, LISTED)],
        "rated": [_player(stats) for stats in top_rated(report.player_stats_aggregate, LISTED)],
        "best_team": [{**_player(stats), "position": position.value} for position, stats in report.team_of_tournament.items()],
        "best_player": best and _player(best),
        **_absences(matches, availability),
        "ranking": _ranking(rankings, matches, ranked) if ranked else [],
        # A replay from another era starts every team level.
        "ranking_starts_level": not rankings.use_real_seed,
    }


def so_far(tournament: AnyTournament, results: List[MatchResult]) -> TournamentReport:
    """The report of a competition that is still being played."""
    return attach_tournament_awards(TournamentReport(
        name="", results=results, standings=tournament.current_standings, pools=tournament.current_pools,
        bracket=tournament.current_bracket, qualification_report=getattr(tournament, "current_qualification", {}),
    ))


def short_stage(stage: str) -> str:
    """"Six Nations Championship - Round 2 of 5" without the name in front, "round-of-16"
    as somebody would write it."""
    stage = stage.split(" - ", 1)[-1].replace("-of-", " of ")
    return stage[:1].upper() + stage[1:]


def _round(round_: BracketRound) -> dict:
    """With the matches that haven't been played yet, `match` is None there."""
    played = [match_json(result) for result in round_.results]
    waiting = [{"match": None, "home": fixture.home, "away": fixture.away, "score": None, "winner": None}
               for fixture in round_.fixtures[len(played):]]
    return {"stage": short_stage(round_.stage), "matches": [
        {**match, "stage": short_stage(fixture.stage)} for fixture, match in zip(round_.fixtures, played + waiting)]}


def _table(standings: Standings) -> List[dict]:
    fields = ("team", "played", "won", "drawn", "lost", "points_for", "points_against", "points_diff", "table_points", "penalty_points")
    return [{field: getattr(row, field) for field in fields} for row in standings.table()]


def match_json(result: MatchResult) -> dict:
    """One line of a list of results. `match` leads to its report."""
    return {
        "match": _register_match(result), "stage": short_stage(getattr(result, "stage", None) or ""),
        "home": result.home.name, "away": result.away.name,
        "score": [result.score_home, result.score_away],
        "winner": result.winner and result.winner.name,  # after a shoot-out too
    }


def _quota(row) -> dict:
    """How many home-grown players a club has named, on average."""
    fields = ("club", "flag", "average", "threshold", "matches_counted", "compliant", "penalty_points", "penalty_kind")
    return {field: getattr(row, field) for field in fields}


def _team(stats: TeamTournamentStats) -> dict:
    fields = (
        "team", "played", "tries", "conversions", "penalty_goals", "drop_goals", "turnovers_won", "handling_errors",
        "penalties_conceded", "yellow_cards", "red_cards", "injuries", "substitutions",
    )
    return {**{field: getattr(stats, field) for field in fields}, "territory": round(stats.avg_territory_pct)}


def _player(stats: PlayerTournamentStats) -> dict:
    return {
        "name": stats.player.name, "team": stats.team, "position": stats.primary_position.value,
        "matches": stats.matches_rated, "started": stats.matches_started, "tries": stats.tries,
        "conversions": stats.conversions, "penalty_goals": stats.penalty_goals, "drop_goals": stats.drop_goals,
        "points": stats.points, "rating": stats.average_rating10,
    }


def _absences(matches: List[MatchResult], availability: TournamentAvailability) -> Dict[str, List[dict]]:
    """The injuries and the cards. `matches_left`: how many more of his team's matches somebody
    misses as of now. Whoever was out twice is out for the last reason only."""
    lines: Dict[str, List[dict]] = {"injuries": [], "cards": []}
    last: Dict[Tuple[str, str], Tuple[dict, Player]] = {}
    for result in matches:
        for detail, (team, player) in zip(result.injury_details, result.injured_players):
            lines["injuries"].append({**_where(result, detail, team), "kind": detail["type"], "severity": detail["severity"],
                                      "missed": detail["layoff_matches"], "matches_left": 0})
            last[team, player.key] = lines["injuries"][-1], player
        for detail, (team, player, card) in zip(result.card_details, result.carded_players):
            lines["cards"].append({**_where(result, detail, team), "card": card, "matches_left": 0})
            if card == "red":
                last[team, player.key] = lines["cards"][-1], player
    for (team, _key), (line, player) in last.items():
        line["matches_left"] = availability.matches_remaining(team, player)
    return lines


def _where(result: MatchResult, detail: dict, team: str) -> dict:
    return {
        "player": detail["player"], "team": team, "minute": detail["minute"],
        "against": result.away.name if team == result.home.name else result.home.name, "match": _register_match(result),
    }


def _ranking(rankings: TeamRankingTracker, results: List[MatchResult], names: Collection[str]) -> List[dict]:
    """The world ranking, the best first, and how it has changed."""
    record: Dict[str, List[int]] = {name: [0, 0, 0] for name in names}
    for result in results:
        for team, other in ((result.home, result.away), (result.away, result.home)):
            if team.name in _NOT_RANKED or other.name in _NOT_RANKED:
                continue
            won = record.setdefault(team.name, [0, 0, 0])
            winner = result.winner
            won[1 if winner is None else 0 if winner.name == team.name else 2] += 1
    rows = []
    for name, (won, drawn, lost) in record.items():
        rating = rankings.rating(name)
        rows.append({"team": name, "rating": round(rating, 1), "change": round(rating - rankings.first_rating(name), 1),
                     "won": won, "drawn": drawn, "lost": lost})
    return sorted(rows, key=lambda row: -row["rating"])
