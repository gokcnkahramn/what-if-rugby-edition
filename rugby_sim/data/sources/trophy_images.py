"""Real trophy PHOTOS (not competition crests/logos) for the Trophy
Cabinet (14c) - a physical cup/shield, not a federation emblem.

Unlike `team_logos.py`/`competition_logos.py`, a trophy photo isn't a
field inside the competition's own Wikipedia infobox - there's no
generic `trophy =` field to parse. So this is a hand-verified, explicit
Commons filename per trophy, each confirmed live (via MediaWiki's
imageinfo API) to actually resolve and to actually depict that
competition's real trophy:

- Rugby World Cup -> Webb Ellis Cup (dedicated Wikipedia article, own
  infobox photo).
- Top 14 -> Bouclier de Brennus (dedicated Wikipedia article's page
  image).
- Six Nations, Premiership, URC, Champions Cup, Super Rugby Pacific -> a
  real Commons photo (or, for Champions Cup, a vector graphic - no real
  photo found) of that competition's own trophy, found via Commons file
  search / the "Trophies of rugby union" Commons category.
- Rugby Championship, Challenge Cup, Rugby Europe Championship, Nations
  Championship, Pacific Nations Cup -> Commons/Wikipedia had no usable
  result for these (see below), so these 5 are real photos the user
  themselves sourced and handed over directly (official competition/press
  photos, cropped to isolate the trophy) rather than fetched from
  Wikipedia - placed straight in `LOGO_DIR` as `trophy_<id>.png`, no
  Commons filename to record here (`TROPHY_IMAGE_FILES[id] = None` marks
  "no fetch, already cached by hand" so `get_trophy_image_path` still
  serves them without trying to re-fetch).

Autumn Nations Series still has no image here - it has no single physical
trophy at all (it's an umbrella name for a set of standalone bilateral
Tests, confirmed via its own Wikipedia article - no infobox, no
pageimage). The Trophy Cabinet UI falls back to the existing competition
logo (`competition_logos.py`) for any id missing here, same "no fake
data" convention as every other module in this project.
"""

from __future__ import annotations

import logging
import os
from typing import Dict, Optional

from .team_logos import CLUB_TROPHY_DIR, NATIONAL_TROPHY_DIR, _ensure_png, _fetch_thumbnail_png

logger = logging.getLogger(__name__)

# Same national/club split `competition_logos.py` uses for its own
# tournament logos, applied here to trophy photos - see `web/logos`'s own
# national/club directory split.
CLUB_TROPHY_CODES = {
    "premiership", "top14", "urc", "super_rugby", "champions_cup", "challenge_cup",
    "pro_d2", "currie_cup", "japan_league_one",
}


def _trophy_dir_for(trophy_id: str) -> str:
    return CLUB_TROPHY_DIR if trophy_id in CLUB_TROPHY_CODES else NATIONAL_TROPHY_DIR

# trophy catalog id -> Commons filename to fetch, or `None` if the real
# photo was sourced by hand and already placed directly at
# `LOGO_DIR/trophy_<id>.png` (see module docstring).
TROPHY_IMAGE_FILES: Dict[str, Optional[str]] = {
    "world_cup": "Webb Ellis Cup, 2013 (cropped) (cropped).jpg",
    "top14": "BouclierBrennusRugby.png",
    "six_nations": "Six Nations trophy.jpg",
    "premiership": "Premiership Rugby trophy.jpg",
    "urc": "The United Rugby Championship trophy in 2024.png",
    "champions_cup": "European Rugby Champions Cup Trophy.svg",
    # Real photo of the physical Super 12/14/15 -> Super Rugby Pacific cup
    # (same trophy lineage across rebrandings, same simplification already
    # used for Premiership's sponsor-renamed trophy) - confirmed live via
    # Commons' own "Trophies of rugby union" category + file metadata: a
    # real photo taken at the actual 2006 Super 14 Final (Crusaders v
    # Hurricanes, Jade Stadium).
    "super_rugby": "Super14 Cup.JPG",
    # Hand-sourced by the user (official photos), no Commons equivalent found.
    "rugby_championship": None,
    "challenge_cup": None,
    "rugby_europe_championship": None,
    "nations_championship": None,
    "pacific_nations_cup": None,
    # The user confirmed this should use the same Nations Championship
    # trophy photo - the Autumn Nations Series November windows are now
    # folded into the Nations Championship's own silverware (see
    # `season.py`'s nations_championship/autumn_nations_series fallback
    # relationship), so it's the same real trophy, not a placeholder.
    "autumn_nations_series": None,
    # Hand-sourced by the user (official photos), no Commons equivalent
    # confirmed - Pro D2 has no single uniquely-named trophy (the champion
    # is simply the playoff final winner, per research), Currie Cup is the
    # physical cup itself.
    "pro_d2": None,
    "currie_cup": None,
    # Hand-sourced by the user - Japan Rugby League One's real trophy is
    # a physical cup awarded to the playoff final winner.
    "japan_league_one": None,
}


def get_trophy_image_path(trophy_id: str) -> Optional[str]:
    """Returns the on-disk path to this trophy's cached PNG photo,
    fetching it on first use. Returns None if this trophy has no
    confirmed real photo (caller should fall back to the competition
    logo - never raises)."""
    if trophy_id not in TROPHY_IMAGE_FILES:
        return None
    trophy_dir = _trophy_dir_for(trophy_id)
    os.makedirs(trophy_dir, exist_ok=True)
    cache_path = os.path.join(trophy_dir, f"trophy_{trophy_id}.png")
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path
    filename = TROPHY_IMAGE_FILES[trophy_id]
    if not filename:
        return None  # hand-sourced entry with no cached file yet - nothing to fetch
    content = _fetch_thumbnail_png(filename, width=480)
    if not content:
        return None
    with open(cache_path, "wb") as f:
        f.write(_ensure_png(content))
    return cache_path


def fetch_all_trophy_images() -> Dict[str, bool]:
    """Pre-fetches every known trophy photo to disk - run once
    (`python -m rugby_sim.data.sources.trophy_images`). A hand-sourced
    entry (`None` filename) is "fetched" trivially if already cached."""
    results = {}
    for trophy_id in TROPHY_IMAGE_FILES:
        results[trophy_id] = bool(get_trophy_image_path(trophy_id))
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    results = fetch_all_trophy_images()
    ok = [c for c, found in results.items() if found]
    fail = [c for c, found in results.items() if not found]
    logger.info("Trophy images cached: %d/%d", len(ok), len(results))
    if fail:
        logger.info("Failed (not an error - will fall back to logo): %s", ', '.join(fail))
