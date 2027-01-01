"""Broad calibration harness: the same sanity-check idea as
`calibrate_ratings.py`/`calibrate_ratings_out_of_sample.py`, but across
ALL 90 of this project's real, curated "Classic Matches" catalog entries
(`rugby_sim/data/classics/` - real Rugby World Cup finals/classics,
real Six Nations matches 1995-2026, real Rugby Championship/Tri Nations
matches 1996-2025) instead of a single 15-fixture season.

Why this catalog and not a fresh real-fixture-list pull: every entry
already has a real, sourced `real_score` string, a real `date`, and a
ready-made `resolve_pools()` helper that returns the real two-team player
pool for that exact match (rugbydata box scores for 2018+, Wikipedia-
sourced historical squads for pre-2018 World Cups/Six Nations/Rugby
Championship) - reusing it means every score/roster here is a fact already
checked into this repo, not a second hand-typed table risking a new
transcription error. `rugby_sim/tournament/real_fixtures.py`'s own fixture
index has no score/result field at all (confirmed in that module's and
`calibrate_ratings.py`'s own comments), so a full-season real-fixture pull
could not have given real scores to compare against anyway.

This also gives a genuinely broader spread than a single competition/
season: 3 competitions, 31 different years (1995-2026), a deliberate mix of
eras (pre-2018 archetype/Wikipedia-proxy ratings AND 2018+ real rugbydata
ratings) - good for checking whether accuracy holds up across both rating
regimes, not just the modern one.

Same house style as `calibrate_ratings.py`: a directional sanity check,
never a predictive-accuracy claim, never tuned/cherry-picked to hit a
number. Real-world upsets and this project's own honestly-documented
engine limitations (see `rugby_sim/engine/MATCH_ENGINE_MODEL.md`) mean
100% was never the goal.

Run: `python scripts/calibrate_ratings_broad.py`
"""

from __future__ import annotations

import re
import sys
import time
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.classics import CLASSIC_MATCHES
from rugby_sim.data.classics.squads import resolve_pools
from rugby_sim.data.sources.auto_draft import auto_draft_lineup
from rugby_sim.data.sources.venues import VENUES
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.models.team import Team

RUNS_PER_FIXTURE = 25  # odd, so the modal-vote tie-break is rare (raised from 15 to cut seed noise)

_SCORE_RE = re.compile(r"^(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+?)(?:\s*\(.*\))?$")


def parse_real_score(real_score: str, home_name: str, away_name: str) -> tuple[int, int]:
    """`real_score` strings are free text like "France 48-46 England" or
    "South Africa 15-12 New Zealand (after extra time)" - team-name order
    in the string isn't guaranteed to match `home_name`/`away_name` order
    (it's whatever reads naturally in the blurb), so this matches by name,
    not position. Verified against all 90 real entries before writing this
    (zero unparsed, zero name mismatches) - raises loudly if a future
    catalog entry doesn't fit this shape, rather than silently guessing."""
    m = _SCORE_RE.match(real_score)
    if not m:
        raise ValueError(f"Could not parse real_score: {real_score!r}")
    team1, s1, s2, team2 = m.group(1).strip(), int(m.group(2)), int(m.group(3)), m.group(4).strip()
    if team1 == home_name and team2 == away_name:
        return s1, s2
    if team1 == away_name and team2 == home_name:
        return s2, s1
    raise ValueError(f"real_score {real_score!r} names don't match {home_name!r}/{away_name!r}")


def real_winner(home_score: int, away_score: int, home: str, away: str) -> str:
    if home_score == away_score:
        return "draw"
    return home if home_score > away_score else away


