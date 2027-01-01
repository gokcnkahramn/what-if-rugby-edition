"""Save/load a drafted `Team` (lineup + bench + captain) to a plain JSON
file - so a squad you spent time drafting in the interactive CLI or web UI
doesn't have to be rebuilt from scratch next time, and can be shared as a
file independent of this machine's network/data cache.

The whole `Player` (attributes, nation, era, notes, data_source) is
serialized inline, not just a reference into a pool - so a loaded squad
works completely offline, even for a player who came from a live Wikipedia/
rugbydata pull or a specific historical season that isn't cached anymore.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from ..models.attributes import Attributes
from ..models.player import Player
from ..models.position import Position
from ..models.team import Lineup, Team

FORMAT_VERSION = 1
MAX_NAME_LENGTH = 100


def plain_name(value: object, whose: str) -> str:
    """`value` if it can be a name. Names typed by the user or read from a file
    end up on every screen and in saved reports, so HTML has no place in them.
    ValueError says whose name is wrong."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{whose} name is missing")
    if len(value) > MAX_NAME_LENGTH:
        raise ValueError(f"{whose} name is longer than {MAX_NAME_LENGTH} characters")
    if "<" in value or ">" in value:
        raise ValueError(f"{whose} name can't contain < or >")
    return value


def _player_to_dict(player: Player) -> dict:
    return {
        "name": player.name,
        "nation": player.nation,
        "natural_position": player.natural_position.value,
        "also_plays": [position.value for position in player.also_plays],
        "attributes": player.attributes.as_dict(),
        "era": player.era,
        "notes": player.notes,
        "data_source": player.data_source,
    }


def _player_from_dict(data: dict) -> Player:
    return Player(
        name=plain_name(data["name"], "a player's"),
        nation=plain_name(data["nation"], "a nation's"),
        natural_position=Position(data["natural_position"]),
        also_plays=tuple(Position(value) for value in data.get("also_plays", ())),
        attributes=Attributes.from_dict(data["attributes"]),
        era=data.get("era"),
        notes=data.get("notes", ""),
        data_source=data.get("data_source", "manual"),
    )


def team_to_dict(team: Team) -> dict:
    """Builds the JSON-ready structure for one `Team`. Players are
    deduplicated by identity so a bench player who's also referenced
    elsewhere isn't written out twice."""
    players: list = []
    index_by_identity: dict = {}

    def player_index(player: Player) -> int:
        key = id(player)
        if key not in index_by_identity:
            index_by_identity[key] = len(players)
            players.append(_player_to_dict(player))
        return index_by_identity[key]

    starters = {
        position.value: player_index(slot.player)
        for position, slot in team.lineup.starters.items()
    }
    bench = [player_index(p) for p in team.lineup.bench]
    captain = player_index(team.lineup.captain) if team.lineup.captain else None

    return {
        "format_version": FORMAT_VERSION,
        "name": team.name,
        "short_code": team.short_code,
        "players": players,
        "starters": starters,
        "bench": bench,
        "captain": captain,
    }


def team_from_dict(data: dict) -> Team:
    """The team in a file. The file may come from anybody: ValueError says what
    is wrong with it."""
    try:
        return _team_from_dict(data)
    except (KeyError, IndexError, TypeError, AttributeError) as e:
        raise ValueError(f"this is not a team file ({type(e).__name__}: {e})") from e


def _team_from_dict(data: dict) -> Team:
    players = [_player_from_dict(p) for p in data["players"]]

    lineup = Lineup()
    for pos_value, idx in data["starters"].items():
        lineup.set_starter(Position(pos_value), players[idx])
    for idx in data.get("bench", []):
        lineup.add_bench(players[idx])
    if data.get("captain") is not None:
        lineup.captain = players[data["captain"]]

    name = plain_name(data["name"], "the team's")
    short_code = plain_name(data.get("short_code", name[:3].upper()), "the team's short")
    return Team(name=name, short_code=short_code, lineup=lineup)


def save_team(team: Team, path: Union[str, Path]) -> None:
    Path(path).write_text(json.dumps(team_to_dict(team), indent=2, ensure_ascii=False), encoding="utf-8")


def load_team(path: Union[str, Path]) -> Team:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return team_from_dict(data)
