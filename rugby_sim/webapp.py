"""Clickable local web UI for the "what if" builder.

    python -m rugby_sim.webapp

Starts a Flask server on http://127.0.0.1:5000 serving a single-page,
click-driven team builder (no typing required for the core flow - pick a
pool, click a position, click a player) on top of the exact same
`POOLS`/`get_all_legends`/`MatchEngine` used by the interactive CLI. This
is a thin JSON API + static frontend, not a reimplementation - all rugby
logic (fit ratings, match simulation) is the real engine, called directly.

Single-process, single-user, local-only tool: team/player state lives in
plain in-memory dicts (`_TEAMS`, `_PLAYER_BY_ID`), reset whenever the
server restarts. Not meant to be exposed on a network or shared between
browser tabs expecting isolation.
"""

from __future__ import annotations

import os
import pickle
import random
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from flask import Flask, jsonify, request, send_from_directory

import json
from pathlib import Path

from .data.classic_matches import (
    CLASSIC_MATCHES,
    get_classic_match,
    group_by_tournament,
    resolve_pools,
)
from .data.dream_team import DREAM_TEAM_DEFAULT_NAME, available_dream_team_years, get_dream_team_pool
from .data.legends import get_all_legends
from .data.national_teams import POOLS
from .data.sources.auto_draft import auto_draft_team
from .data.sources.historical_weather import classify_weather, fetch_historical_weather
from .data.clubs import CLUB_POOLS
from .data.sources.club_registry import CLUBS_BY_CODE
from .tournament.transfers import (
    SALARY_CAP_BY_LEAGUE, assign_contract, buy_out_cost, cap_space,
    ensure_position_coverage, evaluate_buy_out, evaluate_salary_offer,
    find_cross_league_buyout_candidates, find_cross_league_free_agents,
    simulate_ai_transfer_market, simulate_random_ai_squads,
)
from .data.sources.pool_builder import DEFAULT_SEASON, NATION_DISPLAY, NATION_TO_CODE
from .data.sources.venues import VENUES
from .data.squad_repository import team_from_dict, team_to_dict
from .engine import MatchEngine
from .engine.match_engine import MatchResult, PENALTY_CHOICES, team_tactical_identity, team_defensive_identity
from .models import Lineup, Player, Position, Team
from .tournament import (
    ALL_TEAMS_2027,
    CODE_BY_NATION,
    CustomTournament,
    POOLS_2027,
    Standings,
    Tournament,
    TournamentReport,
    list_tournaments,
)
from .data.sources.pool_builder import ALL_TEAM_IDS, build_season_pool, build_union_pool
from .tournament.monte_carlo import (
    DEFAULT_MONTE_CARLO_RUNS, MAX_MONTE_CARLO_RUNS, aggregate_monte_carlo, run_monte_carlo_matches,
)
from .tournament.rankings import TeamRankingTracker
from .tournament.real_fixtures import TOURNAMENTS, load_real_fixtures
from .tournament.season import (
    ClubSeasonPlan, SeasonFixtureBlock, SeasonPlan, SeasonSession, club_squad_for_team, run_season, squad_for_team,
)
from .data.sources.pool_builder import build_widest_season_pool

app = Flask(__name__, static_folder=None)

# A priority order of generally-strong unions, used to auto-fill a custom
# tournament's teams you didn't name yourself ("mostly the best ones").
# Not a ranking claim beyond "reasonable depth of real data" - just a
# sensible default fill order.
STRONG_UNIONS_FILL_ORDER = [
    "NZL", "RSA", "FRA", "IRE", "ENG", "ARG", "AUS", "WAL", "SCO", "ITA",
    "FIJ", "JPN", "GEO", "SAM", "TGA", "ROU", "USA", "CAN", "URU", "POR",
    "ESP", "CHI", "NAM",
]

# -- player id registry (stable ids for the frontend to reference) --------
_PLAYER_BY_ID: Dict[int, Player] = {}
_ID_BY_PLAYER: Dict[int, int] = {}  # keyed by python id(player)
_next_id = 1


def _register(players: List[Player]) -> None:
    global _next_id
    for p in players:
        key = id(p)
        if key not in _ID_BY_PLAYER:
            _ID_BY_PLAYER[key] = _next_id
            _PLAYER_BY_ID[_next_id] = p
            _next_id += 1


def _dedupe_players_by_name(players: List[Player]) -> List[Player]:
    """Merging several sources into one pool (e.g. draft mode's union codes
    + historical squads + Legends) can genuinely include the same real
    person twice - each source builds its own fresh `Player` objects, so
    they're distinct by identity even when they're the same athlete (same
    convention/problem `build_union_pool` already handles *within* one
    union's own pool, see README - this is the same fix applied across a
    multi-source merge). Keeps whichever occurrence came first."""
    seen = set()
    deduped = []
    for p in players:
        if p.name in seen:
            continue
        seen.add(p.name)
        deduped.append(p)
    return deduped


def _player_json(p: Player) -> dict:
    return {
        "id": _ID_BY_PLAYER[id(p)],
        "name": p.name,
        "nation": p.nation,
        "era": p.era,
        "natural_position": p.natural_position.value,
        # Fit rating at their own natural position - not the same as /api/rank's
        # "fit", which is rated against whatever target position *you're*
        # filling (e.g. a flanker's /api/rank "fit" when considering them for
        # No. 8 is lower than this). This is just "how good are they at their
        # own normal job" - useful anywhere a player is listed without a
        # specific slot in mind yet, like the draft mode pool/roster lists.
        "natural_fit": round(p.rating_at(p.natural_position), 1),
        "data_source": p.data_source,
        "notes": p.notes,
        **({"club": p.club} if p.club else {}),
        **({"salary": p.salary, "contract_years_left": p.contract_years_left} if p.salary is not None else {}),
    }


# -- team registry ----------------------------------------------------------
_TEAMS: Dict[str, Team] = {}
_next_team_id = 1

# -- match-result registry (so a tournament's individual matches can be
# drilled into afterwards, same detail as a single friendly) ---------------
_MATCH_RESULTS: Dict[str, MatchResult] = {}
_next_match_id = 1
# A tournament's progress/results-so-far gets rebuilt from scratch on every
# status poll (see `_tournament_session_state_json`) - this caches one
# `match_id` per result (keyed by python id(result)) so re-describing the
# same already-played match across polls doesn't keep minting fresh ids for
# it, which would break any link to it (e.g. from the injury report below)
# saved from an earlier poll.
_MATCH_ID_BY_RESULT: Dict[int, str] = {}


def _register_match(result: MatchResult) -> str:
    global _next_match_id
    existing = _MATCH_ID_BY_RESULT.get(id(result))
    if existing is not None:
        return existing
    match_id = f"m{_next_match_id}"
    _next_match_id += 1
    _MATCH_RESULTS[match_id] = result
    _MATCH_ID_BY_RESULT[id(result)] = match_id
    return match_id


# -- static frontend ----------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(_web_dir(), "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(_web_dir(), filename)


def _web_dir():
    import os
    return os.path.join(os.path.dirname(__file__), "web")


# -- API: reference data -------------------------------------------------
@app.get("/api/unions")
def api_unions():
    return jsonify([
        {"code": code, "name": NATION_DISPLAY.get(code, code)}
        for code in sorted(POOLS.keys())
    ])


@app.get("/api/clubs")
def api_clubs():
    """Domestic club pools (Premiership/Top 14/URC/Super Rugby Pacific) -
    the club equivalent of `/api/unions`, grouped by league so the frontend
    can render a collapsible section per league (same `collapsibleHtml`
    pattern already used elsewhere)."""
    from .data.sources.club_registry import CLUB_REGISTRY, LEAGUE_DISPLAY_NAMES

    by_league: Dict[str, list] = {}
    for entry in CLUB_REGISTRY:
        by_league.setdefault(entry.league, []).append({"code": entry.code, "name": entry.name})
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


@app.get("/api/club_pool/<code>")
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


@app.get("/api/positions")
def api_positions():
    return jsonify([p.value for p in Position])


@app.get("/api/pool/<code>")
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


@app.get("/api/logos")
def api_logos():
    """Which union/Barbarians codes have a cached PNG crest ready to serve
    at `/logos/<CODE>.png` (see `team_logos.py`) - fetched ahead of time via
    `python -m rugby_sim.data.sources.team_logos`, not on-demand per
    request, since pulling from Wikipedia live is too slow for a page
    load. A code missing here just means no logo displays for it - not an
    error, some unions (e.g. Tonga) don't have a badge in their own
    Wikipedia infobox at all."""
    import os

    from .data.sources.club_colors import CLUB_COLORS
    from .data.sources.club_logos import CLUB_LOGO_PAGES
    from .data.sources.club_registry import CLUBS_BY_CODE
    from .data.sources.team_colors import TEAM_COLORS
    from .data.sources.team_logos import HISTORICAL_NATION_ALIASES, LOGO_DIR, TEAM_LOGO_PAGES, safe_logo_stem

    codes = list(TEAM_LOGO_PAGES.keys()) + ["BAR", "LIO", "PAC"] + list(CLUB_LOGO_PAGES.keys())
    available = {}
    for code in codes:
        stem = safe_logo_stem(code)
        path = os.path.join(LOGO_DIR, f"{stem}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[code] = f"/logos/{stem}.png"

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

    return jsonify({"logos": available, "name_to_code": name_to_code, "colors": colors})


@app.get("/api/competition_logos")
def api_competition_logos():
    """Which real competition/tournament codes have a cached PNG logo ready
    to serve at `/logos/comp_<code>.png` (see `competition_logos.py`) -
    same pre-fetched, never-live-per-request convention as `/api/logos`.
    A code missing here just means no logo displays for it (e.g. Rugby
    Europe Championship/Autumn Nations Series have no usable Wikipedia
    `logo =` field) - not an error."""
    import os

    from .data.sources.competition_logos import COMPETITION_LOGO_PAGES, HAND_SOURCED_LOGO_CODES
    from .data.sources.team_logos import LOGO_DIR

    available = {}
    for code in set(COMPETITION_LOGO_PAGES) | HAND_SOURCED_LOGO_CODES:
        path = os.path.join(LOGO_DIR, f"comp_{code}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[code] = f"/logos/comp_{code}.png"
    return jsonify({"logos": available})


@app.get("/api/trophy_images")
def api_trophy_images():
    """Which Trophy Cabinet ids have a real, cached PHOTO of their actual
    trophy (not just the competition crest) ready at
    `/logos/trophy_<id>.png` (see `trophy_images.py`). An id missing here
    just means no confirmed real trophy photo exists - the frontend falls
    back to the competition logo for it, not an error."""
    import os

    from .data.sources.team_logos import LOGO_DIR
    from .data.sources.trophy_images import TROPHY_IMAGE_FILES

    available = {}
    for trophy_id in TROPHY_IMAGE_FILES:
        path = os.path.join(LOGO_DIR, f"trophy_{trophy_id}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            available[trophy_id] = f"/logos/trophy_{trophy_id}.png"
    return jsonify({"images": available})


@app.get("/api/backgrounds")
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


@app.get("/api/legends")
def api_legends():
    players = get_all_legends()
    _register(players)
    return jsonify([_player_json(p) for p in players])


@app.get("/api/dream_team/years")
def api_dream_team_years():
    from .data.dream_team import available_dream_team_years
    return jsonify({"years": available_dream_team_years()})


@app.get("/api/dream_team/<int:year>")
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


@app.get("/api/world_cup_2027/pools")
def api_wc27_pools():
    return jsonify({
        "pools": POOLS_2027,
        "teams": ALL_TEAMS_2027,
        "code_by_nation": CODE_BY_NATION,
    })


@app.get("/api/historical_rwc/years")
def api_historical_rwc_years():
    from .data.sources.historical_rwc import AVAILABLE_RWC_YEARS
    return jsonify({"years": AVAILABLE_RWC_YEARS})


@app.get("/api/historical_rwc/<int:year>")
def api_historical_rwc_year(year: int):
    """Real pool draw + each team's real historical squad (already-built
    `Player`s, registered here so `/api/team/auto`'s fixed-pool variant or a
    manual draft can reference them by id - same pattern as `/api/pool`)."""
    from .data.sources.historical_rwc import get_rwc_year_data

    try:
        pools, squads = get_rwc_year_data(year)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404

    for squad in squads.values():
        _register(squad)

    return jsonify({
        "year": year,
        "pools": pools,
        "squads": {name: [_player_json(p) for p in squad] for name, squad in squads.items()},
    })


@app.get("/api/historical_six_nations/years")
def api_historical_six_nations_years():
    from .data.sources.historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS
    return jsonify({"years": AVAILABLE_SIX_NATIONS_YEARS})


@app.get("/api/historical_six_nations/<int:year>")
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

    for squad in squads.values():
        _register(squad)

    return jsonify({
        "year": year,
        "squads": {name: [_player_json(p) for p in squad] for name, squad in squads.items()},
    })


@app.get("/api/historical_rugby_championship/years")
def api_historical_rugby_championship_years():
    from .data.sources.historical_rugby_championship import AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS
    return jsonify({"years": AVAILABLE_RUGBY_CHAMPIONSHIP_YEARS})


@app.get("/api/historical_rugby_championship/<int:year>")
def api_historical_rugby_championship_year(year: int):
    """Each real team's real historical squad for that Tri Nations/Rugby
    Championship edition, plus the real chronological fixture list - same
    registration pattern as the historical Six Nations endpoint above."""
    from .data.sources.historical_rugby_championship import get_rugby_championship_year_data

    try:
        squads, fixtures = get_rugby_championship_year_data(year)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404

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
@app.post("/api/rank")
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


# -- API: build + validate a team ---------------------------------------
@app.post("/api/team")
def api_build_team():
    body = request.get_json(force=True)
    name: str = body["name"]
    slots: Dict[str, int] = body["slots"]  # position value -> player id
    captain_id: Optional[int] = body.get("captain")
    bench_ids: List[int] = body.get("bench", [])

    duplicate_ids = {pid for pid in slots.values() if list(slots.values()).count(pid) > 1}
    duplicate_ids |= {pid for pid in bench_ids if bench_ids.count(pid) > 1}
    duplicate_ids |= set(slots.values()) & set(bench_ids)
    # Also catch a duplicate by NAME, not just id: a Wikipedia/historical-
    # sourced pool can contain the same real person twice under two
    # different ids, one per "twin" position (e.g. a real winger with no
    # recorded left/right split - see
    # `wikipedia_squad.with_twin_position_duplicates`) - the id-only check
    # above would miss that real person being fielded in two starting
    # slots (or a slot AND the bench) under their two different ids.
    all_ids = list(slots.values()) + bench_ids
    names_seen: Dict[str, int] = {}
    for pid in all_ids:
        player = _PLAYER_BY_ID.get(pid)
        if player is None:
            continue
        if player.name in names_seen and names_seen[player.name] != pid:
            duplicate_ids.add(pid)
            duplicate_ids.add(names_seen[player.name])
        names_seen[player.name] = pid
    if duplicate_ids:
        names = ", ".join(
            sorted({_PLAYER_BY_ID[pid].name for pid in duplicate_ids if pid in _PLAYER_BY_ID})
        )
        return jsonify({"error": f"same player picked more than once in this squad: {names}"}), 400

    lineup = Lineup()
    for pos_value, pid in slots.items():
        player = _PLAYER_BY_ID.get(pid)
        if player is None:
            return jsonify({"error": f"unknown player id {pid}"}), 400
        lineup.set_starter(Position(pos_value), player)
    for pid in bench_ids:
        player = _PLAYER_BY_ID.get(pid)
        if player is not None:
            try:
                lineup.add_bench(player)
            except ValueError:
                break
    if captain_id is not None and captain_id in _PLAYER_BY_ID:
        lineup.captain = _PLAYER_BY_ID[captain_id]

    problems = lineup.validate()
    team = Team(name=name, short_code=name[:3].upper(), lineup=lineup)
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "problems": problems,
        "fit_ratings": {
            pos.value: round(slot.player.rating_at(pos), 1)
            for pos, slot in lineup.starters.items()
        },
    })


def _register_team(team: Team) -> str:
    global _next_team_id
    team_id = f"t{_next_team_id}"
    _next_team_id += 1
    _TEAMS[team_id] = team
    return team_id


@app.post("/api/team/auto")
def api_team_auto():
    """Auto-drafts a full XV (greedy best-fit, see `auto_draft.py`) instead
    of making the user pick all 15 slots - for "I'll draft my own team(s),
    auto-fill the rest of the tournament" in the web UI's tournament mode."""
    body = request.get_json(force=True)
    name: str = body["name"]
    code: Optional[str] = body.get("code")
    season: str = body.get("season", DEFAULT_SEASON)

    if not code:
        code = NATION_TO_CODE.get(name)

    from .data.clubs import CLUB_POOLS

    if code and code in CLUB_POOLS:
        try:
            pool = CLUB_POOLS[code](season=season)
        except TypeError:
            pool = CLUB_POOLS[code]()
    elif code and code in POOLS:
        try:
            pool = POOLS[code](season=season)
        except TypeError:
            pool = POOLS[code]()
    else:
        return jsonify({"error": f"don't know which union/club pool to use for '{name}' - pass a code"}), 400
    if not pool:
        return jsonify({"error": f"no players found for {code} {season}"}), 404
    _register(pool)

    team = auto_draft_team(name, pool, short_code=code)
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "code": code,
        "problems": team.lineup.validate(),
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in team.lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in team.lineup.bench],
        "captain": _ID_BY_PLAYER[id(team.lineup.captain)] if team.lineup.captain else None,
        "pool": [_player_json(slot.player) for slot in team.lineup.starters.values()]
        + [_player_json(p) for p in team.lineup.bench],
    })


