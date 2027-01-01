"""A transfer window for the browser."""

from __future__ import annotations

from typing import List

from .career.ageing import age_in
from .career.market import Market
from .career.money import buy_out_fee, severance
from .career.quotas import is_foreign
from .data.sources.club_registry import LEAGUE_DISPLAY_NAMES
from .models import Player
from .webapp_state import _ID_BY_PLAYER, _register

_OUR_CODE = {"FIJ": "FJI", "TGA": "TON"}  # instead of Wikipedia's


def window_json(market: Market) -> dict:
    """Everything that a deal can change. `squad` is the user's own."""
    _register(market.squad)
    return {
        "kind": market.window.kind, "club": market.club.name, "year": market.year, "league": market.league,
        "league_name": LEAGUE_DISPLAY_NAMES[market.league], "has_marquee": market.has_marquee,
        "budget": market.career.budget, "cap": market.cap, "room": market.room, "quota": market.quota,
        "problem": market.problem(), "signed": market.window.signed,
        "squad": [_own_json(player, market) for player in market.squad],
        "offers": [{"key": offer.key, "club": offer.club, "fee": offer.fee} for offer in market.window.offers],
        "deals": market.log[market.window.earlier_deals:],
    }


def _own_json(player: Player, market: Market) -> dict:
    return {**_row(player, market), "id": _ID_BY_PLAYER[id(player)], "salary": int(player.salary or 0),
            "is_marquee": player.is_marquee, "severance": severance(player)}


def targets_json(market: Market) -> List[dict]:
    """Everybody who can be asked to come. There are thousands, so it is only what a table of
    them shows, and they have no `id` before somebody wants to know more about one."""
    return [target_json(player, market) for player in market.targets()]


def target_json(player: Player, market: Market) -> dict:
    clubs = market.clubs
    return {**_row(player, market), "club": player.nation, "league": clubs.league_of.get(player.nation, ""),
            "fee": buy_out_fee(player), "wants_to_come": player.key in clubs.wanted_to_come}


def _row(player: Player, market: Market) -> dict:
    """`asks`: a year, from this club, if it isn't more than one year."""
    return {
        "key": player.key, "name": player.name, "natural_position": player.natural_position.value,
        "positions": [position.value for position in player.positions], "natural_fit": round(player.best_rating, 1),
        "age": age_in(player, market.year), "country": _OUR_CODE.get(player.real_nation, player.real_nation),
        "is_foreign": is_foreign(player, market.club.code), "years": player.contract_years_left or 0, "asks": market.asks(player),
    }
