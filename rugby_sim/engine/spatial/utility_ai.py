"""Hybrid utility + FSM decision layer - Phase 2.

Each tick, `update_decisions(state)` looks at the whole match state once and
assigns every agent a `PlayerState` + movement target. This is intentionally
NOT per-agent-isolated: "who is the nearest defender to the carrier" is a
global question, so the simplest correct place to answer it is here, once
per tick, rather than having 30 agents each separately scan the other 29.

Scope: this module still only picks INTENT (what an agent is trying to do and
where it's heading) - it does not itself resolve passes or tackles. As of
Phase 3, `simulation.py` DOES mechanically resolve what happens once an agent
reaches TACKLING state (see `tackling.py`) or a carrier decides to pass (see
`passing.py`); rucks/scrums/lineouts/kicking remain unresolved (Phase 4/5).
"""

from __future__ import annotations

import math
import random
from typing import Optional

from rugby_sim.models.position import FORWARDS, Position

from .constants import AWAY_TRY_LINE_X, FIELD_Y_MAX, FIELD_Y_MIN, HOME_TRY_LINE_X
from .match_state import SpatialMatchState
from .player_agent import PlayerAgent
from .player_states import PlayerState
from .spatial_awareness import decision_quality

# Phase 8 calibration: neither a shortened post-ruck immunity window nor a
# widened press-trigger/tackle-contact range meaningfully moved a 107-120-
# tries/match full-match baseline (a widened tackle range drastically
# OVERCORRECTED instead - 700+ rucks/match, single-digit scores - since exit
# receivers often start within range of an already-onside defender). Both
# reverted to their original values; the real fix was the tackle outcome
# math itself (see `tackling.py`'s new `TACKLE_DEFENDER_BIAS`), which had no
# baseline bias toward the defender at all.
TACKLE_RANGE_M = 1.5
# Phase 8 deep calibration R5: reduced from 25.0 after the separation-
# exclusion fix (below) let a presser genuinely close distance for the first
# time - at 25m, a presser started chasing to intercept 2m ahead of the
# carrier on almost every single phase of play from the moment possession
# changed, producing near-certain contact every phase (826-849 tackle
# attempts/match, 615-667 rucks/match over 80 minutes - both drastically
# above real rugby's ~130-160/~130-200). A real defensive line only actively
# closes down a carrier at a realistic engagement distance, not from 25m out
# on every single carry; beyond this range a defender still DRIFTS to hold
# the line (see the else branch below), it just doesn't commit to an active
# chase/intercept until genuinely close.
PRESS_TRIGGER_RANGE_M = 10.0  # defenders beyond this just hold the defensive line
# Phase 8 deep calibration R3: how many of the closest defenders actively
# press the carrier (was hard-coded to exactly 1) - see the note in
# `update_decisions` for why a single presser produced an unrealistically
# pass-heavy, contact-light match.
# Phase 8 deep calibration R5: reverted to 1 after the separation-exclusion
# bug fix in simulation.py's `_move_agent` (PRESSING pairs are now genuinely
# allowed to close distance, unlike before) - with that fix in place, 2
# simultaneous pressers closing unopposed produced near-certain contact on
# almost every phase (864 tackle attempts/match, 654-692 rucks/match, tries
# collapsed to 0-1/match) - a new overcorrection in the opposite direction.
# A single presser closing correctly (post-fix) already produces a realistic
# contact rate; see the R5 entry in SPATIOTEMPORAL.md for the full before/
# after numbers across both the separation fix and this revert.
PRESSING_DEFENDER_COUNT = 1

