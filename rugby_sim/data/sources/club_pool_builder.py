"""Builds a real player pool for one domestic CLUB from rugbydata - the club
equivalent of `pool_builder.build_union_pool`, same pipeline shape (team
match-log -> which players featured that season -> each player's full match
history -> aggregate box-score stats over that club's own competition rows ->
map to `Attributes`), reusing every reusable piece of `pool_builder.py`
directly (`_collect_season_player_ids`, `_latest_available_season`,
`map_raw_position`, `map_stats_to_attributes`, `build_peer_proxies`) rather
than re-implementing them.

Two honest, deliberate differences from the national pipeline:
- No club-strength scaling (`pool_builder.scale_to_union_strength`'s
  equivalent): there is no real, sourced "club strength" table for these 4
  leagues the way `attribute_mapping.UNION_STRENGTH` exists for national
  unions - inventing one would violate this project's own "never invent
  data" rule, so a club pool's attributes are left at their raw
  percentile-mapped values (`map_stats_to_attributes`), scaled against a
  LEAGUE-level reference pool instead of a national one (see
  `_league_reference_peer_proxies`).
- No Wikipedia-squad top-up for a thin pool (unlike `build_union_pool`'s
  `WIKI_UNION_PAGES` fallback) - scoped out of this pass; a club whose
  rugbydata rows are genuinely thin just returns a thinner pool, flagged
  honestly rather than silently padded. A real follow-up, not forgotten.
"""

from __future__ import annotations

import difflib
from typing import Dict, List, Optional, Set

from ...models.attributes import Attributes
from ...models.player import Player
from ...models.position import Position
from .attribute_mapping import build_peer_proxies, map_stats_to_attributes
from .club_registry import CLUBS_BY_CODE, LEAGUE_COMPETITION_IDS
from .pool_builder import (
    _blend_thin_sample,
    _collect_season_player_ids,
    _era_suffix,
    _latest_available_season,
    _opponent_quality_weight,
    _OPPONENT_WEIGHTED_STAT_COLUMNS,
)
from .position_mapping import map_raw_position
from .rugby_data_client import fetch_player_history
from .uncapped_pool import CLUB_POS_HEADING_MAP, _parse_senior_squad
from .wikipedia_squad import _ARCHETYPES, _cross_reference_attributes, fetch_wikitext

DEFAULT_SEASON = "2025"


def _aggregate_club_caps(history, club_team_ids: Set[str], competition_ids: List[str], season: str):
    return _blend_thin_sample(
        lambda h, s: _aggregate_club_caps_for_season(h, club_team_ids, competition_ids, s),
        history, season,
    )


def _aggregate_club_caps_for_season(history, club_team_ids: Set[str], competition_ids: List[str], season: str):
    import pandas as pd
    from collections import Counter

    # Filtered by `team_id`, not the `team` display-name column: confirmed
    # live that a player's own match-history rows spell the same club
    # differently than `fetch_season_fixture_index`'s home/away columns do
    # (e.g. "Leicester" here vs. "Leicester Tigers" there, both `team_id`
    # 5081cb86) - `team_id` is the one field guaranteed stable across that
    # spelling drift. `club_team_ids` can be more than one real id (see
    # `ClubEntry.alt_dataset_team_id`'s own docstring for the confirmed
    # quirk this covers).
    caps = history[
        (history["team_id"].isin(club_team_ids))
        & history["game_date"].astype(str).str.startswith(season)
        & history["competition_id"].isin(competition_ids)
    ]
    if caps.empty:
        return None

    if "team_vs" in caps.columns:
        caps = caps.copy()
        weight = caps["team_vs"].map(_opponent_quality_weight)
        for col in _OPPONENT_WEIGHTED_STAT_COLUMNS:
            if col in caps.columns:
                caps[col] = caps[col] * weight

    numeric_cols = [
        c for c in caps.columns
        if pd.api.types.is_numeric_dtype(caps[c]) and c not in ("weight_kg", "height_cm")
    ]
    summed = caps[numeric_cols].sum(numeric_only=True)
    if "kick_percent_success" in caps.columns:
        summed["kick_percent_success"] = caps["kick_percent_success"].mean()

    raw_positions = [p for p in caps["position"].tolist() if map_raw_position(p)]
    if not raw_positions:
        return None
    primary_raw = Counter(raw_positions).most_common(1)[0][0]
    position = map_raw_position(primary_raw)

    return summed, len(caps), position


