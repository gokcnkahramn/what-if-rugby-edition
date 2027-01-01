"""Endpoints that say which pictures there are: crests, logos of competitions, trophies,
boards around the pitch and stadiums. And what every team wears.

They were fetched ahead by the modules named below and are served as files. One that is
missing is just not shown.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from flask import Blueprint, jsonify

from .data.sources.background_image import HOME_GROUNDS, STADIUM_PHOTOS, large_grounds_in
from .data.sources.club_away_colors import CLUB_AWAY_COLORS
from .data.sources.club_colors import CLUB_COLORS
from .data.sources.club_kit_patterns import CLUB_KIT_PATTERNS
from .data.sources.club_registry import CLUBS_BY_CODE
from .data.sources.competition_logos import CLUB_COMPETITION_CODES, COMPETITION_LOGO_PAGES, HAND_SOURCED_LOGO_CODES
from .data.sources.team_away_colors import TEAM_AWAY_COLORS
from .data.sources.team_colors import TEAM_COLORS
from .data.sources.team_kit_patterns import TEAM_KIT_PATTERNS
from .data.sources.team_logos import HISTORICAL_NATION_ALIASES, TEAM_LOGO_PAGES, safe_logo_stem
from .data.sources.trophy_images import CLUB_TROPHY_CODES, TROPHY_IMAGE_FILES
from .data.sources.union_registry import NATION_TO_CODE
from .tournament.world_cup_2027 import HOST_NATION
from .webapp_state import WEB, app

bp = Blueprint("pictures", __name__)

NATIONAL_CODES = [*TEAM_LOGO_PAGES, "BAR", "LIO", "PAC"]


def _there(paths: Dict[str, str]) -> Dict[str, str]:
    """The addresses of those that are there. An empty file is a download that failed."""
    files = {name: Path(WEB, path) for name, path in paths.items()}
    return {name: f"/{paths[name]}" for name, file in files.items() if file.is_file() and file.stat().st_size}


def _folder(is_club: bool, kind: str) -> str:
    return f"logos/{'club' if is_club else 'national'}/{kind}"


@bp.get("/api/logos")
def api_logos():
    """Everything by a team's code; `name_to_code` for whoever knows only its name. Countries
    and clubs share these tables, so a club can't have the code of a country. `clubs`: which
    codes are those of clubs, because they don't change their shirts like countries do."""
    crests = {
        code: f"{_folder(is_club, 'crests')}/{safe_logo_stem(code)}.png"
        for is_club, codes in ((False, NATIONAL_CODES), (True, CLUBS_BY_CODE)) for code in codes
    }
    former = {old: NATION_TO_CODE[now] for old, now in HISTORICAL_NATION_ALIASES.items() if now in NATION_TO_CODE}
    clubs = {club.name: club.code for club in CLUBS_BY_CODE.values()}
    return jsonify({
        "logos": _there(crests),
        "name_to_code": {**NATION_TO_CODE, **former, **clubs},
        "clubs": list(CLUBS_BY_CODE),
        "colors": {**TEAM_COLORS, **CLUB_COLORS},
        "patterns": {**TEAM_KIT_PATTERNS, **CLUB_KIT_PATTERNS},
        "away_colors": {**TEAM_AWAY_COLORS, **CLUB_AWAY_COLORS},
    })


@bp.get("/api/competition_logos")
def api_competition_logos():
    codes = {*COMPETITION_LOGO_PAGES, *HAND_SOURCED_LOGO_CODES}
    return jsonify({"logos": _there({
        code: f"{_folder(code in CLUB_COMPETITION_CODES, 'tournaments')}/comp_{code}.png" for code in codes
    })})


@bp.get("/api/trophy_images")
def api_trophy_images():
    """Photos of real trophies. A competition without one is shown by its logo."""
    return jsonify({"images": _there({
        code: f"{_folder(code in CLUB_TROPHY_CODES, 'trophies')}/trophy_{code}.png" for code in TROPHY_IMAGE_FILES
    })})


@bp.get("/api/pitch_ad_boards")
def api_pitch_ad_boards():
    """The boards of a competition by the code of its logo, some clubs' ones also as `<code>_alt`."""
    boards = {}
    for is_club in (False, True):
        folder = _folder(is_club, "adboards")
        for file in Path(WEB, folder).glob("adboard_*.png"):
            boards[file.stem.removeprefix("adboard_")] = f"{folder}/{file.name}"
    return jsonify({"boards": _there(boards)})


@bp.get("/api/backgrounds")
def api_backgrounds():
    """Photos of stadiums. Their licences ask for the author's name, so the page shows it.
    `homes`: whose ground is which. `world_cups`: where each of them is or was played."""
    there = _there({key: f"backgrounds/{key}.jpg" for key in STADIUM_PHOTOS})
    return jsonify({
        "backgrounds": {
            key: {"url": address, "caption": photo.caption, "license": photo.license, "author": photo.author, "large": photo.large}
            for key, address in there.items() for photo in [STADIUM_PHOTOS[key]]
        },
        "homes": {code: key for code, key in HOME_GROUNDS.items() if key in there},
        "world_cups": {year: [key for key in large_grounds_in(host) if key in there] for year, host in HOST_NATION.items()},
    })


app.register_blueprint(bp)
