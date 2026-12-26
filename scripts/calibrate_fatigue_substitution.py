"""Calibrates how strongly late-match fatigue should degrade a player's
effective rating, in BOTH engines, so that a "sub off your tired starter"
decision produces a real, statistically detectable effect on match outcome -
something this project's own prior measurement (paired same-seed A/B test,
n=250, Italy v Wales) found was NOT true under today's constants (a forced
substitution at minute 65 moved mean margin by only 0.02pt, SE=0.11,
completely undetectable), unlike an actual injury (-4.80pt, SE=2.29,
|t|=2.10 - a real, borderline-significant effect, because an injury removes
a player entirely rather than just softening their rating a little).

Old Engine lever: `STAMINA_MIN_FACTOR` (rating-softening floor) and
`STAMINA_DECAY_PER_MINUTE` (how fast condition actually drops - the more
under-tuned knob per this project's own code comments: a *typical* player
only reaches ~condition 62 by full time, nowhere near the documented
`STAMINA_FLOOR` of 20).

Spatial Engine lever: the `0.7 + 0.3 * stamina_fraction` curve in
`player_agent.py`'s `max_speed()`, plus `STAMINA_DEPLETION_PER_METRE` in
`simulation.py` (how fast `stamina` actually drops with movement).

Run: `PYTHONPATH=. python scripts/calibrate_fatigue_substitution.py [old|spatial|both]`
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.sources.auto_draft import auto_draft_team
from rugby_sim.data.sources.pool_builder import build_union_pool
from rugby_sim.engine import match_engine as me
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.engine.spatial import player_agent as pa
from rugby_sim.engine.spatial import simulation as spsim
from rugby_sim.engine.spatial.constants import SIM_DT
from rugby_sim.engine.spatial.simulation import SpatialSimulation

# ------------------------- fixtures (reuse earlier investigation's) -------
_POOL_CACHE = {}


def _pool(code):
    if code not in _POOL_CACHE:
        _POOL_CACHE[code] = build_union_pool(code)
    return _POOL_CACHE[code]


def make_fixture_close():
    """Italy v Wales - the genuinely close matchup from the prior test."""
    home = auto_draft_team("Italy", _pool("ITA"), short_code="ITA")
    away = auto_draft_team("Wales", _pool("WAL"), short_code="WAL")
    return home, away


def make_fixture_lopsided():
    """Scotland v Fiji - the one-sided matchup from the prior test."""
    home = auto_draft_team("Scotland", _pool("SCO"), short_code="SCO")
    away = auto_draft_team("Fiji", _pool("FIJ"), short_code="FIJ")
    return home, away


# ------------------------- Old Engine: baseline + paired test -------------

def measure_typical_condition(home, away, n=20, seed_start=9000):
    """Average/min final condition across all starters, home side, over n
    independent full matches - the real "how fatigued does a typical player
    actually get" baseline."""
    finals = []
    for i in range(n):
        eng = MatchEngine(home, away, seed=seed_start + i)
        eng.run()
        for slot in eng._active[home.name].values():
            finals.append(eng.condition_for(slot.player))
    return statistics.mean(finals), min(finals)


def on_checkpoint_force_sub(engine, minute, team):
    starters = engine._active[team.name]
    if not starters:
        return
    tired_pos, tired_slot = min(starters.items(), key=lambda kv: engine.condition_for(kv[1].player))
    engine.apply_substitution(team, tired_pos)


def paired_test_old(home, away, n=250, checkpoint_minute=65, seed_start=0):
    """Same-seed A/B: control = untouched full match; treatment = force a
    substitution for the most-fatigued home starter at `checkpoint_minute`.
    Returns (mean_diff, se, t_stat, control_margins, treat_margins)."""
    diffs = []
    for i in range(n):
        seed = seed_start + i
        control = MatchEngine(home, away, seed=seed).run()
        control_margin = control.score_home - control.score_away

        treat_eng = MatchEngine(home, away, seed=seed)
        result = treat_eng.run_interactive(
            [checkpoint_minute], lambda e, m: on_checkpoint_force_sub(e, m, home)
        )
        treat_margin = result.score_home - result.score_away
        diffs.append(treat_margin - control_margin)

    mean_diff = statistics.mean(diffs)
    se = statistics.pstdev(diffs) / (len(diffs) ** 0.5) if len(diffs) > 1 else float("nan")
    t_stat = mean_diff / se if se else float("nan")
    return mean_diff, se, t_stat


