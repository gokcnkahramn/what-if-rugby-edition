"""Real team crests (PNG, transparent background) for the web UI, pulled
straight from each national team's own Wikipedia infobox - not invented,
not a generic placeholder.

How: every national-team Wikipedia page's `{{Infobox national rugby team}}`
has a `Badge = <File name>.svg|png` field (confirmed live across Tier 1,
Tier 2, Hong Kong/Zimbabwe). Whatever that file is - usually an SVG - is
resolved to a transparent-background PNG thumbnail via MediaWiki's own
imageinfo API (`iiurlwidth=`), which rasterizes an SVG's alpha channel
faithfully; no re-encoding or background-fill is done on our side. Results
are cached to disk (`rugby_sim/web/logos/<code>.png`) so this is a one-time
network cost per team, same convention as every other Wikipedia-sourced
pipeline in this project.

Historical-year squads reuse the *current* crest for that union - most
federation logos have been stable for decades, and sourcing a specific
historical year's exact logo for 20+ teams across 8 World Cup editions
isn't something Wikipedia's current-squad infobox gives us for free (that
would need a dedicated per-year image search per team, undocumented and
unverifiable at this scale) - this is a known, intentional simplification,
not silently papered over.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Dict, Optional

from .union_registry import UNION_REGISTRY
from .wikipedia_squad import USER_AGENT, fetch_wikitext

LOGO_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "web", "logos")
# Subfolders under `LOGO_DIR`: national vs club (the two logo "sources" this
# project ever draws from), each split further into crests (team/union
# badges), tournaments (`comp_<code>.png`), and trophies (`trophy_<id>.png`)
# - previously one single flat 120-file directory, reorganized for
# readability. Served at the same `/logos/<nested path>.png` static URL
# either way (see `webapp.py`'s catch-all static route - it already handles
# arbitrary nested paths, so this split needed no route changes, only these
# path-building constants and the writers/readers that use them).
NATIONAL_CREST_DIR = os.path.join(LOGO_DIR, "national", "crests")
NATIONAL_TOURNAMENT_DIR = os.path.join(LOGO_DIR, "national", "tournaments")
NATIONAL_TROPHY_DIR = os.path.join(LOGO_DIR, "national", "trophies")
CLUB_CREST_DIR = os.path.join(LOGO_DIR, "club", "crests")
CLUB_TOURNAMENT_DIR = os.path.join(LOGO_DIR, "club", "tournaments")
CLUB_TROPHY_DIR = os.path.join(LOGO_DIR, "club", "trophies")

# Windows reserves these device names (case-insensitively, for ANY
# extension - "CON.png" is just as blocked as bare "CON") - a real club
# code can collide with one (confirmed live: Connacht Rugby's own code is
# "CON", see `club_registry.py`). A file named exactly that breaks plain
# Win32 file APIs - git (via its POSIX/MSYS layer) can still read/write
# it, which is why this was invisible in this project's own tooling, but
# GitHub Desktop/Explorer/etc. hang or error on it. Every cache filename
# this project writes to `LOGO_DIR` from a short code should go through
# this first, not just clubs - a national union code could collide too,
# even though none currently does (checked live against `union_registry`).
_WINDOWS_RESERVED_NAMES = (
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def safe_logo_stem(code: str) -> str:
    """A cache-filename-safe stem for a short code - identical to `code`
    unless it collides with a reserved Windows device name, in which case
    a trailing underscore disambiguates it (`CON` -> `CON_`)."""
    return f"{code}_" if code.upper() in _WINDOWS_RESERVED_NAMES else code

# code -> Wikipedia page title for that union's national team article.
# Derived from `union_registry.UNION_REGISTRY` (the single source of truth
# for a union's Wikipedia page title, plus which unions this specific dict
# covers - 6 Rugby Europe Championship unions are deliberately excluded,
# `has_logo_page=False`, unverified whether their pages expose a `Badge=`
# field) - same contents as the hand-written dict this replaced. Mirrors
# `pool_builder.ALL_TEAM_IDS`/`NATION_DISPLAY` naming, plus the two
# Wikipedia-only 2027-draw unions and the Barbarians/Lions/Pacific
# Islanders (direct Commons files, not a national-team infobox, since
# they're invitational sides - see below).
TEAM_LOGO_PAGES: Dict[str, str] = {
    e.code: e.wiki_page_title for e in UNION_REGISTRY
    if e.wiki_page_title and e.has_logo_page
}

# A handful of historical nation names (pre-current naming/branding) that
# should visually fall back to today's equivalent union's crest.
HISTORICAL_NATION_ALIASES: Dict[str, str] = {
    "Western Samoa": "Samoa",
}

_BADGE_FIELD_RE = re.compile(r"\|\s*Badge\s*=\s*([^\n|]+)")

_BARBARIANS_FILE = "Barbarians.png"  # resolved directly via Commons, see fetch_team_logo("BAR")
# Same direct-Commons-file approach as the Barbarians - both the Lions and
# the Pacific Islanders use a different infobox template
# (`{{Infobox rugby team}}`'s `image=` field) than a national team's own
# `{{Infobox national rugby team}}`'s `Badge=` field, so these are pinned
# directly rather than parsed from the page (confirmed live - see
# `invitational_squads.py`'s own docstrings for the exact pages checked).
_LIONS_FILE = "British & Irish Lions logo (2023).svg"
_PACIFIC_ISLANDERS_FILE = "pacificislanderrugbylogo.JPG"


_WIKILINK_FILE_PREFIX_RE = re.compile(r"^\[\[\s*(?:file|image)\s*:\s*", re.IGNORECASE)


def _clean_filename(raw: str) -> str:
    """A `Badge=`/`image=` field is USUALLY just a bare filename, but a few
    real club infoboxes write it as a full `[[Image:...]]`/`[[File:...]]`
    wikilink instead (confirmed live: Munster Rugby's `image =
    [[Image:Munster Rugby logo.svg|225px|Munster Rugby Logo]]`) - the
    caller's own field regex already stops at the first `|`, so this just
    needs to strip the leading `[[Image:`/`[[File:` wikilink prefix (and a
    stray trailing `]]`, in case a field has no `|` at all)."""
    name = raw.strip()
    name = re.sub(r"\{\{.*$", "", name).strip()  # drop any trailing template noise
    name = _WIKILINK_FILE_PREFIX_RE.sub("", name).strip()
    if name.lower().startswith("file:"):
        name = name[5:].strip()
    name = name.rstrip("]").strip()
    return name


def _extract_badge_filename(nation_code: str) -> Optional[str]:
    if nation_code == "BAR":
        return _BARBARIANS_FILE
    if nation_code == "LIO":
        return _LIONS_FILE
    if nation_code == "PAC":
        return _PACIFIC_ISLANDERS_FILE
    title = TEAM_LOGO_PAGES.get(nation_code)
    if not title:
        return None
    wikitext = fetch_wikitext(title)
    if not wikitext:
        return None
    m = _BADGE_FIELD_RE.search(wikitext)
    if not m:
        return None
    return _clean_filename(m.group(1))


#: `upload.wikimedia.org` (the raw image CDN, as opposed to the `api.php`
#: endpoints) was confirmed live to return a hard 429 specifically for the
#: plain `USER_AGENT` string every other fetch in this project uses
#: unmodified (even after waiting and retrying) - it wants something that
#: looks more like a normal browser/compliant client. This is used ONLY for
#: the raw image-byte download below, not for any `api.php`/wikitext call
#: (those keep using the shared `USER_AGENT` unchanged, since they were
#: never the problem).
_IMAGE_DOWNLOAD_USER_AGENT = (
    "Mozilla/5.0 (compatible; what-if-rugby-edition/0.1; "
    "+https://github.com/example/what-if-rugby-edition)"
)


def _request_with_backoff(url: str, as_json: bool):
    """Same 429-aware retry convention as `wikipedia_squad.fetch_wikitext` -
    this module hits the same API, so it's just as rate-limit-prone."""
    agent = USER_AGENT if as_json else _IMAGE_DOWNLOAD_USER_AGENT
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
            time.sleep(1)  # politeness delay between live calls
            return json.loads(raw.decode("utf-8")) if as_json else raw
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:
                time.sleep(8 * (attempt + 1))
                continue
            return None
        except Exception:
            return None
    return None


def _get_json(url: str) -> Optional[dict]:
    return _request_with_backoff(url, as_json=True)


def _get_bytes(url: str) -> Optional[bytes]:
    return _request_with_backoff(url, as_json=False)


def _strip_flat_background(img):
    """Most crests are an SVG rasterized with real alpha already (nothing
    to do here - detected by real alpha variation already being present).
    A few real unions' own Wikipedia badge upload (confirmed live: Georgia,
    Uruguay) is a flat JPEG/PNG with an opaque white-ish background baked
    into the source file itself - not a bug in this pipeline, a real
    property of that specific upload. Flood-fills transparency in from
    each of the four corners, bounded by a real per-channel similarity
    threshold, so only the CONTIGUOUS background region touching the edge
    is ever removed - a white element that's part of the crest's own
    design (not connected to the border) is never touched, so this can't
    accidentally eat real logo detail. A no-op for an image that already
    has real alpha variation."""
    from PIL import ImageDraw

    img = img.convert("RGBA")
    alpha = img.split()[-1]
    if alpha.getextrema()[0] < 250:
        return img  # already has real transparency - leave it alone
    w, h = img.size
    if w < 2 or h < 2:
        return img
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        r, g, b, a = img.getpixel((x, y))
        if a == 0:
            continue  # already transparent there
        # Strip a flat LIGHT or flat DARK corner background (both found live
        # - Georgia/Uruguay white, the Six Nations/Nations Championship
        # logos black) - a genuinely colorful crest edge (neither near-white
        # nor near-black) is left alone rather than guessed at.
        if not (min(r, g, b) >= 200 or max(r, g, b) <= 60):
            continue
        ImageDraw.floodfill(img, (x, y), (r, g, b, 0), thresh=30)
    return img


def _ensure_png(content: bytes) -> bytes:
    """MediaWiki's `iiurlwidth` thumbnail API only ever RESIZES a raster
    image - it never changes format, so a source file that's already a
    JPEG (confirmed live for the Pacific Islanders' crest, a `.JPG` upload,
    unlike every other team's SVG badge) comes back as JPEG bytes even
    though this cache always saves to a `<code>.png` path. Re-encodes to a
    real PNG here (via Pillow, already a project dependency - see
    `favicon.py`) so the on-disk file's bytes actually match its
    extension, then runs `_strip_flat_background` (a no-op for anything
    that already has real transparency)."""
    from io import BytesIO

    from PIL import Image

    if content[:8] == b"\x89PNG\r\n\x1a\n":
        img = Image.open(BytesIO(content))
    else:
        img = Image.open(BytesIO(content))
    img = _strip_flat_background(img)
    out = BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _fetch_thumbnail_png(filename: str, width: int = 240, extra_api_bases: tuple = ()) -> Optional[bytes]:
    """Resolves a Commons/enwiki file name to a rasterized PNG thumbnail
    (transparent where the source has alpha) via MediaWiki's own imageinfo
    API - tries Commons first (where most team badges actually live), then
    enwiki, since a `File:` reference is resolved per-wiki. `extra_api_bases`
    lets a caller (e.g. `club_logos.py`'s real frwiki fallback for a club
    whose enwiki-listed file has since been deleted/renamed) also try
    another wiki's own local upload, without duplicating this lookup
    logic."""
    import urllib.parse

    for api_base in ("https://commons.wikimedia.org/w/api.php", "https://en.wikipedia.org/w/api.php") + tuple(extra_api_bases):
        params = urllib.parse.urlencode({
            "action": "query", "titles": f"File:{filename}", "prop": "imageinfo",
            "iiprop": "url", "iiurlwidth": width, "format": "json",
        })
        try:
            data = _get_json(f"{api_base}?{params}")
        except Exception:
            continue
        if not data:
            continue
        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            if "missing" in page:
                continue
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            url = infos[0].get("thumburl") or infos[0].get("url")
            if not url:
                continue
            try:
                content = _get_bytes(url)
                if content:
                    return _ensure_png(content)
            except Exception:
                continue
    return None


def get_logo_path(nation_code: str) -> Optional[str]:
    """Returns the on-disk path to this union's cached PNG crest, fetching
    and rasterizing it on first use. Returns None if no badge could be
    resolved (never raises - a missing logo just means the UI falls back
    to no image, not a broken page)."""
    os.makedirs(NATIONAL_CREST_DIR, exist_ok=True)
    cache_path = os.path.join(NATIONAL_CREST_DIR, f"{nation_code}.png")
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path

    filename = _extract_badge_filename(nation_code)
    if not filename:
        return None
    content = _fetch_thumbnail_png(filename)
    if not content:
        return None
    with open(cache_path, "wb") as f:
        f.write(content)
    return cache_path


def fetch_all_logos() -> Dict[str, bool]:
    """Pre-fetches every known union's crest to disk - run once
    (`python -m rugby_sim.data.sources.team_logos`) so the web UI never
    hits Wikipedia live on a page load; `/api/logos` only reports what's
    already cached. Safe to re-run - cached files are skipped."""
    results = {}
    for code in list(TEAM_LOGO_PAGES.keys()) + ["BAR", "LIO", "PAC"]:
        path = get_logo_path(code)
        results[code] = bool(path)
    return results


def resolve_logo_code(nation_name_or_code: str) -> Optional[str]:
    """Best-effort: given either a union code (already correct) or a real
    nation display name (as historical squads use, e.g. "South Africa",
    "Western Samoa"), returns the code to use for a logo lookup."""
    if nation_name_or_code in TEAM_LOGO_PAGES or nation_name_or_code in ("BAR", "LIO", "PAC"):
        return nation_name_or_code
    aliased = HISTORICAL_NATION_ALIASES.get(nation_name_or_code, nation_name_or_code)
    from .pool_builder import NATION_TO_CODE
    return NATION_TO_CODE.get(aliased)


if __name__ == "__main__":
    results = fetch_all_logos()
    ok = [c for c, found in results.items() if found]
    fail = [c for c, found in results.items() if not found]
    print(f"Logos cached: {len(ok)}/{len(results)}")
    if fail:
        print(f"No badge found (no logo for these - not an error): {', '.join(fail)}")