# Phase 8 deep calibration R6: replaces the binary "within TACKLE_RANGE_M ->
# guaranteed contact attempt every tick" trigger (R5's genuine separation-
# force fix let pressers finally close into this range reliably, which then
# made contact near-certain on almost every phase - 770-864 tackle attempts/
# match, 602-692 rucks/match over 80 minutes, vs real rugby's ~130-160/~130-
# 200). Being within range is now necessary but not sufficient: a genuine
# contact attempt is a probabilistic decision, re-rolled roughly once per
# CONTACT_DECISION_INTERVAL_S (not every tick, to avoid the tick-compounding
# trap already fixed once for Phase 6.9's open-lane pass chance and once for
# Phase 8 R3's pass-decision cadence), scaled by real, already-existing
# attributes/state: closing speed (effective_max_speed_ms(), fatigue-scaled),
# defender tackling/strength vs. carrier agility/footwork (the same skill
# axis `_carrier_evasion_offset` already uses), and defender stamina (a
# gassed defender commits to contact less reliably than a fresh one). A
# failed roll does NOT reset the chase - the defender stays PRESSING and
# re-rolls next interval, so a near-miss plausibly lets the carrier exploit
# the gap (pass, keep running) before the next attempt, rather than either
# never closing (the pre-R5 bug) or an instant guaranteed tackle the moment
# proximity is reached (R5's overcorrection).
CONTACT_DECISION_INTERVAL_S = 0.2
CONTACT_BASE_CHANCE = 0.65  # baseline chance per decision when squarely in contact range at even attributes/speed
# Phase 6.9 (C): non-involved backs widen their support slot toward a
# genuine overlap side (more width where the numbers favour attack) and tuck
# in slightly on the side with no advantage, instead of a fixed width
# regardless of the actual situation - a small, cheap step toward real
# attacking shape rather than every back holding an identical lane width.
OVERLAP_WIDEN_FACTOR = 1.35
OVERLAP_NARROW_FACTOR = 0.8

# Live feedback (2026-12): `LANE_OFFSET_BY_POSITION` (player_agent.py) is the
# SAME absolute per-position map used by both sides - a defending Left Wing's
# `lane_offset` is numerically identical to the attacking Left Wing's. Since
# a DRIFTING defender's target was `_fold_lane_y(carrier.y, agent.lane_offset)`
# with no further adjustment, every attacking channel was covered by its
# exact positional counterpart at the same width every tick: a rigid 1:1
# "shadow mark" rather than a coordinated line with real gaps, regardless of
# the actual attacking shape or numbers on each side. This is a real,
# user-reported bug ("rakip takımı bir gölge tutuyor gibi boş yerden
# geçemiyor"), not a tuning nit - a defensive line should hold a shape
# relative to itself and the real attacking numbers, not individually chase
# each attacker's absolute identity. Two independent, additive corrections:
# (1) compress the defending line's width below the attack's (a slightly
# conservative real defensive width always leaves a sliver of touchline
# space the outermost defender doesn't fully cover - DEFENSIVE_LANE_COMPRESSION
# keeps this bounded and real, not an invented "gap generator"), and
# (2) make the line direction-aware of the SAME `overlap` signal already fed
# to attackers (`spatial_awareness.overlap_side`) - the defending line should
# shade toward the side with more attacking numbers, which mechanically
# thins out the side WITHOUT the overlap, same as a real defence choosing to
# cover numbers rather than splitting evenly regardless of the situation.
DEFENSIVE_LANE_COMPRESSION = 0.85
DEFENSIVE_OVERLAP_SHIFT_M = 3.0

# Coordinated defensive line-speed, added in a recent calibration round.
# Before this, every DRIFTING defender's `hold_depth` was a pure function of
# `defensive_style`/`clock_seconds` only - already identical across all of
# them in a given tick (no per-agent divergence), but static regardless of
# what the team's single presser (PRESSING_DEFENDER_COUNT=1) was actually
# doing. A real defensive line doesn't just hold a fixed depth - the whole
# line steps up together as its presser closes down the carrier ("line
# speed"), then settles back once the presser disengages. `line_advance_m`
# is computed ONCE per team per tick in `update_decisions` (how close the
# team's own presser currently is to the carrier, 0 beyond
# LINE_SPEED_TRIGGER_RANGE_M, scaling up to LINE_SPEED_ADVANCE_MAX_M at
# point-blank) and passed into every defender's `_decide_defender` call
# uniformly - this is the "shared signal", not a per-agent roll. It only
# nudges `hold_depth` (a DRIFTING target), never `PRESS_TRIGGER_RANGE_M` or
# `_contact_engagement_chance()`, so actual tackle-outcome math is untouched.
LINE_SPEED_ADVANCE_MAX_M = 1.5
LINE_SPEED_TRIGGER_RANGE_M = 6.0


