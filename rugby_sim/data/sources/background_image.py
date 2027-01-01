"""Photos of real stadiums for behind every screen: the grounds of the countries and the
clubs, and those on which the Classic Matches were played.

`web/backgrounds/photos.json` lists them, next to the pictures themselves (`<key>.jpg`):

    "ellis_park": {
        "caption": "Ellis Park Stadium, Johannesburg, South Africa",  # ends with the country
        "file": "Ellis Park Stadium.jpg",                # its name on Wikimedia Commons
        "license": "CC BY-SA 2.0", "author": "Leglo09",  # the page shows both with the photo
        "home_of": ["RSA", "LNS", "GLI"],                # codes of countries and clubs
        "large": true                                    # good for a match without hosts as well
    }

Every one was picked by eye: the whole ground or its stands, nobody anybody could recognise
from close up, and a licence that allows it, as Commons states it. The key of a ground is
the one it has in `venues.py`, if it is there.

Six clubs have another ground than the one they play on, because Commons has no good
photo of that: Griquas and Griffons the nearest stadium, the one in Bloemfontein; Nice the
large one of its city; the Ospreys the one they had until 2025; Urayasu and Valence the
place where they train.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .team_logos import _get_bytes, _get_json  # they wait when the site asks for it

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).resolve().parents[2] / "web" / "backgrounds"
WIDTH = 1920  # one of the few the site gives away


@dataclass(frozen=True)
class StadiumPhoto:
    caption: str
    file: str
    license: str
    author: str
    home_of: Tuple[str, ...] = ()
    large: bool = False

    @property
    def country(self) -> str:
        return self.caption.rpartition(", ")[2]


def _listed() -> Dict[str, StadiumPhoto]:
    photos = json.loads((FOLDER / "photos.json").read_text(encoding="utf-8"))
    return {key: StadiumPhoto(**{**photo, "home_of": tuple(photo.get("home_of", ()))}) for key, photo in photos.items()}


STADIUM_PHOTOS = _listed()
#: Code of a country or a club -> the photo of its ground.
HOME_GROUNDS = {code: key for key, photo in STADIUM_PHOTOS.items() for code in photo.home_of}


def large_grounds_in(country: str) -> List[str]:
    return [key for key, photo in STADIUM_PHOTOS.items() if photo.large and photo.country == country]


def _download(file: str) -> Optional[bytes]:
    query = urllib.parse.urlencode({
        "action": "query", "titles": f"File:{file}", "prop": "imageinfo", "iiprop": "url", "iiurlwidth": WIDTH, "format": "json",
    })
    answer = _get_json(f"https://commons.wikimedia.org/w/api.php?{query}") or {}
    for page in answer.get("query", {}).get("pages", {}).values():
        for info in page.get("imageinfo", []):
            return _get_bytes(info.get("thumburl") or info["url"])
    return None


def fetch_missing() -> List[str]:
    """Downloads the photos that are listed and not there yet. Returns what couldn't be had."""
    failed = []
    for key, photo in STADIUM_PHOTOS.items():
        target = FOLDER / f"{key}.jpg"
        if target.exists() and target.stat().st_size:
            continue
        content = _download(photo.file)
        if content:
            target.write_bytes(content)
        else:
            failed.append(key)
    return failed


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logger.info("Photos listed: %d. Not to be had: %s", len(STADIUM_PHOTOS), ", ".join(fetch_missing()) or "none")
