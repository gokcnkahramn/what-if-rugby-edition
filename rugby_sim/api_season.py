"""Blueprint for Season mode: chaining every real tournament a chosen
nation (or club) played in a chosen real calendar year into one continuous
interactive run, sharing one ranking tracker/availability across the whole
season.

Pulled out of the monolithic `webapp.py` - see `webapp_state.py`'s own
module docstring for the general reasoning behind this split.
"""

from __future__ import annotations

import os
import pickle
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from flask import Blueprint, jsonify, request

from .data.clubs import CLUB_POOLS
from .data.sources.club_registry import CLUBS_BY_CODE
from .data.sources.pool_builder import (
    ALL_TEAM_IDS, DEFAULT_SEASON, NATION_DISPLAY, build_season_pool, build_widest_season_pool,
)
from .engine.match_engine import MatchResult
from .models import Player
from .tournament.season import (
    ClubSeasonPlan, SeasonFixtureBlock, SeasonPlan, SeasonSession, club_squad_for_team, run_season, squad_for_team,
)
from .tournament.transfers import (
    SALARY_CAP_BY_LEAGUE, assign_contract, buy_out_cost, cap_space, ensure_position_coverage, evaluate_buy_out,
    evaluate_salary_offer, find_cross_league_buyout_candidates, find_cross_league_free_agents,
    foreign_player_limit, home_flag_for_club,
    simulate_ai_transfer_market, simulate_random_ai_squads,
)
from .webapp_json import _report_json, _season_progress_json, _season_state_json
from .webapp_state import _ID_BY_PLAYER, _PLAYER_BY_ID, _player_json, _register

bp = Blueprint("season", __name__)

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


@bp.get("/api/season/<session_id>/block/<int:index>")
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


@bp.get("/api/season/widest_pool")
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


