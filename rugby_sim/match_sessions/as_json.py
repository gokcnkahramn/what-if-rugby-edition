"""What the browser is told about a match, the same for both engines."""

from __future__ import annotations

import random
from typing import Dict, List, Optional

from ..engine.rules.match_day import MAX_SUBSTITUTIONS
from ..engine.rules.matchups import plays_by_itself
from ..engine.rules.tactics import PENALTY_CHOICES
from ..engine.spatial.referee import name_of_the_referee
from ..match_json import box_score_json, events_json
from ..webapp_state import _player_json
from .game import Penalty
from .session import MatchSession
from .sheet import SIDES, Listed


FIRST_ON_THE_BENCH = 16


def session_json(match: MatchSession, told: int = 0) -> dict:
    """`told`: how many lines of the commentary the browser has already."""
    with match.lock:
        game, setup, events = match.game, match.setup, match.events
        home, away = match.score
        return {
            "id": match.id,
            "engine": match.engine,
            "kicked_off": match.kicked_off,
            "paused": match.paused,
            "finished": match.finished,
            "simulating": match.to_the_end and not match.finished,
            "speed": match.speed,
            "view": match.view,
            "attention": match.attention,
            "begins_again": match.begins_again,
            "pending_penalty": _penalty_json(match.pending_penalty),
            "minute": game.minute,
            "clock_seconds": round(game.clock_seconds, 1),
            "score": {"home": home, "away": away},
            "shootout_winner": game.shootout_winner,
            "managed_sides": list(setup.managed_sides),
            "decide_winner": setup.decide_winner,
            "home_advantage_for": setup.home_advantage_for,
            "weather": match.weather,
            "referee": name_of_the_referee(random.Random(f"{setup.seed}/words")),
            "max_substitutions": MAX_SUBSTITUTIONS,
            **{side: _side_json(match, side) for side in SIDES},
            "stats": box_score_json(game.stats()),
            "told": len(events),
            "events": events_json(events[told:]),
            "picture": game.picture(),
        }


def _penalty_json(penalty: Optional[Penalty]) -> Optional[dict]:
    return penalty and {
        "side": penalty.side, "where": penalty.where,
        "choices": [choice for choice in PENALTY_CHOICES if choice != "posts" or penalty.can_go_for_posts],
    }


def _side_json(match: MatchSession, side: str) -> dict:
    team, sheet = match.setup.team(side), match.sheet(side)
    shirts = {id(player): number for number, player in enumerate(team.lineup.bench, FIRST_ON_THE_BENCH)}
    return {
        "name": team.name,
        "short_code": team.short_code,
        "lineup": [_listed_json(listed, match.setup.fits) for listed in sheet.lineup],
        "bench": [{**_listed_json(listed, match.setup.fits), "shirt": shirts[id(listed.player)]} for listed in sheet.bench],
        "reserves": [_listed_json(listed, match.setup.fits) for listed in sheet.reserves],
        "absent": [{**_player_json(player), "matches": matches, "reason": reason} for player, matches, reason in match.setup.absent[side]],
        "captain": team.lineup.captain and _player_json(team.lineup.captain)["id"],
        "subs_used": sheet.subs_used,
        "tactics": match.tactics[side],
        "plan": [{"player": _player_json(team.lineup.bench[seat])["id"], "position": position.value, "minute": minute}
                 for seat, position, minute in match.setup.plans[side] if seat < len(team.lineup.bench)],
        "by_itself": plays_by_itself(team.lineup.starters.values()),
    }


def _listed_json(listed: Listed, fits: Dict[int, List[float]]) -> dict:
    return {
        **_player_json(listed.player),
        "position": listed.position and listed.position.value,
        "fits": fits[id(listed.player)],
        "condition": round(listed.condition, 1),
        "rating": listed.rating and round(listed.rating, 1),
        "form": listed.form, "mood": listed.mood,
        "card": listed.card, "back_in": listed.back_in, "off": listed.off, "leaving": listed.leaving,
    }
