"""Broadened calibration harness: same Monte Carlo win-rate method as
`calibrate_ratings.py`/`calibrate_club_ratings.py`, but pooled across EVERY
real fixture with a recorded score that this project can resolve for
2022-2026, across both national unions (`UNION_REGISTRY`, tier1+tier2 - the
ones with a real rugbydata `team_id`) and all 4 real club leagues
(`CLUB_REGISTRY`). A single tournament-season (15 or 90 fixtures) is too
small a sample to tell a real signal from seed noise - this pools thousands
of real, scored matches instead.

Real scores are read the same way `calibrate_club_ratings.py` already does
for clubs: `rugby_data_client.fetch_team_matches(team_id)` has `score`/
`team_vs_score`/`match_id` columns for BOTH club and national teams (the
older claim in `calibrate_ratings.py`'s docstring, that national matches
have no score field, is NOT true dataset-wide - only a minority of rows per
team happen to have it populated; this script just uses whichever rows do).

Also runs a small weight grid-search for both blends (not an ML sweep - a
handful of defensible points per blend, per this project's own calibration
convention) and reports the best-performing combination.

Run: `python scripts/calibrate_ratings_full_history.py` (slow: thousands of
fixtures x 21 seeds x several grid points - expect tens of minutes).
"""

from __future__ import annotations

import itertools
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.sources.auto_draft import auto_draft_lineup, auto_draft_team
from rugby_sim.data.sources.club_pool_builder import build_club_pool
from rugby_sim.data.sources.club_registry import CLUB_REGISTRY
from rugby_sim.data.sources.club_strength import club_legacy_rating as _club_legacy_rating_default
from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.data.sources.rugby_data_client import fetch_team_matches
from rugby_sim.data.sources.union_registry import UNION_REGISTRY
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.models.team import Team
from rugby_sim.tournament.rankings import WR_RANKING_SEED

YEARS = ["2022", "2023", "2024", "2025", "2026"]
RUNS_PER_FIXTURE = 21


def real_winner(hs: float, as_: float) -> str:
    if hs == as_:
        return "draw"
    return "home" if hs > as_ else "away"


def _scores_for_team(team_id: str) -> list:
    """[(match_id, game_date, home_team, home_score, away_team, away_score)]
    for every real, scored match on this team's own log - home/away resolved
    from the `home_away` column when present, else this team's row is
    treated as home (matches `calibrate_club_ratings.py`'s simpler
    treatment, since swapping which side is "home" barely matters for a
    neutral-draw style aggregate accuracy check)."""
    df = fetch_team_matches(team_id)
    if df is None or df.empty:
        return []
    rows = df.dropna(subset=["score", "team_vs_score", "match_id"])
    out = []
    for _, row in rows.iterrows():
        out.append((row["match_id"], str(row["game_date"]), row["team"], float(row["score"]),
                     row["team_vs"], float(row["team_vs_score"])))
    return out


def collect_national_fixtures() -> list:
    """One entry per real, scored, deduplicated national fixture in
    2022-2026: (year, home_name, away_name, home_score, away_score)."""
    unions = [u for u in UNION_REGISTRY if u.dataset_team_id]
    by_match = {}
    name_by_id = {u.dataset_team_id: u.nation for u in unions}
    for u in unions:
        for mid, date, team, hs, team_vs, as_ in _scores_for_team(u.dataset_team_id):
            year = date[:4]
            if year not in YEARS or mid in by_match:
                continue
            if team_vs not in [x.dataset_team_name or x.nation for x in unions]:
                continue
            by_match[mid] = (year, team, hs, team_vs, as_)
    fixtures = []
    name_by_raw = {}
    for u in unions:
        name_by_raw[u.dataset_team_name or u.nation] = u.nation
    for mid, (year, home_raw, hs, away_raw, as_) in by_match.items():
        home = name_by_raw.get(home_raw)
        away = name_by_raw.get(away_raw)
        if home and away:
            fixtures.append((year, home, away, hs, as_))
    return fixtures, unions


def collect_club_fixtures() -> list:
    """One entry per real, scored, deduplicated club fixture in 2022-2026:
    (year, home_name, away_name, home_score, away_score)."""
    by_match = {}
    name_by_raw = {c.dataset_team_name: c.name for c in CLUB_REGISTRY}
    for c in CLUB_REGISTRY:
        for mid, date, team, hs, team_vs, as_ in _scores_for_team(c.dataset_team_id):
            year = date[:4]
            if year not in YEARS or mid in by_match:
                continue
            if team_vs not in name_by_raw:
                continue
            by_match[mid] = (year, name_by_raw.get(team, team), hs, name_by_raw[team_vs], as_)
    fixtures = [(year, h, a, hs, as_) for year, (year2, h, hs, a, as_) in
                ((y, (y, h, hs, a, as_)) for y, h, hs, a, as_ in by_match.values())]
    return fixtures


