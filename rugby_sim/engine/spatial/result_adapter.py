"""A finished Spatial Engine match as a `MatchResult`, so that tables, lay-offs,
tournament statistics and reports work the same for both engines."""

from __future__ import annotations

from ...models.player import Player
from ..results import MatchResult
from .pitch import SIDES
from .simulation import SpatialSimulation


def spatial_result_to_match_result(sim: SpatialSimulation) -> MatchResult:
    state, box = sim.state, sim.box
    names = {side: state.name(side) for side in SIDES}
    players = {(side, p.name): p for side in SIDES for p in sim.team(side).lineup.matchday_squad()}

    def whom(entry: dict) -> Player:
        return players[entry["team"], entry["player"]]  # names are unique within a squad

    for side in SIDES:
        box.teams[side].territory_pct = box.territory_pct(side)
    player_stats = box.players()
    winner, detail = sim.periods.shootout or (None, None)
    return MatchResult(
        home=sim.home,
        away=sim.away,
        score_home=state.score_home,
        score_away=state.score_away,
        events=list(sim.story.events),
        stats={names[side]: box.teams[side] for side in SIDES},
        player_stats=player_stats,
        player_of_the_match=max(player_stats, key=lambda ps: ps.rating10).player,
        injured_players=[(names[i["team"]], whom(i)) for i in state.injuries],
        injury_details=[{**i, "team": names[i["team"]]} for i in state.injuries],
        carded_players=[(names[c["team"]], whom(c), c["card_type"]) for c in state.cards],
        card_details=[{**c, "team": names[c["team"]]} for c in state.cards],
        defensive_zone_interventions={names[side]: dict(box.won_where[side]) for side in SIDES},
        home_advantage_for=sim.home_advantage_for,
        shootout_winner=winner,
        shootout_detail=detail,
    )