@app.post("/api/team/auto_from_ids")
def api_team_auto_from_ids():
    """Auto-drafts a full XV from an explicit list of already-registered
    player ids, rather than a `POOLS` union code - used for historical
    World Cup squads, which aren't a standing national pool (a team's 1995
    squad isn't the same player list as its 2026 one)."""
    body = request.get_json(force=True)
    name: str = body["name"]
    player_ids: List[int] = body["player_ids"]
    code: Optional[str] = body.get("code")

    pool = [_PLAYER_BY_ID[pid] for pid in player_ids if pid in _PLAYER_BY_ID]
    if not pool:
        return jsonify({"error": "no known player ids given"}), 400

    team = auto_draft_team(name, pool, short_code=code or name[:3].upper())
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "problems": team.lineup.validate(),
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in team.lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in team.lineup.bench],
        "captain": _ID_BY_PLAYER[id(team.lineup.captain)] if team.lineup.captain else None,
    })


def _team_stats_json(result: MatchResult) -> dict:
    """Per-team box score, including the match-stats/analysis system's new
    DERIVED percentages (match stats system, item 16) - computed from the
    real counting stats already collected above, never a separately
    invented number. `possession_pct` needs BOTH teams' raw `possessions`
    counts at once (one team's share of the total), so it's computed here
    rather than per-team in isolation."""
    total_possessions = sum(s.possessions for s in result.stats.values()) or 1

    def rate(made: int, attempted: int) -> Optional[float]:
        return round(100 * made / attempted, 1) if attempted else None

    return {
        name: {
            "tries": s.tries, "conversions": s.conversions,
            "penalty_goals": s.penalty_goals, "drop_goals": s.drop_goals,
            "turnovers_won": s.turnovers_won, "turnovers_conceded": s.turnovers_conceded,
            "handling_errors": s.handling_errors,
            "penalties_conceded": s.penalties_conceded,
            "yellow_cards": s.yellow_cards, "red_cards": s.red_cards,
            "territory_pct": round(s.territory_pct, 1),
            "possession_pct": round(100 * s.possessions / total_possessions, 1),
            "injuries": s.injuries, "substitutions": s.substitutions,
            "carries": s.carries, "metres_gained": s.metres_gained, "passes": s.passes,
            "defenders_beaten": s.defenders_beaten,
            "tackles_made": s.tackles_made, "tackles_missed": s.tackles_missed,
            "rucks_won": s.rucks_won, "rucks_lost": s.rucks_lost,
            "scrums_won": s.scrums_won, "scrums_contested": s.scrums_contested,
            "scrum_success_rate": rate(s.scrums_won, s.scrums_contested),
            "lineouts_won": s.lineouts_won, "lineouts_contested": s.lineouts_contested,
            "lineout_success_rate": rate(s.lineouts_won, s.lineouts_contested),
            "kicks_attempted": s.kicks_attempted, "kicks_successful": s.kicks_successful,
            "kicking_accuracy": rate(s.kicks_successful, s.kicks_attempted),
            "kicking_metres": s.kicking_metres,
            "try_conversion_rate": rate(s.conversions, s.tries),
            "red_zone_possessions": s.red_zone_possessions, "red_zone_tries": s.red_zone_tries,
            "red_zone_efficiency": rate(s.red_zone_tries, s.red_zone_possessions),
        }
        for name, s in result.stats.items()
    }


def _match_json(result: MatchResult) -> dict:
    pom = result.player_of_the_match
    pom_json = None
    if pom is not None:
        pom_json = {
            "name": pom.name, "nation": pom.nation, "natural_position": pom.natural_position.value,
            **({"club": pom.club} if pom.club else {}),
        }
    return {
        "scoreline": result.scoreline(),
        "score_home": result.score_home,
        "score_away": result.score_away,
        "home_advantage_for": result.home_advantage_for,
        # Set only when a knockout fixture (`decide_winner=True`) was still
        # level after extra time + the sudden-death cap - see
        # `MatchResult.shootout_winner`'s field comment. `score_home`/
        # `score_away` above are NEVER changed by a shootout - a shootout-
        # decided match is still officially recorded as tied on the
        # scoreboard, same as the real law.
        "shootout_winner": result.shootout_winner,
        "shootout_detail": result.shootout_detail,
        "player_of_the_match": pom_json,
        "top_scorers": [
            {"name": ps.player.name, "team": ps.team, "points": ps.points,
             "tries": ps.tries, "conversions": ps.conversions, "penalty_goals": ps.penalty_goals}
            for ps in sorted(result.player_stats, key=lambda p: p.points, reverse=True)
            if ps.points > 0
        ],
        # Match stats/analysis system, item 14: a comprehensive "match
        # performance" ranking (`PlayerMatchStats.performance_score`), not
        # just scoring - a heavy-involvement non-scorer (carries, tackles,
        # turnovers won) can show up here even with zero points, unlike
        # `top_scorers` above.
        "top_performers": [
            {
                "name": ps.player.name, "team": ps.team,
                "performance_score": round(ps.performance_score, 1),
                "tries": ps.tries, "carries": ps.carries, "metres_gained": ps.metres_gained,
                "defenders_beaten": ps.defenders_beaten,
                "tackles_made": ps.tackles_made, "tackles_missed": ps.tackles_missed,
                "turnovers_won": ps.turnovers_won,
            }
            for ps in sorted(result.player_stats, key=lambda p: p.performance_score, reverse=True)
            if ps.performance_score > 0
        ][:10],
        "events": [
            {"minute": e.minute, "team": e.team, "text": e.text,
             "score_home": e.score_home, "score_away": e.score_away, "zone": e.zone, "side": e.side,
             "home_attack_shape": e.home_attack_shape, "home_defensive_style": e.home_defensive_style, "home_kick_tendency": e.home_kick_tendency,
             "away_attack_shape": e.away_attack_shape, "away_defensive_style": e.away_defensive_style, "away_kick_tendency": e.away_kick_tendency,
             "phases": e.phases}
            for e in result.events
        ],
        "injuries": list(result.injury_details),
        "cards": list(result.card_details),
        "stats": _team_stats_json(result),
        # Team-cohesion/game-control follow-up: where each side's real
        # defensive wins (breakdown turnover, scrum against the head,
        # lineout steal) actually happened, by zone - see
        # `MatchResult.defensive_zone_interventions`'s own comment.
        "defensive_zone_interventions": result.defensive_zone_interventions,
        # The STARTING XV only (never mutated mid-match, unlike the live
        # engine's own working copy - see `Team.lineup`'s own docstring) -
        # exactly what the finished-report screen's average-position pitch
        # diagram needs (see `app.js`'s `averagePlayerPositions`). A
        # deliberate simplification: a player swapped out partway through
        # still shows as having "played" their slot for the whole average,
        # not just the real sub window - the report doesn't currently
        # track per-player on-field minutes either, so this is consistent
        # with the rest of this JSON, not a new gap.
        "home_lineup": [
            {"position": pos.value, "name": slot.player.name}
            for pos, slot in result.home.lineup.starters.items()
        ],
        "away_lineup": [
            {"position": pos.value, "name": slot.player.name}
            for pos, slot in result.away.lineup.starters.items()
        ],
        "home_name": result.home.name, "away_name": result.away.name,
        "tactical_identity": {
            result.home.name: team_tactical_identity(result.home.lineup),
            result.away.name: team_tactical_identity(result.away.lineup),
        },
        "defensive_identity": {
            result.home.name: team_defensive_identity(result.home.lineup),
            result.away.name: team_defensive_identity(result.away.lineup),
        },
        # Team strength/ranking system: a snapshot "how good is this
        # lineup on paper" number (`Lineup.squad_quality_score`),
        # deliberately separate from the real-performance-based
        # `TeamRankingTracker` rating (surfaced in `_team_form_json`/
        # `_match_summary_json`'s `rating_swing_*` instead) - lets the UI
        # show both side by side so a team visibly over/under-performing
        # its own squad quality is something the user can actually see.
        "squad_quality": {
            result.home.name: round(result.home.lineup.squad_quality_score(), 1),
            result.away.name: round(result.away.lineup.squad_quality_score(), 1),
        },
        "rating_swing_home": getattr(result, "rating_swing_home", None),
        "rating_swing_away": getattr(result, "rating_swing_away", None),
    }


def _standings_json(standings: Standings) -> list:
    return [
        {
            "team": row.team, "played": row.played, "won": row.won,
            "drawn": row.drawn, "lost": row.lost,
            "points_for": row.points_for, "points_against": row.points_against,
            "points_diff": row.points_diff, "table_points": row.table_points,
        }
        for row in standings.table()
    ]


def _match_summary_json(result: MatchResult) -> dict:
    """One tournament match's scoreline + a `match_id` to drill into its
    full event-by-event detail via `/api/match/<id>` (same shape as a
    single friendly's report). `rating_swing_home`/`rating_swing_away`
    (team strength/ranking system) are plain extra attributes `Tournament.
    _play` sets directly on `result` when a `TeamRankingTracker` is in
    play - `None` for a friendly/draft-mode match with no ranking tracker
    attached, never a fabricated 0.0."""
    return {
        "home": result.home.name, "away": result.away.name,
        "score_home": result.score_home, "score_away": result.score_away,
        "scoreline": result.scoreline(), "match_id": _register_match(result),
        "rating_swing_home": getattr(result, "rating_swing_home", None),
        "rating_swing_away": getattr(result, "rating_swing_away", None),
    }


def _team_tournament_stats_json(s) -> dict:
    return {
        "team": s.team, "played": s.played, "tries": s.tries,
        "conversions": s.conversions, "penalty_goals": s.penalty_goals,
        "drop_goals": s.drop_goals, "turnovers_won": s.turnovers_won,
        "handling_errors": s.handling_errors, "penalties_conceded": s.penalties_conceded,
        "yellow_cards": s.yellow_cards, "red_cards": s.red_cards,
        "avg_territory_pct": s.avg_territory_pct,
        "injuries": s.injuries, "substitutions": s.substitutions,
    }


def _player_tournament_stats_json(s) -> dict:
    return {
        "name": s.player.name, "nation": s.player.nation, "team": s.team,
        "position": s.primary_position.value if s.primary_position else None,
        "matches_started": s.matches_started,
        "tries": s.tries, "conversions": s.conversions, "penalty_goals": s.penalty_goals,
        "points": s.points, "average_performance": s.average_performance,
        "played_late_stage": s.played_late_stage,
    }


def _injury_report_json(results: List[MatchResult], availability=None) -> list:
    """Every injury across every match in `results` (auto-simmed AND the
    user's own, in an interactive tournament - `results` is just whichever
    list the caller has: `session.completed` mid-tournament, or
    `report.results` for the final/non-interactive report), each one
    carrying its own match's `match_id` so the web UI can link straight to
    that match's full report, same convention as "Results so far".

    `availability`, if given (the `Tournament`/`CustomTournament`'s own
    `TournamentAvailability`), adds a LIVE `matches_remaining` - how many
    more of that player's team's matches they're sidelined for as of right
    now, which can be less than the injury's original `layoff_matches` if
    further matches have already been played since. Without it (no
    tournament context, e.g. called on a plain list of results), each entry
    still has its own `layoff_matches`/`severity` from the match itself,
    just not a live countdown."""
    out = []
    for result in results:
        if not result.injury_details:
            continue
        match_id = _register_match(result)
        # Lines up with `injury_details` by index - see
        # `availability.record_match`'s own identical assumption.
        players_by_index = list(result.injured_players)
        for i, detail in enumerate(result.injury_details):
            entry = {
                **detail,
                "match_id": match_id,
                "scoreline": result.scoreline(),
                "home": result.home.name, "away": result.away.name,
            }
            if availability is not None and i < len(players_by_index):
                team_name, player = players_by_index[i]
                entry["matches_remaining"] = availability.matches_remaining(team_name, player)
            out.append(entry)
    return out


def _card_report_json(results: List[MatchResult], availability=None) -> list:
    """Every card across every match in `results` - same shape/purpose as
    `_injury_report_json` (see there for the general pattern), each entry
    carrying its own match's `match_id` to link back to the full report.

    `availability`, if given, adds a LIVE `matches_remaining` for a red
    card (first-time or escalated from a second yellow) - whether that
    player's suspension for their team's next match is still in effect
    right now. A plain yellow never gets this field: it never carries a
    tournament-level suspension at all (see `tournament/availability.py`)."""
    out = []
    for result in results:
        if not result.card_details:
            continue
        match_id = _register_match(result)
        # Lines up with `card_details` by index - see
        # `availability.record_match`'s own identical assumption for injuries.
        players_by_index = list(result.carded_players)
        for i, detail in enumerate(result.card_details):
            entry = {
                **detail,
                "match_id": match_id,
                "scoreline": result.scoreline(),
                "home": result.home.name, "away": result.away.name,
            }
            if (
                availability is not None and detail.get("card_type") == "red"
                and i < len(players_by_index)
            ):
                team_name, player, _card_type = players_by_index[i]
                entry["matches_remaining"] = availability.matches_remaining(team_name, player)
            out.append(entry)
    return out


def _team_form_json(rankings, results: List[MatchResult], universe: Optional[Set[str]] = None) -> list:
    """One row per union this project tracks at all - every code in
    `pool_builder.ALL_TEAM_IDS`/`NATION_DISPLAY`, unioned with every name
    already in `rankings.rankings.WR_RANKING_SEED` (covers a few seeded
    unions, e.g. Hong Kong, that aren't in `ALL_TEAM_IDS`), MINUS every code
    in `pool_builder.NON_RANKED_CODES` (the Barbarians, the British & Irish
    Lions, the Pacific Islanders - real, draftable invitational/composite
    sides, but none of them a real World-Rugby-ranked national team, so
    none of them has any business in a world rankings table at all, not
    even at a 0-0-0/baseline row) - not just teams that happen to
    appear in `results` (Ask 2: a team with zero matches played yet still
    shows up, at its seed/baseline rating and a 0-0-0 record, so the full
    world rankings are always visible). A World-Rugby-style ranking rating
    (see `tournament/rankings.py`) plus the W/D/L record `results` gives
    each team that did play. `rankings`, if given (the
    `Tournament`/`CustomTournament`/`SeasonSession`'s own
    `TeamRankingTracker`), supplies each team's live current rating and
    `baseline` (its `WR_RANKING_SEED`/default starting point) - `change`
    is the net movement since that baseline, i.e. across every match this
    tracker has ever recorded for that team (within this tournament, or -
    for a shared Season-mode tracker - across the whole season so far).
    `universe`, if given, REPLACES the default "every union this project
    tracks" set - Season mode passes in just the unions appearing in that
    season's own chained blocks (see `_season_state_json`), so a union with
    no real tournament this project can source for that particular year
    simply isn't listed at all, instead of sitting there at an unmoving
    baseline rating forever (the other half of Ask 2: no tournament to
    track it with this year -> no row, not a frozen one)."""
    if rankings is None:
        return []
    from .data.sources.pool_builder import NATION_DISPLAY, NON_RANKED_CODES
    from .tournament.rankings import DEFAULT_RATING, WR_RANKING_SEED

    wins: Dict[str, int] = {}
    draws: Dict[str, int] = {}
    losses: Dict[str, int] = {}

    non_ranked_names = {NATION_DISPLAY[code] for code in NON_RANKED_CODES if code in NATION_DISPLAY}
    if universe is None:
        universe = set(NATION_DISPLAY.values()) | set(WR_RANKING_SEED.keys())
    universe = set(universe) - non_ranked_names

    def _touch(name: str) -> None:
        if name in non_ranked_names:
            return
        if name not in wins:
            wins[name] = draws[name] = losses[name] = 0
        universe.add(name)

    for result in results:
        home, away = result.home.name, result.away.name
        _touch(home)
        _touch(away)
        if home in non_ranked_names or away in non_ranked_names:
            continue
        if result.score_home > result.score_away:
            wins[home] += 1
            losses[away] += 1
        elif result.score_away > result.score_home:
            wins[away] += 1
            losses[home] += 1
        else:
            draws[home] += 1
            draws[away] += 1

    out = []
    for name in universe:
        rating = rankings.rating(name)
        baseline = WR_RANKING_SEED.get(name, DEFAULT_RATING)
        out.append({
            "team": name, "rating": round(rating, 1), "baseline": round(baseline, 1),
            "change": round(rating - baseline, 1),
            "wins": wins.get(name, 0), "draws": draws.get(name, 0), "losses": losses.get(name, 0),
        })
    out.sort(key=lambda row: row["rating"], reverse=True)
    return out


