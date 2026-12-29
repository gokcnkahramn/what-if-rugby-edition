"""Blueprint for every read-only "what data exists" endpoint.

Pulled out of the monolithic `webapp.py` - these endpoints never mutate
any shared state, they just expose what reference data (unions, clubs,
positions, logos, historical squads/fixtures, ranking candidates, ...) the
app already has pools/catalogs for. See `webapp_state.py`'s own module
docstring for the general reasoning behind this split.
"""

from __future__ import annotations

from typing import Dict, List

from flask import Blueprint, jsonify, request

from .data.legends import get_all_legends
from .data.national_teams import POOLS
from .data.sources.pool_builder import (
    ALL_TEAM_IDS, DEFAULT_SEASON, NATION_DISPLAY, NATION_TO_CODE, _collect_season_player_ids,
)
from .models import Player, Position
from .tournament import ALL_TEAMS_2027, CODE_BY_NATION, POOLS_2027
from .webapp_state import _PLAYER_BY_ID, _player_json, _register

bp = Blueprint("catalog", __name__)


@bp.get("/api/unions")
def api_unions():
    return jsonify([
        {"code": code, "name": NATION_DISPLAY.get(code, code)}
        for code in sorted(POOLS.keys())
    ])


#: Same flat candidate list as the frontend's own `SEASON_YEARS` (`app_core.js`)
#: and `api_tournament.py`'s `_TOURNAMENT_SEASON_CANDIDATES` - real rugbydata
#: coverage is 2022-2026 (see README).
_UNION_SEASON_CANDIDATES = ["2022", "2023", "2024", "2025", "2026"]


@bp.get("/api/union/<code>/seasons")
def api_union_seasons(code: str):
    """Which of `_UNION_SEASON_CANDIDATES` this specific union actually has
    real rugbydata rows for - user-reported: the union+season picker offered
    years that silently fell back to a different real season server-side
    (`build_union_pool`'s own `_collect_raw_entries` fallback, see its
    docstring) with no way to tell in advance which years were real. Mirrors
    `ClubEntry.first_season`/`last_season` (`club_registry.py`) for clubs,
    computed live here instead of hand-curated since a union's real season
    coverage is only knowable by actually checking the dataset (same
    reasoning as `api_tournament_real_seasons`'s own "try loading it" check) -
    cheap after the first call since `fetch_team_matches` (via
    `_collect_season_player_ids`) is disk-cached. A wiki-only union (no
    rugbydata team_id - see `TIER2_WIKI_ONLY_TEAM_IDS`) isn't season-bound at
    all (`build_wikipedia_pool` always returns its one current squad
    regardless of season), so every candidate year counts as real for it.
    """
    entry = ALL_TEAM_IDS.get(code)
    if entry is None:
        return jsonify({"years": list(_UNION_SEASON_CANDIDATES)})
    team_id, _dataset_name, _nation = entry
    if team_id is None:
        return jsonify({"years": list(_UNION_SEASON_CANDIDATES)})
    years = [y for y in _UNION_SEASON_CANDIDATES if _collect_season_player_ids(team_id, y)]
    return jsonify({"years": years or list(_UNION_SEASON_CANDIDATES)})


@bp.get("/api/clubs")
def api_clubs():
    """Domestic club pools (Premiership/Top 14/URC/Super Rugby Pacific) -
    the club equivalent of `/api/unions`, grouped by league so the frontend
    can render a collapsible section per league (same `collapsibleHtml`
    pattern already used elsewhere)."""
    from .data.sources.club_registry import CLUB_REGISTRY, LEAGUE_DISPLAY_NAMES

    by_league: Dict[str, list] = {}
    for entry in CLUB_REGISTRY:
        by_league.setdefault(entry.league, []).append({
            "code": entry.code, "name": entry.name,
            # Real data-coverage bounds (`ClubEntry.first_season`/`last_season`/
            # `excluded_seasons` - see `club_registry.py`'s own docstring) so
            # the frontend's per-club season picker can only ever offer years
            # this specific club actually has real data for (e.g. London
            # Irish left the Premiership after 2022-23 - `last_season`
            # "2022" - so its own season dropdown shouldn't offer 2023+).
            "first_season": entry.first_season, "last_season": entry.last_season,
            "excluded_seasons": list(entry.excluded_seasons),
        })
    return jsonify({
        "leagues": [
            {
                "key": league,
                "name": LEAGUE_DISPLAY_NAMES.get(league, league),
                "clubs": sorted(clubs, key=lambda c: c["name"]),
            }
            for league, clubs in by_league.items()
        ],
    })


