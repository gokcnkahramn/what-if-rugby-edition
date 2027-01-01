"""The report of a finished match for the browser, whichever engine played it and in
whichever mode."""

from __future__ import annotations

from typing import Optional

from .engine.results import MatchResult, PlayerMatchStats
from .match_json import box_score_json, events_json
from .webapp_state import _ID_BY_PLAYER

SIDES = ("home", "away")
_COUNTED = (
    "tries", "conversions", "penalty_goals", "drop_goals", "points", "carries", "metres_gained", "defenders_beaten",
    "passes", "kicks", "tackles_made", "tackles_missed", "turnovers_won", "knock_ons", "penalties_conceded",
    "yellow_cards", "red_cards",
)


def report_json(result: MatchResult) -> dict:
    teams = {side: getattr(result, side) for side in SIDES}
    side_of = {team.name: side for side, team in teams.items()}
    winner = result.shootout_winner
    return {
        "score": {side: getattr(result, f"score_{side}") for side in SIDES},
        "shootout": winner and {"winner": side_of[winner], **result.shootout_detail},
        "home_advantage_for": result.home_advantage_for,
        **{side: {
            "name": team.name,
            "short_code": team.short_code,
            "players": _best_first(result, team.name),
        } for side, team in teams.items()},
        "player_of_the_match": _player_of_the_match(result, side_of),
        "stats": box_score_json({side: result.stats[team.name] for side, team in teams.items()}),
        "events": events_json(result.events),
        "injuries": [{**injury, "side": side_of[injury["team"]]} for injury in result.injury_details],
        "cards": [{**card, "side": side_of[card["team"]]} for card in result.card_details],
    }


def _best_first(result: MatchResult, team_name: str) -> list:
    """Everybody who has played."""
    played = [stats for stats in result.player_stats if stats.team == team_name]
    return [_player_json(stats) for stats in sorted(played, key=lambda stats: -stats.rating10)]


def _player_json(stats: PlayerMatchStats) -> dict:
    return {
        "id": _ID_BY_PLAYER.get(id(stats.player)),
        "name": stats.player.name,
        "position": stats.position and stats.position.value,
        "minutes": round(stats.minutes),
        "rating": round(stats.rating10, 1),
        **{counted: getattr(stats, counted) for counted in _COUNTED},
    }


def _player_of_the_match(result: MatchResult, side_of: dict) -> Optional[dict]:
    best = next((stats for stats in result.player_stats if stats.player is result.player_of_the_match), None)
    return best and {**_player_json(best), "side": side_of[best.team]}