def run_old_sweep():
    print("=== OLD ENGINE ===")
    close = make_fixture_close()
    lopsided = make_fixture_lopsided()

    print("\n-- Baseline: typical final condition today (STAMINA_MIN_FACTOR="
          f"{me.STAMINA_MIN_FACTOR}, STAMINA_DECAY_PER_MINUTE={me.STAMINA_DECAY_PER_MINUTE}) --")
    for label, (home, away) in [("Italy v Wales", close), ("Scotland v Fiji", lopsided)]:
        mean_c, min_c = measure_typical_condition(home, away)
        print(f"  {label}: mean final condition={mean_c:.1f}, min={min_c:.1f}")

    candidates = [
        ("baseline (current)", me.STAMINA_MIN_FACTOR, me.STAMINA_DECAY_PER_MINUTE),
        ("deeper floor", 0.55, me.STAMINA_DECAY_PER_MINUTE),
        ("faster decay", me.STAMINA_MIN_FACTOR, 0.80),
        ("both, moderate", 0.6, 0.68),
    ]
    orig_floor, orig_decay = me.STAMINA_MIN_FACTOR, me.STAMINA_DECAY_PER_MINUTE
    results = []
    try:
        for name, floor, decay in candidates:
            me.STAMINA_MIN_FACTOR = floor
            me.STAMINA_DECAY_PER_MINUTE = decay
            print(f"\n-- Candidate: {name} (floor={floor}, decay/min={decay}) --")
            mean_c, min_c = measure_typical_condition(close[0], close[1])
            print(f"  typical final condition (ITA v WAL): mean={mean_c:.1f}, min={min_c:.1f}")
            t0 = time.perf_counter()
            mean_diff, se, t_stat = paired_test_old(*close, n=250)
            elapsed = time.perf_counter() - t0
            sig = "SIGNIFICANT" if abs(t_stat) >= 1.96 else "within noise"
            print(f"  paired sub test (ITA v WAL, n=250): mean_diff={mean_diff:+.2f}pt, "
                  f"SE={se:.2f}, t={t_stat:.2f} -> {sig} ({elapsed:.1f}s)")
            results.append((name, floor, decay, mean_c, mean_diff, se, t_stat))
    finally:
        me.STAMINA_MIN_FACTOR, me.STAMINA_DECAY_PER_MINUTE = orig_floor, orig_decay

    print("\n=== OLD ENGINE SWEEP SUMMARY ===")
    for name, floor, decay, mean_c, mean_diff, se, t_stat in results:
        print(f"  {name:20s} floor={floor:.2f} decay={decay:.2f} typical_cond={mean_c:5.1f} "
              f"diff={mean_diff:+6.2f} SE={se:5.2f} t={t_stat:5.2f}")
    return results


# ------------------------- Spatial Engine: baseline + paired test ---------

FULL_MATCH_SECONDS = 4800.0
CHECKPOINT_SECONDS = 65 * 60.0  # minute 65, same as Old Engine's checkpoint


def _run_spatial_to(sim, until_seconds):
    ticks = int(round((until_seconds - sim.state.clock_seconds) / SIM_DT))
    for _ in range(max(0, ticks)):
        sim.step()


def measure_typical_stamina_spatial(home, away, n=5, seed_start=9000):
    finals = []
    for i in range(n):
        sim = SpatialSimulation(home, away, seed=seed_start + i)
        _run_spatial_to(sim, FULL_MATCH_SECONDS)
        for agent in sim.state.active_agents_for("home"):
            finals.append(agent.stamina)
    return statistics.mean(finals), min(finals)


def force_sub_spatial(sim, team_side="home"):
    active = sim.state.active_agents_for(team_side)
    bench = sim._bench[team_side]
    if not active or not bench:
        return False
    tired = min(active, key=lambda a: a.stamina)
    if sim.state.ball.carrier is tired:
        return False
    replacement = max(bench, key=lambda p: p.rating_at(tired.position))
    bench.remove(replacement)
    sim._subs_used[team_side] += 1
    sim._start_substitution_animation(team_side, tired, replacement, reason="forced_test")
    return True