def _collect_club_raw_entries(code: str, season: str, _allow_fallback: bool = True) -> tuple:
    entry = CLUBS_BY_CODE[code]
    team_id = entry.dataset_team_id
    team_ids = {team_id} | ({entry.alt_dataset_team_id} if entry.alt_dataset_team_id else set())
    competition_ids = LEAGUE_COMPETITION_IDS[entry.league]

    player_ids = _collect_season_player_ids(team_id, season)
    if not player_ids and _allow_fallback:
        latest = _latest_available_season(team_id)
        if latest and latest != season:
            return _collect_club_raw_entries(code, latest, _allow_fallback=False)

    # Same cross-player_id-duplicate-name guard `pool_builder.py` already
    # established for national pools (confirmed real, e.g. Wales's Ellis
    # Mee) - keep whichever id has more appearances for this club.
    best_by_name: dict = {}
    for pid in player_ids:
        history = fetch_player_history(pid)
        if history is None or history.empty:
            continue
        aggregated = _aggregate_club_caps(history, team_ids, competition_ids, season)
        if aggregated is None:
            continue
        stats, apps, position = aggregated
        if position is None:
            continue

        name_rows = history[history["team_id"].isin(team_ids)]
        name = name_rows["name"].iloc[0] if not name_rows.empty else pid

        existing = best_by_name.get(name)
        if existing is not None and existing[0] >= apps:
            continue
        best_by_name[name] = (apps, stats, position)

    # A real data-quality quirk, confirmed live: `team/<id>.parquet` can
    # list real players as having featured for this club in `season` (so
    # `player_ids` is non-empty), while those SAME players' own
    # `player/<id>.parquet` history rows for that season are tagged under a
    # DIFFERENT team_id for the same real club (e.g. ACT Brumbies' 2025
    # Super Rugby Pacific appearances are genuinely missing/under-recorded
    # at team_id `25e057f2` despite other seasons using it correctly) - so
    # `best_by_name` can end up empty even though `player_ids` wasn't. Same
    # "retry with the most recent season that actually has usable rows"
    # fallback as the `not player_ids` branch above, just checked again
    # here since THIS failure mode only shows up after aggregation.
    # Same threshold `pool_builder.build_union_pool` uses to decide a pool
    # is too thin to field a legal XV (15 starters across 9 distinct
    # position slots) - not just "completely empty".
    if len(best_by_name) < 15 and _allow_fallback:
        latest = _latest_available_season(team_id)
        if latest and latest != season:
            retried, actual_season = _collect_club_raw_entries(code, latest, _allow_fallback=False)
            if len(retried) > len(best_by_name):
                return retried, actual_season

    return best_by_name, season


_LEAGUE_REFERENCE_CACHE: dict = {}


def _league_reference_peer_proxies(league: str, season: str) -> dict:
    """Same rationale as `pool_builder._global_reference_peer_proxies`, but
    scoped to one LEAGUE's own clubs rather than every national union - a
    club player's raw stat volume (many more matches/season than an
    international) isn't directly comparable to a national-team peer pool,
    so percentile-ranking a club player against other REAL players in the
    SAME league keeps the comparison honest."""
    cache_key = (league, season)
    if cache_key in _LEAGUE_REFERENCE_CACHE:
        return _LEAGUE_REFERENCE_CACHE[cache_key]

    by_position: dict = {}
    for code, entry in CLUBS_BY_CODE.items():
        if entry.league != league:
            continue
        entries, _actual_season = _collect_club_raw_entries(code, season)
        for apps, stats, position in entries.values():
            by_position.setdefault(position, []).append((stats, apps))

    result = {position: build_peer_proxies(entries) for position, entries in by_position.items()}
    _LEAGUE_REFERENCE_CACHE[cache_key] = result
    return result