@bp.get("/api/club_pool/<code>")
def api_club_pool(code: str):
    from .data.clubs import CLUB_POOLS
    from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON

    code = code.upper()
    if code not in CLUB_POOLS:
        return jsonify({"error": f"unknown club code {code}"}), 404
    season = request.args.get("season", CLUB_DEFAULT_SEASON)
    try:
        from .data.sources.club_pool_builder import build_club_pool
        players = build_club_pool(code, season=season)
    except TypeError:
        players = CLUB_POOLS[code]()
    _register(players)
    return jsonify([_player_json(p) for p in players])


@bp.get("/api/positions")
def api_positions():
    return jsonify([p.value for p in Position])


@bp.get("/api/pool/<code>")
def api_pool(code: str):
    code = code.upper()
    if code not in POOLS:
        return jsonify({"error": f"unknown code {code}"}), 404
    season = request.args.get("season", "2026")
    try:
        players = POOLS[code](season=season)
    except TypeError:
        players = POOLS[code]()
    _register(players)
    return jsonify([_player_json(p) for p in players])


@bp.get("/api/logos")
def api_logos():
    """Which union/Barbarians codes have a cached PNG crest ready to serve
    at `/logos/<CODE>.png` (see `team_logos.py`) - fetched ahead of time via
    `python -m rugby_sim.data.sources.team_logos`, not on-demand per
    request, since pulling from Wikipedia live is too slow for a page
    load. A code missing here just means no logo displays for it - not an
    error, some unions (e.g. Tonga) don't have a badge in their own
    Wikipedia infobox at all."""
    import os

    from .data.sources.club_away_colors import CLUB_AWAY_COLORS
    from .data.sources.club_colors import CLUB_COLORS
    from .data.sources.club_kit_patterns import CLUB_KIT_PATTERNS
    from .data.sources.club_logos import CLUB_LOGO_PAGES
    from .data.sources.club_registry import CLUBS_BY_CODE
    from .data.sources.team_colors import TEAM_COLORS
    from .data.sources.team_kit_patterns import TEAM_KIT_PATTERNS
    from .data.sources.team_logos import (
        CLUB_CREST_DIR, HISTORICAL_NATION_ALIASES, NATIONAL_CREST_DIR, TEAM_LOGO_PAGES, safe_logo_stem,
    )

    # National crests (union + invitational-side codes) live under
    # `national/crests/`, club crests under `club/crests/` - see
    # `team_logos.py`'s own module docstring for the full `web/logos`
    # national/club directory split.
    #
    # `available`/`colors`/`patterns` below are all single flat dicts keyed
    # by short code, built national-codes-first then club-codes-second -
    # a club code that happened to collide with a national one would
    # silently win here (club processed last), with no way for either dict
    # to hold both at once. User-reported real case: Chile's national crest
    # (code "CHI") was being replaced by the Chiefs' (Super Rugby club,
    # also "CHI" before this fix) crest. Fixed at the source instead of
    # here - `club_registry.py` renamed both real collisions (Chiefs ->
    # "CHF", the URC Lions -> "LNS") since club codes are this project's
    # own invention (not a real external identifier, see `ClubEntry.code`'s
    # own docstring), so they're free to rename; the union codes they
    # collided with (Chile/the British & Irish Lions) are the more
    # standard/expected ones and were left alone. No other club/union code
    # pair collides (checked every registered code, both registries).
    national_codes = list(TEAM_LOGO_PAGES.keys()) + ["BAR", "LIO", "PAC"]
    club_codes = list(CLUB_LOGO_PAGES.keys())
    available = {}
    for code, crest_dir, url_prefix in (
        [(c, NATIONAL_CREST_DIR, "national/crests") for c in national_codes]
        + [(c, CLUB_CREST_DIR, "club/crests") for c in club_codes]
    ):
        stem = safe_logo_stem(code)
        path = os.path.join(crest_dir, f"{stem}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[code] = f"/logos/{url_prefix}/{stem}.png"

    # Historical squads are keyed by real nation name ("South Africa"), not
    # a union code - this lets the frontend resolve either one to a logo.
    name_to_code = dict(NATION_TO_CODE)
    for old_name, current_name in HISTORICAL_NATION_ALIASES.items():
        if current_name in name_to_code:
            name_to_code[old_name] = name_to_code[current_name]
    # Clubs are displayed/keyed everywhere by their real display name (e.g.
    # "Leicester Tigers"), never by the internal club code - same resolution
    # path a historical nation name already uses above.
    for entry in CLUBS_BY_CODE.values():
        name_to_code[entry.name] = entry.code

    colors = dict(TEAM_COLORS)
    colors.update(CLUB_COLORS)

    # Real kit PATTERNS (stripes/hoops/halves/quarters/bands/checks/motifs),
    # layered on top of `colors` above - see `club_kit_patterns.py`'s own
    # docstring for the pattern-type vocabulary. Same merge precedence as
    # `colors` - and same collision risk `available` above now documents;
    # no club code collides with a union code today (both real past
    # collisions were renamed at the source, see that comment).
    patterns = dict(TEAM_KIT_PATTERNS)
    patterns.update(CLUB_KIT_PATTERNS)

    # Away-kit base color override, only for the handful of clubs whose away
    # kit is a genuinely different solid base rather than the home base with
    # a pattern accent on top - see `club_away_colors.py`'s own docstring.
    # Everything absent here keeps using `colors` above for both sides, same
    # as before this existed.
    away_colors = dict(CLUB_AWAY_COLORS)

    return jsonify({
        "logos": available, "name_to_code": name_to_code, "colors": colors,
        "patterns": patterns, "away_colors": away_colors,
    })


@bp.get("/api/competition_logos")
def api_competition_logos():
    """Which real competition/tournament codes have a cached PNG logo ready
    to serve at `/logos/comp_<code>.png` (see `competition_logos.py`) -
    same pre-fetched, never-live-per-request convention as `/api/logos`.
    A code missing here just means no logo displays for it (e.g. Rugby
    Europe Championship/Autumn Nations Series have no usable Wikipedia
    `logo =` field) - not an error."""
    import os

    from .data.sources.competition_logos import (
        CLUB_COMPETITION_CODES, COMPETITION_LOGO_PAGES, HAND_SOURCED_LOGO_CODES,
    )
    from .data.sources.team_logos import CLUB_TOURNAMENT_DIR, NATIONAL_TOURNAMENT_DIR

    available = {}
    for code in set(COMPETITION_LOGO_PAGES) | HAND_SOURCED_LOGO_CODES:
        is_club = code in CLUB_COMPETITION_CODES
        tournament_dir = CLUB_TOURNAMENT_DIR if is_club else NATIONAL_TOURNAMENT_DIR
        url_prefix = "club/tournaments" if is_club else "national/tournaments"
        path = os.path.join(tournament_dir, f"comp_{code}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[code] = f"/logos/{url_prefix}/comp_{code}.png"
    return jsonify({"logos": available})


@bp.get("/api/trophy_images")
def api_trophy_images():
    """Which Trophy Cabinet ids have a real, cached PHOTO of their actual
    trophy (not just the competition crest) ready at
    `/logos/trophy_<id>.png` (see `trophy_images.py`). An id missing here
    just means no confirmed real trophy photo exists - the frontend falls
    back to the competition logo for it, not an error."""
    import os

    from .data.sources.team_logos import CLUB_TROPHY_DIR, NATIONAL_TROPHY_DIR
    from .data.sources.trophy_images import CLUB_TROPHY_CODES, TROPHY_IMAGE_FILES

    available = {}
    for trophy_id in TROPHY_IMAGE_FILES:
        is_club = trophy_id in CLUB_TROPHY_CODES
        trophy_dir = CLUB_TROPHY_DIR if is_club else NATIONAL_TROPHY_DIR
        url_prefix = "club/trophies" if is_club else "national/trophies"
        path = os.path.join(trophy_dir, f"trophy_{trophy_id}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[trophy_id] = f"/logos/{url_prefix}/trophy_{trophy_id}.png"
    return jsonify({"images": available})


@bp.get("/api/pitch_ad_boards")
def api_pitch_ad_boards():
    """Which real per-competition stadium ad-board banner strips are cached
    and ready to serve at `/logos/<national|club>/adboards/adboard_<id>.png`.
    These are hand-cropped from 2 reference sheets the user supplied (33
    banners total: 19 international + 9 club leagues + 5 "(Alternate)" club
    variants) - no fetch/generation pipeline, just a static directory scan,
    same "missing id just means no board for it" convention as every other
    logo endpoint here. `id` reuses the SAME competition codes
    `competition_logos.py`'s `COMPETITION_LOGO_PAGES`/`HAND_SOURCED_LOGO_CODES`
    already use (so the frontend can resolve a match's `competitionKey` the
    exact same way `competitionCenterLogoSrc` does), plus `<id>_alt` for the
    5 alternate club variants which have no other use in this project."""
    import os

    from .data.sources.competition_logos import CLUB_COMPETITION_CODES
    from .data.sources.team_logos import LOGO_DIR

    national_dir = os.path.join(LOGO_DIR, "national", "adboards")
    club_dir = os.path.join(LOGO_DIR, "club", "adboards")
    available = {}
    for tournament_dir, url_prefix in ((national_dir, "national/adboards"), (club_dir, "club/adboards")):
        if not os.path.isdir(tournament_dir):
            continue
        for filename in os.listdir(tournament_dir):
            if not (filename.startswith("adboard_") and filename.endswith(".png")):
                continue
            path = os.path.join(tournament_dir, filename)
            if os.path.getsize(path) <= 0:
                continue
            board_id = filename[len("adboard_"):-len(".png")]
            available[board_id] = f"/logos/{url_prefix}/{filename}"
    return jsonify({"boards": available, "club_codes": sorted(CLUB_COMPETITION_CODES)})


@bp.get("/api/backgrounds")
def api_backgrounds():
    """Which blurred-background stadium photos are cached and ready to
    serve at `/backgrounds/<key>.jpg` (see `background_image.py`) - same
    pre-fetched, never-live-per-request convention as `/api/logos`. Every
    entry's `license`/`author` is included because every one of these
    photos is under a Creative Commons license that requires attribution -
    the web UI shows it, this isn't optional metadata."""
    import os

    from .data.sources.background_image import BACKGROUND_DIR, BACKGROUND_IMAGES

    available = {}
    for key, entry in BACKGROUND_IMAGES.items():
        path = os.path.join(BACKGROUND_DIR, f"{key}.jpg")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[key] = {
                "url": f"/backgrounds/{key}.jpg",
                "caption": entry.caption,
                "license": entry.license,
                "author": entry.author,
            }
    return jsonify({"backgrounds": available})


@bp.get("/api/legends")
def api_legends():
    players = get_all_legends()
    _register(players)
    return jsonify([_player_json(p) for p in players])


@bp.get("/api/dream_team/years")
def api_dream_team_years():
    from .data.dream_team import available_dream_team_years
    return jsonify({"years": available_dream_team_years()})


@bp.get("/api/dream_team/<int:year>")
def api_dream_team(year: int):
    """The real World Rugby Men's 15s Dream Team of the Year for `year` -
    see `dream_team.py`'s own module docstring for why this is only ever
    surfaced in Friendly/Draft/Custom Tournament modes on the frontend
    (`TeamBuilder`'s `allowDreamTeam` option), never Tournament/Season
    mode: a real honour, not a real competing union."""
    from .data.dream_team import get_dream_team_pool
    try:
        players = get_dream_team_pool(year)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    _register(players)
    return jsonify([_player_json(p) for p in players])


@bp.get("/api/world_cup_2027/pools")
def api_wc27_pools():
    return jsonify({
        "pools": POOLS_2027,
        "teams": ALL_TEAMS_2027,
        "code_by_nation": CODE_BY_NATION,
    })


@bp.get("/api/historical_rwc/years")
def api_historical_rwc_years():
    from .data.sources.historical_rwc import AVAILABLE_RWC_YEARS
    return jsonify({"years": AVAILABLE_RWC_YEARS})


@bp.get("/api/historical_rwc/<int:year>")
def api_historical_rwc_year(year: int):
    """Real pool draw + each team's real historical squad (already-built
    `Player`s, registered here so `/api/team/auto`'s fixed-pool variant or a
    manual draft can reference them by id - same pattern as `/api/pool`)."""
    from .data.sources.historical_rwc import get_rwc_year_data

    try:
        pools, squads = get_rwc_year_data(year)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        # `get_rwc_year_data` only caches a year's result once the WHOLE
        # ~20-team scrape succeeds (see its own docstring) - a single
        # transient network hiccup partway through raised here previously
        # fell straight through to Flask's default HTML error page, which
        # the frontend's `api()` then failed to `JSON.parse` ("Unexpected
        # token '<'", user-reported) instead of showing the real cause. A
        # retry after this usually succeeds (each individual page fetch is
        # disk-cached, so less network work the second time) - this just
        # makes the failure itself legible instead of a cryptic JS error.
        return jsonify({"error": f"failed to load {year} squads: {e}"}), 502

    for squad in squads.values():
        _register(squad)

    return jsonify({
        "year": year,
        "pools": pools,
        "squads": {name: [_player_json(p) for p in squad] for name, squad in squads.items()},
    })


@bp.get("/api/historical_six_nations/years")
def api_historical_six_nations_years():
    from .data.sources.historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS
    return jsonify({"years": AVAILABLE_SIX_NATIONS_YEARS})


@bp.get("/api/historical_six_nations/<int:year>")
def api_historical_six_nations_year(year: int):
    """Each of the six teams' real historical squad for that Six Nations
    edition - same registration pattern as the historical World Cup
    endpoint, usable both by the dedicated tournament-mode flow and by the
    generic "historical squad" picker in free-pool team building."""
    from .data.sources.historical_six_nations import get_six_nations_year_data

    try:
        squads = get_six_nations_year_data(year)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        # Same fix as `/api/historical_rwc/<year>` - a mid-scrape network
        # hiccup should come back as a readable JSON error, not an HTML 500
        # page the frontend can't parse.
        return jsonify({"error": f"failed to load {year} squads: {e}"}), 502

    for squad in squads.values():
        _register(squad)

    return jsonify({
        "year": year,
        "squads": {name: [_player_json(p) for p in squad] for name, squad in squads.items()},
    })


@bp.get("/api/historical_rugby_championship/years")
def api_historical_rugby_championship_years():
    from .data.sources.historical_rugby_championship import AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS
    return jsonify({"years": AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS})


@bp.get("/api/historical_rugby_championship/<int:year>")
def api_historical_rugby_championship_year(year: int):
    """Each real team's real historical squad for that Tri Nations/Rugby
    Championship edition, plus the real chronological fixture list - same
    registration pattern as the historical Six Nations endpoint above."""
    from .data.sources.historical_rugby_championship import get_rugby_championship_year_data

    try:
        squads, fixtures = get_rugby_championship_year_data(year)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        # Same fix as `/api/historical_rwc/<year>` - a mid-scrape network
        # hiccup should come back as a readable JSON error, not an HTML 500
        # page the frontend can't parse.
        return jsonify({"error": f"failed to load {year} squads: {e}"}), 502

    for squad in squads.values():
        _register(squad)

    return jsonify({
        "year": year,
        "squads": {name: [_player_json(p) for p in squad] for name, squad in squads.items()},
        "fixtures": [
            {"home": h, "away": a, "home_score": hs, "away_score": as_}
            for h, a, hs, as_ in fixtures
        ],
    })


# -- API: rate candidates for a position -------------------------------
@bp.post("/api/rank")
def api_rank():
    body = request.get_json(force=True)
    player_ids: List[int] = body["player_ids"]
    position = Position(body["position"])
    candidates = [_PLAYER_BY_ID[pid] for pid in player_ids if pid in _PLAYER_BY_ID]
    ranked = sorted(candidates, key=lambda p: p.rating_at(position), reverse=True)
    # A real player can appear twice in a pool under two different ids - once
    # per "twin" position (see wikipedia_squad.with_twin_position_duplicates).
    # Both copies are legitimate candidates for whichever slot they fit best,
    # but showing the same real name twice in one candidate list is just
    # confusing clutter - keep only the highest-rated copy per name (already
    # the first one encountered, since `ranked` is sorted descending).
    seen_names = set()
    deduped = []
    for p in ranked:
        if p.name in seen_names:
            continue
        seen_names.add(p.name)
        deduped.append(p)
    return jsonify([
        {**_player_json(p), "fit": p.rating_at(position)}
        for p in deduped
    ])


from .webapp_state import app as _app
_app.register_blueprint(bp)
