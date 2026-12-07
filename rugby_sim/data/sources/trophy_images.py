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
- Six Nations, Premiership, URC, Champions Cup -> a real Commons photo
  (or, for Champions Cup, a vector graphic - no real photo found) of
  that competition's own trophy, found via Commons file search.

The remaining catalog entries (Rugby Championship, Super Rugby Pacific,
Challenge Cup, Autumn Nations Series, Pacific Nations Cup, Rugby Europe
Championship, Nations Championship) have NO confirmed real trophy photo
on Commons as of this writing (searched live, no clean dedicated result -
Rugby Championship's own search results were dominated by other
competitions' trophies, Super Rugby Pacific/Autumn Nations Series/Pacific
Nations Cup/Rugby Europe Championship had no relevant hits at all) - so
they're deliberately left out of this dict rather than guessed at. The
Trophy Cabinet UI falls back to the existing competition logo
(`competition_logos.py`) for any id missing here, same "no fake data"
convention as every other module in this project.
"""

from __future__ import annotations

import os
from typing import Dict, Optional

from .team_logos import LOGO_DIR, _ensure_png, _fetch_thumbnail_png

# trophy catalog id (matches app.js's TROPHY_CATALOG ids) -> real,
# hand-verified Commons filename of that competition's own trophy.
TROPHY_IMAGE_FILES: Dict[str, str] = {
    "world_cup": "Webb Ellis Cup, 2013 (cropped) (cropped).jpg",
    "top14": "BouclierBrennusRugby.png",
    "six_nations": "Six Nations trophy.jpg",
    "premiership": "Premiership Rugby trophy.jpg",
    "urc": "The United Rugby Championship trophy in 2024.png",
    "champions_cup": "European Rugby Champions Cup Trophy.svg",
}


def get_trophy_image_path(trophy_id: str) -> Optional[str]:
    """Returns the on-disk path to this trophy's cached PNG photo,
    fetching it on first use. Returns None if this trophy has no
    confirmed real photo (caller should fall back to the competition
    logo - never raises)."""
    filename = TROPHY_IMAGE_FILES.get(trophy_id)
    if not filename:
        return None
    os.makedirs(LOGO_DIR, exist_ok=True)
    cache_path = os.path.join(LOGO_DIR, f"trophy_{trophy_id}.png")
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path
    content = _fetch_thumbnail_png(filename, width=480)
    if not content:
        return None
    with open(cache_path, "wb") as f:
        f.write(_ensure_png(content))
    return cache_path


def fetch_all_trophy_images() -> Dict[str, bool]:
    """Pre-fetches every known trophy photo to disk - run once
    (`python -m rugby_sim.data.sources.trophy_images`)."""
    results = {}
    for trophy_id in TROPHY_IMAGE_FILES:
        results[trophy_id] = bool(get_trophy_image_path(trophy_id))
    return results


if __name__ == "__main__":
    results = fetch_all_trophy_images()
    ok = [c for c, found in results.items() if found]
    fail = [c for c, found in results.items() if not found]
    print(f"Trophy images cached: {len(ok)}/{len(results)}")
    if fail:
        print(f"Failed (not an error - will fall back to logo): {', '.join(fail)}")