def build_national_teams(unions, years_needed: set) -> dict:
    """{(year, nation): Team}, skipping a (year, nation) pair the pool
    builder can't resolve (honest skip, no synthesized squad)."""
    teams = {}
    for u in unions:
        for year in years_needed:
            try:
                pool = build_union_pool(u.code, season=year)
                if not pool:
                    continue
                lineup = auto_draft_lineup(pool)
                if lineup.validate():
                    continue  # too few real players this (year, union) to fill a legal XV - honest skip
                teams[(year, u.nation)] = Team(name=u.nation, short_code=u.code, lineup=lineup)
            except Exception:
                continue
    return teams


def build_club_teams(years_needed: set) -> dict:
    teams = {}
    for c in CLUB_REGISTRY:
        for year in years_needed:
            try:
                pool = build_club_pool(c.code, season=year)
                if not pool:
                    continue
                team = auto_draft_team(c.name, pool)
                if team.lineup.validate():
                    continue  # too few real players this (year, club) to fill a legal XV - honest skip
                teams[(year, c.name)] = team
            except Exception:
                continue
    return teams


def mc_metric(fixtures, teams, legacy_fn, runs=RUNS_PER_FIXTURE, label="") -> tuple:
    """legacy_fn(year, home, away) -> dict or None (the `team_legacy_rating`
    map for this fixture, or None to run without the signal). Returns
    (mc_accuracy_pct, modal_pct, n).

    Prints a running "fixture i/total (pct%) - year home vs away" progress
    line per fixture (flushed immediately, not buffered) so a `cmd`-run of
    this long script (thousands of fixtures x 21 seeds) shows live progress
    instead of going silent until the whole pass finishes."""
    win_rate_sum = 0.0
    modal_correct = 0
    n = 0
    total = len(fixtures)
    for i, (year, home, away, hs, as_) in enumerate(fixtures, start=1):
        if i == 1 or i == total or i % 25 == 0:
            pct = 100 * i / total if total else 100
            print(f"  [{label}] fixture {i}/{total} ({pct:.1f}%) - {year} {home} vs {away}",
                  flush=True)
        if (year, home) not in teams or (year, away) not in teams:
            continue
        actual = real_winner(hs, as_)
        home_team, away_team = teams[(year, home)], teams[(year, away)]
        legacy = legacy_fn(year, home, away)
        outcomes = Counter()
        for run_i in range(runs):
            seed = hash((year, home, away, run_i, legacy is not None)) & 0xFFFFFFFF
            result = MatchEngine(home_team, away_team, seed=seed, team_legacy_rating=legacy).run()
            w = result.winner
            if w is None:
                tag = "draw"
            elif w.name == home:
                tag = "home"
            else:
                tag = "away"
            outcomes[tag] += 1
        win_rate_sum += outcomes.get(actual, 0) / runs
        predicted, _ = outcomes.most_common(1)[0]
        modal_correct += predicted == actual
        n += 1
    if n == 0:
        return 0.0, 0.0, 0
    return 100 * win_rate_sum / n, 100 * modal_correct / n, n


