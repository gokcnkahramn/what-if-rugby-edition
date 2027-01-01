"""The transfer window of a club: who can be had, and every deal in it. The rules are in
`career/market.py`, the page only says what the user wants."""

from __future__ import annotations

from typing import Optional

from flask import Blueprint, jsonify, request

from .career.market import Market, NotPossible
from .career.seasons import market_of
from .api_season import SEASONS_OPEN
from .career.contracts import LONGEST
from .market_json import target_json, targets_json, window_json
from .models import Player
from .season_saves import save_season
from .tournament.season import SeasonSession
from .webapp_state import _ID_BY_PLAYER, _register, app

bp = Blueprint("market", __name__, url_prefix="/api/season/<session_id>/market")


@bp.errorhandler(NotPossible)
def _not_possible(reason: NotPossible):
    return jsonify({"error": str(reason)}), 400


def _open_window(session_id: str) -> tuple:
    session: SeasonSession = SEASONS_OPEN.find(session_id)
    if session.status not in ("summer", "transfer_window") or session.team_kind != "club":
        raise NotPossible("No transfer window is open.")
    return session, market_of(session)


def _player(market: Market, key: Optional[str]) -> Player:
    found = next((player for player in (*market.squad, *market.targets()) if player.key == key), None)
    if found is None:
        raise NotPossible("He isn't on the market any more.")
    return found


@bp.get("")
def window(session_id: str):
    """The window with everybody on the market."""
    _session, market = _open_window(session_id)
    return jsonify({**window_json(market), "targets": targets_json(market)})


@bp.get("/<key>")
def somebody(session_id: str, key: str):
    """{id, asks}: for `/api/player/<id>`, and what he wants a year for one year, for two ..."""
    _session, market = _open_window(session_id)
    player = _player(market, key)
    _register([player])
    return jsonify({"id": _ID_BY_PLAYER[id(player)], "asks": [market.asks(player, years) for years in range(1, LONGEST + 1)]})


@bp.post("/offer")
def offer(session_id: str):
    """A contract. body: {key, salary, years}. The answer is the window with `answer`:
    {accepted, asks, is_over}; `asks` is what he wants now if he doesn't take it."""
    session, market = _open_window(session_id)
    body = request.get_json(force=True)
    answer = market.offer(_player(market, body.get("key")), int(body["salary"]), int(body["years"]))
    save_season(session)
    return jsonify({**window_json(market), "answer": answer._asdict()})


@bp.post("/renew_all")
def renew_all(session_id: str):
    """New contracts for everybody whose old one is over. The answer is the window with how many
    have `renewed`."""
    session, market = _open_window(session_id)
    renewed = market.renew_all()
    save_season(session)
    return jsonify({**window_json(market), "renewed": renewed})


_DEALS = {
    "find_buyer": Market.find_a_buyer, "sell": Market.sell, "refuse": Market.refuse, "let_go": Market.let_go, "marquee": Market.choose_marquee,
}


@bp.post("/<any(" + ", ".join(_DEALS) + "):deal>")
def own_player(session_id: str, deal: str):
    """What can be done with a player of his own. body: {key}, without one nobody is the
    marquee player any more. The answer is the window, with whoever has `left` as one of the
    others on the market."""
    session, market = _open_window(session_id)
    key = request.get_json(force=True).get("key")
    player = _player(market, key) if key else None
    _DEALS[deal](market, player)
    save_season(session)
    has_left = player and player not in market.squad
    left = next((one for one in market.targets() if one.key == key), None) if has_left else None
    return jsonify({**window_json(market), "left": left and target_json(left, market)})


app.register_blueprint(bp)