def _club_squad_nationalities(entry) -> Dict[str, str]:
    """Real per-player nationality flag codes (e.g. "ENG"/"FRA"/"RSA"),
    parsed from this club's own current Wikipedia squad listing - the SAME
    `{{RU squad player|NAT|Name|...}}` rows `_wikipedia_squad_topup` below
    already reads for its own purposes (`uncapped_pool._parse_senior_squad`,
    reused, not re-implemented), just keyed here by lowercased player name
    instead of filtered to one nation. Used by `build_club_pool` to populate
    `Player.real_nation` (see that field's own docstring for why it exists
    separately from `nation`, which already means something else - "which
    club" - for a club-pool player). Empty dict (not a crash) if this club
    has no `wiki_page_title`, or the live/cached fetch or parse yields
    nothing - an honest gap, never a guess; `real_nation` simply stays
    `None` for every player of a club this returns {} for."""
    if not entry.wiki_page_title:
        return {}
    wikitext = fetch_wikitext(entry.wiki_page_title)
    if not wikitext:
        return {}
    return {
        squad_entry["name"].strip().lower(): squad_entry["nat"]
        for squad_entry in _parse_senior_squad(wikitext)
        if squad_entry["name"].strip()
    }


def _match_real_nation(name: str, nat_by_name: Dict[str, str]) -> Optional[str]:
    """Resolves a rugbydata-sourced player's own name spelling to a real
    nationality in `nat_by_name` (keyed by that SAME club's Wikipedia squad
    page's own name spelling) - exact (lowercased) match first, then the
    identical close-match fallback `wikipedia_squad._cross_reference_attributes`
    already uses for the same "same real person, different name spelling
    across two data sources" problem (`difflib.get_close_matches`,
    cutoff=0.93 - a near-identical spelling only, never a loose/coincidental
    one). `None` when neither finds a confident match - left unset on the
    `Player`, never guessed."""
    if not nat_by_name:
        return None
    key = name.strip().lower()
    if key in nat_by_name:
        return nat_by_name[key]
    close = difflib.get_close_matches(key, list(nat_by_name.keys()), n=1, cutoff=0.93)
    return nat_by_name[close[0]] if close else None


def _wikipedia_squad_topup(entry, actual_season: str, peer_proxies_by_position: dict, already_named: Set[str]) -> List[Player]:
    """Current-squad players from this club's own Wikipedia page who aren't
    already covered by the rugbydata-derived pool above (name not in
    `already_named`) - same parsing this project's `uncapped_pool.py`
    already uses for domestic club squads (`{{Rugby union squad start}}`
    blocks), reused directly rather than re-implemented. Diversifies
    sourcing beyond one season's rugbydata rows (a current squad can list a
    just-signed player with no `actual_season` rugbydata caps yet, or a
    historical great the stats pull alone would miss): each name is run
    through `wikipedia_squad._cross_reference_attributes`, which itself
    cascades through curated Hall-of-Fame ratings, the real EA Sports Rugby
    08 game dataset, and rugbydata's own global player registry, before
    falling back to a plain position archetype - so this single top-up step
    is how Wikipedia, rugbydata, AND the Rugby 08 dataset all end up
    contributing to one club's pool, not three separate code paths."""
    if not entry.wiki_page_title:
        return []
    wikitext = fetch_wikitext(entry.wiki_page_title)
    if not wikitext:
        return []

    extra: List[Player] = []
    for squad_entry in _parse_senior_squad(wikitext):
        name = squad_entry["name"].strip()
        key = name.lower()
        if not name or key in already_named:
            continue
        position = CLUB_POS_HEADING_MAP.get(squad_entry["pos"])
        if position is None:
            continue
        already_named.add(key)

        attrs, source = _cross_reference_attributes(
            name, peer_proxies=peer_proxies_by_position.get(position), position=position,
        )
        if attrs is None:
            attrs = Attributes(**_ARCHETYPES.get(position, {})).clamp()
            source = "club_wikipedia_archetype"
        else:
            source = f"club_wikipedia_{source}"

        extra.append(Player(
            name=name,
            nation=entry.name,
            natural_position=position,
            attributes=attrs,
            era=_era_suffix(actual_season),
            notes=(
                f"Listed on {entry.wiki_page_title}'s current Wikipedia squad - "
                f"not found in {entry.name}'s {actual_season} rugbydata rows "
                "(a top-up source, not this club's primary rating source)."
            ),
            data_source=source,
            # Straight from this same squad row - no name-matching needed,
            # unlike `build_club_pool`'s rugbydata-sourced players.
            real_nation=squad_entry["nat"],
        ))
    return extra