def _report_json(report: TournamentReport, availability=None, rankings=None, team_kind: str = "nation") -> dict:
    top_scorers = sorted(
        (s for s in report.player_stats_aggregate.values() if s.points > 0),
        key=lambda s: s.points, reverse=True,
    )[:15]
    return {
        "name": report.name,
        "results": [_match_summary_json(r) for r in report.results],
        "standings": _standings_json(report.standings) if report.standings else None,
        "pools": (
            {name: _standings_json(s) for name, s in report.pools.items()}
            if report.pools else None
        ),
        "bracket": [
            {"stage": rnd.stage, "matches": [_match_summary_json(r) for r in rnd.results]}
            for rnd in report.bracket
        ],
        "champion": report.champion,
        "team_stats": [_team_tournament_stats_json(s) for s in report.team_stats.values()],
        "top_scorers": [_player_tournament_stats_json(s) for s in top_scorers],
        "team_of_tournament": [
            {"position": position.value, **_player_tournament_stats_json(s)}
            for position, s in report.team_of_tournament.items()
        ],
        "player_of_tournament": (
            _player_tournament_stats_json(report.player_of_tournament)
            if report.player_of_tournament else None
        ),
        "injury_report": _injury_report_json(report.results, availability=availability),
        "card_report": _card_report_json(report.results, availability=availability),
        "team_form": [] if team_kind == "club" else _team_form_json(rankings, report.results),
        # True for a historical replay (see `Tournament(historical=True)`/
        # `rankings.HISTORICAL_NEUTRAL_RATING`) - every team's "Team form"
        # rating started level, not from a real current-day ranking, so the
        # frontend shows a caveat instead of implying a real historical rank.
        "rankings_are_historical_neutral": bool(rankings is not None and not rankings.use_real_seed),
    }


@app.get("/api/match/<match_id>")
def api_match_detail(match_id: str):
    """Full event-by-event detail for one match already simulated as part
    of a tournament - same JSON shape `/api/match` returns for a friendly,
    so the frontend can reuse the same report renderer."""
    result = _MATCH_RESULTS.get(match_id)
    if result is None:
        return jsonify({"error": f"unknown match_id {match_id}"}), 404
    return jsonify(_match_json(result))


# -- API: save/load a team as JSON ---------------------------------------
@app.get("/api/team/<team_id>/export")
def api_team_export(team_id: str):
    team = _TEAMS.get(team_id)
    if team is None:
        return jsonify({"error": f"unknown team_id {team_id}"}), 404
    return jsonify(team_to_dict(team))


@app.post("/api/team/import")
def api_team_import():
    body = request.get_json(force=True)
    try:
        team = team_from_dict(body)
    except (KeyError, ValueError) as e:
        return jsonify({"error": f"invalid team file: {e}"}), 400

    for slot in team.lineup.starters.values():
        _register([slot.player])
    _register(team.lineup.bench)

    team_id = _register_team(team)
    pool_json = [_player_json(slot.player) for slot in team.lineup.starters.values()]
    pool_json += [_player_json(p) for p in team.lineup.bench]
    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "problems": team.lineup.validate(),
        "slots": {pos.value: _ID_BY_PLAYER[id(slot.player)] for pos, slot in team.lineup.starters.items()},
        "bench": [_ID_BY_PLAYER[id(p)] for p in team.lineup.bench],
        "captain": _ID_BY_PLAYER[id(team.lineup.captain)] if team.lineup.captain else None,
        "pool": pool_json,
    })


# -- API: Classic Matches mode -------------------------------------------
# Small persistence helper mirroring `rugby_data_client.py`'s `_cache_path`
# idiom (NOT the general rugbydata cache itself) - writes to
# rugby_sim/data/cache/classic_match_progress.json, already gitignored
# (per-machine, local, never committed). Shape:
# {"mode": "3"|"5", "completed": {match_id: {"stars": int, "objectives_passed": [...]}}}
_CLASSIC_PROGRESS_PATH = Path(__file__).resolve().parent / "data" / "cache" / "classic_match_progress.json"
_CLASSIC_PROGRESS_DEFAULT = {"mode": "3", "completed": {}}


def _load_classic_progress() -> dict:
    if not _CLASSIC_PROGRESS_PATH.exists():
        return dict(_CLASSIC_PROGRESS_DEFAULT, completed={})
    try:
        with open(_CLASSIC_PROGRESS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return dict(_CLASSIC_PROGRESS_DEFAULT, completed={})
    data.setdefault("mode", "3")
    data.setdefault("completed", {})
    return data


def _save_classic_progress(progress: dict) -> None:
    _CLASSIC_PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_CLASSIC_PROGRESS_PATH, "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2)


def _classic_match_weather(match) -> dict:
    """Real venue name/city + real historical weather for this match's real
    `date`, if its `venue` has been researched and added to `VENUES` - see
    `data/sources/venues.py`/`historical_weather.py`. Never blocks the app:
    a missing venue or a failed live fetch just means no venue/weather
    info is shown (and the live match falls back to "dry"), same "visual
    nicety, never required" convention as team crests/background photos."""
    venue = VENUES.get(match.venue) if match.venue else None
    if venue is None:
        return {"venue_name": None, "venue_city": None, "real_conditions": "dry", "real_temperature_max_c": None}
    weather_data = fetch_historical_weather(venue.latitude, venue.longitude, match.date)
    return {
        "venue_name": venue.name, "venue_city": f"{venue.city}, {venue.country}",
        "real_conditions": classify_weather(weather_data),
        "real_temperature_max_c": weather_data["temperature_2m_max"] if weather_data else None,
    }


def _classic_match_json(match, progress: dict) -> dict:
    entry = progress["completed"].get(match.id)
    return {
        "id": match.id, "tournament": match.tournament, "year": match.year,
        "display_name": match.display_name, "date": match.date,
        "home_code": match.home_code, "home_name": match.home_name,
        "away_code": match.away_code, "away_name": match.away_name,
        "blurb": match.blurb, "real_score": match.real_score,
        "focus_team": match.focus_team,
        "must_have_winner": match.must_have_winner,
        "base_objectives": [o.description for o in match.objectives if o.tier == "base"],
        "bonus_objectives": [o.description for o in match.objectives if o.tier == "bonus"],
        "best_stars": entry["stars"] if entry else 0,
        "best_objectives_passed": entry["objectives_passed"] if entry else [],
    }


@app.get("/api/classic_matches")
def api_classic_matches():
    progress = _load_classic_progress()
    groups = group_by_tournament()
    return jsonify({
        "mode": progress["mode"],
        "tournaments": {
            tournament: [_classic_match_json(m, progress) for m in matches]
            for tournament, matches in groups.items()
        },
    })


@app.post("/api/classic_matches/settings")
def api_classic_matches_settings():
    body = request.get_json(force=True)
    mode = str(body.get("mode", "3"))
    if mode not in ("3", "5"):
        return jsonify({"error": "mode must be '3' or '5'"}), 400
    progress = _load_classic_progress()
    progress["mode"] = mode
    _save_classic_progress(progress)
    return jsonify({"mode": mode})


@app.post("/api/classic_matches/<match_id>/start")
def api_classic_matches_start(match_id: str):
    """Resolves both real pools for this classic match. Like Rugby 08's
    "Classic Rugby" mode, the user only drafts the lineup for the FOCUS
    team (`match.focus_team`) - the objectives are all about what that side
    achieves. That pool is returned for the frontend's existing
    `TeamBuilder` (`fixedPool`) flow, same as before. The OTHER side is
    auto-drafted here, server-side, via the EXISTING greedy
    `auto_draft_team`/`_register_team` flow (same helper
    `/api/draft/<id>/finalize_ai` and `/api/team/auto_from_ids` already use
    for AI-controlled sides everywhere else in this codebase) and
    registered as a normal team, ready for `_start_live_match` - the
    frontend shows it read-only (not another `TeamBuilder`)."""
    match = get_classic_match(match_id)
    if match is None:
        return jsonify({"error": f"unknown classic match {match_id}"}), 404

    try:
        home_pool, away_pool = resolve_pools(match)
    except Exception as e:  # network/data issues resolving a real pool
        return jsonify({"error": f"could not resolve real player pools: {e}"}), 502
    if not home_pool or not away_pool:
        return jsonify({"error": "one of this match's real pools came back empty"}), 502

    _register(home_pool)
    _register(away_pool)

    if match.focus_team == "home":
        focus_name, focus_code, focus_pool = match.home_name, match.home_code, home_pool
        auto_name, auto_code, auto_pool = match.away_name, match.away_code, away_pool
    else:
        focus_name, focus_code, focus_pool = match.away_name, match.away_code, away_pool
        auto_name, auto_code, auto_pool = match.home_name, match.home_code, home_pool

    auto_team = auto_draft_team(auto_name, auto_pool, short_code=auto_code)
    auto_team_id = _register_team(auto_team)
    auto_lineup = [
        {"position": pos.value, "name": slot.player.name}
        for pos, slot in auto_team.lineup.starters.items()
    ]
    auto_bench = [p.name for p in auto_team.lineup.bench]

    return jsonify({
        "match": _classic_match_json(match, _load_classic_progress()),
        "weather": _classic_match_weather(match),
        "focus_team": match.focus_team,
        "focus": {
            "name": focus_name, "code": focus_code,
            "pool": [_player_json(p) for p in focus_pool],
        },
        "auto": {
            "name": auto_name, "code": auto_code, "team_id": auto_team_id,
            "problems": auto_team.lineup.validate(),
            "lineup": auto_lineup, "bench": auto_bench,
        },
        # Kept for backwards compatibility with anything still reading the
        # old shape (both full pools) - the frontend now uses "focus"/"auto".
        "home": {
            "name": match.home_name, "code": match.home_code,
            "pool": [_player_json(p) for p in home_pool],
        },
        "away": {
            "name": match.away_name, "code": match.away_code,
            "pool": [_player_json(p) for p in away_pool],
        },
    })


@app.post("/api/classic_matches/<match_id>/complete")
def api_classic_matches_complete(match_id: str):
    """Evaluates this match's objectives against an already-finished live
    match's real `MatchResult` (same `_LIVE_MATCHES` session the existing
    `/api/match/live/...` endpoints already ran to completion - nothing new
    simulated here), returns which base/bonus objectives passed and the
    resulting star count (capped at 3 or 5 per the current mode setting),
    and persists the best-ever star count for this match id."""
    match = get_classic_match(match_id)
    if match is None:
        return jsonify({"error": f"unknown classic match {match_id}"}), 404

    body = request.get_json(force=True)
    session_id = body.get("session_id")
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    if not engine.is_finished():
        return jsonify({"error": "this live match hasn't finished yet"}), 400

    result = engine.result
    progress = _load_classic_progress()
    mode = progress["mode"]
    star_cap = 3 if mode == "3" else 5

    objectives_to_check = [o for o in match.objectives if mode == "5" or o.tier == "base"]
    passed = []
    failed = []
    for o in objectives_to_check:
        (passed if o.check(result) else failed).append({"key": o.key, "tier": o.tier, "description": o.description})

    stars = sum(1 for o in passed if True)
    stars = min(stars, star_cap)

    existing = progress["completed"].get(match.id)
    best_stars = max(stars, existing["stars"]) if existing else stars
    progress["completed"][match.id] = {
        "stars": best_stars,
        "objectives_passed": [p["key"] for p in passed],
    }
    _save_classic_progress(progress)

    return jsonify({
        "match_id": match.id,
        "real_score": match.real_score,
        "result": _match_json(result),
        "objectives_passed": passed,
        "objectives_failed": failed,
        "stars": stars,
        "best_stars": best_stars,
        "star_cap": star_cap,
        "mode": mode,
    })


@app.post("/api/classic_matches/reset_progress")
def api_classic_matches_reset_progress():
    """Clears earned star progress from the local cache file. With a
    `match_id` in the body, resets just that one match; with none (or
    `match_id: null`), clears every match's progress."""
    body = request.get_json(silent=True) or {}
    match_id = body.get("match_id")
    progress = _load_classic_progress()
    if match_id:
        progress["completed"].pop(match_id, None)
    else:
        progress["completed"] = {}
    _save_classic_progress(progress)
    return jsonify({"completed": progress["completed"]})


# -- API: run a single match --------------------------------------------
@app.post("/api/match")
def api_match():
    body = request.get_json(force=True)
    home = _TEAMS.get(body["home_team_id"])
    away = _TEAMS.get(body["away_team_id"])
    if home is None or away is None:
        return jsonify({"error": "unknown team_id - build both teams first"}), 400
    seed = body.get("seed")
    tactics = body.get("tactics")
    favored_players = body.get("favored_players")

    try:
        result = MatchEngine(home, away, seed=seed, tactics=tactics, favored_players=favored_players).run()
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_match_json(result))


@app.post("/api/experimental/legends_vs_dreamteam")
def api_experimental_legends_vs_dreamteam():
    """Experimental pitch-visualization test (user's own explicit request:
    a no-team-building, instantly-running fixed matchup to try a new
    continuously-animated player-movement pitch diagram against, without
    touching or risking the existing, proven live-match rendering system
    at all - see `app.js`'s own `renderExperimentalMatch`/
    `computeExperimentalPlayerPositions`, a completely separate code path
    from `renderLiveMatchState`/`computePlayerPositions`).

    A fixed matchup - the full Hall of Fame roster (`get_all_legends()`,
    already 100+ players, plenty for a real bench) vs. EVERY available
    World Rugby Dream Team of the Year edition merged into one pool
    (`available_dream_team_years()` + `get_dream_team_pool(year)` for each,
    deduped by real-person name via the existing `_dedupe_players_by_name`
    - the exact same "mix in dream team years" convention draft mode's own
    `/api/draft/start` already uses above, reused as-is, not reinvented -
    the same real player picked in multiple years, e.g. 2025 and 2026,
    collapses to one `Player` record, keeping whichever year's version was
    encountered first). A single year (2026) only ever has exactly 15
    eligible players, so auto-drafting it alone leaves zero bench - merging
    every year gives a real surplus, so `auto_draft_team`'s own bench-
    filling logic (same as every other auto-drafted team) naturally
    produces a genuine bench and a real substitution becomes testable -
    auto-drafted the same greedy way every other auto-drafted team in this
    app is (`auto_draft_team`, same helper `/api/team/auto` already uses),
    run to completion server-side (`MatchEngine.run()`, same as the plain
    `/api/match` endpoint above - no live/pausable session needed for a
    pure visualization smoke test), and returned via the EXISTING
    `_match_json` shape - already carries everything the new experimental
    renderer needs (`events` with their real `zone`/`side`/`team`, plus
    `home_lineup`/`away_lineup` position/name lists), no new response shape
    invented."""
    home, away = _build_legends_vs_dreamteam_teams()
    seed = request.get_json(force=True, silent=True) or {}

    try:
        result = MatchEngine(home, away, seed=seed.get("seed")).run()
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_match_json(result))


def _build_legends_vs_dreamteam_teams() -> tuple:
    """Same fixed-matchup team-building `api_experimental_legends_vs_dreamteam`
    above already used (Legends vs. every merged Dream Team year), pulled out
    so the live/pausable variant below can reuse it verbatim instead of
    duplicating the pool-building/registration logic."""
    legends_pool = get_all_legends()
    dreamteam_pool: List[Player] = []
    for year in available_dream_team_years():
        dreamteam_pool.extend(get_dream_team_pool(year))
    dreamteam_pool = _dedupe_players_by_name(dreamteam_pool)
    _register(legends_pool)
    _register(dreamteam_pool)
    home = auto_draft_team("Hall of Fame Legends", legends_pool, short_code="LEG")
    away = auto_draft_team(DREAM_TEAM_DEFAULT_NAME, dreamteam_pool, short_code="WRD")
    return home, away


@app.post("/api/experimental/legends_vs_dreamteam/live/start")
def api_experimental_legends_vs_dreamteam_live_start():
    """Same fixed Legends vs. Dream Team matchup as the endpoint above, but
    started as a real pausable session through the SAME shared
    `_start_live_match` pipeline every other mode's live match already uses -
    so this experimental screen can offer the real manager controls
    (tactics/favored-player picker, substitutions, position swaps, pending-
    penalty decisions, Monte Carlo preview, pause/resume) via the same
    `renderLiveMatchState` frontend function those modes already render
    with, without altering `_start_live_match`'s own signature or behavior
    for any existing caller. Deliberately separate from (and not a
    replacement for) the plain endpoint above, which still powers the
    original continuous-motion dot pitch unchanged - this is an additional
    panel on the same screen, not a rework of the first one. `pre_match`
    (same convention as `/api/match/live/start`): defaults to True here so
    the tactics/favored-player picker shows before kickoff, same as every
    other mode's live match."""
    home, away = _build_legends_vs_dreamteam_teams()
    body = request.get_json(force=True, silent=True) or {}
    seed = body.get("seed")
    pre_match = bool(body.get("pre_match", True))

    try:
        session_id = _start_live_match(
            home, away, seed, auto_advance_to_first_checkpoint=not pre_match,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_live_match_state_json(session_id, _LIVE_MATCHES[session_id]))


