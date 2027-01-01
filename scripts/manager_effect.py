"""Does it pay to prepare for a match? Managers who take their job more or less seriously play
the same matches on both engines, the way somebody plays them in the browser.

    python scripts/manager_effect.py                          600 Old Engine and 90 Spatial Engine matches for each of them
    python scripts/manager_effect.py --old 1200 --spatial 0   only the Old Engine, more exactly
    python scripts/manager_effect.py --managers first_option,prepared
    python scripts/manager_effect.py --plans                  only which plan is best against how many opponents

They manage the first side of every pairing of the Six Nations, on neutral ground. Their
opponents have no manager and do what suits them. Both sides have played every week, so the
usual fifteen of both are tired. For all six managers the Old Engine takes about two minutes
and the Spatial Engine twelve.
"""

from __future__ import annotations

import argparse
import statistics as st
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from realism import PAIRS, SQUAD_SEASON, UNIONS, WORKERS  # noqa: E402

from rugby_sim.data.sources.auto_draft import auto_draft_lineup  # noqa: E402
from rugby_sim.engine.rules.matchups import outlook, strengths  # noqa: E402
from rugby_sim.engine.rules.tactics import KICK_STYLE_CHOICES, PENALTY_CHOICES, TACTIC_CHOICES  # noqa: E402
from rugby_sim.match_sessions.before import Setup  # noqa: E402
from rugby_sim.match_sessions.scouting import scouting_json  # noqa: E402
from rugby_sim.match_sessions.session import MatchSession  # noqa: E402
from rugby_sim.models.team import Team  # noqa: E402

# Condition at kick-off of who has started every week, of who has come on every week
# (`tournament/tiredness.py`), and nobody else is tired.
STARTED, CAME_ON = 86.0, 94.0


# -- the managers -----------------------------------------------------------------------------

class Manager(NamedTuple):
    about: str
    before: Callable[[MatchSession], None]
    at_a_penalty: Callable[[List[str]], str] = lambda choices: "auto"


def _takes_the_first(match: MatchSession) -> None:
    match.set_tactics("home", {**{axis: next(iter(choices)) for axis, choices in TACTIC_CHOICES.items()}, "kick_style": KICK_STYLE_CHOICES[0]})


def _reads_the_report(match: MatchSession) -> None:
    pays = {axis: found["pays"] for axis, found in scouting_json(match, "home")["tactics"].items()}
    match.set_tactics("home", {axis: max(TACTIC_CHOICES[axis], key=pays[axis].get) for axis in TACTIC_CHOICES})


def _rests_the_tired(match: MatchSession) -> None:
    match.pick("home")


def _plans_the_changes(match: MatchSession) -> None:
    match.plan_changes("home", None)


def _prepares(match: MatchSession) -> None:
    for step in (_rests_the_tired, _reads_the_report, _plans_the_changes):
        step(match)


MANAGERS: Dict[str, Manager] = {
    "first_option": Manager("always takes the first option", _takes_the_first, lambda choices: choices[0]),
    "nothing": Manager("kicks off and does nothing", lambda match: None),
    "report": Manager("only reads the report", _reads_the_report),
    "rests": Manager("only rests the tired", _rests_the_tired),
    "changes": Manager("only plans the changes", _plans_the_changes),
    "prepared": Manager("does all three", _prepares),
}


# -- the matches --------------------------------------------------------------------------------

class Squad(NamedTuple):
    first: Team  # the usual side
    others: list
    condition: Dict[int, float]  # by id(player)


def squad_of(code: str) -> Squad:
    from rugby_sim.data.sources.pool_builder import build_union_pool

    pool = build_union_pool(code, SQUAD_SEASON)
    lineup = auto_draft_lineup(pool)
    named = {player.key for player in lineup.matchday_squad()}
    rest = auto_draft_lineup([player for player in pool if player.key not in named])
    condition = {id(slot.player): STARTED for slot in lineup.starters.values()}
    condition.update((id(player), CAME_ON) for player in lineup.bench)
    return Squad(Team(UNIONS[code], code, lineup), [slot.player for slot in rest.starters.values()], condition)