def _line_advance_m(nearest_defender_to_carrier: Optional[PlayerAgent], carrier: Optional[PlayerAgent]) -> float:
    if nearest_defender_to_carrier is None or carrier is None:
        return 0.0
    dist = _distance(nearest_defender_to_carrier, carrier)
    if dist >= LINE_SPEED_TRIGGER_RANGE_M:
        return 0.0
    closeness = 1.0 - (dist / LINE_SPEED_TRIGGER_RANGE_M)
    return closeness * LINE_SPEED_ADVANCE_MAX_M


def _fold_lane_y(base_y: float, offset: float, margin: float = 2.0) -> float:
    """Same corner-touchline fix as `simulation.py`'s `_fold_lane_y`: reflect
    a lane offset inward off the touchline instead of letting several agents'
    targets all clamp flat onto the same boundary y near a corner."""
    y = base_y + offset
    if y < FIELD_Y_MIN + margin:
        y = FIELD_Y_MIN + margin + (FIELD_Y_MIN + margin - y)
    elif y > FIELD_Y_MAX - margin:
        y = FIELD_Y_MAX - margin - (y - (FIELD_Y_MAX - margin))
    return max(FIELD_Y_MIN + margin, min(FIELD_Y_MAX - margin, y))


def _distance(a: PlayerAgent, b: PlayerAgent) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _attack_direction(team_side: str) -> int:
    """+1 if this side attacks toward +x (home), -1 if toward -x (away)."""
    return 1 if team_side == "home" else -1


def _opposing_try_line_x(team_side: str) -> float:
    return AWAY_TRY_LINE_X if team_side == "home" else HOME_TRY_LINE_X


