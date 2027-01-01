"""Real tournament/competition logos (PNG, transparent where the source
has alpha) - same exact pipeline as `team_logos.py` (that module's own
`_fetch_thumbnail_png`/`_ensure_png` are reused here unchanged), just
pointed at a competition's own Wikipedia infobox `logo =` field instead of
a national team's `Badge =` field.

Confirmed live (not guessed): `{{Infobox rugby league football
competition}}`/`{{Infobox rugby union competition}}` both use a `logo =`
field the same way a team infobox uses `Badge =`. Coverage is real but
uneven - `Rugby Europe Championship`'s own page has an empty `logo =`
field and `Autumn Nations Series` has no dedicated article at all, so
neither resolves through this module's own Wikipedia-fetch pipeline.

`HAND_SOURCED_LOGO_CODES` covers these and `international_test_matches`
(a catch-all bucket this project invented - see `real_fixtures.py` - that
has no real competition article of its own at all) - the user supplied
these 3 logos directly (official competition marks), already placed at
`LOGO_DIR/comp_<code>.png`, no fetch needed. `/api/competition_logos`
reports a code as available if EITHER this module's own Wikipedia fetch
found a `logo =` field OR the code is in this hand-sourced set and its
file is cached - same "a missing logo just falls back to no image"
convention `team_logos.py` already uses, not an error.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Dict, Optional

from .team_logos import (
    CLUB_TOURNAMENT_DIR, NATIONAL_TOURNAMENT_DIR, _clean_filename, _ensure_png, _fetch_thumbnail_png,
)
from .wikipedia_squad import fetch_wikitext

logger = logging.getLogger(__name__)

# The 6 domestic/cross-league CLUB competitions this project tracks -
# everything else in `COMPETITION_LOGO_PAGES`/`HAND_SOURCED_LOGO_CODES` is a
# national/international competition. Used only to pick which of
# `CLUB_TOURNAMENT_DIR`/`NATIONAL_TOURNAMENT_DIR` a code's cached logo lives
# in (see `web/logos`'s own national/club split).
CLUB_COMPETITION_CODES = {"premiership", "top14", "urc", "super_rugby", "champions_cup", "challenge_cup", "pro_d2", "currie_cup", "japan_league_one"}


def _tournament_dir_for(competition_code: str) -> str:
    return CLUB_TOURNAMENT_DIR if competition_code in CLUB_COMPETITION_CODES else NATIONAL_TOURNAMENT_DIR

# competition code -> Wikipedia page title. Codes match
# `rugby_sim.tournament.real_fixtures.list_tournaments()` for the 6 real
# round-robin competitions, plus 2 World Cup codes (the current/future
# draw and the historical-editions generic article - both reused as-is
# for every historical Six Nations/Rugby Championship year too, since
# federation/tournament branding is stable far longer than any one
# season - same simplification `team_logos.py` already documents for
# historical team crests).
COMPETITION_LOGO_PAGES: Dict[str, str] = {
    "six_nations": "Six Nations Championship",
    "rugby_championship": "The Rugby Championship",
    "nations_championship": "Nations Championship",
    "pacific_nations_cup": "Pacific Nations Cup",
    "world_cup": "Rugby World Cup",
    "world_cup_2027": "2027 Rugby World Cup",
    # The real World Rugby Men's 15s Dream Team of the Year uses the
    # governing body's own real logo as its "crest" (see `dream_team.py`) -
    # it's an honour, not a real competing union, so it has no crest of
    # its own to reuse.
    "world_rugby": "World Rugby",
    # No dedicated article / empty `logo =` field, confirmed live - no
    # entry means `get_competition_logo_path` always returns None for
    # these, exactly like a union with no `Badge =` field.

    # Classic Matches wants the REAL, edition-specific Rugby World Cup
    # emblem for an RWC-tagged match (each edition has its own distinct
    # real logo, confirmed live for all 8 professional-era editions) rather
    # than the generic current `world_cup` logo above - `"rwc_<year>"` is
    # the key `logoOf` in `web/js/core/pictures.js` looks for first.
    # Six Nations/Rugby Championship Classic Matches reuse the two generic
    # competition logos above instead - those competitions don't have a
    # distinct emblem per individual year the way a World Cup does.
    "rwc_1995": "1995 Rugby World Cup",
    "rwc_1999": "1999 Rugby World Cup",
    "rwc_2003": "2003 Rugby World Cup",
    "rwc_2007": "2007 Rugby World Cup",
    "rwc_2011": "2011 Rugby World Cup",
    "rwc_2015": "2015 Rugby World Cup",
    "rwc_2019": "2019 Rugby World Cup",
    "rwc_2023": "2023 Rugby World Cup",

    # Trophy Cabinet (14c): the 4 domestic club leagues + the 2 European
    # cross-league cups, each confirmed live to have a real `logo =` field
    # on its own competition-article infobox (`{{Infobox rugby union
    # competition}}`), same pipeline as every entry above.
    "premiership": "Premiership Rugby",
    "top14": "Top 14",
    "urc": "United Rugby Championship",
    "super_rugby": "Super Rugby Pacific",
    "champions_cup": "European Rugby Champions Cup",
    "challenge_cup": "EPCR Challenge Cup",

    # Pro D2 (France, 2nd tier) and Currie Cup (South Africa) - added
    # alongside their own full club-league registration in
    # `club_registry.py` - both confirmed live to have a real `logo =`
    # field on their own competition-article infobox, same pipeline.
    "pro_d2": "Pro D2",
    "currie_cup": "Currie Cup",

    # Japan Rugby League One - added alongside its own full club-league
    # registration in `club_registry.py` - confirmed live to have a real
    # `logo =` field on its own competition-article infobox, same pipeline.
    "japan_league_one": "Japan Rugby League One",
}

# Codes whose `comp_<code>.png` is placed directly by hand (no Wikipedia
# page/field to fetch from) - see module docstring.
HAND_SOURCED_LOGO_CODES = {
    "autumn_nations_series",
    "rugby_europe_championship",
    # World Rugby Hall of Fame emblem (Animation test's "Hall of Fame
    # Legends" fixed-matchup team isn't a real union, same reasoning as the
    # Dream Team's own World Rugby fallback) - user-supplied PNG, no
    # Wikipedia page to fetch it from.
    "hof",
    "international_test_matches",
}

_LOGO_FIELD_RE = re.compile(r"\|\s*logo\s*=\s*([^\n|]+)")


def _extract_logo_filename(competition_code: str) -> Optional[str]:
    title = COMPETITION_LOGO_PAGES.get(competition_code)
    if not title:
        return None
    wikitext = fetch_wikitext(title)
    if not wikitext:
        return None
    m = _LOGO_FIELD_RE.search(wikitext)
    if not m:
        return None
    name = _clean_filename(m.group(1))
    return name or None


def get_competition_logo_path(competition_code: str) -> Optional[str]:
    """Returns the on-disk path to this competition's cached PNG logo,
    fetching and rasterizing it on first use. Returns None if no logo
    could be resolved (never raises)."""
    tournament_dir = _tournament_dir_for(competition_code)
    os.makedirs(tournament_dir, exist_ok=True)
    cache_path = os.path.join(tournament_dir, f"comp_{competition_code}.png")
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path

    filename = _extract_logo_filename(competition_code)
    if not filename:
        return None
    content = _fetch_thumbnail_png(filename)
    if not content:
        return None
    with open(cache_path, "wb") as f:
        f.write(_ensure_png(content))
    return cache_path


def fetch_all_competition_logos() -> Dict[str, bool]:
    """Pre-fetches every known competition's logo to disk - run once
    (`python -m rugby_sim.data.sources.competition_logos`), same
    convention as `team_logos.fetch_all_logos`."""
    results = {}
    for code in COMPETITION_LOGO_PAGES:
        results[code] = bool(get_competition_logo_path(code))
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    results = fetch_all_competition_logos()
    ok = [c for c, found in results.items() if found]
    fail = [c for c, found in results.items() if not found]
    logger.info("Competition logos cached: %d/%d", len(ok), len(results))
    if fail:
        logger.info("No logo found (not an error): %s", ', '.join(fail))
