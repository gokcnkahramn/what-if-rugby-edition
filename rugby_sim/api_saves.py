"""The saved games of every mode: the list of them, and deleting one. To go on with a game it
is enough to ask its own mode for it (see `open_games.py`)."""

from __future__ import annotations

from flask import Blueprint, jsonify

from .open_games import delete_game
from .saves import list_saves
from .webapp_state import app

bp = Blueprint("saves", __name__, url_prefix="/api/saves")


@bp.get("")
def saves():
    """The most recent first. `match` is the one somebody is in the middle of."""
    return jsonify({"saves": list_saves()})


@bp.delete("/<game_id>")
def delete(game_id: str):
    delete_game(game_id)
    return saves()


app.register_blueprint(bp)
