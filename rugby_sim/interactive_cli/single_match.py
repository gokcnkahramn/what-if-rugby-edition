"""One match between two teams, with stops for replacements if the user wants them."""

from __future__ import annotations

from ..engine import MatchEngine
from ..models import Position, Team
from .asking import ask_seed, choose, yes
from .squads import draft_team

STOPS = [20, 40, 60, 70]


def play_a_match() -> None:
    home, away = draft_team(), draft_team()
    if home.name == away.name:  # the match keeps its books by name
        away.name += " II"
    with_stops = yes(f"Stop after {', '.join(map(str, STOPS))} minutes for replacements?")
    engine = MatchEngine(home, away, seed=ask_seed())
    result = engine.run_interactive(STOPS, _replacements) if with_stops else engine.run()
    result.print_report()


def _replacements(engine: MatchEngine, minute: int) -> None:
    print(f"\n--- {minute}' --- {engine.result.scoreline()}")
    while yes("Bring somebody on?"):
        team = choose("  For which team?", [engine.home, engine.away], lambda one: one.name)
        bench = engine.bench_for(team)
        if not bench:
            print("  Nobody is left on that bench.")
            continue
        position = _who_goes_off(engine, team)
        coming = choose("  Who comes on?", bench, lambda player: f"{player.name} - {player.rating_at(position)} at {position.value}")
        done = engine.apply_substitution(team, position, bench_player=coming)
        print(f"  {coming.name} is on." if done else "  That isn't possible: all eight replacements are made, or that place is empty after a card.")


def _who_goes_off(engine: MatchEngine, team: Team) -> Position:
    playing = engine.active_lineup(team)
    return choose("  Who goes off?", list(playing), lambda position: f"{position.value} ({playing[position].player.name})")
