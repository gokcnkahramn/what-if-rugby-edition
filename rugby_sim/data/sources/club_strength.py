"""Real-data-driven club "legacy" strength signal, fed into `MatchEngine.
team_legacy_rating` exactly like `TeamRankingTracker`'s national rating
already is (see `tournament.py`'s `_play`) - clubs have no official world
ranking to seed from, so this module builds an honest stand-in from THREE
real, derivable signals instead of inventing one:

1. Squad attribute power - `Team.squad_quality_score()`, already computed
   from real rugbydata box-score stats via the normal pool-building
   pipeline. No new data here, just reused.
2. Share of internationally-capped players in the squad - `Player.caps`
   is already populated (real, from the union pool-building pipeline) for
   any player who has ever played international rugby; a club whose squad
   is stacked with capped internationals is a real, observable fact about
   that squad's quality beyond raw attribute numbers.
3. Real, dated external Elo rating - Sport Eden's public rugby Elo dataset
   (`data/sport_eden_elo/`, CC BY 4.0, see that package's docstring),
   individually verified per club (`club_registry.ClubEntry.
   sport_eden_team`). Covers Premiership/Top14 fully and most of URC, but
   has ZERO Super Rugby Pacific coverage and 4 URC clubs (Connacht,
   Edinburgh, Ospreys, Scarlets) only have unsafe/ambiguous name matches -
   those clubs honestly renormalize onto the other two signals instead of
   guessing. (An earlier version of this module used European Cup
   win-rate here instead; Sport Eden's dated Elo is a strictly broader,
   more direct "real external rating" signal so it replaced that.)

All three are combined as a weighted average, scaled onto roughly the same
55-95 band `WR_RANKING_SEED` already uses for nations, so `MatchEngine.
_team_legacy_edge`'s existing `TEAM_LEGACY_BASELINE`/`TEAM_LEGACY_SCALE`
constants apply unchanged to a club fixture.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, Optional

from .. import sport_eden_elo
from .club_registry import CLUBS_BY_CODE
from .union_registry import UNION_REGISTRY
from .wikipedia_squad import fetch_wikitext, parse_current_squad

# Weights for the three signals when Sport Eden Elo data IS available for a
# club. Grid-searched against every real, scored club fixture from 2022-2026
# (Monte Carlo win-rate accuracy, see scripts/calibrate_ratings_full_history.py):
# squad quality dominates - %capped and Elo barely moved the needle on real
# data, so they keep only a small, non-zero share rather than being dropped.
CLUB_SQUAD_WEIGHT = 0.8
CLUB_CAPPED_WEIGHT = 0.1
CLUB_ELO_WEIGHT = 0.1

# Renormalized weights (same ratio) when a club has no safe Sport Eden Elo
# match (every Super Rugby Pacific club, plus Connacht/Edinburgh/Ospreys/
# Scarlets - see `club_registry.py`) - never invent the third number, just
# drop it and rescale the other two to still sum to 1.0.
_NO_ELO_TOTAL = CLUB_SQUAD_WEIGHT + CLUB_CAPPED_WEIGHT
CLUB_SQUAD_WEIGHT_NO_EUROCUP = CLUB_SQUAD_WEIGHT / _NO_ELO_TOTAL
CLUB_CAPPED_WEIGHT_NO_EUROCUP = CLUB_CAPPED_WEIGHT / _NO_ELO_TOTAL

# Real observed Sport Eden Elo range across this project's 36 matched clubs
# (2022-2026 files): lowest ~1055 (Zebre), highest ~1600 (Leinster at its
# peak) - used to linearly rescale onto the same 55-95 band `WR_RANKING_SEED`
# spans for nations, so `MatchEngine`'s existing `TEAM_LEGACY_BASELINE`/
# `TEAM_LEGACY_SCALE` constants apply unchanged to a club fixture.
_ELO_LOW = 1000.0
_ELO_HIGH = 1650.0

# Same band `WR_RANKING_SEED` (tournament/rankings.py) spans for nations -
# a club's blended score is rescaled onto this range so `MatchEngine`'s
# existing `TEAM_LEGACY_BASELINE`/`TEAM_LEGACY_SCALE` constants (tuned
# around that band) apply unchanged to a club fixture.
_RATING_BAND_LOW = 55.0
_RATING_BAND_HIGH = 95.0


@lru_cache(maxsize=None)
def _capped_player_names() -> frozenset:
    """Real, currently-capped international players' names, gathered by
    parsing every union's own Wikipedia "Current squad" section
    (`wikipedia_squad.parse_current_squad`, the same real-caps parser the
    national pool pipeline already uses) - not scraping anything new, just
    reusing it across EVERY union (not just the ones that need it as their
    own pool-building fallback) since a club player's international
    caps live on their NATION's page, not their club's. `Player.caps` on
    a club-pool `Player` is essentially always `None` (club-level
    box-score stats carry no international-caps field at all), so this is
    the only real source this project has for "is this club player a
    capped international" - matched back onto a club roster by name."""
    names = set()
    for entry in UNION_REGISTRY:
        if not entry.wiki_page_title:
            continue
        try:
            wikitext = fetch_wikitext(entry.wiki_page_title)
        except Exception:
            continue
        if not wikitext:
            continue
        for row in parse_current_squad(wikitext):
            if (row.get("caps") or 0) <= 0:
                continue
            full = f"{row.get('first', '')} {row.get('last', '')}".strip()
            if full:
                names.add(full.lower())
    return frozenset(names)