def update_decisions(
    state: SpatialMatchState, overlap: int = 0, rng: Optional[random.Random] = None, stances: Optional[dict] = None
) -> None:
    """`overlap`/`rng` (Phase 6.9): a genuine numerical-advantage side (see
    `spatial_awareness.overlap_side`), already computed once by the caller,
    and the simulation's own seeded RNG - used to bias non-involved backs'
    support width toward real space (see `_decide_attacker`).

    `stances` (Phase 7): `{"home": TacticalStance, "away": TacticalStance}` -
    `attack_shape` scales backline width (forward_heavy narrows it, backs_heavy
    widens it) and `defensive_style` scales how aggressively the closest
    defender presses vs. holds depth (blitz presses from further out and sits
    shallower, drift presses from closer in and sits deeper). Missing/None
    falls back to the neutral `default_stance()` shape (unchanged behaviour)."""
    attacking_side = state.attacking_team
    if attacking_side is None:
        # No established possession yet (e.g. pre-kickoff) - nothing to react
        # to; agents just hold position. Real kickoff/possession mechanics
        # are a later-phase concern.
        for agent in state.agents:
            agent.state = PlayerState.HOLDING_POSITION
            agent.target = agent.pos()
        return

    defending_side = "away" if attacking_side == "home" else "home"
    carrier = state.ball.carrier

    attackers = state.active_agents_for(attacking_side)
    defenders = state.active_agents_for(defending_side)

    stances = stances or {}
    attack_shape = getattr(stances.get(attacking_side), "attack_shape", 0.0)
    defensive_style = getattr(stances.get(defending_side), "defensive_style", 0.0)

    # Phase 8 deep calibration R5: the pursuit-equilibrium fix (separation no
    # longer opposes a PRESSING defender closing on the carrier - see
    # simulation.py's `_move_agent`) exposed a second, structural problem: a
    # CARRYING agent ran a perfectly straight line with zero evasive
    # steering, so once a presser with comparable/better speed closed in,
    # capture became near-certain within a couple of ticks regardless of
    # attribute differences - contact on almost every single phase (770-850
    # tackle attempts/match, 615-670 rucks/match over 80 minutes, both far
    # above real rugby's ~130-160/~130-200) with almost no passing happening
    # first (passes:rucks fell below 1:1, when real phases typically see 2-4
    # passes before a breakdown). Reducing `PRESS_TRIGGER_RANGE_M` (25->10)
    # and reverting `PRESSING_DEFENDER_COUNT` (2->1) barely moved this,
    # confirming the real lever isn't engagement range/defender count but the
    # carrier's total lack of evasion. Nearest-defender distance is computed
    # once per tick here (not per-agent) and passed to `_decide_attacker`
    # only for use on the carrier.
    nearest_defender_to_carrier = None
    if carrier is not None and defenders:
        nearest_defender_to_carrier = min(defenders, key=lambda d: _distance(d, carrier))

    for agent in attackers:
        _decide_attacker(
            agent,
            carrier,
            attacking_side,
            overlap=overlap,
            rng=rng,
            attack_shape=attack_shape,
            nearest_defender=nearest_defender_to_carrier,
        )

    # Phase 8 deep calibration R3: previously only the SINGLE closest defender
    # ever actively pressed the carrier - 13-14 of 15 defenders held a passive
    # line no matter how close they were. Combined with a pressured carrier's
    # ability to pass away from that one presser, this made genuine contact
    # (a tackle attempt) rare relative to how often the ball changed hands via
    # pass (~16:1 pass:tackle ratio observed in a full-match calibration run -
    # real rugby's own ratio is closer to 1:1-2:1). A single marker per
    # attacker is also not how a real defensive line behaves near the ball -
    # the two or three nearest defenders genuinely close down a carrier, not
    # just one. Pressing is now the N closest defenders (bounded by how many
    # are actually within the (style-scaled) trigger range), not a hard-coded
    # single agent - this is a genuine defensive-engagement model change, not
    # a tuned constant.
    pressing_ids = set()
    nearest_defender_to_carrier_for_line_speed = None
    if carrier is not None and defenders:
        by_distance = sorted(defenders, key=lambda d: _distance(d, carrier))
        pressing_ids = {id(d) for d in by_distance[:PRESSING_DEFENDER_COUNT]}
        nearest_defender_to_carrier_for_line_speed = by_distance[0]

    # Coordinated line-speed: one shared value per team per tick, not a
    # per-agent roll - see
    # `_line_advance_m`'s docstring above.
    line_advance_m = _line_advance_m(nearest_defender_to_carrier_for_line_speed, carrier)

    attack_direction = _attack_direction(attacking_side)
    for agent in defenders:
        is_pressing_candidate = id(agent) in pressing_ids
        _decide_defender(
            agent,
            carrier,
            defending_side,
            is_pressing_candidate,
            attack_direction,
            defensive_style=defensive_style,
            clock_seconds=state.clock_seconds,
            rng=rng,
            overlap=overlap,
            line_advance_m=line_advance_m,
        )


ENGAGEMENT_EVASION_RANGE_M = 7.0


def _carrier_evasion_offset(agent: PlayerAgent, nearest_defender: Optional[PlayerAgent], rng: Optional[random.Random]) -> float:
    """Phase 8 deep calibration R5: a lateral jink the carrier adds to its
    straight-line target when a defender is genuinely closing in, scaled by
    the carrier's own `agility`/`footwork` against the defender's `tackling`
    (real attributes, no new ones invented). Without this, `agent.target`
    was a perfectly straight line regardless of pressure - once a presser
    could actually close distance (the separation-exclusion fix above), a
    carrier with zero evasive behaviour was captured almost immediately on
    nearly every phase (see `update_decisions`'s note for the full numbers).
    Returns 0.0 (no jink) when no defender is close enough to matter, or no
    `rng` was supplied (keeps this fully optional/backward-compatible)."""
    if nearest_defender is None or rng is None:
        return 0.0
    dist = _distance(agent, nearest_defender)
    if dist > ENGAGEMENT_EVASION_RANGE_M or dist < 1e-6:
        return 0.0
    evasion = (agent.player.attributes.agility + agent.player.attributes.footwork) / 2.0
    contain = nearest_defender.player.attributes.tackling
    # [-1, 1]-ish differential, positive favours the carrier evading.
    skill_edge = (evasion - contain) / 60.0
    closeness = 1.0 - (dist / ENGAGEMENT_EVASION_RANGE_M)  # 0 far .. 1 adjacent
    # Direction: step laterally AWAY from the defender's side of the carrier.
    side = 1.0 if agent.y >= nearest_defender.y else -1.0
    magnitude = max(0.0, 2.0 + skill_edge * 4.0) * closeness
    # A little noise so this isn't perfectly deterministic jink-every-tick.
    magnitude *= 0.6 + rng.random() * 0.8
    return side * magnitude


