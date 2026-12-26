"""Pure JSON-serialization helpers shared across several of `webapp.py`'s
route groups.

Each of these takes a plain model/report object (`MatchResult`, `Standings`,
a tournament/season session, ...) and returns a plain dict/list ready for
`jsonify` - no route decorators, no Flask request handling, just shape-
building. Pulled out of the monolithic `webapp.py` because several of them
are called from more than one route group (e.g. `_match_json` from the
single-match, classic-matches and live-match endpoints alike) - keeping them
in one place avoids either duplicating them or creating an arbitrary "which
blueprint owns this" tie-break. See `webapp_state.py`'s own module docstring
for the general reasoning behind this split.
"""

from __future__ import annotations

from typing import List, Optional, Set

from .engine.match_engine import MAX_SUBSTITUTIONS, MatchResult, team_tactical_identity, team_defensive_identity
from .tournament import Standings, TournamentReport
from .webapp_state import _PLAYER_BY_ID, _player_json, _register_match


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
        # performance" ranking, not just scoring - a heavy-involvement
        # non-scorer (carries, tackles, turnovers won) can show up here even
        # with zero points, unlike `top_scorers` above. Exposed on the same
        # 1-10 `rating10` scale as the live rating badges (`match_rating_for`)
        # rather than the internal unscaled `performance_score` - the two
        # are a monotonic transform of each other, so sorting/filtering on
        # `rating10` here gives the identical ordering.
        "top_performers": [
            {
                "name": ps.player.name, "team": ps.team,
                "rating10": round(ps.rating10, 1),
                "tries": ps.tries, "carries": ps.carries, "metres_gained": ps.metres_gained,
                "defenders_beaten": ps.defenders_beaten,
                "tackles_made": ps.tackles_made, "tackles_missed": ps.tackles_missed,
                "turnovers_won": ps.turnovers_won,
            }
            for ps in sorted(result.player_stats, key=lambda p: p.rating10, reverse=True)
            if ps.rating10 > 6.0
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
        "home_short_code": result.home.short_code, "away_short_code": result.away.short_code,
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
            "penalty_points": row.penalty_points,
        }
        for row in standings.table()
    ]


