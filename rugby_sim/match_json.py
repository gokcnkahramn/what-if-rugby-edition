"""The parts of a match that every screen needs, for the browser: the box score and the
commentary."""

from __future__ import annotations

from typing import Dict, Iterable, Optional

from .engine.commentary import CommentaryEvent
from .engine.moments import moment_of
from .engine.results import TeamMatchStats


def box_score_json(stats: Dict[str, TeamMatchStats]) -> dict:
    """The box score of both teams. Possession is a team's share of all
    carries: a real match counts the time on the ball, which is much the same."""
    all_carries = sum(s.carries for s in stats.values())

    def rate(made: int, attempted: int) -> Optional[float]:
        return round(100 * made / attempted, 1) if attempted else None

    return {
        name: {
            "tries": s.tries, "conversions": s.conversions,
            "penalty_goals": s.penalty_goals, "drop_goals": s.drop_goals,
            "turnovers_won": s.turnovers_won, "turnovers_conceded": s.turnovers_conceded,
            "handling_errors": s.handling_errors,
            "penalties_conceded": s.penalties_conceded,
            "yellow_cards": s.yellow_cards, "red_cards": s.red_cards,
            "territory_pct": round(s.territory_pct, 1),
            "possession_pct": round(100 * s.carries / all_carries, 1) if all_carries else 50.0,
            "injuries": s.injuries, "substitutions": s.substitutions,
            "carries": s.carries, "metres_gained": s.metres_gained, "passes": s.passes,
            "defenders_beaten": s.defenders_beaten,
            "tackles_made": s.tackles_made, "tackles_missed": s.tackles_missed,
            "rucks_won": s.rucks_won, "rucks_lost": s.rucks_lost,
            "scrums_won": s.scrums_won, "scrums_contested": s.scrums_contested,
            "scrum_success_rate": rate(s.scrums_won, s.scrums_contested),
            "lineouts_won": s.lineouts_won, "lineouts_contested": s.lineouts_contested,
            "lineout_success_rate": rate(s.lineouts_won, s.lineouts_contested),
            "kicks_attempted": s.kicks_attempted, "kicks_successful": s.kicks_successful,
            "kicking_accuracy": rate(s.kicks_successful, s.kicks_attempted),
            "kicking_metres": s.kicking_metres,
            "try_conversion_rate": rate(s.conversions, s.tries),
            "red_zone_possessions": s.red_zone_possessions, "red_zone_tries": s.red_zone_tries,
            "red_zone_efficiency": rate(s.red_zone_tries, s.red_zone_possessions),
        }
        for name, s in stats.items()
    }


def events_json(events: Iterable[CommentaryEvent]) -> list:
    """The commentary, of a finished match or as far as it has been told."""
    return [
        {"minute": e.minute, "team": e.team, "text": e.text,
         "kind": e.kind, "moment": moment_of(e.kind), "player": e.player,
         "score_home": e.score_home, "score_away": e.score_away, "zone": e.zone, "side": e.side}
        for e in events
    ]