def is_genuine_home_fixture(match) -> bool:
    """True only when this match's real venue's own real country matches
    the home side's real display name (e.g. England hosting at
    Twickenham) - a neutral-venue fixture (most Rugby World Cup matches, a
    match played at a third country) stays False. This mirrors
    `rugby_sim/tournament/tournament.py`'s own real production convention
    (`_play`'s `home_advantage_for`): round-robin real fixtures there trust
    the real fixture data's home/away label outright, while World Cup-style
    neutral tournaments gate it to the real host nation only - this venue-
    country cross-check generalizes both into one consistent rule for the
    Classic Matches catalog, which has no separate "is this fixture neutral"
    flag of its own, only a real `venue` key per entry. Previously this
    script (unlike production `Tournament._play`, which always applies
    `home_advantage` for a real round-robin/host-nation fixture) never
    passed `home_advantage` at all - a real gap between what was being
    measured and what the app actually simulates for a real match, closed
    here."""
    if not match.venue:
        return False
    venue = VENUES.get(match.venue)
    if venue is None:
        return False
    return venue.country == match.home_name


def build_team(match, side: str) -> Team | None:
    home_pool, away_pool = resolve_pools(match)
    pool = home_pool if side == "home" else away_pool
    if not pool:
        return None
    lineup = auto_draft_lineup(pool)
    if lineup.validate():
        return None
    name = match.home_name if side == "home" else match.away_name
    code = match.home_code if side == "home" else match.away_code
    return Team(name=name, short_code=code, lineup=lineup)


