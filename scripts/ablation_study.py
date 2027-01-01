"""Ablation study: how much does each "situational" subsystem (per-match
player form, tactics derivation, home advantage, stamina/fatigue decay)
actually move real-world modal-winner prediction accuracy?

Reuses the exact same 90-match real "Classic Matches" calibration
(`calibrate_ratings_broad.py`'s own `CLASSIC_MATCHES`/`parse_real_score`/
`real_winner`/`build_team` helpers - imported, not duplicated) and re-runs
it under several conditions, each one a surgical monkeypatch of a single
clean method (NEVER a permanent change to `match_engine.py` itself - this
script only measures, it doesn't ship a behavior change):

  A. baseline        - today's real engine behavior, unmodified.
  B. form_disabled   - `rules.form.roll_level` always returns 0 (nobody has
                        a good or a bad day, or comes in a mood; the roll
                        still happens so no RNG-stream shift is introduced).
  C. tactics_neutral - `_attack_shape_tendency`/`_defensive_style`/
                        `_kick_tendency` always return 0.0 (every team's
                        attribute-derived tactical tendency is flattened to
                        dead-neutral, regardless of its real lineup).
  D. home_advantage  - `home_advantage_for` passed to `MatchEngine` ONLY
                        for a fixture where the home side's real country
                        genuinely matches the real venue's own country
                        (`rugby_sim/data/sources/venues.py` - a neutral-
                        venue fixture, e.g. most Rugby World Cup matches,
                        stays `False`, exactly as today). This is the one
                        condition that ADDS something the baseline
                        calibration script doesn't already do (the
                        existing `calibrate_ratings_broad.py` never passes
                        `home_advantage=True` at all), rather than removing
                        something - answering "would turning on the real,
                        already-built home-advantage mechanic for genuinely
                        home fixtures improve calibration."
  E. stamina_disabled - `_decay_stamina` is a no-op (every player stays at
                        their starting condition for the full 80 minutes).

Each condition re-simulates the SAME 90 real matches at the SAME
`RUNS_PER_FIXTURE` (9, reduced from calibrate_ratings_broad.py's 15 purely
for a tractable 5-condition runtime - still odd, same tie-break rationale)
with the SAME deterministic per-(match,run) seed convention, so any
difference between conditions is attributable to the patched mechanism,
not to a different random sample.

Never tuned/cherry-picked - if a condition doesn't help, that's a real,
reportable finding, not a bug to chase away.

Run: `python scripts/ablation_study.py`
"""

from __future__ import annotations

import sys
import time
import zlib
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from statistics import mean
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.classics import CLASSIC_MATCHES
from rugby_sim.engine import match_engine as me_mod
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.engine.rules import form
from scripts.calibrate_ratings_broad import (
    build_team, is_genuine_home_fixture, parse_real_score, real_winner,
)

RUNS_PER_FIXTURE = 9  # odd; reduced from calibrate_ratings_broad.py's 15 for 5x runtime


@contextmanager
def _patch(obj_path: object, attr: str, replacement: Callable):
    original = getattr(obj_path, attr)
    setattr(obj_path, attr, replacement)
    try:
        yield
    finally:
        setattr(obj_path, attr, original)


@contextmanager
def condition_baseline():
    yield lambda match: False


@contextmanager
def condition_form_disabled():
    roll = form.roll_level
    with _patch(form, "roll_level", lambda rng: 0 * roll(rng)):
        yield lambda match: False


@contextmanager
def condition_tactics_neutral():
    with _patch(me_mod.MatchEngine, "_attack_shape_tendency", lambda self, team: 0.0), \
         _patch(me_mod.MatchEngine, "_defensive_style", lambda self, team: 0.0), \
         _patch(me_mod.MatchEngine, "_kick_tendency", lambda self, team: 0.0):
        yield lambda match: False


@contextmanager
def condition_home_advantage():
    yield is_genuine_home_fixture


@contextmanager
def condition_stamina_disabled():
    with _patch(me_mod.MatchEngine, "_decay_stamina", lambda self, team, opponent, drive_minutes: None):
        yield lambda match: False


CONDITIONS = {
    "A_baseline": condition_baseline,
    "B_form_disabled": condition_form_disabled,
    "C_tactics_neutral": condition_tactics_neutral,
    "D_home_advantage_enabled": condition_home_advantage,
    "E_stamina_disabled": condition_stamina_disabled,
}


def _build_fixtures() -> list[dict]:
    """Builds every real match's home/away `Team` ONCE (pool resolution +
    auto-draft is real network/disk-cache I/O, not free) - reused across
    all 5 ablation conditions below instead of rebuilt 5x per match, since
    rebuilding is identical work every single time (the pool/lineup never
    depends on which condition is being measured)."""
    fixtures = []
    skipped = 0
    for match in CLASSIC_MATCHES:
        try:
            real_hs, real_as = parse_real_score(match.real_score, match.home_name, match.away_name)
        except ValueError:
            skipped += 1
            continue
        try:
            home = build_team(match, "home")
            away = build_team(match, "away")
        except Exception:
            skipped += 1
            continue
        if home is None or away is None:
            skipped += 1
            continue
        fixtures.append({
            "match": match,
            "home": home,
            "away": away,
            "actual": real_winner(real_hs, real_as, match.home_name, match.away_name),
            "real_margin": real_hs - real_as,
        })
    return fixtures, skipped