def _qualification_report_json(qualification: dict) -> list:
    """Season mode Phase 2 (see `transfers.py`'s own docstring) - one entry
    per club with an implemented EQP/JIFF matchday-average rule, empty for
    every other league/competition. Takes a plain `{club: ClubQualification
    Standing}` dict so the SAME helper serves both the finished
    `TournamentReport.qualification_report` and an in-progress `Tournament.
    current_qualification` live snapshot."""
    return [
        {
            "club": row.club, "flag": row.flag, "average": row.average,
            "threshold": row.threshold, "matches_counted": row.matches_counted,
            "compliant": row.compliant, "penalty_points": row.penalty_points,
            "penalty_kind": row.penalty_kind,
        }
        for row in qualification.values()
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
        # Real per-match 1-10 rating average (`PlayerTournamentStats.average_rating10`)
        # - None when no rated match exists yet (e.g. every match this player
        # started was played on the Spatial Engine, which has no per-player
        # rating system), so the UI can show "not available" rather than a
        # fabricated number.
        "average_rating10": s.average_rating10, "matches_rated": s.matches_rated,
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

    wins: dict = {}
    draws: dict = {}
    losses: dict = {}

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
    # Separate from `top_scorers` above (static ability + scoring bonus) -
    # a real per-match 1-10 rating average, only for players who have at
    # least one rated match (see `PlayerTournamentStats.average_rating10`).
    # Naturally empty/short in a tournament played entirely on the Spatial
    # Engine today (no per-player rating system there yet) rather than
    # showing a fabricated ranking.
    top_performers_rating = sorted(
        (s for s in report.player_stats_aggregate.values() if s.average_rating10 is not None),
        key=lambda s: s.average_rating10, reverse=True,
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
        "qualification_report": _qualification_report_json(report.qualification_report),
        "team_stats": [_team_tournament_stats_json(s) for s in report.team_stats.values()],
        "top_scorers": [_player_tournament_stats_json(s) for s in top_scorers],
        "top_performers_rating": [_player_tournament_stats_json(s) for s in top_performers_rating],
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


def _lineup_json(engine, team) -> list:
    # `condition` (live, in-match stamina, see `MatchEngine.condition_for`) is
    # deliberately a separate field from `natural_fit` - position fit and
    # match condition are two different numbers, never folded into one on
    # the wire, even though the engine itself multiplies them together
    # internally when computing a team's rating (see `_stamina_factor`).
    # `live_rating` is the live-match PERFORMANCE number shown on the
    # pitch's FIFA/Sofascore-style rating badge (`MatchEngine.match_rating_for`
    # -> `PlayerMatchStats.rating10`, scaled x10 here to stay on the same
    # 1-100 wire convention every other per-player number uses - the
    # frontend's own badge divides back down to 1-10 for display). Built
    # ENTIRELY from what this player has actually done in the match so far
    # (tries, carries, tackles, turnovers, ...) - deliberately NEVER their
    # underlying ability/`rating_at(position)` (user: "yeteneğinin hiçbir
    # önemi olmaması lazım, tamamen maçta yapabildiği şeylere bağlı") -
    # shown for on-field starters only; a bench player hasn't had a chance
    # to do anything yet, so it's omitted there (see `_bench_json` below).
    return [
        {"position": pos.value, "condition": round(engine.condition_for(slot.player), 1),
         "live_rating": round(engine.match_rating_for(team, slot.player) * 10, 1),
         "form_level": engine.form_level_for(slot.player),
         "momentum_level": engine.momentum_level_for(slot.player, team),
         **_player_json(slot.player)}
        for pos, slot in engine.active_lineup(team).items()
    ]


def _bench_json(engine, team) -> list:
    return [
        {"condition": round(engine.condition_for(p), 1), "form_level": engine.form_level_for(p),
         "momentum_level": engine.momentum_level_for(p, team), **_player_json(p)}
        for p in engine.bench_for(team)
    ]


def _active_card_types(result, minute: int, team_name: str) -> list:
    """Which of `team_name`'s cards are still "live" right now, for the
    broadcast-style scoreboard's card indicators - a red stays shown for the
    rest of the match once issued; a yellow drops off 10 real match-minutes
    after it was shown (same sin-bin duration `_issue_card` itself uses),
    never from a separate expiry clock - `card_details` already has every
    card's real minute, so this is just filtering, not new state."""
    if result is None:
        return []
    types = []
    for d in result.card_details:
        if d["team"] != team_name:
            continue
        if d["card_type"] == "red":
            types.append("red")
        elif minute - d["minute"] < 10:
            types.append("yellow")
    return types


def _active_card_players(result, minute: int, team_name: str) -> list:
    """Same "still live right now" filter as `_active_card_types`, but
    per-player (name + card type + minutes left for a yellow, `None` for a
    red - it never expires) - for the live-match team-management pitch view
    to mark a carded player's own marker, instead of only a team-wide count
    on the scoreboard."""
    if result is None:
        return []
    players = []
    for d in result.card_details:
        if d["team"] != team_name:
            continue
        if d["card_type"] == "red":
            players.append({"player": d["player"], "card_type": "red", "remaining": None})
        else:
            left = 10 - (minute - d["minute"])
            if left > 0:
                players.append({"player": d["player"], "card_type": "yellow", "remaining": left})
    return players


def _live_match_state_json(session_id: str, engine) -> dict:
    result = engine.result
    # `_cheer_for_override`, if set (see `_start_live_match`'s `cheer_for`
    # param), takes priority over the engine's own `home_advantage_for` -
    # a World Cup fixture needs its host nation to be the only side that
    # cheers regardless of which home/away SLOT this particular fixture
    # put them in, which `home_advantage_for` (always relative to
    # `engine.home`) can't express by itself.
    _unset = object()
    cheer_override = getattr(engine, "_cheer_for_override", _unset)
    home_advantage_for = (
        cheer_override if cheer_override is not _unset
        else (result.home_advantage_for if result else None)
    )
    return {
        "session_id": session_id,
        "minute": engine.minute,
        "finished": engine.is_finished(),
        "score_home": result.score_home if result else 0,
        "score_away": result.score_away if result else 0,
        "scoreline": result.scoreline() if result else "",
        "home_advantage_for": home_advantage_for,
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
            "name": engine.home.name, "short_code": engine.home.short_code,
            "lineup": _lineup_json(engine, engine.home),
            "bench": _bench_json(engine, engine.home),
            "subs_used": engine.subs_used(engine.home),
        },
        "away": {
            "name": engine.away.name, "short_code": engine.away.short_code,
            "lineup": _lineup_json(engine, engine.away),
            "bench": _bench_json(engine, engine.away),
            "subs_used": engine.subs_used(engine.away),
        },
        "max_substitutions": MAX_SUBSTITUTIONS,
        "active_cards": {
            "home": _active_card_types(result, engine.minute, engine.home.name),
            "away": _active_card_types(result, engine.minute, engine.away.name),
        },
        "active_card_players": {
            "home": _active_card_players(result, engine.minute, engine.home.name),
            "away": _active_card_players(result, engine.minute, engine.away.name),
        },
    }


def _spatial_session_live_match_json(session_id: str) -> dict:
    """Phase 2 of the global engine switch: the spatial-engine equivalent of
    `_live_match_state_json` above, for a Tournament/Season session whose
    paused `my_team` fixture is being played on the Spatial Engine
    (`session.engine == "spatial"`, see `api_tournament.py`/`api_season.py`'s
    own `pause_hook`). Reuses `api_spatial_demo._session_state_json` (the
    SAME shape `/api/spatial_demo/start`/`/state` already return) directly,
    plus an explicit `engine`/`session_id` tag so the frontend
    (`handleTournamentSessionState`/the season equivalent) knows to render
    it via `resumeSpatialControlledSession` instead of `renderLiveMatchState`."""
    from .api_spatial_demo import _SPATIAL_DEMO_SESSIONS, _session_state_json

    sim = _SPATIAL_DEMO_SESSIONS[session_id]
    return dict(_session_state_json(sim), engine="spatial", session_id=session_id)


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
        # Phase 2 (see `transfers.py`) - running EQP/JIFF season average,
        # updated after every regular-season match already played so the
        # user can watch it build up rather than only seeing it once the
        # season (and any penalty) is already final. Empty for a
        # league/competition with no implemented matchday rule.
        "qualification": _qualification_report_json(getattr(instance, "current_qualification", {}) or {}),
    }