DECOY_SHIFT_MAX_M = 2.5
DECOY_SHIFT_RANGE_M = 15.0


def _decoy_bias(agent_lane_y: float, presser: Optional[PlayerAgent]) -> float:
    """A cheap approximation of a decoy/support run, without a new attacker
    role or any change to the
    defender's own decision logic. A `SUPPORTING`/`RUNNING_LINE` attacker's
    lane target shifts toward whichever defender is pressing the carrier
    hardest (the single nearest defender - `_decide_defender`'s own PRESSING
    branch already only engages the one closest defender, so this is the
    same agent that branch would be chasing the carrier with).

    This does not add any defender-side "react to nearby attackers" logic -
    that would be a bigger new-AI-role rewrite, only worth trying if this
    cheaper approach proves too subtle in practice.
    Instead it relies on an existing mechanism: `simulation.py`'s cross-team
    separation force (tightened in Phase 8 R5) already pushes apart any two
    opposing agents that get close to each other. By nudging a support
    runner's own target INTO the gap between the presser and the carrier,
    that runner's body becomes a real, physical obstacle the presser's
    separation force has to react to - genuinely slowing/deflecting the
    presser's closing line on the carrier, not just a cosmetic position
    change. Only the runner(s) whose own lane is already closest to the
    presser's lane shift meaningfully (a distance-scaled falloff, capped at
    `DECOY_SHIFT_MAX_M`) - a back on the far side of the pitch is barely
    nudged, so this doesn't collapse the whole backline onto one spot."""
    if presser is None:
        return 0.0
    gap = presser.y - agent_lane_y
    if abs(gap) < 1e-6:
        return 0.0
    weight = max(0.0, 1.0 - abs(gap) / DECOY_SHIFT_RANGE_M)
    if weight <= 0.0:
        return 0.0
    shift = gap * 0.3 * weight
    return max(-DECOY_SHIFT_MAX_M, min(DECOY_SHIFT_MAX_M, shift))