def run_condition(fixtures: list[dict], home_advantage_fn: Callable) -> dict:
    per_match_results = []
    for fx in fixtures:
        match, home, away = fx["match"], fx["home"], fx["away"]
        use_home_advantage = home_advantage_fn(match)
        outcomes: dict[str, int] = defaultdict(int)
        home_scores, away_scores = [], []
        for run_i in range(RUNS_PER_FIXTURE):
            seed = zlib.crc32(repr((match.id, run_i)).encode())  # the same matches every time
            result = MatchEngine(home, away, seed=seed, home_advantage_for=home.name if use_home_advantage else None).run()
            w = result.winner
            outcomes[w.name if w else "draw"] += 1
            home_scores.append(result.score_home)
            away_scores.append(result.score_away)

        predicted = max(outcomes.items(), key=lambda kv: kv[1])
        sim_mean_margin = mean(home_scores) - mean(away_scores)
        per_match_results.append({
            "hit": predicted[0] == fx["actual"],
            "votes": predicted[1],
            "margin_abs_error": abs(fx["real_margin"] - sim_mean_margin),
        })

    total = len(per_match_results)
    correct = sum(r["hit"] for r in per_match_results)
    strong = [r for r in per_match_results if r["votes"] / RUNS_PER_FIXTURE >= 0.66]
    close = [r for r in per_match_results if r["votes"] / RUNS_PER_FIXTURE < 0.66]
    return {
        "total": total,
        "correct": correct,
        "accuracy": 100 * correct / total if total else 0.0,
        "strong_n": len(strong),
        "strong_acc": 100 * sum(r["hit"] for r in strong) / len(strong) if strong else None,
        "close_n": len(close),
        "close_acc": 100 * sum(r["hit"] for r in close) / len(close) if close else None,
        "margin_mae": mean(r["margin_abs_error"] for r in per_match_results) if per_match_results else 0.0,
    }


def main() -> None:
    t_start = time.time()
    print(f"Ablation study: {len(CLASSIC_MATCHES)} real Classic Matches, "
          f"{RUNS_PER_FIXTURE} seeded runs/fixture, {len(CONDITIONS)} conditions.\n")

    print("Building every fixture's real home/away Team once (reused across all conditions)...")
    t_build = time.time()
    fixtures, skipped = _build_fixtures()
    print(f"Built {len(fixtures)} fixtures ({skipped} skipped) in {time.time() - t_build:.0f}s.\n")

    results = {}
    for name, ctx in CONDITIONS.items():
        t0 = time.time()
        with ctx() as home_advantage_fn:
            res = run_condition(fixtures, home_advantage_fn)
        res["elapsed"] = time.time() - t0
        results[name] = res
        strong_str = "n/a" if res["strong_acc"] is None else f"{res['strong_acc']:.1f}%"
        close_str = "n/a" if res["close_acc"] is None else f"{res['close_acc']:.1f}%"
        print(
            f"[{name}] {res['correct']}/{res['total']} ({res['accuracy']:.1f}%) "
            f"strong={strong_str} (n={res['strong_n']}) "
            f"close={close_str} (n={res['close_n']}) "
            f"margin_mae={res['margin_mae']:.1f} "
            f"[{res['elapsed']:.0f}s]"
        )

    print("\n--- Summary (delta vs. A_baseline) ---")
    base = results["A_baseline"]
    for name, res in results.items():
        if name == "A_baseline":
            continue
        d_acc = res["accuracy"] - base["accuracy"]
        d_mae = res["margin_mae"] - base["margin_mae"]
        conf_gap = (
            (res["strong_acc"] - res["close_acc"])
            if res["strong_acc"] is not None and res["close_acc"] is not None
            else None
        )
        base_conf_gap = (
            (base["strong_acc"] - base["close_acc"])
            if base["strong_acc"] is not None and base["close_acc"] is not None
            else None
        )
        conf_gap_str = "n/a" if conf_gap is None else f"{conf_gap:+.1f}pp"
        base_conf_gap_str = "n/a" if base_conf_gap is None else f"{base_conf_gap:+.1f}pp"
        print(
            f"  {name}: accuracy {d_acc:+.1f}pp, margin_mae {d_mae:+.1f}, "
            f"confidence-gap (strong-close) {conf_gap_str} "
            f"(baseline gap {base_conf_gap_str})"
        )

    elapsed = time.time() - t_start
    print(f"\nTotal ablation runtime: {elapsed:.0f}s.")
    print(
        "Directional only, same house style as calibrate_ratings_broad.py - "
        "a condition that doesn't help is a real, honestly-reported finding, "
        "not a signal to go tune it until it does."
    )


if __name__ == "__main__":
    main()
