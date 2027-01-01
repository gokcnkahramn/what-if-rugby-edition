"""The games that are open right now, in every mode, by the id their save has too.

Nobody has to open a save himself: whoever asks for a game that isn't open any more, because
the program was closed in between, gets it from its save.
"""

from __future__ import annotations

import threading
from typing import Callable, Dict, Generic, Optional, TypeVar

from flask import jsonify

from .match_sessions import MatchSession
from .saves import delete_save, list_saves, new_save_id
from .webapp_state import app

T = TypeVar("T")


class GameIsGone(LookupError):
    """It is neither open nor saved."""


@app.errorhandler(GameIsGone)
def _gone(reason: GameIsGone):
    return jsonify({"error": str(reason)}), 404


class OpenGames(Generic[T]):
    """Of one mode."""

    def __init__(self, mode: str, from_save: Callable[[str], T], games: Optional[Dict[str, T]] = None,
                 match_of: Callable[[T], Optional[MatchSession]] = lambda game: getattr(game, "match", None)):
        """`from_save(save_id)` raises FileNotFoundError or ValueError if it can't be done.
        `match_of(game)`: the one somebody is in the middle of."""
        self.games: Dict[str, T] = {} if games is None else games
        self._from_save, self._match_of = from_save, match_of
        self._opening = threading.Lock()
        _MODES[mode] = self

    def add(self, game: T) -> str:
        """Returns the id it has from now on."""
        game_id = new_save_id()
        self.games[game_id] = game
        return game_id

    def find(self, game_id: str) -> T:
        with self._opening:  # a double click must not open it twice
            if game_id not in self.games:
                try:
                    self.games[game_id] = self._from_save(game_id)
                except FileNotFoundError:
                    raise GameIsGone("This game is gone. Begin a new one.") from None
                except ValueError as e:
                    raise GameIsGone(f"This game can't be opened: {e}") from None
            return self.games[game_id]

    def close(self, game_id: str) -> None:
        """From now on nothing of it is saved any more, although its match may still go on."""
        game = self.games.pop(game_id, None)
        match = game and self._match_of(game)
        if match:
            match.is_done_with()


_MODES: Dict[str, OpenGames] = {}


def open_the_game_with(match_id: str) -> None:
    """Somebody still has a match on his screen whose game was closed."""
    for save in list_saves():
        if save["match"] and save["match"]["id"] == match_id:
            _MODES[save["mode"]].find(save["id"])


def delete_game(game_id: str) -> None:
    for mode in _MODES.values():
        mode.close(game_id)
    delete_save(game_id)


def close_all() -> None:
    """As when the program is closed."""
    for mode in _MODES.values():
        for game_id in list(mode.games):
            mode.close(game_id)