@app.post("/api/match/monte_carlo")
def api_match_monte_carlo():
    """Runs the SAME two lineups many times (`run_monte_carlo_matches`) and
    returns real percentage distributions (`aggregate_monte_carlo`) instead
    of one single simulated result - the match outcome, each side's real
    scoreline spread, who was Player of the Match and how often, and every
    real per-team stat's own distribution. `n` (optional, default
    `DEFAULT_MONTE_CARLO_RUNS`) is clamped to `MAX_MONTE_CARLO_RUNS`
    server-side regardless of what's requested."""
    body = request.get_json(force=True)
    home = _TEAMS.get(body["home_team_id"])
    away = _TEAMS.get(body["away_team_id"])
    if home is None or away is None:
        return jsonify({"error": "unknown team_id - build both teams first"}), 400
    n = int(body.get("n", DEFAULT_MONTE_CARLO_RUNS))
    n = max(1, min(n, MAX_MONTE_CARLO_RUNS))
    tactics = body.get("tactics")
    seed_start = int(body.get("seed_start", 0))

    try:
        results = run_monte_carlo_matches(home, away, n, seed_start=seed_start, tactics=tactics)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(aggregate_monte_carlo(results, home.name, away.name))


# -- API: a pausable "live" match, for mid-match substitutions -----------
# Checkpoints a live match pauses at - same convention as the interactive
# CLI's SUB_CHECKPOINTS (rugby_sim/interactive_cli.py).
LIVE_MATCH_CHECKPOINTS = [20, 40, 60, 70]

_LIVE_MATCHES: Dict[str, MatchEngine] = {}
_next_live_match_id = 1


def _lineup_json(engine: MatchEngine, team: Team) -> list:
    # `condition` (live, in-match stamina, see `MatchEngine.condition_for`) is
    # deliberately a separate field from `natural_fit` - position fit and
    # match condition are two different numbers, never folded into one on
    # the wire, even though the engine itself multiplies them together
    # internally when computing a team's rating (see `_stamina_factor`).
    # `live_rating` (new) is the one real, combined "how are they doing
    # right now" number (`MatchEngine.live_rating_for` - the player's own
    # static rating run through the exact same form/stamina composition
    # every in-match probability already uses) - shown for on-field
    # starters only; a bench player hasn't been tracked in-match the same
    # way (no real per-match form/stamina to report while unused - see
    # `_bench_json` below), so it's omitted there rather than shown as a
    # misleadingly-identical static number.
    return [
        {"position": pos.value, "condition": round(engine.condition_for(slot.player), 1),
         "live_rating": round(engine.live_rating_for(slot.player, pos), 1),
         **_player_json(slot.player)}
        for pos, slot in engine.active_lineup(team).items()
    ]


def _bench_json(engine: MatchEngine, team: Team) -> list:
    return [
        {"condition": round(engine.condition_for(p), 1), **_player_json(p)}
        for p in engine.bench_for(team)
    ]


def _live_match_state_json(session_id: str, engine: MatchEngine) -> dict:
    result = engine.result
    return {
        "session_id": session_id,
        "minute": engine.minute,
        "finished": engine.is_finished(),
        "score_home": result.score_home if result else 0,
        "score_away": result.score_away if result else 0,
        "scoreline": result.scoreline() if result else "",
        "home_advantage_for": result.home_advantage_for if result else None,
        "shootout_winner": result.shootout_winner if result else None,
        "shootout_detail": result.shootout_detail if result else None,
        "stats": _team_stats_json(result) if result else {},
        "pending_penalty": engine._pending_penalty,
        "events": [
            {"minute": e.minute, "team": e.team, "text": e.text,
             "score_home": e.score_home, "score_away": e.score_away, "zone": e.zone, "side": e.side,
             "home_attack_shape": e.home_attack_shape, "home_defensive_style": e.home_defensive_style, "home_kick_tendency": e.home_kick_tendency,
             "away_attack_shape": e.away_attack_shape, "away_defensive_style": e.away_defensive_style, "away_kick_tendency": e.away_kick_tendency,
             "phases": e.phases}
            for e in (result.events if result else [])
        ],
        "home": {
            "name": engine.home.name, "lineup": _lineup_json(engine, engine.home),
            "bench": _bench_json(engine, engine.home),
        },
        "away": {
            "name": engine.away.name, "lineup": _lineup_json(engine, engine.away),
            "bench": _bench_json(engine, engine.away),
        },
    }


def _start_live_match(home: Team, away: Team, seed: Optional[int], initial_condition: Optional[Dict[int, float]] = None,
                       decide_winner: bool = False, weather: str = "dry",
                       tactics: Optional[Dict[str, Dict[str, str]]] = None,
                       decision_teams: Optional[list] = None,
                       favored_players: Optional[Dict[str, str]] = None,
                       auto_advance_to_first_checkpoint: bool = True) -> str:
    """Starts a pausable match (engine advanced to its first checkpoint) and
    registers it in `_LIVE_MATCHES`, returning its session id. Shared by the
    single-friendly `/api/match/live/start` endpoint and the interactive
    tournament's pause hook, which needs the exact same pausable flow for
    whichever fixture involves the user's own team. `initial_condition`:
    see `MatchEngine.__init__` - carries a squads-mode team's short-rest
    stamina penalty (if any) into their own interactively-played match too,
    same as an auto-simmed one (`Tournament._play`). `decide_winner`: see
    `MatchEngine.__init__` - set True for a Classic Match whose catalog
    entry is `must_have_winner` (a real knockout fixture), so a tie at full
    time goes to extra time/sudden death/a kicking competition here too,
    through this SAME pausable checkpoint loop (the engine's own
    `is_finished`/`_advance_one_drive` primitives already handle it - no
    separate wiring needed for the live flow). `weather`: defaults to the
    engine's own "dry" default for every caller except the Classic Matches
    flow, which passes the REAL historical weather for that match's real
    venue+date (see `data/sources/historical_weather.py` and
    `api_classic_matches_start` below) - the first real caller of this
    param anywhere in the app (see `MATCH_ENGINE_MODEL.md` item 9)."""
    global _next_live_match_id
    engine = MatchEngine(
        home, away, seed=seed, initial_condition=initial_condition,
        decide_winner=decide_winner, weather=weather, tactics=tactics,
        decision_teams=decision_teams, favored_players=favored_players,
    )
    engine.start()
    # Pre-match screen (manager controls pass follow-up): a manager should
    # get to set tactics BEFORE a single minute is simulated, not only once
    # the match is already live - so `auto_advance_to_first_checkpoint=False`
    # (every tournament/season/classic-match fixture, and an opted-in
    # friendly/draft one) leaves the engine sitting at a real, genuine
    # kickoff (`minute == 0`, zero events) instead of immediately jumping to
    # the first checkpoint. The frontend reads that exact state (minute 0,
    # no events) as "not kicked off yet" and shows a pre-match screen
    # (tactics picker + "Start match"/"Simulate match") before ever calling
    # `/continue` for the first time.
    if auto_advance_to_first_checkpoint:
        if LIVE_MATCH_CHECKPOINTS:
            engine.advance_to(LIVE_MATCH_CHECKPOINTS[0])
        else:
            engine.finish()
    session_id = f"live{_next_live_match_id}"
    _next_live_match_id += 1
    _LIVE_MATCHES[session_id] = engine
    return session_id


@app.post("/api/match/live/start")
def api_match_live_start():
    """Starts a pausable match - advances straight to the first checkpoint
    (not minute 0) so the very first response already has something to
    react to. The frontend keeps calling .../continue to reach each
    further checkpoint, optionally calling .../substitute in between.
    `decide_winner` (optional, default False): the frontend's Classic
    Matches flow passes `match.must_have_winner` here for a real knockout
    classic match, so a tie goes to extra time/sudden death/a kicking
    competition instead of just ending level - see
    `MatchEngine.__init__`. `weather` (optional, default "dry"): the
    Classic Matches flow passes the real historical weather category for
    that match's real venue+date here (see `_classic_match_json`'s
    `real_conditions` field) - every other caller leaves it at the
    engine's own default."""
    body = request.get_json(force=True)
    home = _TEAMS.get(body["home_team_id"])
    away = _TEAMS.get(body["away_team_id"])
    if home is None or away is None:
        return jsonify({"error": "unknown team_id - build both teams first"}), 400
    seed = body.get("seed")
    decide_winner = bool(body.get("decide_winner", False))
    weather = str(body.get("weather", "dry"))
    tactics = body.get("tactics")
    decision_teams = body.get("decision_teams")
    favored_players = body.get("favored_players")
    # `pre_match: true` (the web UI's default for every mode - see
    # `renderPreMatchScreen` in app.js) leaves the engine at a genuine
    # kickoff instead of jumping straight to the first checkpoint - see
    # `_start_live_match`'s own docstring/comment above.
    pre_match = bool(body.get("pre_match", False))

    try:
        session_id = _start_live_match(
            home, away, seed, decide_winner=decide_winner, weather=weather, tactics=tactics,
            decision_teams=decision_teams, favored_players=favored_players,
            auto_advance_to_first_checkpoint=not pre_match,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_live_match_state_json(session_id, _LIVE_MATCHES[session_id]))


@app.post("/api/match/live/<session_id>/continue")
def api_match_live_continue(session_id: str):
    """Advances to the next checkpoint (or finishes the match, finalizing
    stats/Player of the Match, once checkpoints are exhausted)."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    if engine.is_finished():
        return jsonify(_live_match_state_json(session_id, engine))

    remaining = [m for m in LIVE_MATCH_CHECKPOINTS if m > engine.minute]
    if remaining:
        engine.advance_to(remaining[0])
    else:
        engine.finish()

    state = _live_match_state_json(session_id, engine)
    if engine.is_finished():
        state["result"] = _match_json(engine.result)
    return jsonify(state)


@app.post("/api/match/live/<session_id>/monte_carlo_preview")
def api_match_live_monte_carlo_preview(session_id: str):
    """Opt-in "how would this likely end?" preview for an already-paused
    live match (Friendly/Draft/Tournament/Season all funnel through the
    same `_LIVE_MATCHES` registry - this one endpoint covers every mode
    that calls it). Runs `n` FRESH, independent simulations of the exact
    same two lineups (`engine.home`/`engine.away`) - never peeks at or
    reuses the live match's own actual seed/progress, so this is purely an
    informational side panel, not a spoiler of the specific match actually
    being played out. The caller decides whether to show this at all (not
    wired into Classic Matches' flow in the frontend, since that mode's
    whole point is playing out one specific real scenario, not previewing
    aggregate odds for it)."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(silent=True) or {}
    n = int(body.get("n", DEFAULT_MONTE_CARLO_RUNS))
    n = max(1, min(n, MAX_MONTE_CARLO_RUNS))
    results = run_monte_carlo_matches(engine.home, engine.away, n)
    return jsonify(aggregate_monte_carlo(results, engine.home.name, engine.away.name))


@app.post("/api/match/live/<session_id>/set_tactics")
def api_match_live_set_tactics(session_id: str):
    """Sets or changes one team's tactics for an already-started live
    match - callable before the first checkpoint (a genuine "pick your
    gameplan before kickoff" case) or at any later paused checkpoint (a
    genuine mid-match tactical switch) - see
    `MatchEngine.update_tactics`."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(force=True)
    team_name = body.get("team")
    if team_name not in (engine.home.name, engine.away.name):
        return jsonify({"error": f"unknown team {team_name!r} for this match"}), 400
    engine.update_tactics(team_name, body.get("tactics") or {})
    if "favored_player" in body:
        favored_player = body.get("favored_player")
        if favored_player:
            engine._favored_players[team_name] = favored_player
        else:
            engine._favored_players.pop(team_name, None)
    return jsonify(_live_match_state_json(session_id, engine))


@app.post("/api/match/live/<session_id>/decide_penalty")
def api_match_live_decide_penalty(session_id: str):
    """Manager-controls pass: applies a decision-team's choice for the
    currently pending penalty (`"posts"`/`"touch"`/`"quick_tap"`/`"scrum"` - see
    `MatchEngine.resolve_pending_decision`/`PENALTY_CHOICES` - or `"auto"`,
    a real 4th option letting the manager skip this one decision and let
    the AI auto-pick exactly as it would for a non-decision team -
    `resolve_pending_decision` already falls through to that same roll for
    any choice it doesn't recognize as "posts"/"touch", so "auto" needs no
    separate engine-side branch), then advances to the next checkpoint
    exactly like `.../continue` - the frontend calls THIS instead of
    `.../continue` whenever the live state it's showing has a non-null
    `pending_penalty`."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    if engine._pending_penalty is None:
        return jsonify({"error": "no penalty decision is currently pending"}), 400
    body = request.get_json(force=True)
    choice = body.get("choice")
    can_go_for_posts = engine._pending_penalty.get("can_go_for_posts", True)
    if choice not in PENALTY_CHOICES and choice != "auto":
        return jsonify({"error": f"invalid choice {choice!r} for this penalty"}), 400
    if choice == "posts" and not can_go_for_posts:
        return jsonify({"error": f"invalid choice {choice!r} for this penalty"}), 400
    engine.resolve_pending_decision(choice)

    remaining = [m for m in LIVE_MATCH_CHECKPOINTS if m > engine.minute]
    if remaining and engine._pending_penalty is None:
        engine.advance_to(remaining[0])
    elif engine._pending_penalty is None:
        engine.finish()

    state = _live_match_state_json(session_id, engine)
    if engine.is_finished():
        state["result"] = _match_json(engine.result)
    return jsonify(state)