def session(engine: str, home: Squad, away: Squad, seed: int) -> MatchSession:
    """The other side names its best team on the day."""
    everybody = away.first.lineup.matchday_squad() + away.others
    theirs = Team(away.first.name, away.first.short_code, auto_draft_lineup(everybody, condition=away.condition))
    return MatchSession(engine, Setup(home.first, theirs, seed, managed_sides=("home",), reserves={"home": home.others},
                                      initial_condition={**home.condition, **away.condition}))


def play(match: MatchSession, manager: Manager) -> int:
    """By how many points the managed side has won."""
    manager.before(match)
    match.kick_off()
    while not match.finished:
        penalty = match.pending_penalty
        if penalty:
            match.decide_penalty(manager.at_a_penalty([choice for choice in PENALTY_CHOICES if choice != "posts" or penalty.can_go_for_posts]))
        if match.paused:
            match.resume()
        match.watch_for(3600)
    home, away = match.score
    return home - away


_SQUADS: Dict[str, Squad] = {}  # of this process


def _margin(task: tuple) -> tuple:
    engine, name, (home, away), seed = task
    for code in (home, away):
        if code not in _SQUADS:
            _SQUADS[code] = squad_of(code)
    return engine, name, play(session(engine, _SQUADS[home], _SQUADS[away], seed), MANAGERS[name])


def results(engine: str, names: List[str], matches: int, pool: ProcessPoolExecutor) -> Dict[str, List[int]]:
    tasks = [(engine, name, PAIRS[i % len(PAIRS)], i) for i in range(matches) for name in names]
    found: Dict[str, List[int]] = {name: [] for name in names}
    for _, name, margin in pool.map(_margin, tasks, chunksize=1 if engine == "spatial" else 10):
        found[name].append(margin)
    return found


# -- the tables ------------------------------------------------------------------------------------

def print_results(engine: str, found: Dict[str, List[int]]) -> None:
    print(f"\n{engine} engine, {len(next(iter(found.values())))} matches each{'':12}{'won %':>8}{'points ahead':>15}")
    for name, margins in found.items():
        won = 100 * sum((margin > 0) + (margin == 0) / 2 for margin in margins) / len(margins)
        print(f"  {MANAGERS[name].about:38}{won:8.0f}{st.mean(margins):+11.1f} ± {st.stdev(margins) / len(margins) ** 0.5:.1f}")


def print_plans() -> None:
    """How often each choice is the one that pays most, by what the report says."""
    own = {code: strengths(squad_of(code).first.lineup.starters.values()) for code in UNIONS}
    print(f"\nwhich choice pays most in the {len(PAIRS)} pairings{'':10}{'best in':>9}{'at best':>9}{'at worst':>9}")
    for axis, choices in TACTIC_CHOICES.items():
        pays = [outlook(axis, own[home], own[away]).pays for home, away in PAIRS]
        best = Counter(max(choices, key=one.get) for one in pays)
        for choice in choices:
            worth = [one[choice] for one in pays]
            print(f"  {axis:18}{choice:24}{100 * best[choice] / len(PAIRS):8.0f} %{max(worth):+9.1f}{min(worth):+9.1f}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--old", type=int, default=600)
    parser.add_argument("--spatial", type=int, default=90)
    parser.add_argument("--managers", default=",".join(MANAGERS))
    parser.add_argument("--plans", action="store_true")
    args = parser.parse_args()
    print_plans()
    if args.plans:
        return
    with ProcessPoolExecutor(WORKERS) as pool:
        for engine, matches in (("old", args.old), ("spatial", args.spatial)):
            if matches:
                print_results(engine, results(engine, args.managers.split(","), matches, pool))


if __name__ == "__main__":
    main()
