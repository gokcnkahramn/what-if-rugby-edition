"""The Flask app and what all of its endpoints share: the players, teams and finished
matches the browser names by an id.

All of that is gone when the game is closed. What stays is written by `saves.py`. It is a
program for one person on one computer, not for a network.
"""

from __future__ import annotations

import itertools
import mimetypes
import os
import time
from typing import Dict, Iterable, List, Optional

from flask import Flask, send_from_directory

from .engine.results import MatchResult
from .models import Player, Team

app = Flask(__name__, static_folder=None)
# Some Windows installations call scripts "text/plain", and browsers don't run modules of that type.
mimetypes.add_type("text/javascript", ".js")

WEB = os.path.join(os.path.dirname(__file__), "web")


@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/<path:filename>")
def static_files(filename: str):
    return send_from_directory(WEB, filename)


# -- ids ------------------------------------------------------------------------

# Other ones every time the game is started: a page from before would take one player for another.
_FIRST_NUMBER = int(time.time() * 1000)


class IdRegistry:
    """Gives everything it is shown an id, and the same object always the same one."""

    def __init__(self, prefix: Optional[str] = None):
        self.by_id: Dict[object, object] = {}
        self.id_of: Dict[int, object] = {}  # by `id(value)`; `by_id` keeps the value alive
        self._prefix = prefix
        self._numbers = itertools.count(_FIRST_NUMBER)  # several requests may ask at the same time

    def register(self, value) -> object:
        known = self.id_of.get(id(value))
        if known is None:
            number = next(self._numbers)
            known = number if self._prefix is None else f"{self._prefix}{number}"
            self.by_id[known], self.id_of[id(value)] = value, known
        return known


_players, _teams, _matches = IdRegistry(), IdRegistry("t"), IdRegistry("m")
_PLAYER_BY_ID: Dict[int, Player] = _players.by_id
_ID_BY_PLAYER: Dict[int, int] = _players.id_of
_TEAMS: Dict[str, Team] = _teams.by_id
_MATCH_RESULTS: Dict[str, MatchResult] = _matches.by_id


def _register(players: Iterable[Player]) -> None:
    for player in players:
        _players.register(player)


def _register_team(team: Team) -> str:
    return _teams.register(team)


def _register_match(result: MatchResult) -> str:
    return _matches.register(result)


def _players_by_id(player_ids: Optional[Iterable[int]]) -> List[Player]:
    """Without the ids nobody knows: the page may be older than the game that is running."""
    return [_PLAYER_BY_ID[player_id] for player_id in player_ids or () if player_id in _PLAYER_BY_ID]


def _player_json(p: Player) -> dict:
    return {
        "id": _ID_BY_PLAYER[id(p)],
        "name": p.name,
        "nation": p.nation,
        "era": p.era,
        "natural_position": p.natural_position.value,
        "positions": [position.value for position in p.positions],
        "natural_fit": round(p.best_rating, 1),  # how good he is where he is best
        "data_source": p.data_source,
        "notes": p.notes,
        **({"club": p.club} if p.club else {}),
        **({"salary": p.salary, "contract_years_left": p.contract_years_left, "is_marquee": p.is_marquee,
            "real_nation": p.real_nation} if p.salary is not None else {}),
    }