@app.post("/api/match/live/<session_id>/substitute")
def api_match_live_substitute(session_id: str):
    """Manually brings on a specific bench player at a position - the
    "pause, make a substitution" control. `team` is `"home"` or `"away"`;
    `bench_player_id` picks exactly who comes on."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(force=True)
    team = engine.home if body.get("team") == "home" else engine.away
    try:
        position = Position(body["position"])
    except ValueError:
        return jsonify({"error": f"unknown position {body.get('position')}"}), 400
    bench_player = _PLAYER_BY_ID.get(body.get("bench_player_id"))
    if bench_player is None:
        return jsonify({"error": "unknown bench_player_id"}), 400

    ok = engine.apply_substitution(team, position, bench_player=bench_player)
    if not ok:
        return jsonify({"error": "could not make that substitution (not on the bench, or 8-sub cap reached)"}), 400
    return jsonify(_live_match_state_json(session_id, engine))


@app.post("/api/match/live/<session_id>/swap")
def api_match_live_swap(session_id: str):
    """Swaps two of a team's own ON-FIELD players between their two
    positions (e.g. fly-half <-> fullback mid-match) - not a substitution,
    see `MatchEngine.swap_positions`. `team` is "home"/"away";
    `position_a`/`position_b` are both currently-filled positions."""
    engine = _LIVE_MATCHES.get(session_id)
    if engine is None:
        return jsonify({"error": f"unknown live match session {session_id}"}), 404
    body = request.get_json(force=True)
    team = engine.home if body.get("team") == "home" else engine.away
    try:
        position_a = Position(body["position_a"])
        position_b = Position(body["position_b"])
    except ValueError:
        return jsonify({"error": "unknown position"}), 400

    ok = engine.swap_positions(team, position_a, position_b)
    if not ok:
        return jsonify({"error": "could not make that swap (both positions must be currently filled, and different)"}), 400
    return jsonify(_live_match_state_json(session_id, engine))


# -- API: tournament modes ------------------------------------------------
@app.get("/api/tournament/options")
def api_tournament_options():
    from .data.sources.club_registry import LEAGUE_DISPLAY_NAMES
    from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON

    return jsonify({
        "real_keys": list_tournaments(),
        "real_key_names": {key: TOURNAMENTS[key].name for key in list_tournaments()},
        "club_league_keys": list(LEAGUE_DISPLAY_NAMES.keys()),
        "club_league_names": LEAGUE_DISPLAY_NAMES,
        "club_default_season": CLUB_DEFAULT_SEASON,
        "world_cup_2027": {"teams": ALL_TEAMS_2027, "pools": POOLS_2027, "code_by_nation": CODE_BY_NATION},
        "strong_unions_fill_order": STRONG_UNIONS_FILL_ORDER,
        "default_season": DEFAULT_SEASON,
    })


@app.get("/api/tournament/real/teams")
def api_tournament_real_teams():
    key = request.args.get("key")
    season = request.args.get("season", "2026")
    fixtures = load_real_fixtures(key, season)
    if not fixtures:
        return jsonify({"error": "no fixtures found for that competition/season"}), 404
    team_names = sorted({f.home for f in fixtures} | {f.away for f in fixtures})
    code_by_nation = {name: NATION_TO_CODE[name] for name in team_names if name in NATION_TO_CODE}
    return jsonify({"teams": team_names, "code_by_nation": code_by_nation})


@app.get("/api/tournament/real_club/teams")
def api_tournament_real_club_teams():
    from .tournament.real_fixtures import load_real_club_fixtures

    league = request.args.get("league")
    season = request.args.get("season", "2025")
    fixtures = load_real_club_fixtures(league, season)
    if not fixtures:
        return jsonify({"error": "no fixtures found for that league/season"}), 404
    team_names = sorted({f.home for f in fixtures} | {f.away for f in fixtures})
    # The whole registry, not just `CLUBS_BY_LEAGUE[league]` - a European cup
    # (champions_cup/challenge_cup) has real participants from several
    # different domestic leagues at once, not just one.
    code_by_name = {e.name: e.code for e in CLUBS_BY_CODE.values()}
    return jsonify({"teams": team_names, "code_by_name": code_by_name})


@app.post("/api/tournament/run")
def api_tournament_run():
    """`team_ids`: display name -> a pre-built team's `team_id` (the
    original, fixed-lineup-for-the-whole-tournament mode). `squad_player_ids`,
    for the same tournament, lets a different subset of teams use the
    "fresh squad every match" mode instead - display name -> a list of
    player ids forming that team's full pool; `Tournament`/`CustomTournament`
    auto-draft a new lineup for that team before every single match, and an
    in-match injury/red card sidelines that player for their team's next
    match (see `tournament/availability.py`). A name must be in exactly one
    of the two maps, never both."""
    body = request.get_json(force=True)
    kind = body["type"]  # "real" | "real_club" | "world_cup_2027" | "historical_world_cup" | "historical_six_nations" | "custom"
    team_ids: Dict[str, str] = body.get("team_ids", {})
    squad_player_ids: Dict[str, List[int]] = body.get("squad_player_ids", {})
    seed = body.get("seed")

    teams: Dict[str, Team] = {}
    for name, tid in team_ids.items():
        team = _TEAMS.get(tid)
        if team is None:
            return jsonify({"error": f"unknown team_id for {name}"}), 400
        teams[name] = team

    squads: Dict[str, List[Player]] = {}
    for name, pids in squad_player_ids.items():
        pool = [_PLAYER_BY_ID[pid] for pid in pids if pid in _PLAYER_BY_ID]
        if not pool:
            return jsonify({"error": f"no known players in the squad pool for {name}"}), 400
        squads[name] = pool

    try:
        if kind == "real":
            t = Tournament(teams=teams, squads=squads)
            if body["key"] == "nations_championship":
                report = t.run_nations_championship(int(body.get("season", "2026")), seed=seed)
            else:
                report = t.run_real(body["key"], season=body.get("season", "2026"), seed=seed)
        elif kind == "real_club":
            from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON

            t = Tournament(teams=teams, squads=squads)
            report = t.run_real_club(body["league"], season=body.get("season", CLUB_DEFAULT_SEASON), seed=seed)
        elif kind == "world_cup_2027":
            t = Tournament(teams=teams, squads=squads)
            report = t.run_world_cup_2027(fixture_mode=body.get("fixture_mode", "specific"), seed=seed)
        elif kind == "historical_world_cup":
            t = Tournament(teams=teams, squads=squads, historical=True)
            report = t.run_historical_world_cup(int(body["year"]), seed=seed)
        elif kind == "historical_six_nations":
            t = Tournament(teams=teams, squads=squads, historical=True)
            report = t.run_historical_six_nations(int(body["year"]), seed=seed)
        elif kind == "historical_rugby_championship":
            t = Tournament(teams=teams, squads=squads, historical=True)
            report = t.run_historical_rugby_championship(int(body["year"]), seed=seed)
        elif kind == "custom":
            fmt = body.get("format", "round_robin")
            pool_count = int(body.get("pool_count", 2))
            t = CustomTournament(teams=teams, format=fmt, squads=squads)
            report = t.run(pool_count=pool_count, seed=seed)
        else:
            return jsonify({"error": f"unknown tournament type {kind}"}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify(_report_json(
        report, availability=t.availability, rankings=t.rankings,
        team_kind="club" if kind == "real_club" else "nation",
    ))


# -- API: interactive ("my team") tournaments ----------------------------
# Same tournament modes as `/api/tournament/run`, but the user picks which
# team is theirs: every fixture NOT involving that team is auto-simmed
# exactly as before, but a fixture that DOES involve it pauses, mid-
# tournament, on the same pausable "live match" flow the single-friendly
# live match uses (`_LIVE_MATCHES`, `/api/match/live/.../continue` +
# `.../substitute`) - so the user can actually play their own matches out
# while the rest of the draw simulates itself around them.
#
# Implementation: `Tournament`/`CustomTournament` still run start-to-finish,
# synchronously, in their own existing `run_*` methods - no rewrite of the
# bracket/pool logic into a generator. Instead each session's tournament
# runs on a background thread; its `pause_hook` (passed to `Tournament`)
# blocks that thread on a `threading.Event` the moment it hits a `my_team`
# fixture, after registering a live match the same way a single friendly
# would. The Flask request thread that kicked things off (or that later
# resumes it) waits on a separate "state changed" event and returns as soon
# as the tournament thread either pauses or finishes - so each HTTP call
# still gets a normal, bounded response, never streaming or polling.
@dataclass
class TournamentSession:
    state_changed: threading.Event
    resume_event: threading.Event
    status: str = "running"  # "running" | "paused" | "finished" | "error"
    live_session_id: Optional[str] = None
    home_name: Optional[str] = None
    away_name: Optional[str] = None
    pending_result: Optional[MatchResult] = None
    report: Optional[TournamentReport] = None
    error: Optional[str] = None
    thread: Optional[threading.Thread] = None
    # Every fixture's result, in play order, as soon as it's resolved -
    # auto-simmed ones and my_team's own - so the web UI can show a running
    # "results so far" feed instead of only the single final report.
    completed: List[MatchResult] = field(default_factory=list)
    # Current stage name + live standings/pools/bracket, refreshed after
    # every match (see `_tournament_progress_json`) - lets the web UI show
    # "what stage am I in, what's the table like right now" mid-tournament.
    progress: Optional[dict] = None
    # The running `Tournament`/`CustomTournament` instance's own
    # `TournamentAvailability`, once it exists - lets `_injury_report_json`
    # compute a LIVE "matches remaining" for each injury (see
    # `_tournament_session_state_json`).
    availability: Optional[object] = None
    # The running instance's own `TeamRankingTracker` (12b), once it
    # exists - same convention/timing as `availability` above, lets
    # `_team_form_json` compute a live "Team form / rankings" section.
    rankings: Optional[object] = None
    # "nation" | "club" - `rankings`/`TeamRankingTracker` is a real
    # reimplementation of World Rugby's own NATIONAL ranking formula (see
    # its own module docstring); it has no real meaning for a domestic
    # club (no such official ranking exists), so "Team form" is suppressed
    # entirely for a `kind == "real_club"` tournament rather than show a
    # club a national-team-formula number that isn't real.
    team_kind: str = "nation"


_TOURNAMENT_SESSIONS: Dict[str, TournamentSession] = {}
_next_tournament_session_id = 1


def _tournament_progress_json(instance) -> dict:
    """Live snapshot of an in-progress `Tournament`/`CustomTournament` -
    `current_stage`/`current_standings`/`current_pools`/`current_bracket`
    are updated in place as the tournament runs (see `Tournament.__init__`),
    so this always reflects every match played up to this exact point, not
    just the final report."""
    return {
        "stage": instance.current_stage,
        "standings": _standings_json(instance.current_standings) if instance.current_standings else None,
        "pools": (
            {name: _standings_json(s) for name, s in instance.current_pools.items()}
            if instance.current_pools else None
        ),
        "bracket": [
            {"stage": rnd.stage, "matches": [_match_summary_json(r) for r in rnd.results]}
            for rnd in instance.current_bracket
        ],
    }


def _tournament_session_state_json(session_id: str, session: TournamentSession) -> dict:
    # `results_so_far`/`progress` are cumulative (every fixture resolved up
    # to the moment this response was built) and sent on every response
    # shape - paused, finished, or error - so the web UI always has a full
    # running feed + current stage/standings to show alongside whatever
    # else is happening.
    results_so_far = [_match_summary_json(r) for r in session.completed]
    injury_report = _injury_report_json(session.completed, availability=session.availability)
    card_report = _card_report_json(session.completed, availability=session.availability)
    team_form = [] if session.team_kind == "club" else _team_form_json(session.rankings, session.completed)
    # See `_report_json`'s own `rankings_are_historical_neutral` - same
    # meaning here, surfaced on every session-state shape (not just the
    # final report) so a paused/live historical tournament's "Team form"
    # section shows the caveat too, not only at the very end.
    rankings_are_historical_neutral = bool(session.rankings is not None and not session.rankings.use_real_seed)
    progress = session.progress
    if session.status == "paused":
        live = _LIVE_MATCHES[session.live_session_id]
        return {
            "session_id": session_id, "status": "paused",
            "home": session.home_name, "away": session.away_name,
            "live_match": _live_match_state_json(session.live_session_id, live),
            "results_so_far": results_so_far, "progress": progress,
            "injury_report": injury_report, "card_report": card_report, "team_form": team_form,
            "rankings_are_historical_neutral": rankings_are_historical_neutral,
        }
    if session.status == "finished":
        return {
            "session_id": session_id, "status": "finished",
            "report": _report_json(
                session.report, availability=session.availability, rankings=session.rankings,
                team_kind=session.team_kind,
            ),
            "results_so_far": results_so_far,
            "progress": progress, "injury_report": injury_report,
            "card_report": card_report, "team_form": team_form,
            "rankings_are_historical_neutral": rankings_are_historical_neutral,
        }
    if session.status == "error":
        return {
            "session_id": session_id, "status": "error", "error": session.error,
            "results_so_far": results_so_far, "progress": progress,
            "injury_report": injury_report, "card_report": card_report, "team_form": team_form,
            "rankings_are_historical_neutral": rankings_are_historical_neutral,
        }
    return {
        "session_id": session_id, "status": session.status,
        "results_so_far": results_so_far, "progress": progress,
        "injury_report": injury_report, "card_report": card_report, "team_form": team_form,
        "rankings_are_historical_neutral": rankings_are_historical_neutral,
    }


def _build_tournament(kind: str, body: dict, teams: Dict[str, Team], squads: Dict[str, List[Player]],
                       my_team: Optional[str], pause_hook, on_match_played, holder: dict) -> TournamentReport:
    """`holder['instance']` is set to the `Tournament`/`CustomTournament`
    right after construction, before its `run_*` is called - this is how
    `_run_tournament_session` gets a live reference to read
    `current_stage`/`current_standings`/`current_pools`/`current_bracket`
    off of while the tournament is still running (they're the only thing
    the caller has *during* the run; the return value is just the final
    report)."""
    seed = body.get("seed")
    if kind == "real":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played)
        holder["instance"] = t
        if body["key"] == "nations_championship":
            return t.run_nations_championship(int(body.get("season", "2026")), seed=seed)
        return t.run_real(body["key"], season=body.get("season", "2026"), seed=seed)
    if kind == "real_club":
        from .data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played)
        holder["instance"] = t
        return t.run_real_club(body["league"], season=body.get("season", CLUB_DEFAULT_SEASON), seed=seed)
    if kind == "world_cup_2027":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played)
        holder["instance"] = t
        return t.run_world_cup_2027(fixture_mode=body.get("fixture_mode", "specific"), seed=seed)
    if kind == "historical_world_cup":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played, historical=True)
        holder["instance"] = t
        return t.run_historical_world_cup(int(body["year"]), seed=seed)
    if kind == "historical_six_nations":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played, historical=True)
        holder["instance"] = t
        return t.run_historical_six_nations(int(body["year"]), seed=seed)
    if kind == "historical_rugby_championship":
        t = Tournament(teams=teams, squads=squads, my_team=my_team, pause_hook=pause_hook, on_match_played=on_match_played, historical=True)
        holder["instance"] = t
        return t.run_historical_rugby_championship(int(body["year"]), seed=seed)
    if kind == "custom":
        fmt = body.get("format", "round_robin")
        pool_count = int(body.get("pool_count", 2))
        t = CustomTournament(
            teams=teams, format=fmt, squads=squads, my_team=my_team, pause_hook=pause_hook,
            on_match_played=on_match_played,
        )
        holder["instance"] = t
        return t.run(pool_count=pool_count, seed=seed)
    raise ValueError(f"unknown tournament type {kind}")


def _run_tournament_session(session: TournamentSession, kind: str, body: dict,
                             teams: Dict[str, Team], squads: Dict[str, List[Player]], my_team: Optional[str]):
    # Manager-controls pass applied to EVERY match mode, not just a single
    # friendly: the user's own team gets the exact same selectable tactics
    # (`tactics`, a one-time choice applied to every one of their fixtures
    # across the whole tournament - real coaches don't re-pick a gameplan
    # before every single match either) and in-match penalty decisions
    # (`decision_teams=[my_team]`) here that Friendly/Draft mode already
    # has - the opponent, whoever it is that match, keeps auto-deciding
    # both exactly as before.
    tactics = {my_team: body["tactics"]} if my_team and body.get("tactics") else None
    favored_players = {my_team: body["favored_player"]} if my_team and body.get("favored_player") else None

    holder: dict = {}

    def pause_hook(home_name, away_name, home_team, away_team, seed, initial_condition=None, decide_winner=False):
        live_session_id = _start_live_match(
            home_team, away_team, seed, initial_condition, decide_winner=decide_winner,
            tactics=tactics, decision_teams=[my_team] if my_team else None,
            favored_players=favored_players,
            # Every tournament/season fixture gets the same real kickoff
            # (minute 0, no auto-advance) a Friendly/Draft pre-match live
            # match now does - see `_start_live_match`'s own comment. The
            # frontend shows a pre-match screen (adjust tactics for this
            # specific match / "Start match" / "Simulate match") before
            # ever calling `/continue` for the first time.
            auto_advance_to_first_checkpoint=False,
        )
        session.live_session_id = live_session_id
        session.home_name, session.away_name = home_name, away_name
        session.status = "paused"
        # Real bug fix: `session.progress` (read by the frontend as
        # `progress.stage`, shown next to "Now playing: ...") was only ever
        # refreshed by `on_match_played`, i.e. once the PREVIOUS fixture
        # finished - so a paused fixture's own stage label was always one
        # match stale (e.g. a tournament's actual Final paused showing
        # "semi-final", since that was the last fully-played round at the
        # time of this pause). `instance.current_stage` is already updated
        # to THIS fixture's real stage (set at the top of each `run_*`
        # knockout round, before any match in that round is played), so
        # refresh `session.progress` here too, right before blocking -
        # this is what made a real single-elimination tournament's final
        # stretch LOOK like the same round was being replayed twice, the
        # user's exact report, even though the actual bracket/results were
        # always correct underneath.
        instance = holder.get("instance")
        if instance is not None:
            session.progress = _tournament_progress_json(instance)
        session.resume_event.clear()
        session.state_changed.set()
        session.resume_event.wait()
        return session.pending_result

    def on_match_played(home_name, away_name, result):
        session.completed.append(result)
        instance = holder.get("instance")
        if instance is not None:
            session.progress = _tournament_progress_json(instance)
            session.availability = instance.availability
            session.rankings = instance.rankings

    try:
        report = _build_tournament(kind, body, teams, squads, my_team, pause_hook, on_match_played, holder)
        session.report = report
        session.status = "finished"
    except ValueError as e:
        session.error = str(e)
        session.status = "error"
    except Exception as e:  # pragma: no cover - defensive, surfaces instead of hanging the request
        session.error = f"unexpected error: {e}"
        session.status = "error"
    finally:
        session.state_changed.set()


@app.post("/api/tournament/start")
def api_tournament_start():
    """Same body as `/api/tournament/run`, plus `my_team` (a display name
    already present in `team_ids`/`squad_player_ids`). Starts the
    tournament on a background thread and blocks until it either pauses on
    the user's own first fixture or (if `my_team` is absent, not in this
    tournament, or the tournament finishes without the thread ever
    reaching a `my_team` fixture) runs straight through to completion -
    either way the response is the resulting state, same shape
    `/api/tournament/<id>/resume` returns."""
    global _next_tournament_session_id
    body = request.get_json(force=True)
    kind = body["type"]
    team_ids: Dict[str, str] = body.get("team_ids", {})
    squad_player_ids: Dict[str, List[int]] = body.get("squad_player_ids", {})
    my_team: Optional[str] = body.get("my_team") or None

    teams: Dict[str, Team] = {}
    for name, tid in team_ids.items():
        team = _TEAMS.get(tid)
        if team is None:
            return jsonify({"error": f"unknown team_id for {name}"}), 400
        teams[name] = team

    squads: Dict[str, List[Player]] = {}
    for name, pids in squad_player_ids.items():
        pool = [_PLAYER_BY_ID[pid] for pid in pids if pid in _PLAYER_BY_ID]
        if not pool:
            return jsonify({"error": f"no known players in the squad pool for {name}"}), 400
        squads[name] = pool

    session_id = f"ts{_next_tournament_session_id}"
    _next_tournament_session_id += 1
    session = TournamentSession(
        state_changed=threading.Event(), resume_event=threading.Event(),
        team_kind="club" if kind == "real_club" else "nation",
    )
    _TOURNAMENT_SESSIONS[session_id] = session

    thread = threading.Thread(
        target=_run_tournament_session, args=(session, kind, body, teams, squads, my_team), daemon=True,
    )
    session.thread = thread
    thread.start()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_tournament_session_state_json(session_id, session))


@app.post("/api/tournament/<session_id>/resume")
def api_tournament_resume(session_id: str):
    """Call once the user's own live match (started by the pause above,
    under `live_match.session_id`) is finished - its result is handed back
    into the tournament's ongoing standings/bracket, and the tournament
    auto-advances again until either the next `my_team` fixture pauses it
    or the tournament ends."""
    session = _TOURNAMENT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown tournament session {session_id}"}), 404
    if session.status != "paused":
        return jsonify({"error": f"tournament session {session_id} is not paused (status: {session.status})"}), 400

    live = _LIVE_MATCHES.get(session.live_session_id)
    if live is None or not live.is_finished():
        return jsonify({"error": "the live match for this pause point hasn't finished yet - "
                                  "use /api/match/live/.../continue (and .../substitute) to finish it first"}), 400

    session.pending_result = live.result
    session.state_changed.clear()
    session.resume_event.set()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_tournament_session_state_json(session_id, session))


@app.get("/api/tournament/<session_id>/status")
def api_tournament_status(session_id: str):
    session = _TOURNAMENT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown tournament session {session_id}"}), 404
    return jsonify(_tournament_session_state_json(session_id, session))


# -- API: Season mode (12c, reworked interactive in 13b) ------------------
# Chains every real tournament a chosen nation actually played in a chosen
# real calendar year into one continuous run (see `tournament/season.py`),
# sharing ONE `TournamentAvailability`/`TeamRankingTracker` across the
# whole season so sidelining/condition/ratings carry over between
# tournaments - not reset per tournament the way Tournament mode is.
#
# 13b: the season now runs exactly like an interactive Tournament-mode
# session (see `TournamentSession`/`_run_tournament_session` above) but for
# EVERY block chained together on one background thread: the user picks one
# nation as `my_team`, drafts it from the widest real pool
# (`build_widest_season_pool`), and that nation's own fixtures pause on the
# same pausable live-match flow (`_LIVE_MATCHES`,
# `/api/match/live/<id>/...`) while every other nation auto-drafts/auto-sims
# unattended - across every block, with no manual "play next block" call.
_SEASON_SESSIONS: Dict[str, SeasonSession] = {}
_next_season_session_id = 1

# -- Season checkpoint persistence (server-restart protection, club mode
# only - confirmed with the user: match-based granularity, a server
# restart loses at most whichever ONE match was actually live/in-progress,
# never the whole season) -----------------------------------------------
# Plain `pickle`, not hand-rolled JSON: `SeasonSession`'s own fields
# (`Player`, `TeamRankingTracker`, `TournamentAvailability`, `MatchResult`,
# `Standings`...) are all plain dataclasses with no open handles/closures,
# so pickling the whole object graph reconstructs every nested bit of
# state exactly, with zero custom (de)serialization code for any of them -
# only the live `threading.Event`/`Thread` fields need excluding (handled
# in `_save_season_checkpoint`/`_load_season_checkpoints` below).
SEASON_CHECKPOINT_DIR = Path(__file__).resolve().parent / "data" / "cache" / "season_checkpoints"


def _season_checkpoint_path(session_id: str) -> Path:
    SEASON_CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    return SEASON_CHECKPOINT_DIR / f"{session_id}.pkl"


def _save_season_checkpoint(session_id: str, session: SeasonSession, squad_player_ids: Dict[str, List[int]],
                             seed: Optional[int], tactics: Optional[Dict[str, str]], favored_player: Optional[str]) -> None:
    # Only club-mode seasons are checkpointed - nation seasons' richer,
    # multi-competition-per-year block chaining wasn't in this feature's
    # agreed scope (see the user's own confirmation: "sadece kulüp modunu
    # etkileyecek şekilde sınırlayabilirim").
    if session.team_kind != "club":
        return
    payload = {
        "nation_code": session.nation_code, "year": session.year, "blocks": session.blocks,
        "team_kind": session.team_kind, "my_team": session.my_team,
        "pool": session.pool, "uncapped_pool": session.uncapped_pool,
        "availability": session.availability, "rankings": session.rankings,
        "current_block_index": session.current_block_index,
        "block_reports": session.block_reports, "all_results": session.all_results,
        "roster_overrides": session.roster_overrides, "transfer_log": session.transfer_log,
        "status": session.status, "progress": session.progress, "error": session.error,
        "squad_player_ids": squad_player_ids, "seed": seed, "tactics": tactics, "favored_player": favored_player,
    }
    path = _season_checkpoint_path(session_id)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    with open(tmp, "wb") as f:
        pickle.dump(payload, f)
    os.replace(tmp, path)


def _delete_season_checkpoint(session_id: str) -> None:
    path = _season_checkpoint_path(session_id)
    if path.exists():
        path.unlink()


def _load_season_checkpoints() -> None:
    """Called once at process startup: restores every season checkpoint
    found on disk into `_SEASON_SESSIONS`, and - for anything that wasn't
    already "finished"/"error" when the previous process died - relaunches
    its background thread, resuming from whichever match was last
    completed (see `season.run_season`'s own `start_block_*` params).
    A season whose status was "paused" or "transfer_window" at save time
    had a live match/window actually in flight when the process died -
    that one specific interaction is lost (confirmed scope with the user),
    so it's simply re-entered as a fresh upcoming fixture/window instead."""
    global _next_season_session_id
    if not SEASON_CHECKPOINT_DIR.exists():
        return
    for path in SEASON_CHECKPOINT_DIR.glob("*.pkl"):
        session_id = path.stem
        try:
            with open(path, "rb") as f:
                payload = pickle.load(f)
        except Exception as e:
            print(f"[webapp] could not restore season checkpoint {path}: {e}")
            continue

        session = SeasonSession(
            nation_code=payload["nation_code"], year=payload["year"], blocks=payload["blocks"],
            team_kind=payload["team_kind"], my_team=payload["my_team"],
            pool=payload["pool"], uncapped_pool=payload["uncapped_pool"],
            availability=payload["availability"], rankings=payload["rankings"],
            current_block_index=payload["current_block_index"],
            block_reports=payload["block_reports"], all_results=payload["all_results"],
            roster_overrides=payload["roster_overrides"], transfer_log=payload["transfer_log"],
            status=payload["status"] if payload["status"] in ("finished", "error") else "running",
            progress=payload["progress"], error=payload.get("error"),
            state_changed=threading.Event(), resume_event=threading.Event(),
        )
        _SEASON_SESSIONS[session_id] = session
        try:
            n = int(session_id[2:]) if session_id.startswith("ss") else 0
            _next_season_session_id = max(_next_season_session_id, n + 1)
        except ValueError:
            pass
        _register(session.pool + session.uncapped_pool)
        for squad in session.roster_overrides.values():
            _register(squad)

        if session.finished or payload["status"] in ("finished", "error"):
            continue

        prior_results_count = sum(len(r.results) for r in session.block_reports)
        start_block_skip_n = len(session.all_results) - prior_results_count
        start_block_preloaded = session.all_results[prior_results_count:]
        thread = threading.Thread(
            target=_run_season_session,
            args=(session, payload["squad_player_ids"], payload["seed"], payload["tactics"], payload["favored_player"]),
            kwargs={
                "session_id": session_id,
                "start_block_index": session.current_block_index,
                "start_block_skip_n": start_block_skip_n,
                "start_block_preloaded": start_block_preloaded,
            },
            daemon=True,
        )
        session.thread = thread
        thread.start()
        print(f"[webapp] resumed season checkpoint {session_id} "
              f"(block {session.current_block_index}, {start_block_skip_n} match(es) replayed from checkpoint)")


def _season_block_json(block: SeasonFixtureBlock) -> dict:
    return {"kind": block.kind, "key": block.key, "display_name": block.display_name, "team_names": block.team_names}


def _season_progress_json(instance) -> dict:
    return _tournament_progress_json(instance) if instance is not None else None


def _season_awards_json(session: SeasonSession) -> dict:
    """"Team of the Season" / "Player of the Season" - the real-world
    concept the user asked for after finishing a full interactive season:
    the same real "best XV by average performance" pick Tournament mode
    already makes per tournament (`tournament_stats.pick_team_of_tournament`/
    `pick_player_of_tournament`), just fed every match from EVERY chained
    block in this season (`session.all_results`) instead of one
    tournament's own `.results` - those two functions only ever read
    `.results` (and, for the knockout-only late-stage restriction,
    `.bracket`), so a tiny duck-typed stand-in is enough; a season has no
    single cohesive knockout bracket spanning every block, so
    `player_of_season` is never restricted to a "played in the final"
    subset the way `player_of_tournament` can be for one tournament."""
    from .tournament.tournament_stats import (
        aggregate_player_stats, pick_player_of_tournament, pick_team_of_tournament,
    )

    class _SeasonAsReport:
        results = session.all_results
        bracket: list = []

    player_stats = aggregate_player_stats(_SeasonAsReport)
    team_of_season = pick_team_of_tournament(player_stats)
    player_of_season = pick_player_of_tournament(player_stats, _SeasonAsReport)
    return {
        "team_of_season": [
            {"position": position.value, **_player_tournament_stats_json(s)}
            for position, s in team_of_season.items()
        ],
        "player_of_season": (
            _player_tournament_stats_json(player_of_season) if player_of_season else None
        ),
    }


def _season_state_json(session_id: str, session: SeasonSession) -> dict:
    results_so_far = [_match_summary_json(r) for r in session.all_results]
    injury_report = _injury_report_json(session.all_results, availability=session.availability)
    card_report = _card_report_json(session.all_results, availability=session.availability)
    season_universe = {name for block in session.blocks for name in block.team_names}
    team_form = (
        [] if session.team_kind == "club"
        else _team_form_json(session.rankings, session.all_results, universe=season_universe)
    )
    base = {
        "session_id": session_id,
        "nation_code": session.nation_code, "year": session.year,
        "my_team": session.my_team,
        "blocks": [_season_block_json(b) for b in session.blocks],
        "current_block_index": session.current_block_index,
        "finished": session.finished,
        "pool": [_player_json(p) for p in session.pool],
        # 12d/13a: kept clearly separate from "pool" (never merged in) -
        # real club players carrying this union's Wikipedia flag but never
        # capped internationally for it - the "extra" part of the widest
        # draft pool `my_team` got to pick from.
        "uncapped_pool": [_player_json(p) for p in session.uncapped_pool],
        "results_so_far": results_so_far,
        "injury_report": injury_report, "card_report": card_report, "team_form": team_form,
        "progress": session.progress,
        "status": session.status,
        # Real user-requested feature: revisit any ALREADY-FINISHED block's
        # own full report (standings/stats/Team of the Tournament/etc.)
        # while the season keeps going, not just the latest one - the data
        # was already being kept (`session.block_reports`, one entry per
        # finished block), just never exposed past the single "latest"
        # slot. See `/api/season/<id>/block/<index>` for the full report.
        "block_history": [
            {"index": i, "display_name": session.blocks[i].display_name}
            for i in range(len(session.block_reports))
        ],
        "transfer_log": session.transfer_log,
    }
    if session.status == "paused":
        live = _LIVE_MATCHES[session.live_session_id]
        base.update({
            "home": session.home_name, "away": session.away_name,
            "live_match": _live_match_state_json(session.live_session_id, live),
        })
    elif session.status == "transfer_window":
        base["transfer_window"] = session.pending_transfer_window
    elif session.status == "finished":
        base["latest_block_report"] = (
            _report_json(
                session.block_reports[-1], availability=session.availability, rankings=session.rankings,
                team_kind=session.team_kind,
            )
            if session.block_reports else None
        )
        base.update(_season_awards_json(session))
    elif session.status == "error":
        base["error"] = session.error
    if session.current_block_report is not None:
        base["latest_block_report"] = _report_json(
            session.current_block_report, availability=session.availability, rankings=session.rankings,
            team_kind=session.team_kind,
        )
    return base


@app.get("/api/season/<session_id>/block/<int:index>")
def api_season_block_report(session_id: str, index: int):
    """Full report (standings/stats/Team of the Tournament/etc.) for ANY
    already-finished block in this season, by its position in
    `session.blocks` - not just the latest one. See `block_history` on the
    main season state for the list of valid indices/display names."""
    session = _SEASON_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown season session {session_id}"}), 404
    if index < 0 or index >= len(session.block_reports):
        return jsonify({"error": f"block {index} hasn't been played yet (or doesn't exist)"}), 404
    return jsonify(_report_json(
        session.block_reports[index], availability=session.availability, rankings=session.rankings,
        team_kind=session.team_kind,
    ))


@app.get("/api/season/widest_pool")
def api_season_widest_pool():
    """`?nation=<code>&year=<year>` - the widest real draft pool for that
    union/year (capped internationals + 12d/13a's uncapped club pool,
    merged - see `build_widest_season_pool`), so the frontend can let the
    user draft their own matchday-23 BEFORE starting the season (their
    nation's first live fixture can happen as early as the season's first
    block)."""
    nation_code = request.args.get("nation")
    year = request.args.get("year")
    if not nation_code or not year:
        return jsonify({"error": "nation and year query params are required"}), 400
    if nation_code not in ALL_TEAM_IDS:
        return jsonify({"error": f"Unknown union short code: {nation_code}"}), 400
    pool = build_widest_season_pool(nation_code, int(year))
    _register(pool)
    return jsonify({"pool": [_player_json(p) for p in pool]})


@app.get("/api/season/club_transfer_window")
def api_season_club_transfer_window():
    """`?club_code=<code>&year=<year>` - Season mode's summer transfer
    window (Phase 1, club teams only - see `tournament/transfers.py`): this
    club's own squad (with heuristic salary/contract assigned), every OTHER
    club's free agents across all 4 leagues (cross-league movement, as
    requested), and a couple of deterministic AI offers for this club's own
    contracted players. The frontend lets the user draft free agents into
    `squad_player_ids` exactly like any other pool player - no separate
    "sign" step needed - and shows the AI offers as information the user
    acts on by choosing whether to keep that player in their squad."""
    club_code = request.args.get("club_code")
    year = request.args.get("year")
    if not club_code or not year:
        return jsonify({"error": "club_code and year query params are required"}), 400
    if club_code not in CLUBS_BY_CODE:
        return jsonify({"error": f"Unknown club code: {club_code}"}), 400
    year = int(year)
    own_entry = CLUBS_BY_CODE[club_code]
    own_league = own_entry.league

    try:
        own_pool = CLUB_POOLS[club_code](season=str(year))
    except TypeError:
        own_pool = CLUB_POOLS[club_code]()
    for p in own_pool:
        assign_contract(p, own_league)
    _register(own_pool)

    free_agents = find_cross_league_free_agents(CLUB_POOLS, CLUBS_BY_CODE, year, exclude_club_code=club_code)
    _register(free_agents)
    buyout_candidates = find_cross_league_buyout_candidates(CLUB_POOLS, CLUBS_BY_CODE, year, exclude_club_code=club_code)
    _register(buyout_candidates)
    buyout_fees = {p.name: buy_out_cost(p) for p in buyout_candidates}

    in_contract = sorted(
        [p for p in own_pool if (p.contract_years_left or 0) > 0],
        key=lambda p: p.rating_at(p.natural_position), reverse=True,
    )
    ai_offers = []
    for p in in_contract[:2]:
        bidder_code = next((c for c in CLUBS_BY_CODE if c != club_code and CLUBS_BY_CODE[c].league != own_league), club_code)
        ai_offers.append({
            "player_name": p.name,
            "from_club": own_entry.name,
            "to_club": CLUBS_BY_CODE[bidder_code].name,
            "salary_offer": round((p.salary or 0) * 1.15, -3),
            "buy_out_fee": buy_out_cost(p),
        })

    return jsonify({
        "league": own_league,
        "cap": SALARY_CAP_BY_LEAGUE.get(own_league),
        "cap_room": cap_space(own_pool, own_league),
        "pool": [_player_json(p) for p in own_pool],
        "free_agents": [_player_json(p) for p in free_agents],
        "buyout_candidates": [dict(_player_json(p), buy_out_fee=buyout_fees[p.name]) for p in buyout_candidates],
        "ai_offers": ai_offers,
    })


@app.post("/api/season/transfer_negotiate")
def api_season_transfer_negotiate():
    """One round of the counter-offer negotiation (requested after Phase 1
    shipped - a real transfer isn't a single take-it-or-leave-it number).
    body: {player_name, player_nation, market_value, offer_salary, cap_room,
    is_in_contract?, buy_out_fee?}. Stateless by design - the frontend
    already has `market_value`/`buy_out_fee` from the transfer-window
    listing, so no pool re-fetch is needed here, just the negotiation math.
    `cap_room` is checked hard: a club cannot register a contract over its
    own real salary cap, no exceptions, matching how these caps actually
    work."""
    body = request.get_json(force=True)
    seed = f"{body.get('player_name', '')}|{body.get('player_nation', '')}"
    market_value = float(body.get("market_value", 0))
    offer_salary = float(body.get("offer_salary", 0))
    cap_room = float(body.get("cap_room", 0))
    if body.get("is_in_contract"):
        result = evaluate_buy_out(seed, market_value, float(body.get("buy_out_fee", 0)), offer_salary, cap_room)
        return jsonify(result)
    result = evaluate_salary_offer(seed, market_value, offer_salary, cap_room)
    return jsonify({
        "accepted": result.accepted, "counter_offer": result.counter_offer,
        "market_value": result.market_value, "reason": result.reason,
    })


def _run_season_session(session: SeasonSession, squad_player_ids: Dict[str, List[int]], seed: Optional[int],
                         tactics: Optional[Dict[str, str]] = None, favored_player: Optional[str] = None,
                         session_id: Optional[str] = None,
                         start_block_index: int = 0, start_block_skip_n: int = 0,
                         start_block_preloaded: Optional[List[MatchResult]] = None):
    holder: dict = {}
    my_team_tactics = {session.my_team: tactics} if session.my_team and tactics else None
    my_team_favored = {session.my_team: favored_player} if session.my_team and favored_player else None

    def pause_hook(home_name, away_name, home_team, away_team, match_seed, initial_condition=None, decide_winner=False):
        live_session_id = _start_live_match(
            home_team, away_team, match_seed, initial_condition, decide_winner=decide_winner,
            tactics=my_team_tactics, decision_teams=[session.my_team] if session.my_team else None,
            favored_players=my_team_favored,
            auto_advance_to_first_checkpoint=False,
        )
        session.live_session_id = live_session_id
        session.home_name, session.away_name = home_name, away_name
        session.status = "paused"
        # Same real bug fix as the Tournament-mode pause_hook above - refresh
        # `session.progress` here too, right before blocking, so a paused
        # fixture's stage label reflects THIS fixture's real stage
        # (`instance.current_stage`), not whichever stage last FINISHED.
        instance = holder.get("instance")
        if instance is not None:
            session.progress = _season_progress_json(instance)
        session.resume_event.clear()
        session.state_changed.set()
        if session_id is not None:
            _save_season_checkpoint(session_id, session, squad_player_ids, seed, tactics, favored_player)
        session.resume_event.wait()
        return session.pending_result

    def on_match_played(home_name, away_name, result):
        session.all_results.append(result)
        instance = holder.get("instance")
        if instance is not None:
            session.progress = _season_progress_json(instance)
        # Match-based checkpoint (requested so a server restart loses, at
        # most, whichever ONE match was actually live/in-progress at crash
        # time - not the whole season): written after every single match,
        # AI-simulated or human-played alike.
        if session_id is not None:
            _save_season_checkpoint(session_id, session, squad_player_ids, seed, tactics, favored_player)

    def progress_hook(instance):
        holder["instance"] = instance
        session.progress = _season_progress_json(instance)

    def mid_season_hook_factory(block, squads):
        # Only a club season can have a block at all (nations never reach
        # here - `block.kind` is only ever "real_club" for a club team_kind
        # season), and only pause when `my_team` actually plays in THIS
        # league block (an AI-only block, e.g. a different league's cup
        # appearance this club isn't even in, must never pause).
        if session.team_kind != "club" or session.my_team not in squads:
            return None

        def hook():
            own_league = CLUBS_BY_CODE[session.nation_code].league
            free_agents = find_cross_league_free_agents(
                CLUB_POOLS, CLUBS_BY_CODE, session.year, exclude_club_code=session.nation_code,
            )
            _register(free_agents)
            session.pending_transfer_window = {
                "kind": "medical_joker",
                "league": own_league,
                "cap_room": cap_space(squads[session.my_team], own_league),
                "candidates": [_player_json(p) for p in free_agents],
            }
            session.status = "transfer_window"
            session.resume_event.clear()
            session.state_changed.set()
            if session_id is not None:
                _save_season_checkpoint(session_id, session, squad_player_ids, seed, tactics, favored_player)
            session.resume_event.wait()

            chosen = session.pending_joker_signing
            session.pending_joker_signing = None
            session.pending_transfer_window = None
            if chosen and chosen.get("player_name"):
                match = next((p for p in free_agents if p.name == chosen["player_name"]), None)
                if match is not None:
                    squads[session.my_team].append(match)
                    session.transfer_log.append({
                        "player_name": match.name, "from_club": "free agent (medical joker)",
                        "to_club": CLUBS_BY_CODE[session.nation_code].name,
                        "salary_offer": chosen.get("salary_offer", match.salary), "buy_out_fee": 0,
                    })
            session.status = "running"

        return hook

    # Builds each block's `squads_by_team` lazily, right before that block
    # runs (next fixture data/years can differ per block, same as the old
    # per-block endpoint did) - `my_team`'s own entry always uses the
    # already-drafted widest-pool roster (`squad_player_ids`), everyone
    # else resolves via plain `squad_for_team` (capped-only).
    squads_by_block: Dict[int, Dict[str, List[Player]]] = {}
    nation = CLUBS_BY_CODE[session.nation_code].name if session.team_kind == "club" else NATION_DISPLAY.get(session.nation_code)
    my_squad = [_PLAYER_BY_ID[pid] for pid in squad_player_ids.get(session.my_team or nation, []) if pid in _PLAYER_BY_ID]
    if not my_squad:
        my_squad = session.pool
    for i, block in enumerate(session.blocks):
        if i < start_block_index:
            continue  # already fully completed before a restart - no need to rebuild its squads
        squads: Dict[str, List[Player]] = {}
        for team_name in block.team_names:
            if team_name == session.my_team:
                squads[team_name] = my_squad
            elif team_name in session.roster_overrides:
                squads[team_name] = session.roster_overrides[team_name]
            elif session.team_kind == "club":
                squads[team_name] = club_squad_for_team(team_name, block.key, session.year)
            else:
                squads[team_name] = squad_for_team(team_name, session.year)
            if not squads[team_name]:
                session.error = f"No roster available for {team_name} in {session.year}."
                session.status = "error"
                session.state_changed.set()
                return
            _register(squads[team_name])
        squads_by_block[i] = squads

    run_season(session, squads_by_block, pause_hook, on_match_played, progress_hook, seed=seed,
               mid_season_hook_factory=mid_season_hook_factory,
               start_block_index=start_block_index, start_block_skip_n=start_block_skip_n,
               start_block_preloaded=start_block_preloaded)
    if session_id is not None:
        _save_season_checkpoint(session_id, session, squad_player_ids, seed, tactics, favored_player)


@app.post("/api/season/start")
def api_season_start():
    """body: {nation_code, year, include_uncapped?, my_team?, squad_player_ids?, seed?}.
    Builds the `SeasonPlan` and this union's season-wide roster, then - if
    `my_team` is given - spawns the season's background thread (mirroring
    `/api/tournament/start`) and blocks until it either pauses on
    `my_team`'s first live fixture or the whole season finishes with no
    `my_team` fixture ever occurring. If `my_team` is omitted, the response
    is just the plan + pool so the frontend can let the user draft from it.

    `pool`/`uncapped_pool` in the response stay the original (12d, pre-13b)
    shape for backward compatibility: `pool` is always the plain capped-only
    roster, `uncapped_pool` is only populated when `include_uncapped=true`
    is passed (default false) - NOT automatically the widest pool. 13b's
    actual widest-pool draft flow (capped + uncapped merged, for `my_team`
    only) goes through the dedicated `/api/season/widest_pool` endpoint
    instead, which the frontend calls before drafting; `squad_player_ids`
    here can be built from either, the background thread doesn't care which
    endpoint supplied the ids."""
    global _next_season_session_id
    body = request.get_json(force=True)
    team_kind = body.get("team_kind", "nation")  # "nation" | "club"
    nation_code = body.get("nation_code") or body.get("club_code")
    year = int(body["year"])
    include_uncapped = bool(body.get("include_uncapped", False))
    my_team: Optional[str] = body.get("my_team") or None
    squad_player_ids: Dict[str, List[int]] = body.get("squad_player_ids", {})
    seed = body.get("seed")
    # Club season mode only (confirmed with the user - nations keep their
    # existing, unchanged draft flow): "squad_mode" - "draft" (the existing
    # pick-your-23-from-the-pool flow) or "original" (skip drafting
    # entirely, play with the club's own full real pool exactly like
    # Tournament mode already does, same as every AI club). "ai_squad_mode"
    # only matters in "draft" mode - "real" (AI clubs keep their own real
    # players, gap-filled if a position has literally no one) or "random"
    # (every AI club in the user's own league is dealt a fully shuffled
    # squad from that league's combined pool).
    squad_mode = body.get("squad_mode", "draft")
    ai_squad_mode = body.get("ai_squad_mode", "real")

    if team_kind == "club":
        if nation_code not in CLUBS_BY_CODE:
            return jsonify({"error": f"Unknown club code: {nation_code}"}), 400
        try:
            blocks = ClubSeasonPlan(nation_code, year)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if not blocks:
            return jsonify({"error": f"No real league fixtures found for {nation_code} in {year}."}), 400

        nation = CLUBS_BY_CODE[nation_code].name
        if my_team is not None and my_team != nation:
            return jsonify({"error": f"my_team ({my_team}) must match this club's display name ({nation})."}), 400

        try:
            pool = CLUB_POOLS[nation_code](season=str(year))
        except TypeError:
            pool = CLUB_POOLS[nation_code]()
        _register(pool)
        uncapped_pool: List[Player] = []

        # AI clubs transacting AMONG THEMSELVES this summer (the user's own
        # explicit follow-up: "kendi aralarında da yapmaları lazım"), not
        # just making offers to the user - only run once the season is
        # actually starting (`my_team` given), since the plan-only preview
        # call doesn't need this ~51-club scan at all.
        ai_roster_overrides: Dict[str, List[Player]] = {}
        ai_transfer_moves: List[dict] = []
        if my_team is not None:
            if squad_mode == "original":
                # Skip drafting entirely - the user's own squad is their
                # club's full real pool, exactly like every AI club already
                # gets (see the squad-building loop in `_run_season_session`).
                squad_player_ids = {my_team: [_ID_BY_PLAYER[id(p)] for p in pool]}

            ai_roster_overrides, ai_transfer_moves = simulate_ai_transfer_market(
                CLUB_POOLS, CLUBS_BY_CODE, year, exclude_club_code=nation_code,
            )
            for squad in ai_roster_overrides.values():
                _register(squad)

            # "ai_squad_mode" only makes sense in "draft" mode - if the user
            # isn't drafting either, every club (including the user's own)
            # already stays on its real, unmodified squad (plus the normal
            # AI-AI transfer market above) - the user's own explicit
            # follow-up: "kadro aynı kalsın dediğimizde diğerlerinin de aynı
            # kalmasını isterim".
            own_league = CLUBS_BY_CODE[nation_code].league
            if squad_mode == "draft" and ai_squad_mode == "random":
                random_rosters = simulate_random_ai_squads(
                    CLUB_POOLS, CLUBS_BY_CODE, year, own_league, exclude_club_code=nation_code,
                )
                for squad in random_rosters.values():
                    _register(squad)
                ai_roster_overrides.update(random_rosters)  # random mode wins over the AI-AI market for this league
            elif squad_mode == "draft" and ai_squad_mode == "real":
                league_wide_pool: List[Player] = []
                for code, entry in CLUBS_BY_CODE.items():
                    if entry.league != own_league:
                        continue
                    try:
                        league_wide_pool.extend(CLUB_POOLS[code](season=str(year)))
                    except TypeError:
                        league_wide_pool.extend(CLUB_POOLS[code]())
                for code, entry in CLUBS_BY_CODE.items():
                    if entry.league != own_league or code == nation_code:
                        continue
                    squad = ai_roster_overrides.get(entry.name)
                    if squad is None:
                        try:
                            squad = CLUB_POOLS[code](season=str(year))
                        except TypeError:
                            squad = CLUB_POOLS[code]()
                    filled = ensure_position_coverage(squad, league_wide_pool, own_league)
                    if len(filled) != len(squad):
                        ai_roster_overrides[entry.name] = filled
                        _register(filled)
    else:
        ai_roster_overrides = {}
        ai_transfer_moves = []
        if nation_code not in ALL_TEAM_IDS:
            return jsonify({"error": f"Unknown union short code: {nation_code}"}), 400
        try:
            blocks = SeasonPlan(nation_code, year)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if not blocks:
            return jsonify({"error": f"No real tournaments found for {nation_code} in {year}."}), 400

        nation = ALL_TEAM_IDS[nation_code][2]
        if my_team is not None and my_team != nation:
            return jsonify({"error": f"my_team ({my_team}) must match this union's display name ({nation})."}), 400

        pool = build_season_pool(nation_code, year)
        _register(pool)
        uncapped_pool = []
        if include_uncapped:
            from .data.sources.uncapped_pool import build_uncapped_pool
            capped_names = {p.name.strip().lower() for p in pool}
            uncapped_pool = [p for p in build_uncapped_pool(nation_code, nation) if p.name.strip().lower() not in capped_names]
            _register(uncapped_pool)

    if team_kind == "club" and my_team is not None and squad_mode != "original":
        my_squad_ids = squad_player_ids.get(my_team, [])
        my_squad_players = [_PLAYER_BY_ID[pid] for pid in my_squad_ids if pid in _PLAYER_BY_ID]
        own_league = CLUBS_BY_CODE[nation_code].league
        own_cap = SALARY_CAP_BY_LEAGUE.get(own_league)
        total_salary = sum(p.salary or 0 for p in my_squad_players)
        if own_cap is not None and total_salary > own_cap:
            return jsonify({
                "error": f"Squad total salary ({round(total_salary):,}) exceeds {own_league}'s real salary cap "
                         f"({round(own_cap):,}) - a real club cannot register this squad. Drop a signing and try again.",
            }), 400

    session_id = f"ss{_next_season_session_id}"
    _next_season_session_id += 1
    session = SeasonSession(
        nation_code=nation_code, year=year, blocks=blocks, team_kind=team_kind, my_team=my_team,
        pool=pool, uncapped_pool=uncapped_pool,
        state_changed=threading.Event(), resume_event=threading.Event(),
        transfer_log=body.get("transfer_log", []) + ai_transfer_moves,
        roster_overrides=ai_roster_overrides,
    )
    _SEASON_SESSIONS[session_id] = session

    if my_team is None:
        session.status = "not_started"
        return jsonify(_season_state_json(session_id, session))

    thread = threading.Thread(
        target=_run_season_session, args=(session, squad_player_ids, seed, body.get("tactics"), body.get("favored_player")),
        kwargs={"session_id": session_id}, daemon=True,
    )
    session.thread = thread
    thread.start()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_season_state_json(session_id, session))