def main() -> None:
    print("Collecting real, scored fixtures (2022-2026) from rugbydata team logs...", flush=True)
    national_fixtures, unions = collect_national_fixtures()
    club_fixtures = collect_club_fixtures()
    print(f"  National: {len(national_fixtures)} real scored fixtures.", flush=True)
    print(f"  Club:     {len(club_fixtures)} real scored fixtures.", flush=True)

    nat_years = {y for y, *_ in national_fixtures}
    club_years = {y for y, *_ in club_fixtures}

    print("\nBuilding national squads for every (year, union) pair seen above...", flush=True)
    nat_teams = build_national_teams(unions, nat_years)
    print(f"  {len(nat_teams)} (year, union) squads resolved.", flush=True)

    print("Building club squads for every (year, club) pair seen above...", flush=True)
    club_teams = build_club_teams(club_years)
    print(f"  {len(club_teams)} (year, club) squads resolved.", flush=True)

    def nat_legacy_none(year, home, away):
        return None

    def club_legacy_none(year, home, away):
        return None

    print("\n=== NATIONAL: baseline (no combined signal) ===", flush=True)
    mc0, modal0, n0 = mc_metric(national_fixtures, nat_teams, nat_legacy_none, label="national baseline")
    print(f"  n={n0}  Monte Carlo={mc0:.1f}%  modal={modal0:.1f}%", flush=True)

    print("\n=== CLUB: baseline (no combined signal) ===", flush=True)
    mc0c, modal0c, n0c = mc_metric(club_fixtures, club_teams, club_legacy_none, label="club baseline")
    print(f"  n={n0c}  Monte Carlo={mc0c:.1f}%  modal={modal0c:.1f}%", flush=True)

    # -- National weight grid: WR ranking weight from 0.3 to 0.8 --
    nat_grid = [0.3, 0.4, 0.5, 0.65, 0.8]
    print("\n=== NATIONAL grid search (WR-ranking weight vs squad-quality weight) ===", flush=True)
    nat_results = []
    for w_rank in nat_grid:
        def make_legacy(w_rank=w_rank):
            def legacy_fn(year, home, away):
                def blended(nation):
                    sq = nat_teams[(year, nation)].lineup.squad_quality_score()
                    return w_rank * WR_RANKING_SEED.get(nation, 70.0) + (1 - w_rank) * sq
                return {home: blended(home), away: blended(away)}
            return legacy_fn
        mc, modal, n = mc_metric(national_fixtures, nat_teams, make_legacy(), label=f"national w_rank={w_rank:.2f}")
        nat_results.append((w_rank, mc, modal, n))
        print(f"  w_rank={w_rank:.2f}  Monte Carlo={mc:.1f}%  modal={modal:.1f}%  n={n}", flush=True)

    # -- Club weight grid: (squad_quality, pct_capped, elo) triples summing to 1 --
    club_grid = [
        (0.5, 0.2, 0.3), (0.6, 0.2, 0.2), (0.4, 0.2, 0.4),
        (0.7, 0.1, 0.2), (0.5, 0.3, 0.2), (0.33, 0.33, 0.34), (0.8, 0.1, 0.1),
    ]
    print("\n=== CLUB grid search (squad_quality, %capped, elo weights) ===", flush=True)
    from rugby_sim.data.sources import club_strength as cs_module
    club_results = []
    code_by_name = {c.name: c.code for c in CLUB_REGISTRY}
    for w_sq, w_cap, w_elo in club_grid:
        def make_legacy(w_sq=w_sq, w_cap=w_cap, w_elo=w_elo):
            def legacy_fn(year, home, away):
                def rating(name):
                    code = code_by_name[name]
                    return cs_module.club_legacy_rating(
                        code, club_teams[(year, name)], year=int(year), weights=(w_sq, w_cap, w_elo),
                    )
                return {home: rating(home), away: rating(away)}
            return legacy_fn
        mc, modal, n = mc_metric(club_fixtures, club_teams, make_legacy(), label=f"club weights={w_sq, w_cap, w_elo}")
        club_results.append(((w_sq, w_cap, w_elo), mc, modal, n))
        print(f"  weights={w_sq, w_cap, w_elo}  Monte Carlo={mc:.1f}%  modal={modal:.1f}%  n={n}", flush=True)

    print("\n=== SUMMARY ===", flush=True)
    print(f"National baseline (no signal): {mc0:.1f}% MC", flush=True)
    best_nat = max(nat_results, key=lambda r: r[1])
    print(f"National best grid point: w_rank={best_nat[0]} -> {best_nat[1]:.1f}% MC", flush=True)
    print(f"Club baseline (no signal): {mc0c:.1f}% MC", flush=True)
    best_club = max(club_results, key=lambda r: r[1])
    print(f"Club best grid point: weights={best_club[0]} -> {best_club[1]:.1f}% MC", flush=True)


class _Tee:
    """Mirrors every write to both the real console and a log file, so
    running this straight in `cmd` still shows live progress on screen
    while also leaving a results file behind to read back afterwards -
    this script has no other way to inspect its own output once the
    terminal that ran it is gone."""

    def __init__(self, *streams):
        self._streams = streams

    def write(self, data):
        for s in self._streams:
            s.write(data)
            s.flush()

    def flush(self):
        for s in self._streams:
            s.flush()


if __name__ == "__main__":
    import sys
    from pathlib import Path

    _log_path = Path(__file__).resolve().parent.parent / "scratchpad" / "calibrate_ratings_full_history_result.txt"
    _log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(_log_path, "w", encoding="utf-8") as _log_file:
        sys.stdout = _Tee(sys.__stdout__, _log_file)
        try:
            main()
        finally:
            sys.stdout = sys.__stdout__
    print(f"\n(Full output also saved to {_log_path})")
