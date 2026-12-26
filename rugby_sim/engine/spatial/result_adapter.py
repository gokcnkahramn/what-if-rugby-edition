"""Converts a finished `SpatialSimulation` into a `MatchResult`
(`engine/match_engine.py`), so the Old-Engine-only post-match bookkeeping in
`tournament/standings.py` (league table) and `tournament/availability.py`
(injury/suspension layoffs) can consume a spatial-engine match without any
changes to that bookkeeping code.

Deliberately NOT populated here (left at their dataclass defaults): `events`
(commentary text - the spatial engine has its own event log, not
`CommentaryEvent` strings), `player_of_the_match` (no MOTM pick model in the
spatial engine yet), `defensive_zone_interventions` (old-engine-only stat),
`shootout_winner`/`shootout_detail` (only ever set by the knockout tie-break
fallback, not by this adapter).

`player_stats` IS populated, via `build_spatial_player_stats` below - see
its own docstring for exactly what it can and can't credit from the spatial
engine's event log today.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ..match_engine import MatchEngine, MatchResult, PlayerMatchStats, TeamMatchStats
from .simulation import SpatialSimulation


def build_spatial_player_stats(sim: SpatialSimulation) -> List[PlayerMatchStats]:
    """Builds the SAME `PlayerMatchStats`/`rating10` shape the Old Engine
    uses (`engine/match_engine.py`), from the spatial engine's own event log
    - reuses that dataclass/formula directly rather than inventing a
    parallel rating system, so both engines' ratings stay on the same 1-10
    scale/semantics. Pure function of `sim.events`/`sim.state` so far - safe
    to call mid-match (for the live rating badge, re-run on every poll) or
    once at full time (this module's own `spatial_result_to_match_result`).
    Never mutates `sim` - read-only, display-only, like the Old Engine's own
    `rating10`.

    Built from what the spatial engine's event log already names a specific
    player for: try scorers, successful conversion/drop-goal kickers, and
    tackle outcomes (`tackling.resolve_tackle`'s `"tackled"`/`"maul_formed"`
    outcomes credit the tackler; `"broken_tackle"` credits the carrier's
    `defenders_beaten` and the tackler's `tackles_missed`). Penalty-kick
    events carry no kicker name today (the kicker is picked internally via
    `scoring.best_kicker` and not recorded) and ruck/scrum/lineout turnovers
    carry no individual credit either - both are honest gaps, not silently
    guessed at, matching this project's "only use what's genuinely tracked"
    convention; carries/metres-gained (tracked for the Old Engine) have no
    spatial-engine equivalent counter yet either."""
    home_name, away_name = sim.home.name, sim.away.name
    name_lookup: Dict[str, Tuple[str, object]] = {}
    for agent in sim.state.agents:
        team_name = home_name if agent.team_side == "home" else away_name
        name_lookup[agent.player.name] = (team_name, agent.player)

    stats: Dict[tuple, PlayerMatchStats] = {}

    def _ps(team_name: str, player) -> PlayerMatchStats:
        key = (team_name, id(player))
        ps = stats.get(key)
        if ps is None:
            ps = PlayerMatchStats(player=player, team=team_name)
            stats[key] = ps
        return ps

    for event in sim.events:
        etype = event.get("type")
        if etype == "try":
            entry = name_lookup.get(event.get("scorer"))
            if entry:
                _ps(*entry).tries += 1
        elif etype == "conversion" and event.get("success"):
            entry = name_lookup.get(event.get("kicker"))
            if entry:
                _ps(*entry).conversions += 1
        elif etype == "drop_goal" and event.get("success"):
            entry = name_lookup.get(event.get("kicker"))
            if entry:
                _ps(*entry).drop_goals += 1
        elif etype == "tackle":
            outcome = event.get("outcome")
            tackler_entry = name_lookup.get(event.get("tackler"))
            carrier_entry = name_lookup.get(event.get("carrier"))
            if outcome in ("tackled", "maul_formed") and tackler_entry:
                _ps(*tackler_entry).tackles_made += 1
            elif outcome == "broken_tackle":
                if tackler_entry:
                    _ps(*tackler_entry).tackles_missed += 1
                if carrier_entry:
                    _ps(*carrier_entry).defenders_beaten += 1

    diff = sim.state.score_home - sim.state.score_away
    for (team_name, _pid), ps in stats.items():
        ps.team_score_diff = diff if team_name == home_name else -diff

    return list(stats.values())


def spatial_result_to_match_result(
    sim: SpatialSimulation, home_advantage_for: Optional[str] = None
) -> MatchResult:
    """`sim` must represent a finished match (full time already reached) -
    this reads final state only, it does not check the clock itself."""
    home_name, away_name = sim.home.name, sim.away.name

    stats = {
        home_name: TeamMatchStats(),
        away_name: TeamMatchStats(),
    }
    for event in sim.events:
        if event.get("type") == "try":
            team_name = home_name if event.get("team") == "home" else away_name
            stats[team_name].tries += 1

    def _find_player(team_name: str, player_name: str):
        side = "home" if team_name == home_name else "away"
        for agent in sim.state.agents:
            if agent.team_side == side and agent.player.name == player_name:
                return agent.player
        return None

    injured_players = []
    injury_details = []
    for detail in sim.state.injuries:
        team_name = home_name if detail.get("team") == "home" else away_name
        player = _find_player(team_name, detail.get("player"))
        if player is None:
            continue
        injured_players.append((team_name, player))
        injury_details.append(detail)
        stats[team_name].injuries += 1

    carded_players = []
    card_details = []
    for card in sim.state.cards:
        team_name = home_name if card.get("team") == "home" else away_name
        player = _find_player(team_name, card.get("player"))
        if player is None:
            continue
        card_type = card.get("card_type", "yellow")
        carded_players.append((team_name, player, card_type))
        card_details.append(card)
        if card_type == "red":
            stats[team_name].red_cards += 1
        else:
            stats[team_name].yellow_cards += 1

    return MatchResult(
        home=sim.home,
        away=sim.away,
        score_home=sim.state.score_home,
        score_away=sim.state.score_away,
        stats=stats,
        player_stats=build_spatial_player_stats(sim),
        injured_players=injured_players,
        carded_players=carded_players,
        injury_details=injury_details,
        card_details=card_details,
        home_advantage_for=home_advantage_for,
    )


def resolve_spatial_knockout_tie(result: MatchResult, seed: Optional[int] = None) -> None:
    """For a `decide_winner=True` knockout fixture that came out level from
    a spatial-engine match: the spatial engine has no extra-time/sudden-death
    simulation of its own (a real scoped gap, not yet built - see the
    engine-switch rollout plan), so this reuses the Old Engine's own
    place-kick-competition math directly (`MatchEngine._run_kicking_competition`)
    on the same two squads, rather than inventing a parallel shootout
    implementation. Mutates `result.shootout_winner`/`result.shootout_detail`
    in place; a no-op if `result` isn't actually tied (nothing to break)."""
    if result.score_home == result.score_away:
        engine = MatchEngine(result.home, result.away, seed=seed)
        engine.result = result
        engine._run_kicking_competition()
