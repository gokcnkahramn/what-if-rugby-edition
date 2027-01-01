"""How close is each engine to real rugby? Prints one table: real matches, the
Old Engine, the Spatial Engine and the range both engines should land in.

    python scripts/realism.py                          300 Old Engine and 12 Spatial Engine matches
    python scripts/realism.py --old 500 --spatial 100  a full calibration run
    python scripts/realism.py --refresh-real           recompute the real column from the local data cache

Both engines play the same Six Nations pairings with the same squads. The
real column comes from the Six Nations matches in the project's own data
(`REAL_SEASONS`) and is stored in `real_match_profile.json`.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PROFILE_FILE = Path(__file__).with_name("real_match_profile.json")
REAL_SEASONS = ("2022", "2023", "2024", "2025", "2026")
SQUAD_SEASON = "2025"
UNIONS = {"ENG": "England", "FRA": "France", "IRE": "Ireland", "SCO": "Scotland", "WAL": "Wales", "ITA": "Italy"}
PAIRS = [(a, b) for a in UNIONS for b in UNIONS if a != b]
WORKERS = 6

# (key, label, lowest and highest acceptable value). Per team and match
# unless the label says otherwise. `None`: shown, but not judged.
MEASURES = (
    ("margin", "average winning margin", 14, 17),
    ("within_7", "decided by 7 points or fewer (%)", 28, 36),
    ("over_30", "won by more than 30 (%)", 10, 18),
    ("nil", "a side fails to score (%)", 0, 10),
    ("points", "points, both sides together", 44, 52),
    ("favourite", "stronger side wins (%)", None, None),
    ("slope", "points of margin per rating point", None, None),
    ("tries", "tries", 2.6, 3.3),
    ("penalty_goals", "penalty goals", 1.2, 2.2),
    ("tackles_made", "tackles made", 130, 170),
    ("tackles_missed", "tackles missed", 18, 27),
    ("carries", "carries", 100, 136),
    ("metres_gained", "metres carried", 355, 480),
    ("passes", "passes", 140, 185),
    ("kicks_attempted", "kicks from hand", 24, 33),
    ("lineouts_contested", "lineouts", 12, 16),
    ("mauls", "mauls", 3, 6),
    ("ruck_loss", "own rucks lost (%)", 2, 5),
    ("handling_errors", "knock-ons", 7, 10),
    ("penalties_conceded", "penalties conceded", 8, 11),
    ("substitutions", "substitutions", 6, 8),
)
_MATCH_KEYS = ("margin", "within_7", "over_30", "nil", "points", "favourite", "slope")


# -- squads ------------------------------------------------------------------

def _squad(job: tuple):
    code, season = job
    from rugby_sim.data.sources.auto_draft import auto_draft_team
    from rugby_sim.data.sources.pool_builder import build_union_pool

    return job, auto_draft_team(UNIONS[code], build_union_pool(code, season), short_code=code)


def build_squads(seasons: tuple) -> dict:
    """{(union, season): Team}"""
    with ProcessPoolExecutor(WORKERS) as pool:
        return dict(pool.map(_squad, [(code, season) for season in seasons for code in UNIONS]))


def strength(team) -> float:
    return st.mean(slot.player.rating_at(position) for position, slot in team.lineup.starters.items())


# -- one match on each engine: (home points, away points, [home stats, away stats]) --

def old_engine_match(home, away, seed: int) -> tuple:
    from rugby_sim.engine.match_engine import MatchEngine

    return _numbers(MatchEngine(home, away, seed=seed).run())


def spatial_match(home, away, seed: int) -> tuple:
    from rugby_sim.engine.spatial.result_adapter import spatial_result_to_match_result
    from rugby_sim.engine.spatial.simulation import SpatialSimulation

    sim = SpatialSimulation(home, away, seed=seed)
    sim.play_to_the_end()
    return _numbers(spatial_result_to_match_result(sim))


def _numbers(result) -> tuple:
    sides = [dict(vars(result.stats[team.name])) for team in (result.home, result.away)]
    for side in sides:
        side["ruck_loss"] = 100 * side["rucks_lost"] / max(1, side["rucks_lost"] + side["rucks_won"])
    return result.score_home, result.score_away, sides


# -- running many ------------------------------------------------------------

_SQUADS: dict = {}


def _load_squads(squads: dict) -> None:
    _SQUADS.update(squads)


def _play(job: tuple) -> dict:
    engine, home_code, away_code, seed = job
    home, away = _SQUADS[home_code], _SQUADS[away_code]
    if home_code == away_code:
        away = copy.deepcopy(home)
        away.name += " II"
    points_home, points_away, sides = {"old": old_engine_match, "spatial": spatial_match}[engine](home, away, seed)
    return {"gap": strength(home) - strength(away), "margin": points_home - points_away,
            "points": points_home + points_away, "nil": min(points_home, points_away) == 0, "sides": sides}


def play_many(engine: str, count: int, squads: dict, mirror: bool = False) -> list:
    """`mirror`: every side meets an exact copy of itself."""
    pairs = [(code, code) for code in UNIONS] if mirror else PAIRS
    # 7 and 30 share no factor, so even a dozen matches cover every union.
    jobs = [(engine, *pairs[(i * 7) % len(pairs)], 40_000 + i) for i in range(count)]
    with ProcessPoolExecutor(WORKERS, initializer=_load_squads, initargs=(squads,)) as pool:
        return list(pool.map(_play, jobs, chunksize=1 if engine == "spatial" else 10))


def summarise(matches: list) -> dict:
    """{measure: (average, standard error)}"""
    def average(values: list) -> tuple:
        error = st.stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0.0
        return st.mean(values), error

    margins = [abs(m["margin"]) for m in matches]
    uneven = [m for m in matches if m["gap"] and m["margin"]]
    found = {
        "margin": average(margins), "points": average([m["points"] for m in matches]),
        "within_7": average([100 * (x <= 7) for x in margins]), "over_30": average([100 * (x > 30) for x in margins]),
        "nil": average([100 * m["nil"] for m in matches]),
    }
    if uneven:
        found["favourite"] = average([100 * ((m["gap"] > 0) == (m["margin"] > 0)) for m in uneven])
        found["slope"] = _slope(uneven)
    for key, *_ in MEASURES:
        values = [side[key] for m in matches for side in m["sides"] if key in side]
        if key not in _MATCH_KEYS and values:
            found[key] = average(values)
    return found


def _slope(matches: list) -> tuple:
    """Least-squares line through (strength gap, margin)."""
    gaps, margins = [m["gap"] for m in matches], [m["margin"] for m in matches]
    mean_gap, mean_margin = st.mean(gaps), st.mean(margins)
    spread = sum((g - mean_gap) ** 2 for g in gaps)
    slope = sum((g - mean_gap) * (m - mean_margin) for g, m in zip(gaps, margins)) / spread
    left_over = [m - mean_margin - slope * (g - mean_gap) for g, m in zip(gaps, margins)]
    return slope, math.sqrt(sum(x * x for x in left_over) / max(1, len(matches) - 2) / spread)


# -- the real column ---------------------------------------------------------

_REAL_COLUMNS = {
    "tries": "tries", "penalty_goals": "penalty_goals",
    "tackles_made": "tackles_made", "tackles_missed": "missed_tackles", "carries": "carries",
    "metres_gained": "metres_carried", "passes": "passes", "kicks_attempted": "kicks_from_hand",
    "lineouts_contested": "total_lineouts", "mauls": "mauls_won", "handling_errors": "turnover_knock_on",
    "penalties_conceded": "penalties_conceded",
}


def _real_rows():
    """One row per player and Six Nations match, from the cached histories."""
    import pandas as pd

    from rugby_sim.data.sources.match_history import players_in_season
    from rugby_sim.data.sources.union_registry import ALL_TEAM_IDS
    from rugby_sim.data.sources.rugby_data_client import fetch_player_history

    player_ids = {pid for code in UNIONS for season in REAL_SEASONS
                  for pid in players_in_season(ALL_TEAM_IDS[code][0], season)}
    histories = [h for h in map(fetch_player_history, sorted(player_ids)) if h is not None and not h.empty]
    rows = pd.concat(histories, ignore_index=True).drop_duplicates(["player_id", "match_id"])
    six_nations = rows["competition"].astype(str).str.contains("Six Nations", case=False)
    in_range = rows["game_date"].astype(str).str[:4].isin(REAL_SEASONS)
    return rows[six_nations & in_range & rows["team"].isin(UNIONS.values())]


def real_profile() -> dict:
    """The same summary the engines get, for real Six Nations matches."""
    rows = _real_rows()
    codes = {name: code for code, name in UNIONS.items()}
    ratings = {key: strength(team) for key, team in build_squads(REAL_SEASONS).items()}
    matches = []
    for _match_id, match in rows.groupby("match_id"):
        by_team = match.groupby("team")
        if by_team.ngroups != 2:
            continue
        totals = by_team[[*_REAL_COLUMNS.values(), "points", "rucks_won"]].sum(min_count=1)
        season = str(match["game_date"].iloc[0])[:4]
        first, second = totals.index
        sides = [{key: float(totals.loc[name, column]) for key, column in _REAL_COLUMNS.items()
                  if totals.loc[name, column] == totals.loc[name, column]} for name in totals.index]
        points = totals["points"]
        matches.append({
            "gap": ratings[codes[first], season] - ratings[codes[second], season],
            "margin": float(points[first] - points[second]), "points": float(points.sum()),
            "nil": bool(points.min() == 0), "sides": sides,
        })
    found = summarise(matches)
    lost = rows.groupby(["match_id", "team"])[["ruck_turnovers", "rucks_won"]].sum(min_count=1).dropna()
    found["ruck_loss"] = (100 * float((lost["ruck_turnovers"] / (lost["ruck_turnovers"] + lost["rucks_won"])).mean()), 0.0)
    return {"matches": len(matches), "seasons": REAL_SEASONS, "measures": {k: [round(x, 3) for x in v] for k, v in found.items()}}


# -- the table ---------------------------------------------------------------

def verdict(key: str, value: float) -> bool:
    low, high = next((m[2], m[3]) for m in MEASURES if m[0] == key)
    return low is None or low <= value <= high


def print_table(columns: dict) -> None:
    """`columns`: {heading: summary}. An engine value outside its range gets a `!`."""
    print(f"{'':36s}" + "".join(f"{heading:>18s}" for heading in columns) + f"{'target':>14s}")
    for key, label, low, high in MEASURES:
        cells = []
        for heading, found in columns.items():
            if key not in found:
                cells.append(f"{'-':>18s}")
                continue
            value, error = found[key]
            mark = " " if heading.startswith("real") or verdict(key, value) else "!"
            cells.append(f"{value:10.1f} ±{error:4.1f} {mark}")
        print(f"{label:36s}" + "".join(cells) + (f"{f'{low}-{high}':>14s}" if low is not None else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--old", type=int, default=300, help="Old Engine matches")
    parser.add_argument("--spatial", type=int, default=12, help="Spatial Engine matches")
    parser.add_argument("--mirror", action="store_true", help="also play every side against a copy of itself")
    parser.add_argument("--refresh-real", action="store_true", help="recompute the real column first")
    args = parser.parse_args()

    started = time.time()
    if args.refresh_real:
        PROFILE_FILE.write_text(json.dumps(real_profile(), indent=1), encoding="utf-8")
    real = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    squads = {code: team for (code, _season), team in build_squads((SQUAD_SEASON,)).items()}

    columns = {f"real ({real['matches']})": real["measures"]}
    for engine, count in (("old", args.old), ("spatial", args.spatial)):
        if count:
            columns[f"{engine} ({count})"] = summarise(play_many(engine, count, squads))
            if args.mirror:
                margin, error = summarise(play_many(engine, max(6, count // 3), squads, mirror=True))["margin"]
                print(f"{engine} engine, a side against its own copy: average margin {margin:.1f} ±{error:.1f}")
    print_table(columns)
    print(f"took {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