@app.post("/api/season/<session_id>/resume")
def api_season_resume(session_id: str):
    """Call once `my_team`'s own live match (started by the pause above,
    under `live_match.session_id`) is finished - mirrors
    `/api/tournament/<id>/resume` exactly: hands the finished result back
    into the season's ongoing block, which auto-advances again (possibly
    straight into the NEXT block with no pause at all) until either the
    next `my_team` fixture pauses it or the whole season ends."""
    session = _SEASON_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown season session {session_id}"}), 404
    if session.status != "paused":
        return jsonify({"error": f"season session {session_id} is not paused (status: {session.status})"}), 400

    live = _LIVE_MATCHES.get(session.live_session_id)
    if live is None or not live.is_finished():
        return jsonify({"error": "the live match for this pause point hasn't finished yet - "
                                  "use /api/match/live/.../continue (and .../substitute) to finish it first"}), 400

    session.pending_result = live.result
    session.state_changed.clear()
    session.resume_event.set()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_season_state_json(session_id, session))


@app.post("/api/season/<session_id>/transfer_window/resolve")
def api_season_resolve_transfer_window(session_id: str):
    """Phase 2: resolves this season's mid-season "medical joker" pause
    point (see `mid_season_hook_factory` above) - mirrors
    `/api/season/<id>/resume` exactly, just handing back a signing choice
    instead of a finished live-match result. body: {player_name?,
    salary_offer?} - omit/empty `player_name` to skip the window entirely
    (same real option a real club has: not every injury crisis needs a
    joker signed)."""
    session = _SEASON_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown season session {session_id}"}), 404
    if session.status != "transfer_window":
        return jsonify({"error": f"season session {session_id} has no pending transfer window (status: {session.status})"}), 400

    body = request.get_json(force=True) or {}
    session.pending_joker_signing = body if body.get("player_name") else None
    session.state_changed.clear()
    session.resume_event.set()
    session.state_changed.wait()
    session.state_changed.clear()
    return jsonify(_season_state_json(session_id, session))