def paired_test_spatial(home, away, n=12, checkpoint_s=CHECKPOINT_SECONDS, seed_start=0):
    diffs = []
    for i in range(n):
        seed = seed_start + i
        control = SpatialSimulation(home, away, seed=seed)
        _run_spatial_to(control, FULL_MATCH_SECONDS)
        control_margin = control.state.score_home - control.state.score_away

        treat = SpatialSimulation(home, away, seed=seed)
        _run_spatial_to(treat, checkpoint_s)
        force_sub_spatial(treat, "home")
        _run_spatial_to(treat, FULL_MATCH_SECONDS)
        treat_margin = treat.state.score_home - treat.state.score_away

        diffs.append(treat_margin - control_margin)

    mean_diff = statistics.mean(diffs)
    se = statistics.pstdev(diffs) / (len(diffs) ** 0.5) if len(diffs) > 1 else float("nan")
    t_stat = mean_diff / se if se else float("nan")
    return mean_diff, se, t_stat


def run_spatial_sweep(n=12):
    print("\n=== SPATIAL ENGINE ===")
    close = make_fixture_close()

    print(f"\n-- Baseline: typical final stamina today (floor={pa.STAMINA_SPEED_FLOOR_FACTOR}, "
          f"depletion/m={spsim.STAMINA_DEPLETION_PER_METRE}) --")
    mean_s, min_s = measure_typical_stamina_spatial(*close)
    print(f"  Italy v Wales: mean final stamina={mean_s:.1f}, min={min_s:.1f}")

    candidates = [
        ("baseline (current)", pa.STAMINA_SPEED_FLOOR_FACTOR, spsim.STAMINA_DEPLETION_PER_METRE),
        ("deeper floor", 0.5, spsim.STAMINA_DEPLETION_PER_METRE),
        ("faster depletion", pa.STAMINA_SPEED_FLOOR_FACTOR, 0.05),
        ("both, moderate", 0.6, 0.042),
    ]
    orig_floor = pa.STAMINA_SPEED_FLOOR_FACTOR
    orig_span = pa.STAMINA_SPEED_FACTOR_SPAN
    orig_deplete = spsim.STAMINA_DEPLETION_PER_METRE
    results = []
    try:
        for name, floor, deplete in candidates:
            pa.STAMINA_SPEED_FLOOR_FACTOR = floor
            pa.STAMINA_SPEED_FACTOR_SPAN = 1.0 - floor
            spsim.STAMINA_DEPLETION_PER_METRE = deplete
            print(f"\n-- Candidate: {name} (floor={floor}, depletion/m={deplete}) --")
            mean_s, min_s = measure_typical_stamina_spatial(*close, n=5)
            print(f"  typical final stamina (ITA v WAL): mean={mean_s:.1f}, min={min_s:.1f}")
            t0 = time.perf_counter()
            mean_diff, se, t_stat = paired_test_spatial(*close, n=n)
            elapsed = time.perf_counter() - t0
            sig = "SIGNIFICANT" if abs(t_stat) >= 1.5 else "within noise"
            print(f"  paired sub test (ITA v WAL, n={n}): mean_diff={mean_diff:+.2f}pt, "
                  f"SE={se:.2f}, t={t_stat:.2f} -> {sig} ({elapsed:.1f}s)")
            results.append((name, floor, deplete, mean_s, mean_diff, se, t_stat))
    finally:
        pa.STAMINA_SPEED_FLOOR_FACTOR = orig_floor
        pa.STAMINA_SPEED_FACTOR_SPAN = orig_span
        spsim.STAMINA_DEPLETION_PER_METRE = orig_deplete

    print("\n=== SPATIAL ENGINE SWEEP SUMMARY ===")
    for name, floor, deplete, mean_s, mean_diff, se, t_stat in results:
        print(f"  {name:20s} floor={floor:.2f} deplete={deplete:.3f} typical_stamina={mean_s:5.1f} "
              f"diff={mean_diff:+6.2f} SE={se:5.2f} t={t_stat:5.2f}")
    return results


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "old"
    if mode in ("old", "both"):
        run_old_sweep()
    if mode in ("spatial", "both"):
        run_spatial_sweep()