def percent_capped(team) -> float:
    """Share (0-100) of this `Team`'s starting XV who are a real,
    currently-capped international per `_capped_player_names()` - 0.0 if
    the lineup isn't built yet (same "no starters, no claim" convention as
    `Lineup.squad_quality_score`). Name-matched, so a transcription/
    nickname mismatch between a club's and a nation's Wikipedia page
    under-counts rather than over-claims - the same honest limitation
    every other name-matched signal in this project already documents."""
    slots = list(team.lineup.starters.values()) if team.lineup else []
    if not slots:
        return 0.0
    capped_names = _capped_player_names()
    capped = sum(1 for slot in slots if slot.player.name.lower() in capped_names)
    return 100.0 * capped / len(slots)


@lru_cache(maxsize=None)
def _sport_eden_rating(sport_eden_team: str, year: int) -> Optional[float]:
    """This club's real, dated Sport Eden Elo rating as of `year`, rescaled
    onto `_RATING_BAND_LOW`..`_RATING_BAND_HIGH` - `None` if this club has
    no safe Sport Eden match or no rating on file for that year (handled
    by the caller's honest renormalization, never by assuming a mid-table
    value)."""
    elo = sport_eden_elo.latest_elo_as_of(sport_eden_team, year)
    if elo is None:
        return None
    frac = (elo - _ELO_LOW) / (_ELO_HIGH - _ELO_LOW)
    frac = max(0.0, min(1.0, frac))
    return _RATING_BAND_LOW + frac * (_RATING_BAND_HIGH - _RATING_BAND_LOW)


def club_legacy_rating(
    club_code: str, team, year: int = 2026, weights: Optional[tuple] = None,
) -> float:
    """The blended club strength rating fed into `MatchEngine.
    team_legacy_rating` for a real-club fixture - see module docstring for
    the three real signals combined and `CLUB_*_WEIGHT`/
    `CLUB_*_WEIGHT_NO_EUROCUP` for exactly how. `year` picks which Sport
    Eden Elo snapshot to use (defaults to the most recent one on file).
    `weights`, if given, is `(squad_weight, capped_weight, elo_weight)` and
    overrides the module-level defaults (renormalized the same way when a
    club has no Elo match) - used by `calibrate_ratings_full_history.py`'s
    grid search; leave unset for normal use."""
    entry = CLUBS_BY_CODE.get(club_code)
    squad_component = team.lineup.squad_quality_score()  # already 0-100
    capped_component = percent_capped(team)  # already 0-100
    elo_component = (
        _sport_eden_rating(entry.sport_eden_team, year)
        if entry and entry.sport_eden_team
        else None
    )

    w_sq, w_cap, w_elo = weights if weights is not None else (
        CLUB_SQUAD_WEIGHT, CLUB_CAPPED_WEIGHT, CLUB_ELO_WEIGHT
    )

    if elo_component is None:
        no_elo_total = w_sq + w_cap
        rating = (
            squad_component * (w_sq / no_elo_total)
            + capped_component * (w_cap / no_elo_total)
        )
    else:
        rating = (
            squad_component * w_sq
            + capped_component * w_cap
            + elo_component * w_elo
        )
    return rating