@app.get("/api/season/<session_id>/state")
def api_season_state(session_id: str):
    session = _SEASON_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown season session {session_id}"}), 404
    return jsonify(_season_state_json(session_id, session))


# -- API: draft mode ------------------------------------------------------
# "Draft mode": a shared player pool built from whichever union/Legends
# codes the user picks, then a PES21/eFootball-style turn-based draft
# (alternating single-player picks between the human and a simple AI
# heuristic) followed by a 3-round "protect a player from your opponent"
# phase, before each side builds their final XV.
#
# Design choice (see README/task notes): the draft itself does NOT assign
# positions - it's purely "whose personal roster does this player join".
# That fits this project's existing "what if, any player in any slot"
# philosophy far better than a position-locked draft would, and it means
# the post-draft step is just the existing `TeamBuilder` UI (for the human,
# seeded from their drafted roster instead of a union pool) plus the
# existing `auto_draft_team` greedy best-fit (for the AI side) - no new
# lineup-building logic needed at all.
#
# State is a simple in-memory dataclass + Dict[str, ...] registry, the same
# convention as `_TEAMS`/`_LIVE_MATCHES`/`_TOURNAMENT_SESSIONS` above -
# single-process, single-user, local-only, reset on server restart.
DRAFT_ROSTER_TARGET = 23  # a real matchday squad: 15 starters + 8 bench, each side drafts this many before the protect phase
PROTECT_ROUNDS = 3