def _tournament_session_state_json(session_id: str, session) -> dict:
    # `results_so_far`/`progress` are cumulative (every fixture resolved up
    # to the moment this response was built) and sent on every response
    # shape - paused, finished, or error - so the web UI always has a full
    # running feed + current stage/standings to show alongside whatever
    # else is happening.
    # Imported lazily (not at module import time) to avoid a circular import -
    # `_LIVE_MATCHES` lives in `api_single_match.py`, which itself imports
    # this module for `_match_json`/`_live_match_state_json`.
    from .api_single_match import _LIVE_MATCHES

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
        live_match = (
            _spatial_session_live_match_json(session.live_session_id)
            if getattr(session, "engine", "old") == "spatial"
            else _live_match_state_json(session.live_session_id, _LIVE_MATCHES[session.live_session_id])
        )
        return {
            "session_id": session_id, "status": "paused",
            "home": session.home_name, "away": session.away_name,
            "live_match": live_match,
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


def _season_block_json(block) -> dict:
    return {"kind": block.kind, "key": block.key, "display_name": block.display_name, "team_names": block.team_names}


def _season_progress_json(instance) -> dict:
    return _tournament_progress_json(instance) if instance is not None else None


def _season_awards_json(session) -> dict:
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
    # Same real per-match 1-10 rating average as Tournament mode's own
    # `top_performers_rating` (`_report_json`), fed every match across the
    # whole chained season - see that field's own comment for why it can be
    # shorter than the season's full roster (Spatial Engine matches don't
    # produce a rating yet).
    top_performers_rating = sorted(
        (s for s in player_stats.values() if s.average_rating10 is not None),
        key=lambda s: s.average_rating10, reverse=True,
    )[:15]
    return {
        "team_of_season": [
            {"position": position.value, **_player_tournament_stats_json(s)}
            for position, s in team_of_season.items()
        ],
        "player_of_season": (
            _player_tournament_stats_json(player_of_season) if player_of_season else None
        ),
        "top_performers_rating": [_player_tournament_stats_json(s) for s in top_performers_rating],
    }


def _season_state_json(session_id: str, session) -> dict:
    from .api_single_match import _LIVE_MATCHES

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
        live_match = (
            _spatial_session_live_match_json(session.live_session_id)
            if getattr(session, "engine", "old") == "spatial"
            else _live_match_state_json(session.live_session_id, _LIVE_MATCHES[session.live_session_id])
        )
        base.update({
            "home": session.home_name, "away": session.away_name,
            "live_match": live_match,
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


