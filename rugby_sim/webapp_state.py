"""Shared Flask app instance + cross-cutting in-memory state for the web UI.

`webapp.py` grew into one 3400+ line monolith mixing many unrelated route
groups (team builder, classic matches, single/live match engine, tournament
mode, season mode, draft mode, reference-data catalog) around a handful of
shared in-memory registries that every one of those groups touches - the
player-id registry, the team registry, and the match-result registry. This
module holds exactly that shared state (and the small accessor functions
tied directly to it), plus the `app` object itself, so every split-out
blueprint module can import it without re-creating it or risking two
different copies of the same "global" dict. See `tournament/report.py`'s own
module docstring for the same kind of split, applied there to
`tournament.py` instead of `webapp.py`.

Single-process, single-user, local-only tool: team/player state lives in
plain in-memory dicts (`_TEAMS`, `_PLAYER_BY_ID`), reset whenever the server
restarts. Not meant to be exposed on a network or shared between browser
tabs expecting isolation.
"""

from __future__ import annotations

import os
from typing import Dict, List

from flask import Flask, send_from_directory

from .engine.match_engine import MatchResult
from .models import Player, Team

app = Flask(__name__, static_folder=None)

# A priority order of generally-strong unions, used to auto-fill a custom
# tournament's teams you didn't name yourself ("mostly the best ones").
# Not a ranking claim beyond "reasonable depth of real data" - just a
# sensible default fill order.
STRONG_UNIONS_FILL_ORDER = [
    "NZL", "RSA", "FRA", "IRE", "ENG", "ARG", "AUS", "WAL", "SCO", "ITA",
    "FIJ", "JPN", "GEO", "SAM", "TGA", "ROU", "USA", "CAN", "URU", "POR",
    "ESP", "CHI", "NAM",
]

# -- player id registry (stable ids for the frontend to reference) --------
_PLAYER_BY_ID: Dict[int, Player] = {}
_ID_BY_PLAYER: Dict[int, int] = {}  # keyed by python id(player)
_next_id = 1


def _register(players: List[Player]) -> None:
    global _next_id
    for p in players:
        key = id(p)
        if key not in _ID_BY_PLAYER:
            _ID_BY_PLAYER[key] = _next_id
            _PLAYER_BY_ID[_next_id] = p
            _next_id += 1


def _dedupe_players_by_name(players: List[Player]) -> List[Player]:
    """Merging several sources into one pool (e.g. draft mode's union codes
    + historical squads + Legends) can genuinely include the same real
    person twice - each source builds its own fresh `Player` objects, so
    they're distinct by identity even when they're the same athlete (same
    convention/problem `build_union_pool` already handles *within* one
    union's own pool, see README - this is the same fix applied across a
    multi-source merge). Keeps whichever occurrence came first."""
    seen = set()
    deduped = []
    for p in players:
        if p.name in seen:
            continue
        seen.add(p.name)
        deduped.append(p)
    return deduped


def _player_json(p: Player) -> dict:
    return {
        "id": _ID_BY_PLAYER[id(p)],
        "name": p.name,
        "nation": p.nation,
        "era": p.era,
        "natural_position": p.natural_position.value,
        # Fit rating at their own natural position - not the same as /api/rank's
        # "fit", which is rated against whatever target position *you're*
        # filling (e.g. a flanker's /api/rank "fit" when considering them for
        # No. 8 is lower than this). This is just "how good are they at their
        # own normal job" - useful anywhere a player is listed without a
        # specific slot in mind yet, like the draft mode pool/roster lists.
        "natural_fit": round(p.rating_at(p.natural_position), 1),
        "data_source": p.data_source,
        "notes": p.notes,
        **({"club": p.club} if p.club else {}),
        **({"salary": p.salary, "contract_years_left": p.contract_years_left, "is_marquee": p.is_marquee,
            "real_nation": p.real_nation} if p.salary is not None else {}),
    }


# -- team registry ----------------------------------------------------------
_TEAMS: Dict[str, Team] = {}
_next_team_id = 1


def _register_team(team: Team) -> str:
    global _next_team_id
    team_id = f"t{_next_team_id}"
    _next_team_id += 1
    _TEAMS[team_id] = team
    return team_id


# -- match-result registry (so a tournament's individual matches can be
# drilled into afterwards, same detail as a single friendly) ---------------
_MATCH_RESULTS: Dict[str, MatchResult] = {}
_next_match_id = 1
# A tournament's progress/results-so-far gets rebuilt from scratch on every
# status poll (see `_tournament_session_state_json`) - this caches one
# `match_id` per result (keyed by python id(result)) so re-describing the
# same already-played match across polls doesn't keep minting fresh ids for
# it, which would break any link to it (e.g. from the injury report below)
# saved from an earlier poll.
_MATCH_ID_BY_RESULT: Dict[int, str] = {}


def _register_match(result: MatchResult) -> str:
    global _next_match_id
    existing = _MATCH_ID_BY_RESULT.get(id(result))
    if existing is not None:
        return existing
    match_id = f"m{_next_match_id}"
    _next_match_id += 1
    _MATCH_RESULTS[match_id] = result
    _MATCH_ID_BY_RESULT[id(result)] = match_id
    return match_id


# -- static frontend ----------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(_web_dir(), "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(_web_dir(), filename)


def _web_dir():
    import os
    return os.path.join(os.path.dirname(__file__), "web")