@bp.get("/api/season/club_transfer_window")
def api_season_club_transfer_window():
    """`?club_code=<code>&year=<year>` - Season mode's summer transfer
    window (Phase 1, club teams only - see `tournament/transfers.py`): this
    club's own squad (with heuristic salary/contract assigned), every OTHER
    club's free agents across all 7 leagues (cross-league movement, as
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

    foreign_limit = foreign_player_limit(club_code, own_league)
    home_flag = home_flag_for_club(club_code, own_league)

    return jsonify({
        "league": own_league,
        "cap": SALARY_CAP_BY_LEAGUE.get(own_league),
        "cap_room": cap_space(own_pool, own_league),
        "pool": [_player_json(p) for p in own_pool],
        "free_agents": [_player_json(p) for p in free_agents],
        "buyout_candidates": [dict(_player_json(p), buy_out_fee=buyout_fees[p.name]) for p in buyout_candidates],
        "ai_offers": ai_offers,
        # Real foreign-player quota (`transfers.py`'s
        # `FOREIGN_LIMIT_BY_HOME_FLAG`/module docstring) for THIS club, or
        # `None` for a club/league with no implemented quota (e.g.
        # Premiership, Japan Rugby League One) - lets the frontend's cap
        # panel show live "X/limit foreign" the same way it already shows
        # live salary-cap usage, not just surface a rejection after the fact.
        "foreign_quota": {"limit": foreign_limit, "home_flag": home_flag} if foreign_limit is not None else None,
    })


@bp.post("/api/season/set_marquee")
def api_season_set_marquee():
    """Toggle the Premiership 'Marquee Player' flag (see `effective_cap_spent`
    in `tournament/transfers.py`) on one already-registered pooled player.
    body: {player_id, is_marquee, squad_player_ids?, league?}. The two
    optional fields let the frontend get back an updated `cap_room` in the
    same round-trip instead of re-fetching the whole transfer window; they're
    omitted when the caller only wants to flip the flag."""
    data = request.get_json(force=True) or {}
    player_id = data.get("player_id")
    if player_id not in _PLAYER_BY_ID:
        return jsonify({"error": f"Unknown player_id: {player_id}"}), 400
    player = _PLAYER_BY_ID[player_id]
    player.is_marquee = bool(data.get("is_marquee", True))
    result = {"player": _player_json(player)}
    squad_ids = data.get("squad_player_ids")
    league = data.get("league")
    if squad_ids and league:
        squad = [_PLAYER_BY_ID[pid] for pid in squad_ids if pid in _PLAYER_BY_ID]
        result["cap_room"] = cap_space(squad, league)
    return jsonify(result)


@bp.post("/api/season/transfer_negotiate")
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
    # Real foreign-player quota check (`transfers.py`'s
    # `FOREIGN_LIMIT_BY_HOME_FLAG`/module docstring) - `club_code`/`league`/
    # `squad_real_nations` are only sent by the frontend when this
    # negotiation actually has a club context (a nation's own squad never
    # does), so this stays a no-op (quota simply not checked) otherwise -
    # same "real data or an honest no-op, never a guess" rule as everywhere
    # else `real_nation` is used.
    quota_blocked = False
    club_code, league = body.get("club_code"), body.get("league")
    if club_code and league:
        limit = foreign_player_limit(club_code, league)
        if limit is not None:
            home_flag = home_flag_for_club(club_code, league)
            player_real_nation = body.get("player_real_nation")
            is_candidate_foreign = bool(player_real_nation) and player_real_nation != home_flag
            if is_candidate_foreign:
                squad_real_nations = body.get("squad_real_nations") or []
                current_foreign = sum(1 for n in squad_real_nations if n and n != home_flag)
                quota_blocked = current_foreign >= limit
    if body.get("is_in_contract"):
        result = evaluate_buy_out(seed, market_value, float(body.get("buy_out_fee", 0)), offer_salary, cap_room, quota_blocked)
        return jsonify(result)
    result = evaluate_salary_offer(seed, market_value, offer_salary, cap_room, quota_blocked)
    return jsonify({
        "accepted": result.accepted, "counter_offer": result.counter_offer,
        "market_value": result.market_value, "reason": result.reason,
    })


def _run_season_session(session: SeasonSession, squad_player_ids: Dict[str, List[int]], seed: Optional[int],
                         tactics: Optional[Dict[str, str]] = None, favored_player: Optional[str] = None,
                         session_id: Optional[str] = None,
                         start_block_index: int = 0, start_block_skip_n: int = 0,
                         start_block_preloaded: Optional[List[MatchResult]] = None):
    from .api_single_match import _start_live_match

    holder: dict = {}
    my_team_tactics = {session.my_team: tactics} if session.my_team and tactics else None
    my_team_favored = {session.my_team: favored_player} if session.my_team and favored_player else None

    def pause_hook(home_name, away_name, home_team, away_team, match_seed, initial_condition=None, decide_winner=False,
                   home_advantage_for=None):
        if session.engine == "spatial":
            from .api_spatial_demo import _SPATIAL_DEMO_SESSIONS
            from .engine.spatial.simulation import SpatialSimulation

            sim = SpatialSimulation(home_team, away_team, seed=match_seed)
            my_side = "home" if session.my_team == home_name else "away" if session.my_team == away_name else None
            sim.manual_penalty_sides = {my_side} if my_side else set()
            live_session_id = uuid.uuid4().hex
            _SPATIAL_DEMO_SESSIONS[live_session_id] = sim
            session.live_session_id = live_session_id
            session.home_name, session.away_name = home_name, away_name
            session.pending_home_advantage_for = home_advantage_for
            session.pending_decide_winner = decide_winner
            session.status = "paused"
            instance = holder.get("instance")
            if instance is not None:
                session.progress = _season_progress_json(instance)
            session.resume_event.clear()
            session.state_changed.set()
            if session_id is not None:
                _save_season_checkpoint(session_id, session, squad_player_ids, seed, tactics, favored_player)
            session.resume_event.wait()
            return session.pending_result
        live_session_id = _start_live_match(
            home_team, away_team, match_seed, initial_condition, decide_winner=decide_winner,
            tactics=my_team_tactics, decision_teams=[session.my_team] if session.my_team else None,
            favored_players=my_team_favored,
            auto_advance_to_first_checkpoint=False,
            # Same fix as Tournament mode's own pause_hook (api_tournament.py)
            # - a human-played season fixture previously never got real
            # fixture home advantage, so `shouldPlayCheer` treated it as a
            # neutral venue and the away side's scores cheered too.
            home_advantage=(home_advantage_for == home_name),
            # Same cheer/stat-boost decoupling as Tournament mode's pause_hook
            # - a World Cup host playing a season's own historical-World-Cup
            # block away from "home" still only cheers for itself.
            cheer_for=home_advantage_for,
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
                "club_code": session.nation_code,
                "cap_room": cap_space(squads[session.my_team], own_league),
                # Real foreign-player quota context (`transfers.py`'s
                # `would_exceed_foreign_quota`) - this club's OWN squad's
                # real nationalities at the moment the window opens, so the
                # frontend's negotiation widget can check a signing against
                # the real quota the same way the summer window does.
                "squad_real_nations": [p.real_nation for p in squads[session.my_team]],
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


@bp.post("/api/season/start")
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
                # Skip drafting entirely - the user's own squad starts as
                # their club's full real pool, exactly like every AI club
                # already gets (see the squad-building loop in
                # `_run_season_session`). User-reported follow-up: locking
                # this mode out of the SAME summer transfer window every AI
                # club already uses (`simulate_ai_transfer_market` below) was
                # an inconsistency, not an intentional restriction - so any
                # extra signings the frontend negotiated beforehand (ids
                # already registered via `/club_transfer_window` +
                # `/transfer_negotiate`, same mechanism "draft" mode uses)
                # are added on top of the real pool here, not discarded.
                extra_ids = squad_player_ids.get(my_team, [])
                base_ids = [_ID_BY_PLAYER[id(p)] for p in pool]
                squad_player_ids = {my_team: base_ids + [pid for pid in extra_ids if pid not in base_ids]}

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
                    filled = ensure_position_coverage(squad, league_wide_pool, own_league, club_code=code)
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

    if team_kind == "club" and my_team is not None:
        # Always checked now, even in "original" mode (see the comment
        # above `squad_mode == "original"`) - a plain original squad is
        # already a real, cap-compliant roster so this never rejects it, but
        # any extra signings negotiated on top of it must stay within cap
        # just like "draft" mode's own signings already do.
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
        # Phase 2 of the global engine switch - same meaning/scope as
        # `api_tournament.TournamentSession.engine`: only `my_team`'s own
        # paused fixture is affected, every auto-simmed fixture stays old
        # engine regardless.
        engine="spatial" if body.get("engine") == "spatial" else "old",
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


@bp.post("/api/season/<session_id>/resume")
def api_season_resume(session_id: str):
    """Call once `my_team`'s own live match (started by the pause above,
    under `live_match.session_id`) is finished - mirrors
    `/api/tournament/<id>/resume` exactly: hands the finished result back
    into the season's ongoing block, which auto-advances again (possibly
    straight into the NEXT block with no pause at all) until either the
    next `my_team` fixture pauses it or the whole season ends."""
    from .api_single_match import _LIVE_MATCHES

    session = _SEASON_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown season session {session_id}"}), 404
    if session.status != "paused":
        return jsonify({"error": f"season session {session_id} is not paused (status: {session.status})"}), 400

    if session.engine == "spatial":
        from .api_spatial_demo import FULL_MATCH_SECONDS, _SPATIAL_DEMO_SESSIONS
        from .engine.spatial.result_adapter import resolve_spatial_knockout_tie, spatial_result_to_match_result

        sim = _SPATIAL_DEMO_SESSIONS.get(session.live_session_id)
        if sim is None or sim.state.clock_seconds < FULL_MATCH_SECONDS:
            return jsonify({"error": "the live match for this pause point hasn't finished yet - "
                                      "keep polling /api/spatial_demo/.../state until it reports finished"}), 400
        result = spatial_result_to_match_result(sim, home_advantage_for=session.pending_home_advantage_for)
        if session.pending_decide_winner:
            resolve_spatial_knockout_tie(result)
        session.pending_result = result
        del _SPATIAL_DEMO_SESSIONS[session.live_session_id]
    else:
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


@bp.post("/api/season/<session_id>/transfer_window/resolve")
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


@bp.get("/api/season/<session_id>/state")
def api_season_state(session_id: str):
    session = _SEASON_SESSIONS.get(session_id)
    if session is None:
        return jsonify({"error": f"unknown season session {session_id}"}), 404
    return jsonify(_season_state_json(session_id, session))


from .webapp_state import app as _app
_app.register_blueprint(bp)
