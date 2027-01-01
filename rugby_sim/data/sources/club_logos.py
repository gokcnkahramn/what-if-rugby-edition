"""Real club crests (PNG, transparent background) for the web UI - same
exact pipeline as `team_logos.py` (that module's own MediaWiki
imageinfo-thumbnail/alpha-flood-fill machinery is reused directly, not
duplicated), just reading a different infobox field.

A domestic rugby CLUB's Wikipedia page uses `{{Infobox rugby team}}`, which
carries its crest in a plain `| image = <File name>.svg|png` field - not the
`| Badge = ` field `{{Infobox national rugby team}}` uses for a national
union (confirmed live, e.g. Leicester Tigers: `image = Leicester Tigers
logo.svg`). Results are cached to the SAME on-disk directory as national
crests (`rugby_sim/web/logos/<code>.png`, keyed by this project's own club
code, e.g. "LEI" - never collides with a union code, both registries are
disjoint 3-letter sets by construction) and served through the identical
`/logos/<code>.png` static route - the frontend's `logoImgHtml`/`LOGOS` map
never needs to know "club" and "union" are two different sources.
"""

from __future__ import annotations

import logging
import re
from typing import Dict, Optional

from .club_registry import CLUB_REGISTRY
from .team_logos import CLUB_CREST_DIR, _clean_filename, _fetch_thumbnail_png, safe_logo_stem
from .wikipedia_squad import fetch_wikitext

logger = logging.getLogger(__name__)

# `club_list.py` names no page of the Kavaliers, because a page there is asked for a squad as well.
CLUB_LOGO_PAGES: Dict[str, str] = {
    **{e.code: e.wiki_page_title for e in CLUB_REGISTRY if e.wiki_page_title}, "KAV": "Boland Cavaliers",
}

_IMAGE_FIELD_RE = re.compile(r"\|\s*image\s*=\s*([^\n|]+)")

# A real, confirmed exception (not guessed): RC Toulon's own English
# Wikipedia infobox still names `image = RCT LOGO.png`, but that exact file
# has since been deleted/renamed there - neither Commons nor enwiki resolve
# it anymore (checked live). The club's CURRENT real crest is hosted
# locally on the French Wikipedia article instead (`Rugby club toulonnais`,
# its own `logo =` field), confirmed live via that page's own wikitext -
# used as a fallback only when the normal enwiki/Commons lookup fails,
# same "document the real exception" convention as `team_logos.py`'s own
# Barbarians/Lions/Pacific Islanders direct-file pins.
_FRWIKI_API = "https://fr.wikipedia.org/w/api.php"
_FRWIKI_LOGO_FALLBACKS: Dict[str, str] = {
    "TLN": "Logo RC Toulon (3 Étoiles) 2020.svg",
    # Nice was called Stade Niçois in the season it has in the game. Its page shows the crest of
    # today's Nissa Rugby, this is the one of 2020 to 2025.
    "NIC": "Logo Stade Niçois Rugby - 2020.svg",
}


def _extract_image_filename(club_code: str) -> Optional[str]:
    title = CLUB_LOGO_PAGES.get(club_code)
    if not title:
        return None
    wikitext = fetch_wikitext(title)
    if not wikitext:
        return None
    m = _IMAGE_FIELD_RE.search(wikitext)
    if not m:
        return None
    return _clean_filename(m.group(1))


def get_club_logo_path(club_code: str) -> Optional[str]:
    """Returns the on-disk path to this club's cached PNG crest, fetching
    and rasterizing it on first use (same convention as `team_logos.
    get_logo_path` - never raises, `None` just means no crest to show)."""
    import os

    os.makedirs(CLUB_CREST_DIR, exist_ok=True)
    cache_path = os.path.join(CLUB_CREST_DIR, f"{safe_logo_stem(club_code)}.png")
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path

    filename = _extract_image_filename(club_code)
    content = _fetch_thumbnail_png(filename) if filename else None
    if not content and club_code in _FRWIKI_LOGO_FALLBACKS:
        content = _fetch_thumbnail_png(_FRWIKI_LOGO_FALLBACKS[club_code], extra_api_bases=(_FRWIKI_API,))
    if not content:
        return None
    with open(cache_path, "wb") as f:
        f.write(content)
    return cache_path


def fetch_all_club_logos() -> Dict[str, bool]:
    """Pre-fetches every registered club's crest to disk - run once
    (`python -m rugby_sim.data.sources.club_logos`), same convention as
    `team_logos.fetch_all_logos`."""
    results = {}
    for code in {**CLUB_LOGO_PAGES, **_FRWIKI_LOGO_FALLBACKS}:
        results[code] = bool(get_club_logo_path(code))
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    results = fetch_all_club_logos()
    ok = [c for c, found in results.items() if found]
    fail = [c for c, found in results.items() if not found]
    logger.info("Club logos cached: %d/%d", len(ok), len(results))
    if fail:
        logger.info("No usable image= field found for these (not an error): %s", ', '.join(fail))