@dataclass
class DraftSession:
    pool_ids: List[int]           # every player id in the shared pool, in draft order
    remaining_ids: List[int]      # not yet drafted by either side
    human_roster: List[int] = field(default_factory=list)
    ai_roster: List[int] = field(default_factory=list)
    first_picker: str = "human"   # who the coin flip gave first pick to
    turn: str = "human"           # whose turn it is right now ("human" | "ai")
    phase: str = "drafting"       # "drafting" | "protect" | "done"
    protect_round: int = 0        # 0..PROTECT_ROUNDS, completed rounds so far
    protected_human: List[int] = field(default_factory=list)
    protected_ai: List[int] = field(default_factory=list)
    log: List[str] = field(default_factory=list)


_DRAFT_SESSIONS: Dict[str, DraftSession] = {}
_next_draft_session_id = 1


def _ai_best_remaining(ids: List[int]) -> Optional[int]:
    """AI drafting heuristic: of the remaining pool, take whoever rates
    highest at their own natural position (a simple, documented stand-in
    for "best player available" - the same greedy "take the best remaining
    fit" idea `auto_draft.py` already uses, just picking one player instead
    of filling a whole lineup)."""
    if not ids:
        return None
    return max(ids, key=lambda pid: _PLAYER_BY_ID[pid].rating_at(_PLAYER_BY_ID[pid].natural_position))


def _draft_session_json(session_id: str, s: DraftSession) -> dict:
    return {
        "session_id": session_id,
        "phase": s.phase,
        "turn": s.turn,
        "first_picker": s.first_picker,
        "protect_round": s.protect_round,
        "protect_rounds_total": PROTECT_ROUNDS,
        "remaining_pool": [_player_json(_PLAYER_BY_ID[pid]) for pid in s.remaining_ids],
        "human_roster": [_player_json(_PLAYER_BY_ID[pid]) for pid in s.human_roster],
        "ai_roster": [_player_json(_PLAYER_BY_ID[pid]) for pid in s.ai_roster],
        "protected_human": s.protected_human,
        "protected_ai": s.protected_ai,
        "log": s.log,
        "roster_target": DRAFT_ROSTER_TARGET,
    }


@app.post("/api/draft/start")
def api_draft_start():
    """Builds the shared pool from `codes` (union codes, all pulled at the
    one shared `season`) and/or `union_squads` (a list of
    `{code, season}` pairs - lets the SAME union be added more than once at
    DIFFERENT seasons in one draft, e.g. "Ireland 2026" and "Ireland 2025"
    together, which a single shared `codes`+`season` pair can never express),
    plus optional `legends` (bool), optional `historical` (a list of
    `{competition: "rwc"|"sn", year: int, team: str}` historical-squad
    selections), and optional `dream_team_years` (a list of real World
    Rugby Dream Team of the Year editions to mix in, see `dream_team.py`) -
    every source merges into the one shared pool, deduped by
    real-person name (see `_dedupe_players_by_name` - the same real player
    can easily appear in e.g. both a 2026 and a 2025 pull). Coin-flips who
    picks first (seedable via `seed` for tests - real randomness otherwise),
    and opens a new draft session. `codes`/`season`/`legends`-only requests
    keep working exactly as before; `union_squads`/`historical` are purely
    additive."""
    global _next_draft_session_id
    body = request.get_json(force=True)
    codes: List[str] = body.get("codes", [])
    season: str = body.get("season", DEFAULT_SEASON)
    union_squads: List[dict] = body.get("union_squads", [])
    club_squads: List[dict] = body.get("club_squads", [])
    include_legends: bool = bool(body.get("legends"))
    historical: List[dict] = body.get("historical", [])
    dream_team_years: List[int] = body.get("dream_team_years", [])
    seed = body.get("seed")

    def _pull_union(code: str, season_: str):
        code = code.upper()
        if code not in POOLS:
            return None, f"unknown union code {code}"
        try:
            return POOLS[code](season=season_), None
        except TypeError:
            return POOLS[code](), None

    pool: List[Player] = []
    for code in codes:
        players, error = _pull_union(code, season)
        if error:
            return jsonify({"error": error}), 400
        pool.extend(players)
    for sel in union_squads:
        code = sel.get("code", "")
        sel_season = sel.get("season", season)
        players, error = _pull_union(code, sel_season)
        if error:
            return jsonify({"error": error}), 400
        pool.extend(players)

    def _pull_club(code: str, season_: str):
        code = code.upper()
        if code not in CLUB_POOLS:
            return None, f"unknown club code {code}"
        try:
            return CLUB_POOLS[code](season=season_), None
        except TypeError:
            return CLUB_POOLS[code](), None

    for sel in club_squads:
        code = sel.get("code", "")
        sel_season = sel.get("season", season)
        players, error = _pull_club(code, sel_season)
        if error:
            return jsonify({"error": error}), 400
        pool.extend(players)
    if include_legends:
        pool.extend(get_all_legends())

    for sel in historical:
        competition = sel.get("competition")
        year = sel.get("year")
        team_name = sel.get("team")
        try:
            if competition == "rwc":
                from .data.sources.historical_rwc import get_rwc_year_data
                _pools, squads = get_rwc_year_data(int(year))
            elif competition == "sn":
                from .data.sources.historical_six_nations import get_six_nations_year_data
                squads = get_six_nations_year_data(int(year))
            elif competition == "rc":
                from .data.sources.historical_rugby_championship import get_rugby_championship_year_data
                squads, _fixtures = get_rugby_championship_year_data(int(year))
            else:
                return jsonify({"error": f"unknown historical competition {competition}"}), 400
        except ValueError as e:
            return jsonify({"error": str(e)}), 404
        squad = squads.get(team_name)
        if squad is None:
            return jsonify({"error": f"unknown historical team {team_name!r} for {competition} {year}"}), 404
        pool.extend(squad)

    for year in dream_team_years:
        from .data.dream_team import get_dream_team_pool
        try:
            pool.extend(get_dream_team_pool(int(year)))
        except ValueError as e:
            return jsonify({"error": str(e)}), 404

    pool = _dedupe_players_by_name(pool)

    if len(pool) < 2 * DRAFT_ROSTER_TARGET:
        return jsonify({
            "error": f"shared pool only has {len(pool)} players - need at least "
                     f"{2 * DRAFT_ROSTER_TARGET} for both sides to draft a full XV",
        }), 400

    _register(pool)
    pool_ids = [_ID_BY_PLAYER[id(p)] for p in pool]

    rng = random.Random(seed) if seed is not None else random.Random()
    first_picker = "human" if rng.random() < 0.5 else "ai"

    session_id = f"d{_next_draft_session_id}"
    _next_draft_session_id += 1
    session = DraftSession(
        pool_ids=pool_ids, remaining_ids=list(pool_ids),
        first_picker=first_picker, turn=first_picker,
        log=[f"Coin flip: {first_picker} picks first."],
    )
    _DRAFT_SESSIONS[session_id] = session
    return jsonify(_draft_session_json(session_id, session))


@app.get("/api/draft/<session_id>/state")
def api_draft_state(session_id: str):
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    return jsonify(_draft_session_json(session_id, session))


@app.get("/api/draft/<session_id>/depth_chart")
def api_draft_depth_chart(session_id: str):
    """A "depth chart" preview of the human's drafted roster so far: for
    every real position, the top 3 roster players ranked by their
    `rating_at(position)` (same per-position rating `/api/rank` uses
    elsewhere - no rugby logic duplicated here). Draft mode deliberately
    doesn't assign positions during the draft itself (see README), so this
    is purely "if I had to assign positions right now, here's who'd play
    where" - a ranking, not a lock-in; more than one drafted player can
    reasonably fit a slot, hence top 3 rather than just the single best."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    roster = [_PLAYER_BY_ID[pid] for pid in session.human_roster]
    chart = {}
    for pos in Position:
        ranked = sorted(roster, key=lambda p: p.rating_at(pos), reverse=True)[:3]
        chart[pos.value] = [
            {**_player_json(p), "fit": round(p.rating_at(pos), 1)}
            for p in ranked
        ]
    return jsonify({"depth_chart": chart})


def _run_ai_pick(session: DraftSession) -> None:
    pid = _ai_best_remaining(session.remaining_ids)
    if pid is None:
        return
    session.remaining_ids.remove(pid)
    session.ai_roster.append(pid)
    session.log.append(f"AI drafts {_PLAYER_BY_ID[pid].name}.")
    session.turn = "human"
    if len(session.human_roster) >= DRAFT_ROSTER_TARGET and len(session.ai_roster) >= DRAFT_ROSTER_TARGET:
        session.phase = "protect"


@app.post("/api/draft/<session_id>/pick")
def api_draft_pick(session_id: str):
    """One human pick, immediately followed by one AI pick (if the draft
    isn't finished and it's the AI's turn next) - keeps the turn-based flow
    to a single request/response per human action instead of needing the
    frontend to poll for the AI's move."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    if session.phase != "drafting":
        return jsonify({"error": f"draft is not in its drafting phase (phase: {session.phase})"}), 400

    body = request.get_json(force=True)
    player_id = body.get("player_id")

    # If it's currently the AI's turn (e.g. AI picks first, or the draft
    # alternates back to it), let it move and return immediately - this
    # same request is then just "please let the AI take its turn", not a
    # human pick, so it never falls through to needing a `player_id`.
    if session.turn == "ai":
        _run_ai_pick(session)
        return jsonify(_draft_session_json(session_id, session))

    if session.turn != "human":
        return jsonify({"error": "not the human's turn"}), 400
    if player_id not in session.remaining_ids:
        return jsonify({"error": "that player isn't in the remaining shared pool"}), 400
    if len(session.human_roster) >= DRAFT_ROSTER_TARGET:
        return jsonify({"error": "your roster is already full"}), 400

    session.remaining_ids.remove(player_id)
    session.human_roster.append(player_id)
    session.log.append(f"You draft {_PLAYER_BY_ID[player_id].name}.")
    session.turn = "ai"

    if len(session.human_roster) >= DRAFT_ROSTER_TARGET and len(session.ai_roster) >= DRAFT_ROSTER_TARGET:
        session.phase = "protect"
    elif len(session.ai_roster) < DRAFT_ROSTER_TARGET:
        _run_ai_pick(session)

    return jsonify(_draft_session_json(session_id, session))


@app.post("/api/draft/<session_id>/protect_round")
def api_draft_protect_round(session_id: str):
    """Resolves one of the 3 post-draft protect/poach rounds (PES21/
    eFootball-style): the human names up to one of their own already-
    drafted players to protect (`protect_id`) and, optionally, one
    unprotected AI-roster player to poach (`poach_id`); the AI auto-
    protects its own best unprotected player and attempts to poach the
    human's best unprotected player. The explicit, non-negotiable rule: a
    player already marked protected (by either side, in this or an earlier
    round) can never be poached."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    if session.phase != "protect":
        return jsonify({"error": f"not in the protect phase (phase: {session.phase})"}), 400
    if session.protect_round >= PROTECT_ROUNDS:
        return jsonify({"error": "all protect rounds are already complete"}), 400

    body = request.get_json(force=True)
    human_protect_id = body.get("protect_id")
    human_poach_id = body.get("poach_id")

    # 1) Protections are locked in first, simultaneously, before any poach
    #    is resolved - so a poach this same round can never target a
    #    player protected in this same round.
    if human_protect_id is not None:
        if human_protect_id in session.human_roster and human_protect_id not in session.protected_human:
            session.protected_human.append(human_protect_id)
            session.log.append(f"You protect {_PLAYER_BY_ID[human_protect_id].name}.")

    ai_unprotected = [pid for pid in session.ai_roster if pid not in session.protected_ai]
    ai_protect_id = _ai_best_remaining(ai_unprotected) if ai_unprotected else None
    if ai_protect_id is not None:
        session.protected_ai.append(ai_protect_id)
        session.log.append(f"AI protects {_PLAYER_BY_ID[ai_protect_id].name}.")

    # 2) Poaches - a protected player (just now, or from an earlier round)
    #    can never be taken, no matter what.
    if human_poach_id is not None:
        if human_poach_id in session.ai_roster and human_poach_id not in session.protected_ai:
            session.ai_roster.remove(human_poach_id)
            session.human_roster.append(human_poach_id)
            session.log.append(f"You poach {_PLAYER_BY_ID[human_poach_id].name} from the AI.")
        else:
            session.log.append("Your poach attempt failed (player is protected or not on the AI's roster).")

    human_unprotected = [pid for pid in session.human_roster if pid not in session.protected_human]
    ai_poach_id = _ai_best_remaining(human_unprotected) if human_unprotected else None
    if ai_poach_id is not None:
        session.human_roster.remove(ai_poach_id)
        session.ai_roster.append(ai_poach_id)
        session.log.append(f"AI poaches {_PLAYER_BY_ID[ai_poach_id].name} from you.")

    session.protect_round += 1
    if session.protect_round >= PROTECT_ROUNDS:
        session.phase = "done"
        session.log.append("Protect phase complete - build your final lineup.")

    return jsonify(_draft_session_json(session_id, session))


@app.post("/api/draft/<session_id>/finalize_ai")
def api_draft_finalize_ai(session_id: str):
    """Auto-drafts the AI's final lineup (reusing the existing greedy
    `auto_draft_team`, same as everywhere else in this codebase) from
    whatever ended up on its roster after the protect phase. The human
    side isn't finalized here - they build their own lineup through the
    normal `TeamBuilder` UI, seeded from `human_roster` below."""
    session = _DRAFT_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown draft session {session_id}"}), 404
    if session.phase != "done":
        return jsonify({"error": f"protect phase isn't finished yet (phase: {session.phase})"}), 400

    ai_pool = [_PLAYER_BY_ID[pid] for pid in session.ai_roster]
    team = auto_draft_team("AI Draft XV", ai_pool, short_code="AID")
    team_id = _register_team(team)

    return jsonify({
        "team_id": team_id,
        "name": team.name,
        "problems": team.lineup.validate(),
        "human_roster": [_player_json(_PLAYER_BY_ID[pid]) for pid in session.human_roster],
    })


def _parse_listening_pids(netstat_output: str, port: int) -> set:
    """Pure-logic half of `_free_port_if_busy`, split out so it's testable
    without actually shelling out to `netstat`. Parses Windows
    `netstat -ano` output for PIDs LISTENING on `port`."""
    pids = set()
    for line in netstat_output.splitlines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if len(parts) < 5:
            continue
        local_address, pid = parts[1], parts[-1]
        if local_address.endswith(f":{port}") and pid.isdigit() and pid != "0":
            pids.add(pid)
    return pids


def _free_port_if_busy(port: int) -> None:
    """Best-effort: if something (almost always a stale run of this same
    server, left over from before a code change) is already listening on
    `port`, stop it so `python -m rugby_sim.webapp` can always just use the
    same URL instead of climbing to a new port every time. Windows-only
    (uses `netstat`/`taskkill`); on other platforms this is a no-op and
    Flask's own "address already in use" error explains what to do."""
    import platform
    import subprocess

    if platform.system() != "Windows":
        return
    try:
        netstat = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, timeout=5
        ).stdout
    except Exception:
        return

    pids_to_kill = _parse_listening_pids(netstat, port)

    for pid in pids_to_kill:
        print(f"Port {port} is already in use (PID {pid}) - stopping it so this run can use it...")
        try:
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, timeout=5)
        except Exception as e:
            print(f"  could not stop PID {pid}: {e} - you may need to close it yourself.")

    if pids_to_kill:
        import time
        time.sleep(0.5)


def main():
    import os
    port = int(os.environ.get("WEBAPP_PORT", "5000"))
    _free_port_if_busy(port)
    _load_season_checkpoints()
    print(f"What If Rugby Edition - web UI starting on http://127.0.0.1:{port}")
    try:
        app.run(debug=False, port=port, threaded=True)
    except OSError as e:
        print(
            f"\nCould not bind to port {port}: {e}\n"
            f"Something else is using it and couldn't be stopped automatically - "
            f"close it manually, or set WEBAPP_PORT to a free port."
        )


if __name__ == "__main__":
    main()