def _decide_attacker(
    agent: PlayerAgent,
    carrier: Optional[PlayerAgent],
    attacking_side: str,
    overlap: int = 0,
    rng: Optional[random.Random] = None,
    attack_shape: float = 0.0,
    nearest_defender: Optional[PlayerAgent] = None,
) -> None:
    direction = _attack_direction(attacking_side)
    try_line_x = _opposing_try_line_x(attacking_side)

    if carrier is not None and agent is carrier:
        agent.state = PlayerState.CARRYING
        # Simple straight-upfield intent - real line-running/evasion/passing
        # decisions are Phase 3+ (once passing/tackling mechanics exist, a
        # carrier's utility should weigh contact risk vs. space, not just
        # run straight at the line).
        #
        # Target y is anchored ONCE (not re-read from `agent.y` every tick -
        # see `carry_anchor_y`'s docstring in player_agent.py) so small
        # separation-force nudges get corrected back toward a straight line
        # instead of compounding into a long drift toward a corner near the
        # try line.
        if agent.carry_anchor_y is None:
            agent.carry_anchor_y = agent.y

        if agent.post_ruck_distribute_ticks > 0:
            # Phase 4.5: for a short window right after winning/retaining the
            # ball at a ruck, favor lateral+backward movement toward the open
            # side (like a scrum-half distributing off the back of a ruck)
            # instead of driving straight back into the point of contact -
            # that straight-out behaviour ran directly into a still-stacked
            # defensive line with no space to use. `simulation.py` re-anchors
            # `carry_anchor_y` to wherever this window ends, so the straight
            # advance that resumes afterward starts from the new, wider spot.
            agent.state = PlayerState.SUPPORTING
            # Phase 8 calibration fix: this lateral nudge re-anchors
            # `carry_anchor_y` (see simulation.py's post-ruck-distribute-tick
            # handling) every single time the ball is recycled through a
            # ruck. With no bound, several consecutive rucks recycling toward
            # the SAME open side (a common, realistic occurrence - a stacked
            # defence doesn't re-balance instantly) could walk the carry
            # anchor 10m closer to a touchline each cycle, crossing the
            # entire ~70m pitch width in well under 10 phases - this was the
            # single largest driver of a wildly unrealistic full-match
            # lineout count (~400/match vs real rugby's ~15-25) found during
            # Phase 8's full-length calibration runs. Clamping the target
            # within a safety margin of each touchline stops the drift from
            # ever actually reaching the edge on its own, while still letting
            # genuine wide-channel attacking width develop over 1-2 phases.
            target_y = agent.y + agent.post_ruck_open_side * 10.0
            target_y = max(FIELD_Y_MIN + 8.0, min(FIELD_Y_MAX - 8.0, target_y))
            agent.target = (agent.x - direction * 3.0, target_y)
            return

        jink = _carrier_evasion_offset(agent, nearest_defender, rng)
        agent.target = (try_line_x, _fold_lane_y(agent.carry_anchor_y, jink))
        return

    if carrier is None:
        agent.state = PlayerState.HOLDING_POSITION
        agent.target = agent.pos()
        return

    offset_behind = 5.0  # metres onside/behind the ball, a crude support-line gap
    # Each position has its own fixed, individually-unique `lane_offset`
    # (width) and `depth_offset` (distance along the direction of play) -
    # using both (instead of everyone sharing `carrier.y`/a binary +-8 split,
    # and instead of a single shared x) gives every agent its own distinct
    # support slot on BOTH axes, so forwards/backs fan out across width AND
    # depth instead of converging onto one point or stacking into a column.
    #
    # Both branches subtract along the attack direction (stay BEHIND the
    # carrier), never add - a support runner's target must never get ahead
    # of the ball carrier along the attacking direction (that's offside-like
    # positioning in real rugby and, mechanically, previously let several
    # backs sprint past the carrier to the try line and freeze there instead
    # of holding a support line).
    if agent.position in FORWARDS:
        agent.state = PlayerState.SUPPORTING
        lane_y = _fold_lane_y(carrier.y, agent.lane_offset * 0.5)
        lane_y += _decoy_bias(lane_y, nearest_defender)
        agent.target = (
            carrier.x - direction * (offset_behind + agent.depth_offset),
            lane_y,
        )
    else:
        agent.state = PlayerState.RUNNING_LINE
        # Phase 6.9 (C/D): when a genuine overlap exists, backs on that side
        # widen their support slot (real width where the numbers favour
        # attack) and backs on the non-advantaged side tuck in slightly,
        # instead of every back holding an identical lane width regardless
        # of the situation. Gated per-agent by `decision_quality` (their own
        # `game_intelligence`) via the shared seeded RNG, so a sharper player
        # reads/acts on the overlap more often than a less perceptive one -
        # not a hard skill gate, just a recognition-probability one.
        # Phase 7: `attack_shape` scales backline width before the overlap
        # adjustment below - "forward_heavy" (+1) narrows it toward a tighter,
        # pod-based shape (down to 70% width at +1), "backs_heavy" (-1) widens
        # it (up to 130% at -1), "balanced"/unset (0.0) leaves width unchanged.
        lane = agent.lane_offset * (1.0 - attack_shape * 0.3)
        if overlap != 0 and rng is not None:
            side_sign = 1 if lane >= 0 else -1
            if rng.random() < decision_quality(agent):
                narrow_factor = OVERLAP_NARROW_FACTOR
                if agent.position in (Position.LEFT_WING, Position.RIGHT_WING):
                    # Added in the recent rules-compliance pass: a real winger's instinct is to
                    # hold the touchline and stretch the defence even on the
                    # non-advantaged side, not tuck in as readily as an
                    # inside back would - applies the same OVERLAP_NARROW
                    # tuck-in but roughly half as strongly for wings only.
                    narrow_factor = 1.0 - (1.0 - OVERLAP_NARROW_FACTOR) * 0.5
                lane *= OVERLAP_WIDEN_FACTOR if side_sign == overlap else narrow_factor
        lane_y = _fold_lane_y(carrier.y, lane)
        lane_y += _decoy_bias(lane_y, nearest_defender)
        agent.target = (
            carrier.x - direction * (offset_behind + agent.depth_offset),
            lane_y,
        )


