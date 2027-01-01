"""Real, individual player ratings from the 2007 PC game EA Sports Rugby
08, sourced from a real, already-published fan extraction -
`marnoux/rugby08-player-explorer` (GitHub) - which itself reverse-engineers
the game's own `Data/data.gob` archive (EA BIG format, RefPack
compression) via its own `tools/bigdump.js`/`tools/build-data-gob.js`. We
do NOT re-run that extraction ourselves; we fetch the already-built,
already-published `players.json` (confirmed: ~1,904 players, 23 real raw
ratings each, built from the game's own database - see that repo's own
README "Rebuilding the data from the game" section) and cache it on disk,
same convention as every other Wikipedia-sourced pull in this project.

HONESTY NOTES (checked live against the real repo, not assumed):
- The repo has **no LICENSE file** - it's described as "an unofficial fan
  project, not affiliated with or endorsed by EA." Every player built from
  this source is tagged `data_source="rugby08_dataset"` (never silently
  folded into a `"historical_wikipedia"`/`"historical_archetype"` tag) so
  this provenance stays visible and inspectable.
- "Overall (OVR)" on that site is explicitly THEIR OWN computed estimate,
  not a game value - we never read or use their OVR; we read the 23 raw
  ratings directly and compute our own `rating_at`/`sub_ratings` as usual.
- Names in `players.json` are abbreviated (`"D.Hickie"`, not "Denis
  Hickie") - `_rugby08_key` below generates the same abbreviated form from
  a full name to match against it. A real, documented limitation: two
  different real players sharing one surname and first initial (rare, but
  real) will collide on this key - the first real match found wins, not
  silently disambiguated by magic. Nationality, when the caller has it, is
  used as a real tie-breaker among same-key candidates.
- 16 of the 23 raw ratings mean the same as one of our abilities
  (`RATING_TO_ATTRIBUTE`). The other 7 (attack, ruck, hook, aggression,
  consistency, bravery, fitness) don't: the game's "fitness" is how fresh
  somebody is on match day, 100 for nearly everybody, and what we call
  fitness is its "stamina". Abilities it doesn't rate are an average
  player's of that position.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from typing import Dict, List, Optional

from ...atomic_write import write_atomic
from ...models.attributes import Attributes
from ...models.position import Position
from .ability_scale import attributes_at
from .missing_sources import remembered, source_missing
from .online import open_url
from .rugby_data_client import CACHE_DIR

logger = logging.getLogger(__name__)

PLAYERS_JSON_URL = "https://raw.githubusercontent.com/marnoux/rugby08-player-explorer/main/players.json"
DATASET_CACHE_DIR = CACHE_DIR / "rugby08_dataset"
PLAYERS_CACHE_FILE = DATASET_CACHE_DIR / "players.json"

# The 23 raw rating names, in the exact index order `players.json`'s own
# `"r"` array uses - read straight from `index.html`'s own `RATINGS` table
# on the live repo (`{k:'...', l:'...', ...}` entries, in file order).
RUGBY08_RATING_NAMES = [
    "attack", "defence", "speed", "accel", "agility", "handling", "pass", "kick",
    "gkick", "tackle", "strength", "ruck", "scrum", "hook", "lineout", "discipline",
    "aggression", "stamina", "consistency", "temperament", "creativity", "bravery", "fitness",
]

# Our `Attributes` field name -> Rugby08 rating NAME (not raw index, so this
# stays correct even if a future refresh of `RUGBY08_RATING_NAMES` reorders
# anything) - only the honest, clean 1:1 matches (see module docstring for
# why the other 7 raw ratings and 7 of our own fields are left unmapped).
RATING_TO_ATTRIBUTE: Dict[str, str] = {
    "pace": "speed",
    "acceleration": "accel",
    "agility": "agility",
    "handling": "handling",
    "passing": "pass",
    "kicking_game": "kick",
    "goal_kicking": "gkick",
    "strength": "strength",
    "scrummaging": "scrum",
    "lineout_jumping": "lineout",
    "discipline": "discipline",
    "fitness": "stamina",
    "tackle_technique": "defence",
    "tackling": "tackle",
    "composure": "temperament",
    "game_intelligence": "creativity",
}

_RATING_INDEX = {name: i for i, name in enumerate(RUGBY08_RATING_NAMES)}


def _rugby08_key(full_name: str) -> Optional[str]:
    """`"Denis Hickie"` -> `"d.hickie"` - the same abbreviated
    first-initial-plus-surname form `players.json`'s own `"name"` field
    uses (confirmed live: `"D.Hickie"`, `"S.Mertons"`). Returns `None` for
    a name with no real space-separated surname to key off."""
    parts = full_name.strip().split()
    if len(parts) < 2:
        return None
    first, last = parts[0], parts[-1]
    if not first or not last:
        return None
    return f"{first[0]}.{last}".lower()


def _fetch_players_json() -> Optional[str]:
    if PLAYERS_CACHE_FILE.exists():
        return PLAYERS_CACHE_FILE.read_text(encoding="utf-8")
    try:
        req = urllib.request.Request(PLAYERS_JSON_URL, headers={"User-Agent": "what-if-rugby-edition-research"})
        with open_url(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        logger.warning("could not fetch %s: %s", PLAYERS_JSON_URL, e)
        source_missing()
        return None
    write_atomic(PLAYERS_CACHE_FILE, text.encode("utf-8"))
    return text


@remembered
def _load_players_by_key() -> Dict[str, List[dict]]:
    text = _fetch_players_json()
    by_key: Dict[str, List[dict]] = {}
    if text:
        try:
            records = json.loads(text)
        except json.JSONDecodeError:
            records = []
        for rec in records:
            name = rec.get("name")
            if not name:
                continue
            by_key.setdefault(name.strip().lower(), []).append(rec)
    return by_key


# The dataset's own `"nat"` field uses demonym (adjective) form - "English",
# "Fijian", "Tongan" - while this project's own real union display names
# (`union_registry.NATION_DISPLAY`, what every caller actually has on hand)
# are the plain noun/country form - "England", "Fiji", "Tonga". Confirmed
# live, not guessed: building the real 2008 Pacific Islanders tour squad
# found 9 real players whose ONLY candidate at their abbreviated key was
# a genuine, correct match, rejected purely because "Fiji" != "Fijian" -
# the exact same string-literal gap that, left unhandled, would make the
# honest-mismatch fix above (see docstring) throw away real matches, not
# just wrong ones. A small, fixed translation table - the dataset's real
# nationality vocabulary is a short, closed list (the unions that play
# rugby), not open-ended text.
_NATION_DEMONYMS = {
    "england": "english", "wales": "welsh", "scotland": "scottish", "ireland": "irish",
    "france": "french", "italy": "italian", "south africa": "south african",
    "australia": "australian", "fiji": "fijian", "samoa": "samoan", "tonga": "tongan",
    "argentina": "argentine", "georgia": "georgian", "romania": "romanian",
    "japan": "japanese", "usa": "american", "united states": "american", "canada": "canadian",
    "spain": "spanish", "portugal": "portuguese", "uruguay": "uruguayan", "namibia": "namibian",
}


def _normalized_nation(nation: str) -> str:
    n = nation.strip().lower()
    return _NATION_DEMONYMS.get(n, n)


def lookup_rugby08_record(full_name: str, nation: Optional[str] = None) -> Optional[dict]:
    """Returns the raw `players.json` record for `full_name` (abbreviated-
    key match, see `_rugby08_key`), or `None` if no real match exists in
    the dataset. When more than one real player shares that exact
    abbreviated key, `nation` (if given) picks the one whose `"nat"` field
    matches; otherwise the first real match found is used - a documented,
    honest limitation (see module docstring), never a guess dressed up as
    certainty.

    Real bug fixed here: `nation` existing was previously no guarantee it
    was actually USED - if none of the same-key candidates matched it, the
    old code silently fell back to `candidates[0]` anyway, exactly as if
    `nation` had never been passed at all. Confirmed live: "Jordie
    Barrett" (NZL) collided on the abbreviated key with a real but
    unrelated "English" hooker from the 2007/08 game and got that
    stranger's ratings. `nation` is a real caller-supplied disambiguation
    signal, so when it's given but genuinely doesn't match any candidate,
    that's an honest "no real match" - never a best-effort wrong guess."""
    key = _rugby08_key(full_name)
    if key is None:
        return None
    candidates = _load_players_by_key().get(key)
    if not candidates:
        return None
    if nation:
        nation_lower = nation.strip().lower()
        nation_norm = _normalized_nation(nation)
        for rec in candidates:
            rec_nat = str(rec.get("nat", "")).strip().lower()
            if rec_nat == nation_lower or rec_nat == nation_norm:
                return rec
        return None
    return candidates[0]


def rugby08_attributes(position: Position, full_name: str, nation: Optional[str] = None) -> Optional[Attributes]:
    """This player's ratings from the game, with an average player's
    abilities where it has none. `None` if he isn't in it."""
    record = lookup_rugby08_record(full_name, nation)
    if record is None:
        return None
    ratings = record.get("r")
    if not isinstance(ratings, list) or len(ratings) != len(RUGBY08_RATING_NAMES):
        return None

    data = attributes_at(position, 0.5, full_name).as_dict()
    for our_field, rating_name in RATING_TO_ATTRIBUTE.items():
        value = ratings[_RATING_INDEX[rating_name]]
        if our_field == "lineout_jumping" and position == Position.HOOKER:
            our_field = "lineout_throwing"  # his part in a lineout
        if isinstance(value, (int, float)):
            data[our_field] = int(value)
    return Attributes.from_dict(data)