def build_club_pool(code: str, season: str = DEFAULT_SEASON) -> List[Player]:
    """Return every player who appeared for club `code` in `season`'s real
    league fixtures (rugbydata-derived), same honest-fallback convention as
    `build_union_pool`: if `season` has no real rows for this club, retries
    with the most recent season that does, and the resulting players' `era`
    reflects the season actually used. Topped up with this club's current
    Wikipedia squad (see `_wikipedia_squad_topup`) for any real player that
    squad lists but the rugbydata pull missed."""
    if code not in CLUBS_BY_CODE:
        raise ValueError(f"Unknown club code: {code}")
    entry = CLUBS_BY_CODE[code]

    best_by_name, actual_season = _collect_club_raw_entries(code, season)
    era = _era_suffix(actual_season)
    peer_proxies_by_position = _league_reference_peer_proxies(entry.league, actual_season)
    # Real nationality, for Season mode's cross-league transfer quotas (see
    # `Player.real_nation`'s own docstring) - from this SAME club's current
    # Wikipedia squad page `_wikipedia_squad_topup` already fetches below,
    # read once here too (cached, so this costs nothing extra on a repeat
    # build) and matched by name since rugbydata's own name spelling isn't
    # always identical to Wikipedia's.
    nat_by_name = _club_squad_nationalities(entry)

    pool: List[Player] = []
    for name, (apps, stats, position) in best_by_name.items():
        attrs = map_stats_to_attributes(stats, apps, peer_proxies=peer_proxies_by_position.get(position))
        pool.append(
            Player(
                name=name,
                nation=entry.name,  # club identity carried in `nation` (the generic "which side" field `Player` already has)
                natural_position=position,
                attributes=attrs,
                era=era,
                notes=f"{apps} appearance(s) for {entry.name} in {actual_season} (rugbydata-derived club ratings - approximate).",
                data_source="rugbydata_club",
                real_nation=_match_real_nation(name, nat_by_name),
            )
        )

    try:
        already_named = {p.name.strip().lower() for p in pool}
        pool.extend(_wikipedia_squad_topup(entry, actual_season, peer_proxies_by_position, already_named))
    except Exception:
        pass  # Wikipedia top-up is best-effort - a fetch/parse failure just means no extra players, never a broken pool

    # Same Lock (4)/(5) ambiguity fix `build_union_pool` already applies -
    # `position_mapping.RAW_POSITION_MAP` never produces `LOCK_2` on its own.
    lock_duplicates = [
        Player(
            name=p.name, nation=p.nation, natural_position=Position.LOCK_2,
            attributes=p.attributes, era=p.era, notes=p.notes, data_source=p.data_source, caps=p.caps,
            real_nation=p.real_nation,
        )
        for p in pool if p.natural_position == Position.LOCK_1
    ]
    return pool + lock_duplicates