def _contact_engagement_chance(defender: PlayerAgent, carrier: PlayerAgent) -> float:
    """Phase 8 deep calibration R6: probability a defender within contact
    range actually commits to a tackle attempt on this decision, instead of
    the old guaranteed-every-tick trigger. All inputs are real, already-
    established attributes/state - no new ones invented."""
    closing_speed_edge = defender.effective_max_speed_ms() - carrier.effective_max_speed_ms()
    speed_term = max(-0.2, min(0.2, closing_speed_edge / 10.0 * 0.2))

    contain = (defender.player.attributes.tackling + defender.player.attributes.strength) / 2.0
    evasion = (carrier.player.attributes.agility + carrier.player.attributes.footwork) / 2.0
    skill_term = max(-0.3, min(0.3, (contain - evasion) / 100.0 * 0.3))

    stamina_term = max(-0.15, min(0.15, (defender.stamina - 50.0) / 100.0 * 0.3))

    chance = CONTACT_BASE_CHANCE + speed_term + skill_term + stamina_term
    return max(0.1, min(0.9, chance))


def _decide_defender(
    agent: PlayerAgent,
    carrier: Optional[PlayerAgent],
    defending_side: str,
    is_closest: bool,
    attack_direction: int,
    defensive_style: float = 0.0,
    clock_seconds: float = 0.0,
    rng: Optional[random.Random] = None,
    overlap: int = 0,
    line_advance_m: float = 0.0,
) -> None:
    if carrier is None:
        agent.state = PlayerState.HOLDING_POSITION
        agent.target = agent.pos()
        return

    dist_to_carrier = _distance(agent, carrier)

    # Phase 3 placeholder: a carrier just recycled from a resolved ruck is
    # briefly immune from a new tackle resolution (see `post_ruck_immunity_ticks`
    # docstring) - defenders still press toward it, but don't lock into
    # TACKLING (which `simulation.py` resolves) until that immunity lapses.
    if dist_to_carrier <= TACKLE_RANGE_M and carrier.post_ruck_immunity_ticks == 0:
        due = agent.contact_decision_at is None or (clock_seconds - agent.contact_decision_at) >= CONTACT_DECISION_INTERVAL_S
        if due:
            agent.contact_decision_at = clock_seconds
            roll = rng.random() if rng is not None else 0.0
            if rng is None or roll < _contact_engagement_chance(agent, carrier):
                agent.state = PlayerState.TACKLING  # intent only - no resolution in Phase 2
                agent.target = carrier.pos()
                return
        # Still within range but the decision hasn't come up yet (or just
        # failed its roll) - keep closing like a normal press, don't lock
        # into TACKLING, so simulation.py's tackle-resolution check (which
        # only fires on PlayerState.TACKLING) correctly doesn't trigger.
        agent.state = PlayerState.PRESSING
        agent.target = carrier.pos()
        return

    # Phase 7: `defensive_style` scales both how far out the closest defender
    # starts pressing ("blitz", +1, presses from further away) and how deep
    # the rest of the line sits when not pressing ("blitz" sits shallower,
    # "drift", -1, sits deeper off its own try line) - mirrors the real
    # trade-off `match_engine.py`'s own blitz/drift axis represents (more
    # aggressive line speed vs. more cover in behind).
    press_trigger_range = PRESS_TRIGGER_RANGE_M * (1.0 + defensive_style * 0.3)

    # Only the single closest defender actually presses the carrier; everyone
    # else drifts to hold the defensive line at the ball's width. This is a
    # simplification of a real defensive line (one marker per attacker) -
    # good enough for Phase 2's "agents move with purpose" goal, and avoids
    # the degenerate case of all 15 defenders piling onto one point.
    if dist_to_carrier <= press_trigger_range and is_closest:
        # Phase 8 deep calibration R5: aiming at the carrier's exact live
        # position EVERY tick with zero reaction delay (perfect information)
        # meant the carrier's new evasion jink (`_carrier_evasion_offset`)
        # was countered instantly, since the presser re-aimed at the jinked
        # position in the very same tick it happened - no separation was
        # ever created, so the jink alone didn't change anything measurable.
        # Smoothing the press target toward the raw carrier-relative point
        # (instead of snapping straight to it) models a realistic reaction
        # lag, letting a jink actually buy the carrier a moment of real
        # separation it can exploit (pass, keep running) before the press
        # recenters - without preventing capture altogether, since the
        # smoothed target still converges on a straight-running carrier.
        raw_target = (carrier.x + attack_direction * 2.0, carrier.y)
        if agent.state == PlayerState.PRESSING and agent.target is not None:
            lag = 0.4  # fraction of the way to the new raw target per tick
            agent.target = (
                agent.target[0] * (1.0 - lag) + raw_target[0] * lag,
                agent.target[1] * (1.0 - lag) + raw_target[1] * lag,
            )
        else:
            agent.target = raw_target
        agent.state = PlayerState.PRESSING
    else:
        agent.state = PlayerState.DRIFTING
        hold_depth = 8.0 * (1.0 - defensive_style * 0.25) - line_advance_m
        # The defensive line must continuously track the CARRIER's live
        # position (staying `hold_depth` metres between the carrier and this
        # side's own try line), not a value computed from this side's own,
        # fixed try line - the latter never moves as the carrier advances,
        # which is why the line used to lock into a static wall instead of
        # following play. `lane_offset` still spreads each defender across
        # the pitch width relative to the ball.
        #
        # Phase 8 deep-dive fix: this was `carrier.x - attack_direction *
        # hold_depth`, a sign error that put every non-pressing defender
        # BEHIND the carrier along the attacking direction (i.e. on the
        # already-beaten side, toward the attacking team's own half) instead
        # of between the carrier and this side's own try line as the comment
        # above always said was intended. With only the single closest
        # defender ever pressing (see the branch above), that left 13-14 of
        # 15 defenders holding a "line" that trailed the ball on the wrong
        # side every single tick - confirmed directly: a 120s diagnostic
        # sample found 41.8% of non-pressing-defender ticks positioned >1m
        # behind the carrier, with ZERO tackle attempts recorded in that
        # window while tries kept accumulating. `+attack_direction` now
        # correctly places the hold line ahead of the carrier, toward this
        # side's own try line, so a broken press still runs into a genuine
        # second line of defense instead of empty space to the try line.
        # Compress the held line below the attack's own full width (see
        # DEFENSIVE_LANE_COMPRESSION's docstring above) and shade the whole
        # line toward the side with more attacking numbers when a real
        # overlap exists - both break the previous exact 1:1 positional
        # mirror between an attacking channel and its defending counterpart,
        # so a real, exploitable gap can open instead of every attacker
        # always finding an identically-positioned shadow in front of them.
        defensive_lane = agent.lane_offset * DEFENSIVE_LANE_COMPRESSION
        if overlap != 0:
            defensive_lane += overlap * DEFENSIVE_OVERLAP_SHIFT_M
        agent.target = (
            carrier.x + attack_direction * hold_depth,
            _fold_lane_y(carrier.y, defensive_lane),
        )
