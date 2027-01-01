"""Calibration harness: how often does the engine pick the real winner?

This is a *sanity-check* tool, not a claim of predictive accuracy - a
heuristic "what if" rugby simulator built from box-score-derived ratings
will never match real rugby's upsets, injuries-on-the-day, weather, or
coaching, and isn't trying to. The point is a single, honest, re-runnable
number to judge whether a change to `attribute_mapping.py`, `position.py`
or `match_engine.py` moved the model in the right direction (more real
winners picked, more realistic score margins) or the wrong one - not to
chase 100%.

Method: build each 2024 Six Nations union's real squad from real rugbydata
2024 box-score stats (`build_union_pool`), auto-draft a starting XV per
union (`auto_draft_lineup` - the same greedy draft used elsewhere in this
project, not hand-picked), then simulate every one of the 15 real 2024
Six Nations fixtures `RUNS_PER_FIXTURE` times with different seeds. A
fixture's "simulated winner" is whichever side won the most of those
runs (the modal outcome) - since the engine is randomized, a single seed
would just be noise. Compare against the real final score (hardcoded
below from the public 2024 Six Nations record - this is NOT scraped or
guaranteed network-free, it's a small fixed table, see note there).

Run: `python scripts/calibrate_ratings.py`
"""

from __future__ import annotations

import sys
import zlib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.sources.auto_draft import auto_draft_lineup
from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.models.team import Team
from rugby_sim.tournament.rankings import WR_RANKING_SEED, blended_national_rating

SEASON = "2024"
RUNS_PER_FIXTURE = 21  # odd, so the modal-vote tie-break below is rare (raised from 11 to cut seed noise)

# Union short codes used by `build_union_pool`, mapped to the display name
# used in the real results table below.
UNIONS = {
    "ENG": "England", "FRA": "France", "IRE": "Ireland",
    "SCO": "Scotland", "WAL": "Wales", "ITA": "Italy",
}

# Real 2024 Six Nations Championship results - every one of the 15 round-
# robin fixtures (6 choose 2), hardcoded from the public record (Wikipedia,
# "2024 Six Nations Championship", checked 2026-11-14). Not pulled from the
# rugbydata API (which has no score/result field in this project's client),
# and not re-fetched at run time - if a transcription error is ever found
# here, fix this table directly rather than adding a live fetch for it.
# (home, away, home_score, away_score)
REAL_RESULTS = [
    ("France", "Ireland", 17, 38),
    ("Italy", "England", 24, 27),
    ("Wales", "Scotland", 26, 27),
    ("Scotland", "France", 16, 20),
    ("England", "Wales", 16, 14),
    ("Ireland", "Italy", 36, 0),
    ("France", "Italy", 13, 13),
    ("England", "Ireland", 23, 22),
    ("Scotland", "England", 30, 21),
    ("Italy", "Scotland", 31, 29),
    ("Ireland", "Wales", 31, 7),
    ("Wales", "Italy", 21, 24),
    ("Ireland", "Scotland", 17, 13),
    ("France", "England", 33, 31),
    ("Wales", "France", 24, 45),
]


def real_winner(home_score: int, away_score: int, home: str, away: str) -> str:
    if home_score == away_score:
        return "draw"
    return home if home_score > away_score else away


def main() -> None:
    print(f"Building {SEASON} Six Nations squads from real rugbydata box scores...")
    teams: dict[str, Team] = {}
    for code, nation in UNIONS.items():
        pool = build_union_pool(code, season=SEASON)
        lineup = auto_draft_lineup(pool)
        teams[nation] = Team(name=nation, short_code=code, lineup=lineup)
        print(f"  {nation}: {len(pool)} players in pool, lineup valid: {lineup.validate() == []}")

    total = len(REAL_RESULTS)
    print(f"\nSimulating {total} fixtures x {RUNS_PER_FIXTURE} runs each, "
          f"WITHOUT and WITH the combined ranking+squad-quality signal...\n")

    for condition, use_signal in (("WITHOUT combined signal (squad only)", False), ("WITH combined signal", True)):
        modal_correct = 0
        win_rate_sum = 0.0
        for home, away, hs, as_ in REAL_RESULTS:
            actual = real_winner(hs, as_, home, away)
            legacy = None
            if use_signal:
                legacy = {
                    home: blended_national_rating(WR_RANKING_SEED[home], teams[home].lineup.squad_quality_score()),
                    away: blended_national_rating(WR_RANKING_SEED[away], teams[away].lineup.squad_quality_score()),
                }
            outcomes = Counter()
            for run_i in range(RUNS_PER_FIXTURE):
                seed = zlib.crc32(repr((home, away, run_i, use_signal)).encode())  # the same matches every time
                result = MatchEngine(teams[home], teams[away], seed=seed, team_legacy_rating=legacy).run()
                w = result.winner
                outcomes[w.name if w else "draw"] += 1
            predicted, votes = outcomes.most_common(1)[0]
            hit = predicted == actual
            modal_correct += hit
            # Monte Carlo win-rate metric: what fraction of the RUNS_PER_FIXTURE
            # simulated runs picked the side that actually won in real life -
            # i.e. the model's own implied win-probability for the real winner,
            # not just whether its single modal vote matched.
            fixture_win_rate = outcomes.get(actual, 0) / RUNS_PER_FIXTURE
            win_rate_sum += fixture_win_rate
            mark = "OK" if hit else "MISS"
            print(
                f"[{mark}] {home} vs {away}: real={actual} (real {hs}-{as_}), "
                f"predicted={predicted} ({votes}/{RUNS_PER_FIXTURE} runs) -> {dict(outcomes)}, "
                f"win-rate for real winner={fixture_win_rate:.0%}"
            )
        mc_accuracy = 100 * win_rate_sum / total
        print(f"\n{SEASON} Six Nations calibration, {condition}:")
        print(f"  Monte Carlo win-rate accuracy (headline): {mc_accuracy:.1f}% "
              f"(mean, across fixtures, of the model's own run-fraction that backed the real winner)")
        print(f"  Modal-vote accuracy (legacy, kept for continuity): {modal_correct}/{total} "
              f"({100 * modal_correct / total:.0f}%)\n")

    print(
        "This is a directional sanity check, not a predictive-accuracy claim - "
        "real rugby has upsets a box-score-derived heuristic model cannot and "
        "should not try to fully reproduce."
    )


if __name__ == "__main__":
    main()