def main() -> None:
    t_start = time.time()
    print(f"Loading {len(CLASSIC_MATCHES)} real Classic Matches catalog entries "
          f"(Rugby World Cup / Six Nations / Rugby Championship, 1995-2026)...")

    skipped = []
    per_match_results = []  # list of dicts, one per successfully-simulated match

    for i, match in enumerate(CLASSIC_MATCHES):
        try:
            real_hs, real_as = parse_real_score(match.real_score, match.home_name, match.away_name)
        except ValueError as e:
            skipped.append((match.id, f"unparseable real_score: {e}"))
            continue

        try:
            home = build_team(match, "home")
            away = build_team(match, "away")
        except Exception as e:  # real-world pool/network/data issue - skip honestly, never fake it
            skipped.append((match.id, f"pool-build error: {e}"))
            continue
        if home is None or away is None:
            skipped.append((match.id, "empty pool or invalid auto-drafted lineup"))
            continue

        actual = real_winner(real_hs, real_as, match.home_name, match.away_name)
        use_home_advantage = is_genuine_home_fixture(match)
        outcomes = Counter()
        home_scores, away_scores = [], []
        for run_i in range(RUNS_PER_FIXTURE):
            seed = zlib.crc32(repr((match.id, run_i)).encode())  # the same matches every time
            result = MatchEngine(home, away, seed=seed, home_advantage_for=home.name if use_home_advantage else None).run()
            w = result.winner
            outcomes[w.name if w else "draw"] += 1
            home_scores.append(result.score_home)
            away_scores.append(result.score_away)

        predicted, votes = outcomes.most_common(1)[0]
        real_margin = real_hs - real_as
        sim_mean_margin = mean(home_scores) - mean(away_scores)

        per_match_results.append({
            "match": match,
            "actual": actual,
            "predicted": predicted,
            "votes": votes,
            "hit": predicted == actual,
            "real_margin": real_margin,
            "sim_mean_margin": sim_mean_margin,
            "margin_abs_error": abs(real_margin - sim_mean_margin),
            "draws_in_runs": outcomes.get("draw", 0),
            "win_rate_for_actual": outcomes.get(actual, 0) / RUNS_PER_FIXTURE,
        })

        mark = "OK" if predicted == actual else "MISS"
        print(
            f"[{mark}] {match.id} ({match.tournament} {match.year}): "
            f"real={actual} (real {real_hs}-{real_as}), "
            f"predicted={predicted} ({votes}/{RUNS_PER_FIXTURE}) -> {dict(outcomes)}"
        )

    total = len(per_match_results)
    correct = sum(r["hit"] for r in per_match_results)
    total_runs = total * RUNS_PER_FIXTURE
    total_draw_runs = sum(r["draws_in_runs"] for r in per_match_results)

    mc_accuracy = 100 * mean(r["win_rate_for_actual"] for r in per_match_results)

    print(f"\n--- Overall ({total}/{len(CLASSIC_MATCHES)} matches successfully simulated, "
          f"{skipped and len(skipped) or 0} skipped) ---")
    print(f"Monte Carlo win-rate accuracy (headline): {mc_accuracy:.1f}% "
          f"(mean, across fixtures, of the model's own run-fraction that backed the real winner)")
    print(f"Modal-winner accuracy (legacy): {correct}/{total} ({100 * correct / total:.1f}%)")

    # Confidence-bucketed accuracy: a fixture decided by a wide run margin
    # is a more confident prediction than one that barely won the vote.
    strong = [r for r in per_match_results if r["votes"] / RUNS_PER_FIXTURE >= 0.66]
    close = [r for r in per_match_results if r["votes"] / RUNS_PER_FIXTURE < 0.66]
    if strong:
        print(f"  Strong calls (modal outcome >=66% of runs): "
              f"{sum(r['hit'] for r in strong)}/{len(strong)} "
              f"({100 * sum(r['hit'] for r in strong) / len(strong):.1f}%)")
    if close:
        print(f"  Close calls (<66% of runs): "
              f"{sum(r['hit'] for r in close)}/{len(close)} "
              f"({100 * sum(r['hit'] for r in close) / len(close):.1f}%)")

    print(f"Mean absolute margin error (real margin vs. mean simulated margin): "
          f"{mean(r['margin_abs_error'] for r in per_match_results):.1f} points")

    print(f"Draw rate across all {total_runs} simulated runs: "
          f"{100 * total_draw_runs / total_runs:.2f}% "
          f"vs. 1/{len(CLASSIC_MATCHES)} ({100 / len(CLASSIC_MATCHES):.1f}%) of these 90 real matches")

    print("\n--- By competition ---")
    by_comp = defaultdict(list)
    for r in per_match_results:
        by_comp[r["match"].tournament].append(r)
    for comp, rows in sorted(by_comp.items()):
        c = sum(r["hit"] for r in rows)
        print(f"  {comp}: {c}/{len(rows)} ({100 * c / len(rows):.1f}%), "
              f"mean margin error {mean(r['margin_abs_error'] for r in rows):.1f}")

    print("\n--- By rating regime (pre-2018 archetype/Wikipedia-proxy vs. 2018+ real rugbydata) ---")
    pre2018 = [r for r in per_match_results if r["match"].year < 2018]
    post2018 = [r for r in per_match_results if r["match"].year >= 2018]
    for label, rows in (("pre-2018", pre2018), ("2018+", post2018)):
        if not rows:
            continue
        c = sum(r["hit"] for r in rows)
        print(f"  {label}: {c}/{len(rows)} ({100 * c / len(rows):.1f}%), "
              f"mean margin error {mean(r['margin_abs_error'] for r in rows):.1f}")

    print("\n--- By year (chronological drift check) ---")
    by_year = defaultdict(list)
    for r in per_match_results:
        by_year[r["match"].year].append(r)
    for year, rows in sorted(by_year.items()):
        c = sum(r["hit"] for r in rows)
        print(f"  {year}: {c}/{len(rows)}")

    if skipped:
        print(f"\n--- Skipped ({len(skipped)}) ---")
        for match_id, reason in skipped:
            print(f"  {match_id}: {reason}")

    elapsed = time.time() - t_start
    print(f"\nTotal: {total_runs} simulated matches across {total} real fixtures in {elapsed:.0f}s "
          f"({elapsed / max(total_runs, 1):.2f}s/match).")
    print(
        "This is a directional sanity check, not a predictive-accuracy claim - "
        "real rugby has upsets a box-score-derived heuristic model cannot and "
        "should not try to fully reproduce."
    )


if __name__ == "__main__":
    main()
