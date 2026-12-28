"""Fixed-timestep spatial simulation loop.

Builds a `SpatialMatchState` with all 30 agents placed in a starting
formation from two existing `Team`/`Lineup` pairs (same input contract as
`MatchEngine`, per SPATIOTEMPORAL.md PART 10's integration goal), and
exposes `step(dt)` to advance the simulation one tick.

Phase 1 built the state/loop skeleton with agents holding formation and no
decisions. Phase 2 added the utility-AI + FSM decision layer (`utility_ai.py`)
and real steering-based movement (`steering.py`) - agents pick an
action/target each tick and move toward it. Phase 3 adds the actual
mechanical resolution of two of those long-recognized-but-unresolved
intents: a pressured carrier may now actually PASS to a supporting teammate
(`passing.py`), and a defender that reaches TACKLING range now actually
resolves a tackle attempt (`tackling.py`) into "tackled" (play stops, a RUCK
placeholder phase begins - Phase 4's job to contest/resolve) or "broken
tackle" (play continues, that defender briefly can't re-attempt). Rucks
beyond this placeholder, scrums/lineouts/mauls/kicking, and full law
compliance remain out of scope (Phases 4/5/6).
"""

from __future__ import annotations

import math
import random
from typing import Optional

from rugby_sim.engine.match_engine import (
    MOMENTUM_LEVELS,
    PENALTY_CHOICES,
    PLAYER_FORM_LEVELS,
    PLAYER_FORM_WEIGHTS,
)
from rugby_sim.models.position import FORWARDS, Position
from rugby_sim.models.team import Team

from . import cards, injuries, kicking, lineout, maul, passing, ruck, scoring, scrum, spatial_awareness, tackling, utility_ai
from .ball import Ball, BallFlightState
from .constants import (
    AWAY_TRY_LINE_X,
    FIELD_X_MAX,
    FIELD_X_MIN,
    FIELD_Y_MAX,
    FIELD_Y_MIN,
    HALF_TIME_SECONDS,
    HALFWAY_X,
    HOME_TRY_LINE_X,
    SIM_DT,
)
from .formations import starting_positions
from .match_state import PhaseOfPlay, SpatialMatchState
from .player_agent import PlayerAgent, bump_agent_momentum
from .player_states import PlayerState
from .referee import Referee
from .steering import arrive, heading_from_velocity, separation
from .team_tactics import build_stance, stance_dict

STAMINA_DEPLETION_PER_METRE = 0.03  # Phase 2 placeholder - real fatigue curves are Phase 8
STAMINA_REGEN_PER_SECOND_IDLE = 0.5

TACKLE_COOLDOWN_TICKS_AFTER_ATTEMPT = 10  # ~0.67s at 15Hz

# Phase 4: a ruck is now a real two-sided contest (see `ruck.py`), resolved
# after a short fixed duration (ruck speed/duration modeling itself is still
# a simplification - real variable ruck speed is a later-phase refinement).
# Phase 8 deep calibration R7: lengthened 3.0->9.0s. R1-R6 established that
# the remaining too-high ruck/tackle volume (~540-580 rucks/match, ~720-750
# tackles/match vs real rugby's ~130-200/~130-160) isn't a contact-
# probability problem - `match_engine.py`'s own drive model spends
# `drive_minutes = randint(1, 4)` REAL MINUTES per possession regardless of
# phase count, a large dead-time budget (ball-in-play vs. stoppage time)
# this engine's continuous per-tick sim had almost no equivalent of, only a
# ~2.3s immunity window. A first attempt at modeling this as a post-
# resolution "contest suppression" window (defenders present but structurally
# barred from tackling while the carrier keeps running at full pace) was
# tried and reverted - it let carriers break clean through unopposed for
# several real seconds every single phase, exploding tries to 27-46/match
# (confirmed directly: a 5-11s suppression window produced this; even a
# much shorter 2-4s window still pushed tries to ~12/match, both regressions
# against R6's hard-won 2-5/match). The genuine fix is to extend the dead
# time INSIDE the already-existing RUCK phase-of-play state instead, where
# the ball is non-live and `_step_ruck_in_progress` already holds the
# carrier/defensive shape without live contact dynamics running at all -
# this adds real dead-ball time per ruck with ZERO interaction with the
# already-balanced open-play tackle/evasion math, since nothing in that math
# runs while `phase_of_play == RUCK`. 9.0s is still a single flat constant
# (same simplification style as every other phase/fix round in this file),
# chosen as a representative average of real rugby's actual tackle-to-ball-
# available span across both quick and slow rucks (a genuinely fast ruck can
# clear in 2-3s, a slower contested one routinely takes 8-12s+) - see
# SPATIOTEMPORAL.md's R7 entry for the full before/after calibration numbers
# this produced.
# Phase 7.15 (SPATIOTEMPORAL.md): lengthened again, 11.0->15.0s. Empirical
# measurement found this engine still generates ~340 ruck/scrum/lineout/maul
# "phase" events over a full match for a single fixed matchup, vs real
# top-level rugby's own tracked ~85.5 possessions/match (Stats Perform Rugby
# World Cup data) and vs this project's own old drive-based `match_engine.py`
# producing only ~45-55 discrete events/match for the identical matchup - an
# order of magnitude more "trials" per match than either real rugby or this
# project's own calibrated abstraction. Every extra trial re-rolls the same
# skill-differential dice, so even a modest per-trial skill edge compounds
# into a far larger final margin than it would over a realistic number of
# trials (the user's own "stretching a 5-minute match out to 90 minutes"
# framing). This further lengthening is a continuation of R7's established,
# verified-safe direction (not a new mechanism) - see this phase's entry in
# SPATIOTEMPORAL.md for the before/after trial-count and score-margin
# measurements.
RUCK_PLACEHOLDER_DURATION_S = 15.0

# Phase 3 placeholder: grace period after a ruck resolves before the carrier
# can be tackled again - see `PlayerAgent.post_ruck_immunity_ticks`. Round 2
# (movement realism): lengthened from 20->34 ticks (~1.3s->2.3s) so a recycled
# carrier gets a real window to build speed and cross the gain line before
# full-pressure defending resumes, instead of being re-engaged almost
# immediately and making near-zero net progress phase after phase.
# Phase 8 calibration: shortening this (to 15 ticks) in isolation produced
# almost no change to a 107-120-tries/match full-match baseline (still
# 107-115) - the real fix was the tackle outcome math itself (see
# `tackling.py`'s new `TACKLE_DEFENDER_BIAS`). Reverted to its original
# value since the shorter window wasn't earning its keep.
POST_RUCK_IMMUNITY_TICKS = 34  # ~2.3s at 15Hz

# Phase 4 movement-realism fix: how many of the nearest teammates-of-carrier
# and nearest teammates-of-tackler actually run in and cluster at the ruck
# point while it's being contested. Not all 30 agents - a real ruck only
# involves a handful of players; everyone else holds their existing shape.
RUCK_JOINERS_PER_SIDE = 3

# Phase 4.5: how long the exit receiver off a resolved ruck favors
# lateral+backward movement before resuming a straight advance - see
# `PlayerAgent.post_ruck_distribute_ticks`.
POST_RUCK_DISTRIBUTE_TICKS = 20  # ~1.3s at 15Hz

# Phase 4.5: while a ruck is in progress, non-joining agents no longer just
# hold their last pre-ruck target (which kept everyone lined up on the same
# vertical line, the "robotic wall" the user flagged across several rounds -
# a forward pass being illegal meant nobody level with/ahead of that line
# could ever legally receive the ball). Attacking non-joiners instead drop
# back to a staggered depth behind the ruck point (using each position's own
# `depth_offset`/`lane_offset`, so the stagger varies per agent and forms a
# diagonal backline shape, not another flat line); defending non-joiners hold
# roughly level with/behind the ruck's up-field side (no real offside-line
# enforcement yet - that's still a later-phase law-compliance concern, this
# is positioning realism only).
RUCK_ATTACK_STAGGER_BASE_M = 6.0
RUCK_DEFENSE_HOLD_BASE_M = 8.0

# Phase 5: set-piece/kick durations, matching the same short-fixed-contest
# pattern established by the Phase 4 ruck placeholder - not real variable
# timing, just enough to read visually as a distinct stoppage.
# Phase 8 deep calibration R7: lengthened alongside RUCK_PLACEHOLDER_
# DURATION_S's own increase, for the same real-dead-time reason (see that
# constant's comment) - a real scrum engagement/setup and a real lineout
# throw-in both take meaningfully longer than this engine's original
# "just long enough to read as a stoppage" values.
# Phase 7.15: lengthened alongside RUCK_PLACEHOLDER_DURATION_S's own further
# increase - same "too many trials per match" rationale, see that constant's
# comment.
SCRUM_DURATION_S = 13.0
LINEOUT_DURATION_S = 10.0
# Added in the recent rules-compliance pass: real law forbids a lineout
# within 5m of a team's own try line - see `_start_lineout`.
LINEOUT_MIN_DISTANCE_FROM_TRY_LINE_M = 5.0
MAUL_DRIVE_INTERVAL_S = 1.0
MAUL_MAX_DRIVE_TICKS = 8  # absolute safety cap on total drive ticks, regardless of progress
# Added in the recent rules-compliance pass: a maul that keeps genuinely
# advancing is allowed to keep going (up to the absolute safety cap above);
# a stalled maul - no
# ground gained for this many CONSECUTIVE ticks running - is ruled a
# turnover ("held up"), independent of total ticks so far.
MAUL_STALLED_TICKS_FOR_TURNOVER = 2
KICK_FLIGHT_DURATION_S = 2.5
# Phase 5.5: once the fixed ballistic flight ends, the ball sits "loose" at
# the landing point for up to this much extra time while chasers (already
# steering toward it since `_execute_kick`) close the remaining distance -
# resolution fires the moment anyone gets within KICK_CATCH_RADIUS_M, so most
# kicks resolve well before this cap; it only bounds the rare case where
# nobody's close enough yet, instead of resolving/snapping instantly.
KICK_CATCH_RADIUS_M = 3.0
KICK_CONTEST_MAX_EXTRA_S = 4.0


MAX_SUBS_PER_TEAM = 8  # mirrors match_engine.py's MAX_SUBSTITUTIONS

# Phase 7: AI-side tactical/fatigue substitutions. This engine has no "drive"
# concept (match_engine.py's TACTICAL_SUB_WINDOW/P_TACTICAL_SUB_PER_DRIVE is
# minute-of-match + per-drive gated) - the closest recurring analogue here is
# "once per ruck resolution" (same reuse `cards.py`'s periodic card roll
# already made of this exact event). A sub is only even considered when the
# side's most fatigued active agent has actually dropped below the threshold
# (real match_engine.py has no direct fatigue gate on its tactical sub roll,
# since it only tracks team-average condition via `_team_fatigue_factor` for
# injury risk - this engine simulates individual stamina, so gating on the
# single most-tired agent is the natural equivalent).
TACTICAL_SUB_FATIGUE_THRESHOLD = 40.0
P_TACTICAL_SUB_PER_RUCK = 0.05

# Phase 7.5 / 7.19: how long the walk-off/walk-on substitution animation
# takes. Both agents are genuinely physically steered (via the existing
# `arrive()`/`_move_agent()` machinery, same as any other agent) toward the
# touchline/vacated spot, not teleported.
#
# Phase 7.19 made the walk-off route through the nearest CORNER rather than
# the nearest touchline point (per user feedback), which can be a much
# longer trip than the original ~5-35m touchline case (up to the full pitch
# diagonal from a central position) - a single FIXED duration can't cover
# both a short hop and a 60m corner trip without either looking rushed or
# cutting the agent off mid-walk before it visually arrives (a real bug an
# earlier version of this fix had: a fixed half-duration cutoff removed the
# outgoing agent from the pitch while it was still only a third of the way
# to the corner, making it vanish mid-pitch instead of exiting at the
# corner as intended). So each stage's duration is now sized to the ACTUAL
# distance that stage's agent must cover, estimated from that specific
# agent's own `effective_max_speed_ms()` scaled by `SUBSTITUTION_JOG_FACTOR`
# (deliberately a bit slower than the agent's real top speed, so the
# estimate errs toward "arrives a little early and stands for a moment"
# rather than risking a premature cutoff like the bug above), with
# `SUBSTITUTION_ANIM_DURATION_S / 2` kept only as a floor so a very short
# hop still reads as an unhurried walk rather than a snap.
SUBSTITUTION_ANIM_DURATION_S = 4.0
SUBSTITUTION_JOG_FACTOR = 0.8

# Phase 7.6: how long the scoring side's try-celebration converge/pause lasts
# before normal kickoff-restart positioning resumes. Kept short and purely
# cosmetic - no new attribute/mechanic, just a scripted movement/pause window
# AFTER the conversion has already been resolved (see `_score_try`), so the
# celebration can never interfere with `scoring.best_kicker()`'s selection
# from `active_agents_for` during the kick itself.
CELEBRATION_DURATION_S = 3.0
# Phase 7.18 (2026-12-22): was capped at 4 (scorer + 3 nearest), which the
# user found looked wrong ("whole team doesn't join the celebration") -
# raised to the full active side (15) now that celebrants WALK to the
# scorer's spot over the celebration window (Phase 7.6's gradual-target fix)
# rather than teleporting, so a full-team convergence no longer reproduces
# the original scrum-pile bug this constant was first introduced to avoid.
CELEBRATION_MAX_PLAYERS = 15

# Advantage law, added in the recent rules-compliance pass: how long the
# advantaged side gets to make real use of the ball before advantage counts
# as realized on elapsed time alone (a try,
# or the offending side regaining the ball, or a kick to touch, all resolve
# sooner - see `_award_penalty`/`step()`'s advantage-pending handling). 10s
# is roughly 2-3 phases at this engine's pace, matching a referee giving a
# attacking side a fair run rather than an instant one-phase grace window.
ADVANTAGE_WINDOW_S = 10.0

# Fix round (2026-12-20): real lineout jumping order, front post (closest to
# the throw-in, usually the hooker/front row) to back (Number 8) - used by
# `_lineout_formation_targets` to give each side's forwards a genuinely
# unique, evenly-spaced inland depth instead of the general-purpose
# `DEPTH_OFFSET_BY_POSITION` constant (several of which collide for the 8
# forward positions, causing two forwards to stack on the same spot).
LINEOUT_JUMP_ORDER = {
    "Hooker": 0, "Loosehead Prop": 1, "Tighthead Prop": 2,
    "Blindside Flanker": 3, "Lock (4)": 4, "Lock (5)": 5,
    "Openside Flanker": 6, "Number 8": 7,
}


class SpatialSimulation:
    def __init__(
        self,
        home: Team,
        away: Team,
        seed: int = 0,
        home_tactics: Optional[dict] = None,
        away_tactics: Optional[dict] = None,
    ):
        self.home = home
        self.away = away
        self.rng = random.Random(seed)

        # Added in the recent rules-compliance follow-up, parity with
        # `match_engine.py`'s own per-match "form" mechanic: ONE roll per
        # player (starters AND bench, both sides), before anything else reads
        # `self.rng` - a player's day-to-day form is decided the instant the
        # match starts, same as the old engine, and is never re-rolled.
        # Keyed by `id(player)` (mirrors `match_engine.py`'s `_player_form`)
        # since bench players aren't wrapped in a `PlayerAgent` until they
        # actually come on.
        self._player_form: dict[int, int] = {}
        # Rolled momentum (user request: mirrors form's own rationale - a
        # player may carry personal momentum/mood into kickoff independent
        # of anything in THIS match, same bell-curve shape as form but a
        # separate RNG draw so the two can land on opposite signs for the
        # same player). In-match events/decay (see `player_agent.py`'s
        # `bump_agent_momentum`/`agent_momentum_level`) continue to modify
        # this starting value exactly as already built - only the pre-kickoff
        # initialization changes here.
        self._player_momentum: dict[int, int] = {}
        for team in (home, away):
            for slot in team.lineup.starters.values():
                self._player_form[id(slot.player)] = self.rng.choices(
                    PLAYER_FORM_LEVELS, weights=PLAYER_FORM_WEIGHTS, k=1
                )[0]
                self._player_momentum[id(slot.player)] = self.rng.choices(
                    MOMENTUM_LEVELS, weights=PLAYER_FORM_WEIGHTS, k=1
                )[0]
            for bench_player in team.lineup.bench:
                self._player_form[id(bench_player)] = self.rng.choices(
                    PLAYER_FORM_LEVELS, weights=PLAYER_FORM_WEIGHTS, k=1
                )[0]
                self._player_momentum[id(bench_player)] = self.rng.choices(
                    MOMENTUM_LEVELS, weights=PLAYER_FORM_WEIGHTS, k=1
                )[0]

        self._home_stance = build_stance(home_tactics)
        self._away_stance = build_stance(away_tactics)
        self.state = self._build_initial_state()
        self.events: list[dict] = []
        # Phase 7: bench pools + substitution counters, one per side. Bench
        # `Player`s are consumed (not copied) as they come on, same
        # one-shot-per-player semantics as `match_engine.py`'s own `_bench`.
        self._bench = {"home": list(self.home.lineup.bench), "away": list(self.away.lineup.bench)}
        self._subs_used = {"home": 0, "away": 0}

        # Phase 7.9c: live-controlled-match manager controls. `paused` halts
        # `step()` entirely (checked first thing, before any tick work) -
        # used both for an explicit manager pause/resume and automatically
        # while a `pending_penalty` (below) is awaiting the manager's choice.
        # `manual_penalty_sides`: which side(s) get a REAL pending-decision
        # pause instead of `_decide_penalty_choice`'s AI auto-pick - empty by
        # default (every existing caller, e.g. the Phase 7.8 highlight-reel
        # background job, keeps the old always-auto-resolved behavior
        # unchanged).
        self.paused = False
        self.pending_penalty: Optional[dict] = None
        self.manual_penalty_sides: set = set()

        # Advantage law, added in the recent rules-compliance pass: real-law
        # advantage. Set by `_award_penalty`
        # instead of immediately resolving a penalty whenever the awarded
        # side already has the ball in open play (see that method) - cleared
        # either by `_resolve_deferred_penalty` (advantage reverted: the
        # offending side regains the ball, or the advantaged side's own
        # carrier is driven into touch - a kick to touch does NOT count as
        # advantage realized, same as the real law) or by the per-tick
        # window check in `step()` / `_score_try` (advantage realized: the
        # advantaged side keeps the ball long enough, or scores).
        self.advantage_pending: Optional[dict] = None

        # Half-time end-swap (user-reported gap: this engine ran one
        # continuous 80-minute clock with no break and teams never changed
        # ends at all) - fires once, the first quiet tick (see
        # `_half_time_due`'s own docstring for what "quiet" means here) at or
        # after `HALF_TIME_SECONDS`.
        self._half_time_done = False

    def _stances(self) -> dict:
        return {"home": self._home_stance, "away": self._away_stance}

    def _build_initial_state(self) -> SpatialMatchState:
        agents: list[PlayerAgent] = []
        for team, side in ((self.home, "home"), (self.away, "away")):
            layout = starting_positions(side)
            for position in Position:
                slot = team.lineup.starters.get(position)
                if slot is None:
                    # Assumes a validated, fully-filled lineup (see
                    # `Lineup.validate()`); an incomplete lineup is a caller
                    # error, not something this skeleton should paper over.
                    raise ValueError(
                        f"{side} lineup is missing a starter for {position.value}; "
                        "SpatialSimulation requires a fully validated Lineup."
                    )
                x, y = layout[position]
                form_level = self._player_form.get(id(slot.player), 0)
                momentum_level = self._player_momentum.get(id(slot.player), 0)
                agents.append(PlayerAgent.from_player(
                    slot.player, position, side, x, y,
                    form_level=form_level, momentum_level=momentum_level,
                ))

        ball = Ball(x=HALFWAY_X, y=35.0)

        state = SpatialMatchState(
            home_name=self.home.name,
            away_name=self.away.name,
            agents=agents,
            ball=ball,
            phase_of_play=PhaseOfPlay.PRE_KICKOFF,
            team_tactics={"home": stance_dict(self._home_stance), "away": stance_dict(self._away_stance)},
            # Phase 6.96: the referee exists from this same construction call,
            # i.e. before kickoff/clock_seconds=0, not created lazily on the
            # first foul.
            referee=Referee.assign(self.rng),
        )

        # Phase 2 placeholder possession: real kickoff/restart mechanics are
        # Phase 3+ territory. Without SOME possession established, there is
        # nothing for the utility-AI layer to react to, so Phase 2 starts
        # "mid-phase" with the home scrum-half already holding the ball in
        # open play - deliberately simple, not a modeled kickoff.
        state.possession = "home"
        state.attacking_team = "home"
        state.phase_of_play = PhaseOfPlay.OPEN_PLAY
        scrum_half = next(a for a in state.agents if a.team_side == "home" and a.position == Position.SCRUM_HALF)
        state.ball.carrier = scrum_half
        state.ball.owner_team = "home"
        state.ball.flight_state = BallFlightState.HELD
        state.ball.phase_of_play = PhaseOfPlay.OPEN_PLAY.value
        state.ball.x, state.ball.y = scrum_half.x, scrum_half.y

        return state

    def step(self, dt: Optional[float] = None) -> SpatialMatchState:
        """Advance the simulation by one fixed tick (defaults to SIM_DT).

        Phase 7.9c: a no-op while `self.paused` (an explicit manager
        pause, or automatically while `self.pending_penalty` awaits the
        manager's own decision - see `_award_penalty`/
        `resolve_pending_decision`) - the clock does not advance and no
        agent moves, so a paused live-controlled match can sit indefinitely
        without drifting or needing special-casing anywhere else."""
        if self.paused:
            return self.state
        dt = SIM_DT if dt is None else dt
        self.state.clock_seconds += dt

        if not self._half_time_done and self._half_time_due():
            self._swap_ends()
            self._half_time_done = True

        for agent in self.state.agents:
            if agent.tackle_cooldown_ticks > 0:
                agent.tackle_cooldown_ticks -= 1
            if agent.post_ruck_immunity_ticks > 0:
                agent.post_ruck_immunity_ticks -= 1
            if agent.post_ruck_distribute_ticks > 0:
                agent.post_ruck_distribute_ticks -= 1
                if agent.post_ruck_distribute_ticks == 0:
                    # Lock in the lateral position reached during the
                    # distribute window as the new straight-line anchor, so
                    # the advance that resumes afterward starts from the
                    # wider spot instead of snapping back toward the old line.
                    agent.carry_anchor_y = agent.y

        # Advantage law: advantage over on a turnover (checked here,
        # once per tick, against last tick's resulting carrier - a one-tick
        # delay vs. the exact instant possession changed, same latency as
        # every other elapsed-time check in this engine, e.g.
        # RUCK_PLACEHOLDER_DURATION_S above) or on elapsed time (realized -
        # the advantaged side got a fair run with the ball, see
        # ADVANTAGE_WINDOW_S). The "kick to touch doesn't count" half of the
        # rule is handled separately, at the lineout-formation call site
        # below, since that's a deliberate action rather than a passive
        # state to poll for.
        if self.advantage_pending is not None:
            pending = self.advantage_pending
            carrier_now = self.state.ball.carrier
            if carrier_now is not None and carrier_now.team_side == pending["offending_side"]:
                self.advantage_pending = None
                self._resolve_deferred_penalty(pending)
                return self.state
            if self.state.clock_seconds - pending["started_t"] >= ADVANTAGE_WINDOW_S:
                self.advantage_pending = None
                self.events.append({"type": "advantage_realized", "t": self.state.clock_seconds, "team": pending["team"]})
                self.state.referee.log(self.state, "advantage_realized", team=pending["team"])

        # Phase 7.5: finalize any substitution whose walk-off/walk-on timer
        # has elapsed. Runs unconditionally, every tick, regardless of the
        # current phase of play - a substitution plays out in parallel with
        # ongoing rucks/open-play/etc, it isn't a phase of its own.
        self._step_substitution_animations()

        # Phase 7.6: finalize any try-celebration whose pause window has
        # elapsed - same "runs every tick regardless of phase" reasoning as
        # the substitution step above, since a celebration plays out AFTER
        # `_restart_after_score` has already repositioned everyone for the
        # ensuing kickoff.
        self._step_celebrations()

        # Fix round (2026-12-19): while a try-celebration plays out, hold off
        # on the conversion attempt and the kickoff-equivalent restart - both
        # now fire together, right here, the instant the celebration window
        # elapses (celebrate -> opponent resets into formation -> convert ->
        # restart), instead of all happening in the same tick as the try
        # (the old behavior that looked like a scrum pile - see `_score_try`).
        if self.state.post_try_pending is not None:
            pending = self.state.post_try_pending
            if self.state.clock_seconds < pending["end_at"]:
                for agent in self.state.agents:
                    target = agent.target if agent.target is not None else agent.pos()
                    self._move_agent(agent, target, dt)
                return self.state
            self._resolve_conversion(pending["scoring_side"], pending["try_y"])
            conceding_side = "away" if pending["scoring_side"] == "home" else "home"
            self._restart_after_score(conceding_side)
            self.state.post_try_pending = None
            return self.state

        if self.state.phase_of_play == PhaseOfPlay.RUCK:
            # Phase 4: resolve the contested ruck (see `ruck.py`) after a
            # short fixed duration (ruck SPEED/duration itself is still a
            # simplification - that's a later-phase refinement).
            started = self.state.ruck_started_at
            if started is not None and self.state.clock_seconds - started >= RUCK_PLACEHOLDER_DURATION_S:
                self._resolve_ruck()
                # Fall through to the normal open-play decision/movement pass
                # below for this same tick, now that a new carrier is set.
            else:
                # Movement-realism fix: previously this branch did a hard
                # `return self.state`, so literally every one of the 30
                # agents stood frozen for the whole ruck duration - "no
                # players enter the ruck" was reported because none of them
                # moved at all. Now a handful of nearest teammates-of-carrier/
                # teammates-of-tackler actually run in and cluster at the
                # ruck point (see `_step_ruck_in_progress`), while everyone
                # else keeps their last target so separation still lets them
                # jostle instead of being statue-still.
                self._step_ruck_in_progress(dt)
                return self.state
        elif self.state.phase_of_play == PhaseOfPlay.SCRUM:
            if self.state.scrum_started_at is not None and self.state.clock_seconds - self.state.scrum_started_at >= SCRUM_DURATION_S:
                self._resolve_scrum()
            else:
                self._step_set_piece_in_progress(dt, self.state.scrum_point, self.state.scrum_put_in_side)
                return self.state
        elif self.state.phase_of_play == PhaseOfPlay.LINEOUT:
            if self.state.lineout_started_at is not None and self.state.clock_seconds - self.state.lineout_started_at >= LINEOUT_DURATION_S:
                self._resolve_lineout()
            else:
                self._step_set_piece_in_progress(dt, self.state.lineout_point, self.state.lineout_throwing_side)
                return self.state
        elif self.state.phase_of_play == PhaseOfPlay.MAUL:
            last_drive = self.state.maul_last_drive_at
            if last_drive is not None and self.state.clock_seconds - last_drive >= MAUL_DRIVE_INTERVAL_S:
                self._resolve_maul_drive_tick()
                return self.state
            self._step_set_piece_in_progress(dt, self.state.maul_point, self.state.maul_attacking_side)
            return self.state
        elif self.state.phase_of_play == PhaseOfPlay.KICK_IN_FLIGHT:
            elapsed = self.state.clock_seconds - (self.state.kick_started_at or self.state.clock_seconds)
            if not self.state.kick_ball_landed and elapsed >= KICK_FLIGHT_DURATION_S:
                self.state.kick_ball_landed = True
            if self.state.kick_ball_landed:
                receiver = self._nearest_kick_chaser_within_catch_radius()
                if receiver is not None or elapsed >= KICK_FLIGHT_DURATION_S + KICK_CONTEST_MAX_EXTRA_S:
                    self._resolve_kick(receiver)
                else:
                    self._step_kick_in_flight(dt)
                    return self.state
            else:
                self._step_kick_in_flight(dt)
                return self.state
        elif self.state.phase_of_play != PhaseOfPlay.OPEN_PLAY:
            return self.state

        if self.state.pass_start_point is not None:
            # A pass is in flight (backlog #7 fix): deliberately do NOT call
            # utility_ai.update_decisions() here - `state.ball.carrier` is
            # None mid-flight, and that function's "no carrier" branch holds
            # every agent frozen in place, which would visibly stop the whole
            # match for the pass's duration. Instead everyone just keeps
            # steering toward whatever target they already had from the tick
            # before the pass was thrown (set below, same as any other tick),
            # so play looks continuous while only the ball's own position is
            # interpolated along its flight path.
            self._step_pass_in_flight(dt)
            for agent in self.state.agents:
                target = agent.target if agent.target is not None else agent.pos()
                self._move_agent(agent, target, dt)
            return self.state

        # Phase 6.9: cheap, per-tick spatial-awareness signals for the current
        # carrier (lane openness ahead + a genuine overlap, if any) - computed
        # once here and threaded into both the utility-AI's shape decisions
        # and the pass-trigger/target-selection logic below, rather than each
        # consumer re-scanning the same 29 agents separately.
        overlap = 0
        openness = 0.0
        carrier_before_decisions = self.state.ball.carrier
        if carrier_before_decisions is not None and self.state.attacking_team is not None:
            attacking_side = self.state.attacking_team
            defending_side = "away" if attacking_side == "home" else "home"
            attackers_now = self.state.active_agents_for(attacking_side)
            defenders_now = self.state.active_agents_for(defending_side)
            overlap = spatial_awareness.overlap_side(carrier_before_decisions, attackers_now, defenders_now)
            raw_openness = spatial_awareness.lane_openness(carrier_before_decisions, defenders_now)
            # Phase 6.9 (D): a carrier's own `game_intelligence` scales how
            # reliably they read the open lane - lower-attribute players get
            # a noisier read (seeded, so determinism holds), not a perfect
            # one regardless of skill.
            # Fix round (2026-12-19): the noise band was wide enough
            # (+/-0.3) that even a genuinely wide-open lane (raw_openness=1.0)
            # could get read as low as 0.7 for a below-average
            # `game_intelligence` player - combined with the old linear pass-
            # suppression curve, this let open lanes get passed away far more
            # than intended. Narrowed to +/-0.15 - still a real, seeded,
            # skill-scaled misread for a less perceptive player, just no
            # longer enough on its own to make a fully open lane look
            # meaningfully contested.
            quality = spatial_awareness.decision_quality(carrier_before_decisions)
            noise = (1.0 - quality) * self.rng.uniform(-0.15, 0.15)
            openness = max(0.0, min(1.0, raw_openness + noise))

        utility_ai.update_decisions(self.state, overlap=overlap, rng=self.rng, stances=self._stances())

        # Phase 6.75: a minimal, approximate offside check during open play -
        # not full law compliance, just enough to generate occasional,
        # believable penalty opportunities (see `scoring.find_offside_defender`
        # for the exact, deliberately-simple approximation used).
        if self.state.ball.carrier is not None and self.state.attacking_team is not None:
            attacking_side = self.state.attacking_team
            defending_side = "away" if attacking_side == "home" else "home"
            offender = scoring.find_offside_defender(
                self.state.ball.x, attacking_side, self.state.active_agents_for(defending_side), self.rng
            )
            if offender is not None:
                # Phase 8 deep calibration R3: real World Rugby law (9.24)
                # distinguishes ACCIDENTAL offside (a genuine scrum-to-the-
                # non-offending-side, not a penalty - the player was simply
                # out of position with no deliberate interference) from a
                # clear, deliberate infringement (a penalty). This engine has
                # no concept of "intent", so distance-ahead-of-the-ball is
                # used as a reasonable proxy: just barely over the tolerance
                # line reads as a marginal/accidental drift (scrum), clearly
                # ahead and plausibly already interfering with play reads as
                # the real, penalizable case. Previously every single
                # detected offside became a penalty, which the user pointed
                # out doesn't match how real rugby actually resolves most
                # offside calls.
                margin = scoring.attack_direction(attacking_side) * (offender.x - self.state.ball.x)
                if margin < scoring.OFFSIDE_TOLERANCE_M * 2.5:
                    self.state.referee.log(
                        self.state, "scrum_accidental_offside", team=defending_side, offender=offender.player.name
                    )
                    self._start_scrum((self.state.ball.x, self.state.ball.carrier.y), put_in_side=attacking_side)
                    return self.state
                self.state.referee.log(
                    self.state, "penalty_offside", team=attacking_side, offender=offender.player.name
                )
                self._award_penalty(attacking_side, (self.state.ball.x, self.state.ball.carrier.y))
                return self.state

        favored_player = None
        if self.state.ball.carrier is not None:
            favored_player = self._stances()[self.state.ball.carrier.team_side].favored_player
        pass_event = passing.maybe_execute_pass(
            self.state, self.rng, openness=openness, overlap=overlap, favored_player=favored_player
        )
        if pass_event is not None:
            self.events.append(pass_event)
            # The pass just started (ball now in flight, carrier is None) -
            # don't re-run decisions this tick (would hit the frozen "no
            # carrier" branch); let the in-flight path above take over from
            # next tick. Still move agents this tick using their just-set
            # pre-pass targets.
            for agent in self.state.agents:
                target = agent.target if agent.target is not None else agent.pos()
                self._move_agent(agent, target, dt)
            return self.state
        elif self.state.ball.carrier is not None and scoring.should_attempt_drop_goal(self.state.ball.carrier, self.rng):
            self._attempt_drop_goal(self.state.ball.carrier)
            return self.state
        elif self.state.ball.carrier is not None and kicking.should_consider_kick(
            self.state, self.state.ball.carrier, self.rng,
            kick_tendency=self._stances()[self.state.ball.carrier.team_side].kick_tendency,
            kick_style=self._stances()[self.state.ball.carrier.team_side].kick_style,
        ):
            self._execute_kick()
            return self.state

        for agent in self.state.agents:
            target = agent.target if agent.target is not None else agent.pos()
            self._move_agent(agent, target, dt)

        carrier = self.state.ball.carrier
        if carrier is not None:
            # Phase 6.75: a carrier reaching/crossing the opposition try line
            # scores a try - checked before the lineout/out-of-bounds check
            # since reaching the in-goal area takes priority over a touchline
            # exit at the same moment.
            if scoring.try_scored(carrier):
                self._score_try(carrier)
                return self.state

            # Phase 5: a carrier driven to/past the touchline triggers a
            # lineout instead of being silently clamped there forever with no
            # consequence (the prior, Phase 1-4 behaviour).
            if carrier.y <= FIELD_Y_MIN + 1e-6 or carrier.y >= FIELD_Y_MAX - 1e-6:
                # Advantage law: a kick to touch does NOT count as
                # advantage realized (real law) - bring play back for the
                # original penalty instead of forming the lineout, regardless
                # of which side's carrier put the ball out.
                if self.advantage_pending is not None:
                    pending = self.advantage_pending
                    self.advantage_pending = None
                    self._resolve_deferred_penalty(pending)
                    return self.state
                self._start_lineout(carrier)
                return self.state

            self.state.ball.x, self.state.ball.y = carrier.x, carrier.y
            self.state.field_position_x = carrier.x

            tackler = next(
                (
                    a
                    for a in self.state.agents
                    if a.state == PlayerState.TACKLING
                    and a.team_side != carrier.team_side
                    and a.tackle_cooldown_ticks == 0
                ),
                None,
            )
            if tackler is not None:
                outcome = tackling.resolve_tackle(carrier, tackler, self.rng)
                self.events.append(
                    {
                        "type": "tackle",
                        "t": self.state.clock_seconds,
                        "tackler": tackler.player.name,
                        "carrier": carrier.player.name,
                        "outcome": outcome,
                    }
                )
                tackler.tackle_cooldown_ticks = TACKLE_COOLDOWN_TICKS_AFTER_ATTEMPT
                # Open-field contact is where most real injuries happen -
                # roll independently for both players actually in the
                # collision (regardless of outcome: foul play is still
                # contact), before branching on the tackle's own outcome.
                for participant in (tackler, carrier):
                    if participant.is_active_at(self.state.clock_seconds) and injuries.maybe_roll_injury(
                        self.rng, injuries.TACKLE_INJURY_CHANCE
                    ):
                        self._apply_injury(participant)
                # `_apply_injury` may have just put either agent mid
                # walk-off-animation (`sub_animation_until`/`target` set to
                # the exit point) - the outcome branches below must not
                # clobber that by resetting `.state`/`.target` on an injured
                # participant, so every direct mutation of `carrier`/
                # `tackler` from here on is guarded by `.is_active_at(...)`.
                if outcome == "foul_play":
                    # Dangerous/high tackle: penalty to the carrier's team
                    # (reusing the same penalty-kick machinery as the offside
                    # check above), plus a much-higher-than-usual card roll
                    # against the offending tackler.
                    card_event = cards.maybe_issue_card(
                        tackler,
                        self.rng,
                        self.state.clock_seconds,
                        self.state.yellow_history[tackler.team_side],
                        base_chance=cards.CARD_BASE_CHANCE * cards.DANGEROUS_TACKLE_CARD_CHANCE_MULTIPLIER,
                    )
                    if card_event is not None:
                        self.state.cards.append(card_event)
                        self.events.append({"type": "card", "t": self.state.clock_seconds, **card_event})
                        self.state.referee.log(self.state, "card", **card_event)
                        self.state.bump_team_momentum(tackler.team_side, -1)
                    self.state.referee.log(
                        self.state, "penalty_dangerous_tackle", team=carrier.team_side, tackler=tackler.player.name
                    )
                    self._award_penalty(carrier.team_side, (carrier.x, carrier.y))
                    return self.state
                if outcome == "tackled":
                    self.state.phase_of_play = PhaseOfPlay.RUCK
                    self.state.ruck_started_at = self.state.clock_seconds
                    if carrier.is_active_at(self.state.clock_seconds):
                        carrier.state = PlayerState.HOLDING_POSITION
                        carrier.target = carrier.pos()
                    if tackler.is_active_at(self.state.clock_seconds):
                        tackler.state = PlayerState.HOLDING_POSITION
                        tackler.target = tackler.pos()
                    self._assign_ruck_joiners(carrier, tackler)
                    self._enforce_ruck_offside_line(carrier)
                elif outcome == "maul_formed":
                    self._start_maul(carrier, tackler)
                else:
                    # Broken tackle: the attempt is over, carrier keeps going;
                    # the cooldown above stops this same defender from
                    # instantly re-resolving another attempt next tick while
                    # still in contact range.
                    if tackler.is_active_at(self.state.clock_seconds):
                        tackler.state = PlayerState.DRIFTING

        return self.state

    def _move_agent(self, agent: PlayerAgent, target, dt: float) -> None:
        """Shared per-agent steer/separate/move/fatigue step (main loop + ruck loop)."""
        cap = agent.effective_max_speed_ms()
        vx, vy = arrive(agent.x, agent.y, target, cap)

        # Separation: a small repulsion from ALL nearby agents (both teams,
        # not just teammates) on top of the target-seeking velocity, so
        # individually-spaced targets (see utility_ai.py) can't still
        # collapse into a visible stack while multiple attackers AND
        # defenders are mid-converge toward the same contested area of the
        # pitch (teammate-only separation left opposing players free to
        # overlap each other entirely).
        #
        # Round 4: exclude the one legitimate carrier<->presser pair (the
        # single defender in TACKLING/PRESSING range of the ball carrier)
        # from each other's separation list. That pair is SUPPOSED to close
        # to near-zero distance (that's the whole point of an active press) -
        # without this exclusion, the presser's repulsion from the carrier
        # (and vice versa) fights the arrive-toward-target force, and once
        # the carrier's x is pinned near the try line with nowhere left to be
        # pushed along x, that fight bleeds entirely into the y-axis and
        # drags both of them sideways along the try line toward a corner.
        #
        # Phase 8 deep-dive R5: the comment above always said "TACKLING/
        # PRESSING" but the condition below only ever checked TACKLING - a
        # presser closing in on the carrier (PRESSING, not yet within
        # TACKLE_RANGE_M) was NEVER exempted from this mutual repulsion, so
        # the separation force actively pushed the two apart the whole time
        # the presser was still trying to close the final few metres. This
        # produced a stable "pursuit equilibrium" around ~3-4.5m (measured
        # mean 2.95m, only 0.17% of PRESSING ticks ever reached the 1.5m
        # tackle trigger) where the presser's forward progress was
        # permanently counteracted by repulsion once inside the separation
        # radius (4.0m) - the real mechanism behind long, contact-free pass
        # chains (R4's event-log finding).
        #
        # A full exclusion (fully exempting the PRESSING pair, same as
        # TACKLING) was tried first and badly OVERCORRECTED: with zero
        # opposition at all, a presser converged on the carrier almost every
        # single phase regardless of attribute differences (770-850 tackle
        # attempts/match, 615-670 rucks/match over 80 minutes, vs real
        # rugby's ~130-160/~130-200) - full exclusion was reverted. Instead,
        # cross-team pairs now use a tighter separation RADIUS (still a real,
        # felt force, not zero) than same-team pairs, letting a presser
        # realistically close to within normal tackle range over time without
        # making capture instant/guaranteed the way full exclusion did -
        # same-team spacing (crowded support lines, ruck queues) is
        # unaffected.
        # List comprehensions over manual append (CPython has dedicated
        # bytecode for the former) - same two lists, same live positions,
        # purely a speed change (this loop + `separation()`'s pairwise
        # distance checks are this engine's single largest per-tick cost,
        # confirmed via cProfile: ~86% of a full match's wall-clock time).
        agent_side = agent.team_side
        others_same_team = [(o.x, o.y) for o in self.state.agents if o is not agent and o.team_side == agent_side]
        others_opponent = [(o.x, o.y) for o in self.state.agents if o.team_side != agent_side]
        sep_x, sep_y = separation(agent.x, agent.y, others_same_team)
        opp_x, opp_y = separation(agent.x, agent.y, others_opponent, radius=1.2, strength=4.0)
        sep_x, sep_y = sep_x + opp_x, sep_y + opp_y
        vx, vy = vx + sep_x, vy + sep_y
        speed = (vx ** 2 + vy ** 2) ** 0.5
        if speed > cap:
            vx, vy = vx / speed * cap, vy / speed * cap

        agent.vx, agent.vy = vx, vy
        agent.x += vx * dt
        agent.y += vy * dt
        agent.heading_deg = heading_from_velocity(vx, vy, agent.heading_deg)
        self._clamp_to_field(agent)

        distance_moved = (vx ** 2 + vy ** 2) ** 0.5 * dt
        if distance_moved > 1e-6:
            agent.stamina = max(0.0, agent.stamina - distance_moved * STAMINA_DEPLETION_PER_METRE)
        else:
            agent.stamina = min(100.0, agent.stamina + STAMINA_REGEN_PER_SECOND_IDLE * dt)

    def _assign_ruck_joiners(self, carrier: PlayerAgent, tackler: PlayerAgent) -> None:
        """Phase 4 movement-realism fix: pick a few nearest teammates on each
        side to actually run to and cluster at the tackle point for the
        ruck's duration, instead of the whole field going motionless.
        """
        ruck_point = carrier.pos()
        self.state.ruck_point = ruck_point

        def _dist(a: PlayerAgent) -> float:
            return ((a.x - ruck_point[0]) ** 2 + (a.y - ruck_point[1]) ** 2) ** 0.5

        attack_candidates = [a for a in self.state.active_agents_for(carrier.team_side) if a is not carrier]
        defense_candidates = [a for a in self.state.active_agents_for(tackler.team_side) if a is not tackler]
        attack_joiners = sorted(attack_candidates, key=_dist)[:RUCK_JOINERS_PER_SIDE]
        defense_joiners = sorted(defense_candidates, key=_dist)[:RUCK_JOINERS_PER_SIDE]

        joiners = attack_joiners + defense_joiners
        self.state.ruck_joiner_ids = [id(a) for a in joiners]
        for agent in joiners:
            agent.state = PlayerState.RUCK_JOINING
            agent.target = ruck_point

    @staticmethod
    def _fold_lane_y(base_y: float, offset: float, margin: float = 2.0) -> float:
        """Apply a lane offset to `base_y`, reflecting inward off the touchline
        instead of letting it clamp flat against the boundary.

        Phase 6 bug: near a corner, `ruck_point[1] + agent.lane_offset` pushed
        several agents' targets past FIELD_Y_MIN/MAX at once; the simulation's
        own end-of-tick clamp (`_clamp_to_field`) then pinned all of them to
        the exact same touchline y, so a crowd of non-joining agents visibly
        sat lined up on the sideline during a corner ruck instead of holding
        their intended staggered shape. Reflecting the overflow back inside
        the field (minus a small margin) keeps the stagger shape intact near
        a corner instead of collapsing it onto the boundary.
        """
        y = base_y + offset
        if y < FIELD_Y_MIN + margin:
            y = FIELD_Y_MIN + margin + (FIELD_Y_MIN + margin - y)
        elif y > FIELD_Y_MAX - margin:
            y = FIELD_Y_MAX - margin - (y - (FIELD_Y_MAX - margin))
        return max(FIELD_Y_MIN + margin, min(FIELD_Y_MAX - margin, y))

    def _enforce_ruck_offside_line(self, carrier: PlayerAgent) -> None:
        """Fix round (2026-12-19): the moment a tackle resolves into a ruck,
        whichever defender was the single closest/PRESSING agent a split
        second earlier (see `_decide_defender`'s PRESSING target - aimed
        slightly AHEAD of the carrier along the direction of travel, to cut
        off the run) can genuinely be standing just past the carrier on the
        attacking side the instant the ruck forms - a one-tick transient the
        regular `_step_ruck_in_progress` offside clamp wouldn't catch until
        its own next tick, since THIS tick's agent positions were already
        computed under open-play rules before the tackle resolved. Snapping
        any such defender back onto the ruck point itself here, right as the
        ruck starts, closes that one-tick gap instead of leaving it to
        self-correct a frame late."""
        attacking_side = carrier.team_side
        defending_side = "away" if attacking_side == "home" else "home"
        attack_direction = 1 if attacking_side == "home" else -1
        ruck_point = carrier.pos()
        for agent in self.state.agents:
            if agent.team_side == defending_side and (agent.x - ruck_point[0]) * attack_direction < 0:
                agent.x = ruck_point[0]

    def _step_ruck_in_progress(self, dt: float) -> None:
        """Movement for ticks while a Phase 4 ruck contest is still pending:
        joiners steer toward the ruck point. Phase 4.5: non-joiners no longer
        just keep whatever pre-ruck target they last had (which kept the
        whole field lined up on one vertical line) - attacking non-joiners
        drop back to a staggered depth behind the ruck, defending non-joiners
        hold roughly level with/behind its up-field side, both using each
        position's own lane/depth offset so a diagonal shape forms instead of
        another flat line. This resumes once the ruck resolves to OPEN_PLAY,
        at which point `utility_ai.update_decisions` takes back over.
        """
        attacking_side = self.state.attacking_team
        defending_side = "away" if attacking_side == "home" else "home" if attacking_side is not None else None
        attack_direction = 1 if attacking_side == "home" else -1
        ruck_point = self.state.ruck_point

        for agent in self.state.agents:
            # Phase 7.19 fix: a genuine, pre-existing bug this loop shared
            # with every other per-tick formation function - it ran for
            # EVERY agent in `state.agents` unconditionally, including one
            # mid-substitution-walk-off/walk-on (or sin-binned/celebrating),
            # re-overwriting its target back to the ruck formation shape
            # every tick for as long as the ruck stayed open (up to
            # `RUCK_PLACEHOLDER_DURATION_S` = 15s) - completely hijacking the
            # substitution animation's own target, confirmed via a real
            # substitution during an active ruck where the outgoing agent
            # visibly reversed direction mid-walk-off instead of continuing
            # to the corner. `_move_agent` is still called on these agents
            # below (so e.g. a still-moving sin-binned agent keeps settling
            # into its parked spot), just with its OWN already-assigned
            # target instead of this function's formation target.
            if not agent.is_active_at(self.state.clock_seconds):
                self._move_agent(agent, agent.target if agent.target is not None else agent.pos(), dt)
                continue
            if id(agent) in self.state.ruck_joiner_ids:
                target = ruck_point if ruck_point is not None else agent.pos()
            elif ruck_point is not None and attacking_side is not None and agent.team_side == attacking_side:
                stagger = RUCK_ATTACK_STAGGER_BASE_M + agent.depth_offset * 1.5
                target = (ruck_point[0] - attack_direction * stagger, self._fold_lane_y(ruck_point[1], agent.lane_offset))
            elif ruck_point is not None and defending_side is not None and agent.team_side == defending_side:
                hold_depth = RUCK_DEFENSE_HOLD_BASE_M + agent.depth_offset * 0.5
                target = (ruck_point[0] + attack_direction * hold_depth, self._fold_lane_y(ruck_point[1], agent.lane_offset))
            else:
                target = agent.target if agent.target is not None else agent.pos()
            self._move_agent(agent, target, dt)

            # Fix round (2026-12-19, user-reported defensive collapse at
            # rucks): the hold-depth TARGET above already keeps non-joining
            # defenders on their own side of the ruck, but it's only a soft
            # steering target - the separation force in `_move_agent` (which
            # pushes every agent away from every nearby agent, both teams)
            # could still shove a defender across the real ruck offside line
            # (the back foot of the ruck) into the attacking team's side, a
            # genuine law violation this engine never actually enforced as a
            # hard constraint. This pins any defending non-joiner that ends
            # up on the wrong side straight back onto the offside line itself
            # every tick, instead of just hoping the soft target wins out.
            if (
                ruck_point is not None
                and defending_side is not None
                and agent.team_side == defending_side
                and id(agent) not in self.state.ruck_joiner_ids
            ):
                if (agent.x - ruck_point[0]) * attack_direction < 0:
                    agent.x = ruck_point[0]

    def _resolve_ruck(self) -> None:
        """Phase 4: a real contested ruck (see `ruck.py`) - possession can now
        genuinely change teams here, not just the ball-carrier reference.
        """
        carrier = self.state.ball.carrier
        if carrier is None:
            self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
            self.state.ruck_started_at = None
            self.state.ruck_joiner_ids = []
            self.state.ruck_point = None
            return

        attacking_side = carrier.team_side
        defending_side = "away" if attacking_side == "home" else "home"
        attacking_agents = self.state.active_agents_for(attacking_side)
        defending_agents = self.state.active_agents_for(defending_side)

        result = ruck.resolve_ruck_contest(carrier, attacking_agents, defending_agents, self.rng)

        self.events.append(
            {
                "type": "ruck_resolved",
                "t": self.state.clock_seconds,
                "outcome": result["outcome"],
                "contested_by": attacking_side,
                "turnover_chance": round(result["turnover_chance"], 3),
                "infringement": result["infringement"],
            }
        )

        # Momentum trigger (see MOMENTUM_* in `match_engine.py`): a named
        # breakdown turnover win is per-player, not team-wide - mirrors the
        # Old Engine's jackal-flanker trigger.
        if result["outcome"] == "turnover" and result.get("jackal") is not None:
            bump_agent_momentum(result["jackal"], +1, self.state.clock_seconds)

        # Phase 6.95: the periodic (non-foul-specific) card roll - mirrors
        # match_engine.py's once-per-drive roll against the defending team;
        # a ruck resolution is this engine's closest recurring analogue to a
        # drive boundary. Rolled against a random active defender, same as
        # `MatchEngine._issue_card`'s random-active-slot pick.
        active_defenders = [a for a in defending_agents if a.is_active_at(self.state.clock_seconds)]
        if active_defenders:
            card_target = self.rng.choice(active_defenders)
            card_event = cards.maybe_issue_card(
                card_target, self.rng, self.state.clock_seconds, self.state.yellow_history[defending_side]
            )
            if card_event is not None:
                self.state.cards.append(card_event)
                self.events.append({"type": "card", "t": self.state.clock_seconds, **card_event})
                self.state.referee.log(self.state, "card", **card_event)
                self.state.bump_team_momentum(defending_side, -1)

        self._maybe_tactical_sub()
        # Same recurring-contact-event cadence as the card roll just above -
        # see `injuries.py`'s own module docstring for why ruck resolution is
        # this engine's chosen "drive boundary" analogue.
        self._maybe_injure_from_pool(attacking_agents + defending_agents, injuries.RUCK_INJURY_CHANCE)

        if result["infringement"]:
            self.state.referee.log(
                self.state, "penalty_ruck_infringement", team_penalized=attacking_side, put_in=defending_side
            )
            # Phase 5: the ruck's rare infringement roll now has a real
            # mechanical consequence (a scrum) instead of just folding into a
            # plain turnover - the common real-world case (not releasing/off
            # feet) is penalized against the attacking team, so the DEFENDING
            # side gets the put-in. Full penalty-vs-scrum choice/advantage law
            # is Phase 6's job; this always goes to scrum for simplicity.
            ruck_point = self.state.ruck_point if self.state.ruck_point is not None else carrier.pos()
            self._start_scrum(ruck_point, put_in_side=defending_side)
            return

        if result["defender_foul"]:
            # Added in the recent rules-compliance pass: the distinct "hands in the ruck"
            # infringement - the defending jackal's own foul, attributed the
            # other way round from the infringement branch above (penalty TO
            # the attacking side, not a scrum to the defenders). The ball is
            # dead at this point (held up in the ruck, not actually being
            # carried) same as a scrum/lineout foul, so `ball.carrier` is
            # cleared before `_award_penalty` - otherwise it would still
            # point at the tackled carrier and incorrectly trigger the
            # advantage-law branch (§9), which only applies when the ball is
            # genuinely live in open play.
            self.state.referee.log(
                self.state, "penalty_ruck_defender_foul", team_penalized=defending_side, awarded=attacking_side
            )
            ruck_point = self.state.ruck_point if self.state.ruck_point is not None else carrier.pos()
            self.state.ball.carrier = None
            self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
            self.state.ruck_started_at = None
            self.state.ruck_joiner_ids = []
            self.state.ruck_point = None
            self.events.append(
                {
                    "type": "ruck_defender_foul",
                    "t": self.state.clock_seconds,
                    "offending_side": defending_side,
                    "awarded_side": attacking_side,
                }
            )
            self._award_penalty(attacking_side, ruck_point)
            return

        tackler = next(
            (a for a in self.state.agents if a.state == PlayerState.HOLDING_POSITION and a.team_side == defending_side),
            None,
        )

        ruck_point = self.state.ruck_point if self.state.ruck_point is not None else carrier.pos()

        if result["outcome"] == "retained":
            new_attacking_side = attacking_side
            receiver_pool = [a for a in attacking_agents if a is not carrier]
            fallback = carrier
        else:
            new_attacking_side = defending_side
            receiver_pool = list(defending_agents)
            fallback = result["jackal"] or (defending_agents[0] if defending_agents else carrier)

        new_direction = 1 if new_attacking_side == "home" else -1
        # Phase 4.5: the ball goes first to whoever's positioned BEHIND the
        # ruck (the functional scrum-half), not just the tackled carrier
        # itself or whichever jackal happens to be standing right at contact -
        # see `ruck.select_exit_receiver`'s docstring for why.
        new_carrier = ruck.select_exit_receiver(ruck_point, new_direction, receiver_pool) or fallback

        new_defending_side = "away" if new_attacking_side == "home" else "home"
        new_defenders = self.state.active_agents_for(new_defending_side)
        above = sum(1 for d in new_defenders if d.y > ruck_point[1])
        below = len(new_defenders) - above
        open_side = 1 if above <= below else -1

        new_carrier.state = PlayerState.CARRYING
        new_carrier.target = None
        new_carrier.carry_anchor_y = None  # re-anchor fresh for whichever direction this side attacks
        new_carrier.post_ruck_immunity_ticks = POST_RUCK_IMMUNITY_TICKS
        new_carrier.post_ruck_distribute_ticks = POST_RUCK_DISTRIBUTE_TICKS
        new_carrier.post_ruck_open_side = open_side

        for a in (carrier, tackler):
            if a is not None and a is not new_carrier:
                a.state = PlayerState.DRIFTING
                a.target = None

        self.state.ball.carrier = new_carrier
        self.state.ball.owner_team = new_attacking_side
        self.state.ball.x, self.state.ball.y = new_carrier.x, new_carrier.y
        self.state.possession = new_attacking_side
        self.state.attacking_team = new_attacking_side

        self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
        self.state.ruck_started_at = None
        self.state.ruck_joiner_ids = []
        self.state.ruck_point = None

    def _step_set_piece_in_progress(
        self, dt: float, point: Optional[tuple], attacking_side: Optional[str] = None
    ) -> None:
        """Shared movement step for scrum/lineout/maul while a Phase 5
        set-piece contest is pending: every agent just steers toward whatever
        target the corresponding `_start_*` method already assigned it
        (engaged forwards/jumpers converge on `point`, everyone else holds).
        Reused as-is for all three set pieces rather than three near-identical
        copies - breadth over depth, matching this phase's scope.

        During the recent rules-compliance pass, a naive "clamp every
        defender behind `point` along `attack_direction`" was tried here
        (mirroring the ruck's own
        `_enforce_ruck_offside_line`/`_step_ruck_in_progress` hard clamp) and
        REVERTED after multi-seed measurement showed it fighting each phase's
        own legitimate formation geometry instead of catching real
        violations: scrum/maul's own engaged forwards are DELIBERATELY bound
        at/around the point itself (ruck's version only works because it
        explicitly excludes its own `ruck_joiner_ids` from the check - this
        shared version had no equivalent per-phase "who's engaged" exclusion
        to reuse), and a lineout's small X-axis gap between the two teams'
        parallel lines (`_lineout_formation_targets`'s `x_offset`) is a real,
        legal part of the lineout geometry on exactly the axis this check
        treated as the offside line, not a violation at all. `attacking_side`
        is accepted here but currently unused, kept so each `_step_*` call
        site doesn't need to change again if a correctly-scoped version
        (excluding each phase's own engaged/bound agents, built per-phase
        rather than shared) is attempted later. See §2 for the still-open
        gap and the narrower approach it actually needs.
        """
        for agent in self.state.agents:
            target = agent.target if agent.target is not None else agent.pos()
            self._move_agent(agent, target, dt)

    def _start_scrum(self, scrum_point: tuple, put_in_side: str) -> None:
        """Phase 5: begin a scrum - the 8 forwards per side converge on the
        scrum point, everyone else holds their current spot.
        """
        self.state.phase_of_play = PhaseOfPlay.SCRUM
        self.state.scrum_started_at = self.state.clock_seconds
        self.state.scrum_point = scrum_point
        self.state.scrum_put_in_side = put_in_side

        # Clear any leftover ruck state (a scrum can be triggered mid-ruck-
        # resolution, see `_resolve_ruck`'s infringement branch).
        self.state.ruck_started_at = None
        self.state.ruck_joiner_ids = []
        self.state.ruck_point = None

        for agent in self.state.agents:
            if agent.position in FORWARDS:
                agent.state = PlayerState.RUCK_JOINING  # reuse: "converging on a contest point"
                agent.target = scrum_point
            else:
                agent.state = PlayerState.HOLDING_POSITION
                agent.target = agent.pos()

        self.events.append(
            {"type": "scrum_formed", "t": self.state.clock_seconds, "put_in_side": put_in_side}
        )

    def _resolve_scrum(self) -> None:
        put_in_side = self.state.scrum_put_in_side or self.state.attacking_team or "home"
        other_side = "away" if put_in_side == "home" else "home"
        put_in_forwards = [a for a in self.state.active_agents_for(put_in_side) if a.position in FORWARDS]
        other_forwards = [a for a in self.state.active_agents_for(other_side) if a.position in FORWARDS]

        # Added in the recent rules-compliance pass: real law requires
        # scrums go uncontested (no foul roll, no put-in contest - the
        # put-in side simply keeps the
        # ball) if either side has no fit front-row cover (all 3 of
        # loosehead/hooker/tighthead must be active - e.g. after repeated
        # front-row substitutions/injuries exhaust specialist cover). A
        # front-row gap is rare with a normal 8-player bench but genuinely
        # possible, and was previously silently ignored (every scrum ran the
        # full foul+contest machinery regardless).
        front_row_positions = {Position.LOOSEHEAD_PROP, Position.HOOKER, Position.TIGHTHEAD_PROP}
        put_in_front_row = {a.position for a in put_in_forwards} & front_row_positions
        other_front_row = {a.position for a in other_forwards} & front_row_positions
        if len(put_in_front_row) < 3 or len(other_front_row) < 3:
            scrum_point = self.state.scrum_point or (HALFWAY_X, 35.0)
            self.events.append(
                {
                    "type": "scrum_uncontested",
                    "t": self.state.clock_seconds,
                    "put_in_side": put_in_side,
                }
            )
            direction = 1 if put_in_side == "home" else -1
            receiver_pool = self.state.active_agents_for(put_in_side)
            new_carrier = (
                scrum.select_scrum_half_receiver(scrum_point, direction, receiver_pool) or receiver_pool[0]
            )
            self._hand_ball_to(new_carrier, put_in_side, scrum_point)
            self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
            self.state.scrum_started_at = None
            self.state.scrum_point = None
            self.state.scrum_put_in_side = None
            return

        # Added in the recent rules-compliance pass: a scrum foul (collapsing/early engagement/not
        # pushing straight, folded into one abstract pre-contest roll) is
        # checked BEFORE the put-in contest itself - a real scrum penalty,
        # not just a win/loss coin-flip. Clears scrum state and awards a
        # genuine penalty via the same `_award_penalty` machinery every
        # other penalty source uses (Phase 7.9c/7.16's existing visual
        # marker + manual-decision pause already covers this for free).
        foul_side = scrum.resolve_scrum_foul(put_in_forwards, other_forwards, self.rng)
        if foul_side is not None:
            offending_side = put_in_side if foul_side == "put_in" else other_side
            awarded_side = other_side if foul_side == "put_in" else put_in_side
            scrum_point = self.state.scrum_point or (HALFWAY_X, 35.0)
            self.events.append(
                {
                    "type": "scrum_foul",
                    "t": self.state.clock_seconds,
                    "offending_side": offending_side,
                    "awarded_side": awarded_side,
                }
            )
            self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
            self.state.scrum_started_at = None
            self.state.scrum_point = None
            self.state.scrum_put_in_side = None
            self._award_penalty(awarded_side, scrum_point)
            return

        result = scrum.resolve_scrum_contest(put_in_forwards, other_forwards, self.rng)
        winning_side = put_in_side if result["outcome"] == "won_put_in" else other_side
        # Same recurring-contact-event injury roll as `_resolve_ruck` - front
        # row-heavy scrum engagement carries its own, separately-tuned risk.
        self._maybe_injure_from_pool(put_in_forwards + other_forwards, injuries.SCRUM_INJURY_CHANCE)

        self.events.append(
            {
                "type": "scrum_resolved",
                "t": self.state.clock_seconds,
                "outcome": result["outcome"],
                "put_in_side": put_in_side,
                "winning_side": winning_side,
                "loss_chance": round(result["loss_chance"], 3),
            }
        )

        scrum_point = self.state.scrum_point or (HALFWAY_X, 35.0)
        direction = 1 if winning_side == "home" else -1
        receiver_pool = self.state.active_agents_for(winning_side)
        new_carrier = scrum.select_scrum_half_receiver(scrum_point, direction, receiver_pool) or receiver_pool[0]

        self._hand_ball_to(new_carrier, winning_side, scrum_point)

        self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
        self.state.scrum_started_at = None
        self.state.scrum_point = None
        self.state.scrum_put_in_side = None

    def _lineout_formation_targets(self, lineout_point: tuple, throwing_side: str) -> dict:
        """Phase 5 deferred-limitation fix (actioned 2026-12-19), re-fixed
        2026-12-20 (user-reported "tunnel still looks like a flat line, not
        two real columns"): the first fix gave each side its own line (offset
        +/-1.5m along the touchline) but staggered each forward's inland
        depth using `agent.depth_offset` - a general-purpose open-play
        "distance-behind-the-ball" constant (Fullback=12, wings=9, etc, see
        `DEPTH_OFFSET_BY_POSITION`) that was never meant to express lineout
        jumping order. Restricted to just the 8 FORWARDS positions, several
        of those values collide (Hooker/Blindside/Openside Flanker all = 2.0,
        Loosehead/Tighthead Prop both = 1.0) - two forwards per side ended up
        targeting the EXACT same (x,y) point, visually overlapping/stacking
        instead of forming a clean single-file line, which read as "flat"
        rather than a tunnel.

        Fixed by assigning each side's ACTIVE forwards a genuinely unique,
        evenly-spaced depth in real lineout jumping order (hooker at the
        front post, Number 8 at the back) instead of reusing the unrelated
        open-play constant - returns a dict keyed by `id(agent)` to each
        agent's own unique `(x, y)` target, one call per lineout formed
        rather than a per-agent helper, so the whole side's order can be
        computed together."""
        inward_dir = 1 if lineout_point[1] <= (FIELD_Y_MIN + FIELD_Y_MAX) / 2 else -1
        targets: dict = {}
        for team_side in ("home", "away"):
            forwards = sorted(
                (a for a in self.state.active_agents_for(team_side) if a.position in FORWARDS),
                key=lambda a: LINEOUT_JUMP_ORDER.get(a.position.value, 99),
            )
            x_offset = -1.5 if team_side == throwing_side else 1.5
            for i, agent in enumerate(forwards):
                depth = 2.0 + i * 1.3
                y = lineout_point[1] + inward_dir * depth
                y = max(FIELD_Y_MIN + 1.0, min(FIELD_Y_MAX - 1.0, y))
                targets[id(agent)] = (lineout_point[0] + x_offset, y)
        return targets

    def _start_lineout(self, out_carrier: PlayerAgent) -> None:
        """Phase 5: the carrier has gone out of bounds - begin a lineout at
        that touchline point instead of leaving them clamped there forever.
        The side that DIDN'T carry it out throws in (the standard rugby rule
        for a simple, non-penalty touch-finding kick/carry).

        Added in the recent rules-compliance pass: real law forbids a lineout
        forming within 5m of the team's own try line - it's brought in to the
        5m mark instead.
        Only the x-coordinate (distance up/down the pitch) is adjusted; the
        touchline y the ball actually went out at is kept as-is.
        """
        lineout_x = out_carrier.x
        if lineout_x < HOME_TRY_LINE_X + LINEOUT_MIN_DISTANCE_FROM_TRY_LINE_M:
            lineout_x = HOME_TRY_LINE_X + LINEOUT_MIN_DISTANCE_FROM_TRY_LINE_M
        elif lineout_x > AWAY_TRY_LINE_X - LINEOUT_MIN_DISTANCE_FROM_TRY_LINE_M:
            lineout_x = AWAY_TRY_LINE_X - LINEOUT_MIN_DISTANCE_FROM_TRY_LINE_M
        lineout_point = (lineout_x, out_carrier.y)
        throwing_side = "away" if out_carrier.team_side == "home" else "home"

        self.state.phase_of_play = PhaseOfPlay.LINEOUT
        self.state.lineout_started_at = self.state.clock_seconds
        self.state.lineout_point = lineout_point
        self.state.lineout_throwing_side = throwing_side

        formation_targets = self._lineout_formation_targets(lineout_point, throwing_side)
        for agent in self.state.agents:
            if agent.position in FORWARDS:
                agent.state = PlayerState.RUCK_JOINING
                agent.target = formation_targets.get(id(agent), agent.pos())
            else:
                agent.state = PlayerState.HOLDING_POSITION
                agent.target = agent.pos()

        # User-reported gap: pick one real jumper per side to visually flag
        # for the whole formation window (see `PlayerAgent.lineout_jump_until`'s
        # own comment) - a genuinely random pick each lineout (not always the
        # same slot in the line), independent of which side actually wins the
        # contest later in `_resolve_lineout`.
        for team_side in ("home", "away"):
            forwards = [a for a in self.state.active_agents_for(team_side) if a.position in FORWARDS]
            if forwards:
                self.rng.choice(forwards).lineout_jump_until = self.state.clock_seconds + LINEOUT_DURATION_S

        self.events.append(
            {"type": "lineout_formed", "t": self.state.clock_seconds, "throwing_side": throwing_side, "point": lineout_point}
        )

    def _resolve_lineout(self) -> None:
        # Clear the jump-highlight flag `_start_lineout` set (see
        # `PlayerAgent.lineout_jump_until`'s own comment) - the formation
        # window is over the instant this runs (only ever called once
        # `LINEOUT_DURATION_S` has elapsed), on every exit path below
        # (clean contest or a not-straight-throw foul).
        for agent in self.state.agents:
            if agent.lineout_jump_until is not None:
                agent.lineout_jump_until = None

        throwing_side = self.state.lineout_throwing_side or self.state.attacking_team or "home"
        other_side = "away" if throwing_side == "home" else "home"
        throwing_agents = [a for a in self.state.active_agents_for(throwing_side) if a.position in FORWARDS]
        other_agents = [a for a in self.state.active_agents_for(other_side) if a.position in FORWARDS]

        # Added in the recent rules-compliance pass: a not-straight throw is checked BEFORE the
        # jump contest itself, same pre-contest-foul pattern as
        # `_resolve_scrum`'s `scrum.resolve_scrum_foul` - always the
        # throwing side's own infringement under real law, so there is no
        # "which side" attribution step like the scrum foul has.
        if lineout.resolve_lineout_foul(throwing_agents, self.rng):
            lineout_point = self.state.lineout_point or (HALFWAY_X, 35.0)
            self.events.append(
                {
                    "type": "lineout_foul",
                    "t": self.state.clock_seconds,
                    "offending_side": throwing_side,
                    "awarded_side": other_side,
                }
            )
            self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
            self.state.lineout_started_at = None
            self.state.lineout_point = None
            self.state.lineout_throwing_side = None
            self._award_penalty(other_side, lineout_point)
            return

        result = lineout.resolve_lineout_contest(throwing_agents, other_agents, self.rng)
        winning_side = throwing_side if result["outcome"] == "won_throw" else other_side

        self.events.append(
            {
                "type": "lineout_resolved",
                "t": self.state.clock_seconds,
                "outcome": result["outcome"],
                "throwing_side": throwing_side,
                "winning_side": winning_side,
                "loss_chance": round(result["loss_chance"], 3),
            }
        )

        lineout_point = self.state.lineout_point or (HALFWAY_X, 35.0)
        direction = 1 if winning_side == "home" else -1
        receiver_pool = self.state.active_agents_for(winning_side)
        new_carrier = lineout.select_lineout_receiver(lineout_point, direction, receiver_pool) or receiver_pool[0]

        # Pull the receiver in off the touchline before handing them the ball
        # (real lineout ball goes infield immediately) - without this, the
        # new carrier starts right back at/near the FIELD_Y bound it just
        # went out at, and the very next tick's out-of-bounds check (see
        # `step()`) could immediately re-trigger another lineout at the same
        # spot, chaining indefinitely instead of resuming open play.
        inland_y = FIELD_Y_MIN + 5.0 if lineout_point[1] <= (FIELD_Y_MIN + FIELD_Y_MAX) / 2 else FIELD_Y_MAX - 5.0
        new_carrier.x, new_carrier.y = lineout_point[0], inland_y

        self._hand_ball_to(new_carrier, winning_side, (lineout_point[0], inland_y))

        self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
        self.state.lineout_started_at = None
        self.state.lineout_point = None
        self.state.lineout_throwing_side = None

    def _start_maul(self, carrier: PlayerAgent, tackler: PlayerAgent) -> None:
        """Phase 5: the tackle resolved to `"maul_formed"` - carrier stayed on
        their feet with support able to bind on, instead of going to ground
        for a ruck. A few nearest forwards per side converge to drive.
        """
        maul_point = carrier.pos()
        self.state.phase_of_play = PhaseOfPlay.MAUL
        self.state.maul_started_at = self.state.clock_seconds
        self.state.maul_last_drive_at = self.state.clock_seconds
        self.state.maul_drive_ticks_done = 0
        self.state.maul_consecutive_held_ticks = 0
        self.state.maul_point = maul_point
        self.state.maul_attacking_side = carrier.team_side

        carrier.state = PlayerState.HOLDING_POSITION
        carrier.target = carrier.pos()
        tackler.state = PlayerState.HOLDING_POSITION
        tackler.target = tackler.pos()
        self._assign_ruck_joiners(carrier, tackler)  # reuse: same "a few nearest converge" logic

        self.events.append({"type": "maul_formed", "t": self.state.clock_seconds, "attacking_side": carrier.team_side})

    def _resolve_maul_drive_tick(self) -> None:
        attacking_side = self.state.maul_attacking_side or self.state.attacking_team or "home"
        defending_side = "away" if attacking_side == "home" else "home"
        attacking_forwards = [a for a in self.state.active_agents_for(attacking_side) if a.position in FORWARDS]
        defending_forwards = [a for a in self.state.active_agents_for(defending_side) if a.position in FORWARDS]

        result = maul.resolve_maul_drive_tick(attacking_forwards, defending_forwards, self.rng)
        # Same recurring-contact-event injury roll as `_resolve_ruck`/
        # `_resolve_scrum` - gated at `MAUL_DRIVE_INTERVAL_S`, not per tick
        # (see the `_step` dispatch that calls this method).
        self._maybe_injure_from_pool(attacking_forwards + defending_forwards, injuries.MAUL_DRIVE_INJURY_CHANCE)
        self.state.maul_drive_ticks_done += 1
        self.state.maul_last_drive_at = self.state.clock_seconds

        direction = 1 if attacking_side == "home" else -1
        maul_point = self.state.maul_point or (HALFWAY_X, 35.0)
        if result["outcome"] == "gained":
            maul_point = (maul_point[0] + direction * result["gain_m"], maul_point[1])
            self.state.maul_point = maul_point
            self.state.maul_consecutive_held_ticks = 0
            # Keep driving - re-cluster joiners at the new maul point and wait
            # for the next drive interval, rather than resolving immediately.
            for agent in self.state.agents:
                if id(agent) in self.state.ruck_joiner_ids:
                    agent.target = maul_point
        elif result["outcome"] == "held":
            self.state.maul_consecutive_held_ticks += 1

        self.events.append(
            {
                "type": "maul_drive",
                "t": self.state.clock_seconds,
                "outcome": result["outcome"],
                "gain_m": result["gain_m"],
                "tick": self.state.maul_drive_ticks_done,
            }
        )

        stalled = self.state.maul_consecutive_held_ticks >= MAUL_STALLED_TICKS_FOR_TURNOVER
        if result["outcome"] == "turnover" or stalled or self.state.maul_drive_ticks_done >= MAUL_MAX_DRIVE_TICKS:
            # A stalled maul is ruled "held up" - possession goes to the
            # DEFENDING side, same real-law outcome as an explicit turnover
            # roll. Only the absolute safety cap (an advancing maul that
            # simply ran very long) hands it to whoever was winning.
            winning_side = attacking_side if (result["outcome"] == "gained") else defending_side
            direction = 1 if winning_side == "home" else -1
            receiver_pool = self.state.active_agents_for(winning_side)
            new_carrier = ruck.select_exit_receiver(maul_point, direction, receiver_pool) or receiver_pool[0]
            self._hand_ball_to(new_carrier, winning_side, maul_point)

            self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
            self.state.maul_started_at = None
            self.state.maul_last_drive_at = None
            self.state.maul_drive_ticks_done = 0
            self.state.maul_consecutive_held_ticks = 0
            self.state.maul_point = None
            self.state.maul_attacking_side = None
            self.state.ruck_joiner_ids = []

    def _hand_ball_to(self, new_carrier: PlayerAgent, new_attacking_side: str, point: tuple) -> None:
        """Shared post-set-piece bookkeeping: put the ball in `new_carrier`'s
        hands, flip team-level possession, and release everyone else back to
        normal open-play decision-making next tick.
        """
        new_carrier.state = PlayerState.CARRYING
        new_carrier.target = None
        new_carrier.carry_anchor_y = None
        new_carrier.post_ruck_immunity_ticks = POST_RUCK_IMMUNITY_TICKS
        new_carrier.post_ruck_distribute_ticks = POST_RUCK_DISTRIBUTE_TICKS
        new_carrier.post_ruck_open_side = 1

        for agent in self.state.agents:
            if agent is new_carrier:
                continue
            agent.state = PlayerState.DRIFTING
            agent.target = None

        self.state.ball.carrier = new_carrier
        self.state.ball.owner_team = new_attacking_side
        self.state.ball.x, self.state.ball.y = new_carrier.x, new_carrier.y
        self.state.ball.flight_state = BallFlightState.HELD
        self.state.possession = new_attacking_side
        self.state.attacking_team = new_attacking_side

    def _execute_kick(self) -> None:
        carrier = self.state.ball.carrier
        kick_style = self._stances()[carrier.team_side].kick_style
        landing_point = kicking.compute_landing_point(self.state, carrier, kick_style=kick_style)
        kicking_side = carrier.team_side

        self.state.phase_of_play = PhaseOfPlay.KICK_IN_FLIGHT
        self.state.kick_started_at = self.state.clock_seconds
        self.state.kick_start_point = carrier.pos()
        self.state.kick_landing_point = landing_point
        self.state.kick_kicking_side = kicking_side
        self.state.kick_style = kick_style

        self.state.ball.flight_state = BallFlightState.IN_FLIGHT
        self.state.ball.carrier = None
        self.state.ball.owner_team = None

        carrier.state = PlayerState.SUPPORTING
        carrier.target = carrier.pos()
        receiving_side = "away" if kicking_side == "home" else "home"

        # Added in the recent rules-compliance pass: previously every receiving-side player
        # (forwards included) charged straight at the exact landing point,
        # with no fullback-specific "cover deep for kicks" instinct - the
        # whole backline converged on one spot instead of leaving a single
        # designated catcher. The active fullback (real last line of deep
        # cover) is the designated catcher; if subbed off/sin-binned, the
        # nearest active receiving-side player to the landing point takes
        # over that role instead (never leave nobody assigned to catch).
        receiving_pool = [a for a in self.state.active_agents_for(receiving_side)]
        designated_catcher = next((a for a in receiving_pool if a.position == Position.FULLBACK), None)
        if designated_catcher is None and receiving_pool:
            designated_catcher = min(
                receiving_pool, key=lambda a: math.hypot(a.x - landing_point[0], a.y - landing_point[1])
            )

        for agent in self.state.agents:
            if agent is carrier:
                continue
            if agent.team_side == kicking_side:
                agent.state = PlayerState.CHASING_KICK
                agent.target = landing_point
            elif agent.team_side == receiving_side:
                agent.state = PlayerState.DRIFTING
                if agent is designated_catcher:
                    agent.target = landing_point
                else:
                    # Only close PART of the way, holding width/depth for
                    # support instead of crowding the catch.
                    agent.target = (
                        agent.x + (landing_point[0] - agent.x) * 0.4,
                        agent.y + (landing_point[1] - agent.y) * 0.2,
                    )

        self.events.append(
            {
                "type": "kick",
                "t": self.state.clock_seconds,
                "kicker": carrier.player.name,
                "team": kicking_side,
                "from": carrier.pos(),
                "landing": landing_point,
            }
        )

    def _step_kick_in_flight(self, dt: float) -> None:
        if not self.state.kick_ball_landed:
            elapsed = self.state.clock_seconds - (self.state.kick_started_at or self.state.clock_seconds)
            progress = max(0.0, min(1.0, elapsed / KICK_FLIGHT_DURATION_S))
            start = self.state.kick_start_point or (self.state.ball.x, self.state.ball.y)
            end = self.state.kick_landing_point or start
            self.state.ball.x = start[0] + (end[0] - start[0]) * progress
            self.state.ball.y = start[1] + (end[1] - start[1]) * progress
        # Once landed, the ball stays put (loose on the ground) while chasers
        # - already steering toward `kick_landing_point` since `_execute_kick`
        # - keep closing the distance; see the catch-radius check in `step()`.

        for agent in self.state.agents:
            target = agent.target if agent.target is not None else agent.pos()
            self._move_agent(agent, target, dt)

    def _step_pass_in_flight(self, dt: float) -> None:
        """Interpolate the ball along its pass flight; resolve once the short
        duration elapses (backlog #7 - no more instant pass teleport)."""
        started_at = self.state.pass_started_at
        duration = self.state.pass_duration_s
        start = self.state.pass_start_point
        end = self.state.pass_end_point
        if started_at is None or duration is None or start is None or end is None:
            # Defensive fallback - should not happen given how this is set,
            # but never leave the ball stuck mid-air with no way out.
            self._resolve_pass()
            return

        elapsed = self.state.clock_seconds - started_at
        if elapsed >= duration:
            self._resolve_pass()
            return

        progress = max(0.0, min(1.0, elapsed / duration))
        self.state.ball.x = start[0] + (end[0] - start[0]) * progress
        self.state.ball.y = start[1] + (end[1] - start[1]) * progress

    def _resolve_pass(self) -> None:
        receiver = self.state.pass_receiver
        if receiver is not None:
            # Phase 8 deep calibration R3: a real knock-on chance (scaled by
            # the receiver's real `handling` attribute) on every pass
            # reception - the engine previously had no handling-error
            # mechanism at all, so EVERY scrum came from the rare ruck-
            # infringement roll, leaving scrum counts far below real rugby's
            # ~10-18/match. A dropped reception is an immediate knock-on:
            # scrum put-in to the side that did NOT drop it.
            if self.rng.random() < passing.knock_on_chance(receiver):
                defending_side = "away" if receiver.team_side == "home" else "home"
                knock_point = (receiver.x, receiver.y)
                self.events.append(
                    {
                        "type": "knock_on",
                        "t": self.state.clock_seconds,
                        "player": receiver.player.name,
                        "team": receiver.team_side,
                    }
                )
                self.state.referee.log(
                    self.state, "knock_on", team=receiver.team_side, player=receiver.player.name
                )
                self.state.pass_started_at = None
                self.state.pass_start_point = None
                self.state.pass_end_point = None
                self.state.pass_duration_s = None
                self.state.pass_receiver = None
                self.state.pass_passer_side = None
                self.state.ball.carrier = None
                self.state.ball.flight_state = BallFlightState.HELD
                self._start_scrum(knock_point, put_in_side=defending_side)
                return

            # The flight duration is short (0.15-0.4s) and the receiver kept
            # moving on its own pre-pass target the whole time (see step()'s
            # in-flight branch) rather than running toward a fixed catch
            # point - handing the ball to the receiver's own CURRENT position
            # avoids a second, final teleport from the flight's fixed end
            # point to wherever the receiver actually ended up.
            self.state.ball.carrier = receiver
            self.state.ball.owner_team = receiver.team_side
            self.state.ball.x, self.state.ball.y = receiver.x, receiver.y
            self.state.ball.flight_state = BallFlightState.HELD
            receiver.state = PlayerState.CARRYING
            receiver.carry_anchor_y = receiver.y

        self.state.pass_started_at = None
        self.state.pass_start_point = None
        self.state.pass_end_point = None
        self.state.pass_duration_s = None
        self.state.pass_receiver = None
        self.state.pass_passer_side = None

    def _nearest_kick_chaser_within_catch_radius(self) -> Optional[PlayerAgent]:
        landing_point = self.state.kick_landing_point
        if landing_point is None:
            return None
        candidates = [
            a
            for a in self.state.agents
            if a.state in (PlayerState.CHASING_KICK, PlayerState.DRIFTING)
        ]
        if not candidates:
            return None
        nearest = min(candidates, key=lambda a: math.hypot(a.x - landing_point[0], a.y - landing_point[1]))
        if math.hypot(nearest.x - landing_point[0], nearest.y - landing_point[1]) <= KICK_CATCH_RADIUS_M:
            return nearest
        return None

    def _resolve_kick(self, forced_receiver: Optional[PlayerAgent] = None) -> None:
        landing_point = self.state.kick_landing_point or (HALFWAY_X, 35.0)
        kicking_side = self.state.kick_kicking_side or "home"
        receiving_side = "away" if kicking_side == "home" else "home"

        if forced_receiver is not None:
            # A real chaser actually reached the loose ball (within
            # KICK_CATCH_RADIUS_M) - recover it right where they are, no snap.
            receiver = forced_receiver
            winning_side = receiver.team_side
            outcome = "kicking_team_recovers" if winning_side == kicking_side else "receiving_team_recovers"
        else:
            # Fallback: nobody got within catch range inside the extended
            # contest window (rare) - resolve with the usual attribute
            # contest using each side's nearest-to-landing agent, same as
            # before this fix, so a kick can never stall forever.
            kicking_agents = self.state.active_agents_for(kicking_side)
            receiving_agents = self.state.active_agents_for(receiving_side)
            result = kicking.resolve_kick_recovery(
                landing_point, kicking_agents, receiving_agents, self.rng,
                kick_style=self.state.kick_style or "auto",
            )
            winning_side = kicking_side if result["outcome"] == "kicking_team_recovers" else receiving_side
            receiver = result["receiver"] or self.state.active_agents_for(winning_side)[0]
            outcome = result["outcome"]

        self.events.append(
            {
                "type": "kick_resolved",
                "t": self.state.clock_seconds,
                "outcome": outcome,
                "kicking_side": kicking_side,
                "winning_side": winning_side,
                "landing": landing_point,
                "receiver_distance_to_landing": math.hypot(receiver.x - landing_point[0], receiver.y - landing_point[1]),
            }
        )

        # No position snap - the receiver recovers the ball wherever they
        # actually are (at/near the landing point, having run there).
        self._hand_ball_to(receiver, winning_side, receiver.pos())

        self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY
        self.state.kick_started_at = None
        self.state.kick_start_point = None
        self.state.kick_landing_point = None
        self.state.kick_kicking_side = None
        self.state.kick_style = None
        self.state.kick_ball_landed = False

    def _score_try(self, carrier: PlayerAgent) -> None:
        """Phase 6.75: try scored immediately (points + event + referee log).

        Fix round (2026-12-19, user-reported "looks like a scrum pile, then
        play restarts from a corner"): the conversion attempt and the
        kickoff-equivalent restart are now deliberately DEFERRED until the
        celebration window ends, instead of all three (celebrate, convert,
        restart-teleport-all-30-agents) happening in the exact same tick as
        the try. The old same-tick `_restart_after_score` call teleported all
        ~26 non-celebrating agents from both teams straight into their
        midfield kickoff formation in one frame, which - visually, right next
        to the 4 agents converging on the try point - looked exactly like
        everyone piling into a scrum. See `_start_celebration` and
        `step()`'s `post_try_pending` handling for the new celebrate ->
        opponent-resets -> convert -> restart sequence.
        """
        # Advantage law: a try is the clearest possible advantage
        # realized - clear any pending advantage unconditionally (whichever
        # side scored) so a stale entry can't later misfire the turnover
        # check in `step()` against the next phase of play.
        self.advantage_pending = None

        scoring_side = carrier.team_side
        if scoring_side == "home":
            self.state.score_home += scoring.TRY_POINTS
        else:
            self.state.score_away += scoring.TRY_POINTS

        self.events.append(
            {
                "type": "try",
                "t": self.state.clock_seconds,
                "team": scoring_side,
                "scorer": carrier.player.name,
                "score_home": self.state.score_home,
                "score_away": self.state.score_away,
            }
        )

        self.state.referee.log(self.state, "try", team=scoring_side, scorer=carrier.player.name)

        # Momentum trigger (see MOMENTUM_* in `match_engine.py`): scoring
        # side swings up, conceding side swings down.
        conceding_side = "away" if scoring_side == "home" else "home"
        self.state.bump_team_momentum(scoring_side, +1)
        self.state.bump_team_momentum(conceding_side, -1)

        end_at = self.state.clock_seconds + CELEBRATION_DURATION_S
        self._start_celebration(scoring_side, carrier, end_at)

        # The conversion kick and the kickoff-equivalent restart are now
        # resolved later, in `step()`, once `end_at` passes - see
        # `post_try_pending` handling right after `_step_celebrations()`.
        self.state.post_try_pending = {
            "scoring_side": scoring_side,
            "try_x": carrier.x,
            "try_y": carrier.y,
            "end_at": end_at,
        }

    def _start_celebration(self, scoring_side: str, scorer: PlayerAgent, end_at: float) -> None:
        """Phase 7.6: the scorer + up to `CELEBRATION_MAX_PLAYERS - 1` nearest
        active teammates briefly converge on the scorer's own position and
        pause there until `end_at`. Purely cosmetic - no new
        attribute/mechanic, just a scripted movement/pause window, following
        the same temporary-exclusion shape Phase 7.5 already established for
        substitution animations (`celebration_until` mirrors
        `sub_animation_until`).

        Fix round (2026-12-19): every OTHER active agent on the pitch (both
        the scoring side's non-celebrating players AND the whole conceding
        side) is now given a walking target toward its own kickoff-formation
        spot right away, instead of standing still/running normal open-play
        AI until an instant same-tick teleport at the final restart. Since
        `step()` skips `utility_ai.update_decisions()` for the whole
        celebration window (see `post_try_pending` handling), these targets
        are never overwritten - everyone not celebrating gradually walks back
        into position over the celebration window, so the eventual restart
        is a small/invisible correction instead of a sudden 26-agent
        mass-convergence."""
        teammates = [a for a in self.state.active_agents_for(scoring_side) if a is not scorer]
        teammates.sort(key=lambda a: (a.x - scorer.x) ** 2 + (a.y - scorer.y) ** 2)
        celebrants = [scorer] + teammates[: CELEBRATION_MAX_PLAYERS - 1]

        point = scorer.pos()
        for agent in celebrants:
            agent.target = point
            agent.vx, agent.vy = 0.0, 0.0
            agent.celebration_until = end_at

        self.state.celebration_events.append(
            {
                "team": scoring_side,
                "scorer": scorer.player.name,
                "point": point,
                "start_at": self.state.clock_seconds,
                "end_at": end_at,
                "agents": celebrants,
            }
        )

        celebrant_ids = {id(a) for a in celebrants}
        for team_side in ("home", "away"):
            layout = starting_positions(team_side)
            for agent in self.state.active_agents_for(team_side):
                if id(agent) in celebrant_ids:
                    continue
                x, y = layout[agent.position]
                agent.target = (x, y)
                agent.state = PlayerState.HOLDING_POSITION

    def _step_celebrations(self) -> None:
        """Phase 7.6: once a celebration's pause window elapses, reposition its
        celebrants into their own kickoff formation spot (the same layout
        `_restart_after_score` already used for every other agent) and clear
        `celebration_until` so they rejoin normal AI decisions. Runs every
        tick, mirroring `_step_substitution_animations`."""
        if not self.state.celebration_events:
            return
        still_active = []
        for record in self.state.celebration_events:
            if self.state.clock_seconds < record["end_at"]:
                still_active.append(record)
                continue
            team_side = record["team"]
            layout = starting_positions(team_side)
            for agent in record["agents"]:
                x, y = layout[agent.position]
                agent.x, agent.y = x, y
                agent.vx, agent.vy = 0.0, 0.0
                agent.target = None
                agent.state = PlayerState.HOLDING_POSITION
                agent.celebration_until = None
        self.state.celebration_events = still_active

    def _resolve_conversion(self, scoring_side: str, try_y: float) -> None:
        kicker = scoring.best_kicker(self.state.active_agents_for(scoring_side))
        if kicker is None:
            return
        # Conversion distance approximated from how far out (laterally) from
        # the posts (y=35, pitch centre) the try was scored, plus a fixed
        # stand-back distance - a simplification, not a real kick geometry.
        distance_m = abs(try_y - 35.0) + 15.0
        chance = scoring.goal_kick_success_chance(kicker, distance_m)
        success = self.rng.random() < chance
        if success:
            if scoring_side == "home":
                self.state.score_home += scoring.CONVERSION_POINTS
            else:
                self.state.score_away += scoring.CONVERSION_POINTS

        self.events.append(
            {
                "type": "conversion",
                "t": self.state.clock_seconds,
                "team": scoring_side,
                "kicker": kicker.player.name,
                "success": success,
                "chance": round(chance, 3),
                "score_home": self.state.score_home,
                "score_away": self.state.score_away,
            }
        )
        # Momentum trigger (see MOMENTUM_* in `match_engine.py`): per-kicker,
        # not team-wide - mirrors the Old Engine's own conversion trigger.
        bump_agent_momentum(kicker, +1 if success else -1, self.state.clock_seconds)

    def _maybe_tactical_sub(self) -> None:
        """Phase 7: AI-side tactical/fatigue substitution, rolled once per
        ruck resolution per side (this engine's closest recurring analogue to
        `match_engine.py`'s once-per-drive roll - same reuse `cards.py`'s own
        periodic roll already made of this event). Only even considered when
        a side's most fatigued ACTIVE agent has genuinely dropped below
        `TACTICAL_SUB_FATIGUE_THRESHOLD` - an idle/fresh side never subs.
        Picks the bench player who best fits the SAME position (mirrors
        `match_engine.py`'s `apply_substitution` default fallback -
        `max(bench, key=rating_at(position))`) and hands both agents off to
        `_start_substitution_animation` (Phase 7.5) rather than swapping them
        in place instantly - the walk-off/walk-on itself is driven every tick
        by `_step_substitution_animations`."""
        for team_side in ("home", "away"):
            bench = self._bench[team_side]
            if not bench or self._subs_used[team_side] >= MAX_SUBS_PER_TEAM:
                continue
            active = self.state.active_agents_for(team_side)
            if not active:
                continue
            tired = min(active, key=lambda a: a.stamina)
            if tired.stamina >= TACTICAL_SUB_FATIGUE_THRESHOLD:
                continue
            # Never substitute the current ball carrier mid-play - swapping
            # who's holding the ball out from under an in-progress phase of
            # play is a presentation/engine-complexity headache this phase
            # doesn't need to solve; the fatigue roll simply waits for the
            # next tick where that agent isn't carrying.
            if self.state.ball.carrier is tired:
                continue
            if self.rng.random() >= P_TACTICAL_SUB_PER_RUCK:
                continue

            replacement_player = max(bench, key=lambda p: p.rating_at(tired.position))
            bench.remove(replacement_player)
            self._subs_used[team_side] += 1
            self._start_substitution_animation(team_side, tired, replacement_player)

    def _start_substitution_animation(
        self, team_side: str, outgoing: PlayerAgent, replacement_player, reason: str = "fatigue",
    ) -> None:
        """Phase 7.5 / 7.19: begin the walk-off - the outgoing agent is
        re-targeted toward the nearest corner flag (physically steered there
        by the existing `_move_agent`/`arrive()` machinery, over however long
        that actual trip takes at `SUBSTITUTION_JOG_SPEED_MS`, not
        teleported) and is marked `sub_animation_until` so `active_agents_for`
        excludes it from every
        gameplay decision (ruck joiners, defensive line, receiver pools, AI
        decisions, etc.) for the animation's duration - identical exclusion
        mechanism Phase 6.95 already built for sent-off/sin-binned agents.

        Phase 7.19 made this explicitly sequential (the outgoing player must
        fully leave before the replacement appears, per user feedback that
        both walking at once looked wrong) and routed the walk-off through
        the nearest corner rather than the nearest touchline point, so the
        animation reads as "leaving the pitch" rather than just stepping
        sideways. `replacement_player` is kept on the record (not yet turned
        into an agent) - `_step_substitution_animations` spawns the incoming
        `PlayerAgent` only once the outgoing one has actually been removed
        from `state.agents`, which is also what finally lets the outgoing
        player's dot disappear instead of being held at the clamped pitch
        edge by `_clamp_to_field`."""
        vacated_point = outgoing.pos()
        sideline_y = FIELD_Y_MIN if outgoing.y <= (FIELD_Y_MIN + FIELD_Y_MAX) / 2 else FIELD_Y_MAX
        pitch_mid_x = (FIELD_X_MIN + FIELD_X_MAX) / 2
        corner_x = FIELD_X_MIN if outgoing.x <= pitch_mid_x else FIELD_X_MAX
        exit_point = (corner_x, sideline_y)
        walk_off_distance = math.dist(vacated_point, exit_point)
        walk_off_speed = outgoing.effective_max_speed_ms() * SUBSTITUTION_JOG_FACTOR
        walk_off_duration = max(SUBSTITUTION_ANIM_DURATION_S / 2, walk_off_distance / walk_off_speed)
        walk_off_end_at = self.state.clock_seconds + walk_off_duration

        outgoing.target = exit_point
        outgoing.sub_animation_until = walk_off_end_at

        self.state.substitution_animations.append(
            {
                "stage": "walk_off",
                "team": team_side,
                "outgoing": outgoing,
                "replacement_player": replacement_player,
                "exit_point": exit_point,
                "vacated_point": vacated_point,
                "position": outgoing.position.value,
                "start_at": self.state.clock_seconds,
                "end_at": walk_off_end_at,
                "out_stamina": round(outgoing.stamina, 1),
                "reason": reason,
            }
        )

    def _step_substitution_animations(self) -> None:
        """Phase 7.5 / 7.19: advances each substitution through its two
        sequential stages, run every tick before the phase-of-play branches
        (a substitution plays out in parallel with ongoing rucks/open-play/
        etc, not as a phase of its own):

        - "walk_off": once the outgoing agent's timer elapses, it is removed
          from `state.agents` outright (this is what actually lets it vanish
          from the rendered pitch, since `_clamp_to_field` would otherwise
          hold any agent still in the list at the pitch boundary). Only then
          is the incoming `PlayerAgent` spawned, at the same exit point,
          targeted back at the vacated spot - so the replacement visibly
          enters only after the outgoing player is gone, not alongside them.
        - "walk_on": once the incoming agent's own timer elapses it drops
          its `sub_animation_until` marker and becomes a normal active agent
          holding its new position; the substitution event is recorded.
        """
        if not self.state.substitution_animations:
            return
        still_in_progress = []
        for record in self.state.substitution_animations:
            if self.state.clock_seconds < record["end_at"]:
                still_in_progress.append(record)
                continue

            if record["stage"] == "walk_off":
                outgoing: PlayerAgent = record["outgoing"]
                self.state.agents.remove(outgoing)

                exit_point = record["exit_point"]
                vacated_point = record["vacated_point"]
                incoming = PlayerAgent.from_player(
                    record["replacement_player"], outgoing.position, record["team"], exit_point[0], exit_point[1],
                    form_level=self._player_form.get(id(record["replacement_player"]), 0),
                    momentum_level=self._player_momentum.get(id(record["replacement_player"]), 0),
                    clock_seconds=self.state.clock_seconds,
                )
                incoming.target = vacated_point
                walk_on_distance = math.dist(exit_point, vacated_point)
                walk_on_speed = incoming.effective_max_speed_ms() * SUBSTITUTION_JOG_FACTOR
                walk_on_duration = max(SUBSTITUTION_ANIM_DURATION_S / 2, walk_on_distance / walk_on_speed)
                walk_on_end_at = self.state.clock_seconds + walk_on_duration
                incoming.sub_animation_until = walk_on_end_at
                self.state.agents.append(incoming)

                record["stage"] = "walk_on"
                record["incoming"] = incoming
                record["end_at"] = walk_on_end_at
                still_in_progress.append(record)
                continue

            outgoing = record["outgoing"]
            incoming = record["incoming"]
            incoming.sub_animation_until = None
            incoming.state = PlayerState.HOLDING_POSITION
            incoming.target = incoming.pos()

            event = {
                "type": "substitution",
                "t": self.state.clock_seconds,
                "team": record["team"],
                "out": outgoing.player.name,
                "in": incoming.player.name,
                "position": record["position"],
                "reason": record["reason"],
                "out_stamina": record["out_stamina"],
            }
            self.events.append(event)
            self.state.substitutions.append(event)
        self.state.substitution_animations = still_in_progress

    def _maybe_injure_from_pool(self, candidates, chance: float) -> None:
        """Rolls a single injury against a fatigue-weighted pick from
        `candidates` (reuses `injuries.pick_fatigue_weighted_victim`, same
        weighting `match_engine.py`'s `_apply_injury` uses). A no-op if the
        roll misses or the pool is empty - called once per contact-resolution
        event (ruck/scrum/maul-drive-tick), this engine's own recurring
        analogues to the old engine's once-per-drive roll."""
        active = [a for a in candidates if a.is_active_at(self.state.clock_seconds)]
        if not active or not injuries.maybe_roll_injury(self.rng, chance):
            return
        victim = injuries.pick_fatigue_weighted_victim(self.rng, active)
        if victim is not None:
            self._apply_injury(victim)

    def _apply_injury(self, agent: PlayerAgent) -> None:
        """Marks `agent` permanently out for the rest of the match (same
        exclusion effect as a red card, but recorded/reported separately -
        see `PlayerAgent.injured`) and, if the team has bench cover left at
        that position, routes a replacement through the EXACT SAME
        walk-off/walk-on substitution machinery `_maybe_tactical_sub`/
        `manual_substitute` already use, rather than inventing a second
        substitution path. No cover left -> the team plays a player down for
        the rest of the match, same real-law consequence as a red card with
        no replacement."""
        team_side = agent.team_side
        severity, injury_type, layoff_matches = injuries.roll_injury_details(self.rng)
        agent.injured = True

        detail = {
            "clock": self.state.clock_seconds,
            "team": team_side,
            "player": agent.player.name,
            "position": agent.position.value,
            "type": injury_type,
            "severity": severity,
            "layoff_matches": layoff_matches,
        }
        self.state.injuries.append(detail)
        self.events.append({"type": "injury", "t": self.state.clock_seconds, **detail})
        self.state.referee.log(self.state, "injury", **detail)

        bench = self._bench[team_side]
        if bench and self._subs_used[team_side] < MAX_SUBS_PER_TEAM:
            replacement_player = max(bench, key=lambda p: p.rating_at(agent.position))
            bench.remove(replacement_player)
            self._subs_used[team_side] += 1
            self._start_substitution_animation(team_side, agent, replacement_player, reason="injury")
        else:
            # No cover left - park the agent off the pitch immediately
            # (same visual treatment `cards.py` gives a red card with no
            # replacement), since there's no incoming player to animate a
            # walk-on for.
            agent.state = PlayerState.HOLDING_POSITION
            agent.x = -10.0
            agent.y = cards.SIN_BIN_Y
            agent.target = agent.pos()

    def manual_substitute(self, team_side: str, position: Position, bench_player) -> bool:
        """Phase 7.9c: the "pause, make a substitution" manager control -
        same `_start_substitution_animation` walk-off/walk-on mechanism
        Phase 7.5 built for `_maybe_tactical_sub`'s AI heuristic, just
        triggered by a direct user action instead. Returns False (no-op)
        for a request that can't be honored: no active on-field agent
        currently holds `position`, `bench_player` isn't actually on this
        side's own bench, or the 8-per-match cap (mirrors
        `match_engine.py`'s own `MAX_SUBSTITUTIONS`) is already used up."""
        if self._subs_used[team_side] >= MAX_SUBS_PER_TEAM:
            return False
        bench = self._bench[team_side]
        if bench_player not in bench:
            return False
        outgoing = next(
            (a for a in self.state.active_agents_for(team_side) if a.position == position), None,
        )
        if outgoing is None:
            return False
        bench.remove(bench_player)
        self._subs_used[team_side] += 1
        self._start_substitution_animation(team_side, outgoing, bench_player)
        return True

    def manual_swap_positions(self, team_side: str, position_a: Position, position_b: Position) -> bool:
        """Phase 7.9c: swaps two of a team's own ON-FIELD agents between
        their two positions (e.g. fly-half <-> fullback mid-match) - not a
        substitution, mirrors `match_engine.py`'s own `swap_positions`.
        Both positions must currently be filled by an ACTIVE (not mid-
        substitution/celebration/sent-off) agent, and must be different."""
        if position_a == position_b:
            return False
        agent_a = next(
            (a for a in self.state.active_agents_for(team_side) if a.position == position_a), None,
        )
        agent_b = next(
            (a for a in self.state.active_agents_for(team_side) if a.position == position_b), None,
        )
        if agent_a is None or agent_b is None:
            return False
        agent_a.position, agent_b.position = agent_b.position, agent_a.position
        agent_a.depth_offset, agent_b.depth_offset = agent_b.depth_offset, agent_a.depth_offset
        agent_a.lane_offset, agent_b.lane_offset = agent_b.lane_offset, agent_a.lane_offset
        return True

    def update_tactics(self, team_side: str, tactics: dict) -> None:
        """Phase 7.9c: a real mid-match tactical switch (not just the Phase
        7.9 pre-match-only choice) - rebuilds that side's own `TacticalStance`
        (`build_stance`, same Phase 7 parser every caller already uses) and
        updates `self.state.team_tactics`'s own snapshot so the frontend's
        tactics panel reflects the change immediately, mirroring
        `match_engine.py`'s own `update_tactics`."""
        stance = build_stance(tactics)
        if team_side == "home":
            self._home_stance = stance
        else:
            self._away_stance = stance
        self.state.team_tactics[team_side] = stance_dict(stance)

    def _average_scrum_rating(self, team_side: str) -> float:
        forwards = [a for a in self.state.active_agents_for(team_side) if a.position in FORWARDS]
        if not forwards:
            return 50.0
        return sum(a.player.attributes.scrummaging for a in forwards) / len(forwards)

    def _decide_penalty_choice(self, awarded_side: str, other_side: str, distance_m: float) -> str:
        """Phase 7: a real `PENALTY_CHOICES`-shaped decision (posts/touch/
        quick_tap/scrum, see `team_tactics.py`'s docstring and
        `match_engine.py`'s own `PENALTY_CHOICES`), resolved by a simple
        situational heuristic since this demo-only engine has no live
        human-decision UI hook yet (see Phase 7's scope note) - mirrors the
        REAL AI auto-pick shape `match_engine.py`'s own `_apply_penalty_decision`
        uses when `choice=None` (zone-gated kick-for-goal, else an alternative),
        extended with this engine's own `kick_tendency` tactic and a genuine
        scrum-strength comparison for the "elect a scrum" option (real World
        Rugby law 20.3/20.4 - a scrum-dominant side can realistically prefer a
        put-in over a long kick to touch)."""
        kick_tendency = self._stances()[awarded_side].kick_tendency
        if distance_m <= scoring.PENALTY_KICK_MAX_RANGE_M:
            # In kickable range: almost always go for the posts, same as the
            # real engine's zone-gated default - but a strongly ball-in-hand
            # side (kick_tendency <= -0.5) occasionally prefers to keep the
            # ball alive with a quick tap instead of banking a sure 3.
            if kick_tendency <= -0.5 and self.rng.random() < 0.35:
                return "quick_tap"
            return "posts"

        # Out of kickable range: a scrum-dominant pack may elect a scrum
        # (real law 20.3/20.4, see `PENALTY_CHOICES`'s own comment) for a
        # territorial/pushover advantage; otherwise kick to touch for
        # territory, with a strongly ball-in-hand side sometimes tapping
        # instead.
        scrum_edge = self._average_scrum_rating(awarded_side) - self._average_scrum_rating(other_side)
        if scrum_edge >= 8.0 and self.rng.random() < 0.5:
            return "scrum"
        if kick_tendency <= -0.4 and self.rng.random() < 0.3:
            return "quick_tap"
        return "touch"

    def _award_penalty(self, awarded_side: str, point: tuple) -> None:
        """Phase 6.75 base mechanic, extended Phase 7 with a real 4-way
        `PENALTY_CHOICES` decision (see `_decide_penalty_choice`) instead of
        always auto-resolving posts-or-tap-and-go.

        Phase 7.9c: a side named in `self.manual_penalty_sides` (the human-
        controlled side in a live-controlled session, see
        `api_spatial_demo.py`'s `/decide_penalty` endpoint) does NOT get this
        choice auto-picked - the engine instead parks it in
        `self.pending_penalty` and pauses (`self.paused = True`, checked at
        the top of `step()`) until `resolve_pending_decision` is called with
        the manager's own choice, mirroring `match_engine.py`'s own
        `_pending_penalty`/`resolve_pending_decision` pause-for-a-decision
        shape exactly."""
        self.events.append(
            {"type": "penalty_awarded", "t": self.state.clock_seconds, "team": awarded_side, "point": point}
        )
        self.state.referee.log(self.state, "penalty_awarded", team=awarded_side, point=point)

        distance_m = scoring.distance_to_posts(awarded_side, point)
        other_side = "away" if awarded_side == "home" else "home"

        if awarded_side in self.manual_penalty_sides:
            self.pending_penalty = {
                "team": awarded_side,
                "point": point,
                "distance_m": round(distance_m, 1),
                "can_go_for_posts": distance_m <= scoring.PENALTY_KICK_MAX_RANGE_M,
            }
            self.paused = True
            return

        # Advantage law: real-law advantage - if the awarded side
        # already has the ball in open play (true for the offside and
        # dangerous-tackle call sites, never for a scrum/lineout foul, where
        # the ball is still dead and there is nothing to play advantage
        # with), let play continue instead of stopping it dead for the
        # penalty. Deliberately scoped out of `manual_penalty_sides` above -
        # a live-controlled human manager still gets the original immediate
        # pause-for-decision behavior unchanged. See `step()` and the
        # lineout-formation call site for how this resolves (realized,
        # reverted-by-turnover, reverted-by-kick-to-touch).
        carrier = self.state.ball.carrier
        if carrier is not None and carrier.team_side == awarded_side:
            self.advantage_pending = {
                "team": awarded_side,
                "offending_side": other_side,
                "point": point,
                "distance_m": distance_m,
                "started_t": self.state.clock_seconds,
            }
            self.events.append({"type": "advantage_playing", "t": self.state.clock_seconds, "team": awarded_side})
            self.state.referee.log(self.state, "advantage_playing", team=awarded_side)
            return

        choice = self._decide_penalty_choice(awarded_side, other_side, distance_m)
        self.events.append({"type": "penalty_choice", "t": self.state.clock_seconds, "team": awarded_side, "choice": choice})
        self._apply_penalty_choice(awarded_side, other_side, point, distance_m, choice)

    def _resolve_deferred_penalty(self, pending: dict) -> None:
        """Advantage law: brings play back for the original penalty
        once advantage is over without being realized (see
        `_award_penalty`'s advantage-deferral branch and `step()`'s per-tick
        check) - the offending side has regained clean possession, or the
        advantaged side's own carrier has been driven into touch (a kick to
        touch does NOT count as advantage realized, same as the real law).
        Reuses `_decide_penalty_choice`/`_apply_penalty_choice` exactly as
        the immediate-resolution path in `_award_penalty` does, just later."""
        awarded_side = pending["team"]
        other_side = pending["offending_side"]
        self.events.append({"type": "advantage_over", "t": self.state.clock_seconds, "team": awarded_side, "realized": False})
        self.state.referee.log(self.state, "advantage_over", team=awarded_side, realized=False)
        choice = self._decide_penalty_choice(awarded_side, other_side, pending["distance_m"])
        self.events.append({"type": "penalty_choice", "t": self.state.clock_seconds, "team": awarded_side, "choice": choice})
        self._apply_penalty_choice(awarded_side, other_side, pending["point"], pending["distance_m"], choice)

    def resolve_pending_decision(self, choice: str) -> None:
        """Phase 7.9c: applies the human manager's own choice for whatever
        penalty `self.pending_penalty` is currently parked on (set by
        `_award_penalty` for a `manual_penalty_sides` team), then unpauses -
        same name/shape as `match_engine.py`'s own `resolve_pending_decision`
        so `api_spatial_demo.py`'s endpoint reads exactly like
        `api_single_match.py`'s `/decide_penalty` one."""
        pending = self.pending_penalty
        if pending is None:
            return
        if choice not in PENALTY_CHOICES:
            choice = "posts" if pending["can_go_for_posts"] else "touch"
        awarded_side = pending["team"]
        other_side = "away" if awarded_side == "home" else "home"
        self.pending_penalty = None
        self.paused = False
        self.events.append({"type": "penalty_choice", "t": self.state.clock_seconds, "team": awarded_side, "choice": choice})
        self._apply_penalty_choice(awarded_side, other_side, pending["point"], pending["distance_m"], choice)

    def _apply_penalty_choice(self, awarded_side: str, other_side: str, point: tuple, distance_m: float, choice: str) -> None:
        """The actual posts/scrum/touch/quick_tap resolution, factored out of
        `_award_penalty` so both the AI auto-pick path and the manual
        `resolve_pending_decision` path (Phase 7.9c) share one implementation
        instead of two copies that could drift apart."""
        if choice == "posts":
            kicker = scoring.best_kicker(self.state.active_agents_for(awarded_side))
            chance = scoring.goal_kick_success_chance(kicker, distance_m) if kicker is not None else 0.0
            success = self.rng.random() < chance
            if success:
                if awarded_side == "home":
                    self.state.score_home += scoring.PENALTY_POINTS
                else:
                    self.state.score_away += scoring.PENALTY_POINTS

            self.events.append(
                {
                    "type": "penalty_kick",
                    "t": self.state.clock_seconds,
                    "team": awarded_side,
                    "success": success,
                    "chance": round(chance, 3),
                    "score_home": self.state.score_home,
                    "score_away": self.state.score_away,
                }
            )

            # Momentum trigger (see MOMENTUM_* in `match_engine.py`):
            # per-kicker, not team-wide - mirrors the Old Engine's own
            # penalty-goal trigger. `kicker` can be `None` on an empty
            # active-agents list; nothing to bump in that case.
            if kicker is not None:
                bump_agent_momentum(kicker, +1 if success else -1, self.state.clock_seconds)

            if success:
                self._restart_after_score(other_side)
                return
            # A missed penalty at goal goes dead - possession to the other
            # side at roughly that point (a simplification of a 22m dropout).
            new_carrier = ruck.select_exit_receiver(point, scoring.attack_direction(other_side), self.state.active_agents_for(other_side))
            if new_carrier is not None:
                self._hand_ball_to(new_carrier, other_side, point)
            return

        if choice == "scrum":
            self._start_scrum(point, put_in_side=awarded_side)
            return

        if choice == "touch":
            # A kick to touch that the AWARDED side itself throws in to (not
            # the opposite-side-throws-in rule `_start_lineout` uses for a
            # carrier simply running out of bounds) - territory gained, ball
            # stays with the team that won the penalty, same real-rugby shape
            # as `match_engine.py`'s own "touch" choice.
            self.state.phase_of_play = PhaseOfPlay.LINEOUT
            self.state.lineout_started_at = self.state.clock_seconds
            self.state.lineout_point = point
            self.state.lineout_throwing_side = awarded_side
            self.state.ruck_started_at = None
            self.state.ruck_joiner_ids = []
            self.state.ruck_point = None
            formation_targets = self._lineout_formation_targets(point, awarded_side)
            for agent in self.state.agents:
                if agent.position in FORWARDS:
                    agent.state = PlayerState.RUCK_JOINING
                    agent.target = formation_targets.get(id(agent), agent.pos())
                else:
                    agent.state = PlayerState.HOLDING_POSITION
                    agent.target = agent.pos()
            # Same jump-highlight pick as `_start_lineout` (see
            # `PlayerAgent.lineout_jump_until`'s own comment) - this is a
            # second, separate lineout-formation code path (a penalty
            # electing touch, rather than a carrier simply running out of
            # bounds), easy to miss when adding a feature to "the" lineout
            # setup since there are genuinely two of them.
            for team_side in ("home", "away"):
                forwards = [a for a in self.state.active_agents_for(team_side) if a.position in FORWARDS]
                if forwards:
                    self.rng.choice(forwards).lineout_jump_until = self.state.clock_seconds + LINEOUT_DURATION_S
            self.events.append(
                {"type": "lineout_formed", "t": self.state.clock_seconds, "throwing_side": awarded_side, "point": point}
            )
            return

        # "quick_tap": the awarded team keeps the ball and play just resumes
        # from the penalty mark.
        self.events.append({"type": "penalty_tap_and_go", "t": self.state.clock_seconds, "team": awarded_side})
        new_carrier = ruck.select_exit_receiver(point, scoring.attack_direction(awarded_side), self.state.active_agents_for(awarded_side))
        if new_carrier is not None:
            self._hand_ball_to(new_carrier, awarded_side, point)

    def _attempt_drop_goal(self, carrier: PlayerAgent) -> None:
        scoring_side = carrier.team_side
        distance_m = scoring.distance_to_posts(scoring_side, carrier.pos())
        chance = scoring.goal_kick_success_chance(carrier, distance_m)
        success = self.rng.random() < chance

        self.events.append(
            {
                "type": "drop_goal",
                "t": self.state.clock_seconds,
                "team": scoring_side,
                "kicker": carrier.player.name,
                "success": success,
                "chance": round(chance, 3),
            }
        )

        if success:
            if scoring_side == "home":
                self.state.score_home += scoring.DROP_GOAL_POINTS
            else:
                self.state.score_away += scoring.DROP_GOAL_POINTS
            conceding_side = "away" if scoring_side == "home" else "home"
            self._restart_after_score(conceding_side)
        else:
            # A missed drop goal is live play in real rugby, but for this
            # phase's scope a simple turnover to the defending side (ball
            # was heading at the posts, not realistically recoverable by the
            # kicking team) is a reasonable approximation.
            other_side = "away" if scoring_side == "home" else "home"
            new_carrier = ruck.select_exit_receiver(carrier.pos(), scoring.attack_direction(other_side), self.state.active_agents_for(other_side))
            if new_carrier is not None:
                self._hand_ball_to(new_carrier, other_side, carrier.pos())

    def _half_time_due(self) -> bool:
        """True exactly when the clock has reached half-time AND the game is
        in a geometrically "quiet" moment safe to swap ends at (mirror every
        x-coordinate in the world, see `_swap_ends`) - no mid-flight kick/
        pass, no active ruck/scrum/lineout/maul formation, no try-
        celebration/conversion sequence or pending penalty decision, and no
        substitution walk-off/walk-on animation playing. Every one of these
        naturally goes back to `None`/empty at some point during ordinary
        open play (a carrier just running, nothing else in flight at that
        exact tick), so this becomes true within a tick or two of
        `HALF_TIME_SECONDS` in virtually every match - mirroring how a real
        referee actually blows for half-time at the next dead-ball moment,
        not mid-phase."""
        s = self.state
        return (
            s.clock_seconds >= HALF_TIME_SECONDS
            and s.ruck_started_at is None
            and s.scrum_started_at is None
            and s.lineout_started_at is None
            and s.maul_started_at is None
            and s.kick_started_at is None
            and s.pass_started_at is None
            and s.post_try_pending is None
            and self.pending_penalty is None
            and self.advantage_pending is None
            and not s.substitution_animations
        )

    def _swap_ends(self) -> None:
        """The real-rugby half-time end change (user-reported as entirely
        missing) - mirrors every x-coordinate in the world across the pitch
        midline (`FIELD_X_MAX - x`), so both teams genuinely swap which try
        line they're attacking. A pure geometric reflection, rather than
        touching `attack_direction`'s home/away mapping (read in ~10 files
        across this engine, from AI decision-making to kicking/scoring
        geometry): every function that assumes "home always attacks toward
        AWAY_TRY_LINE_X" stays correct exactly as written, because the whole
        world just got reflected around it instead. Only ever called from a
        verified-quiet tick (`_half_time_due`), so every transient geometric
        field not explicitly handled here (ruck/scrum/lineout/maul/kick/pass
        points, the pending-penalty mark) is already guaranteed `None`."""
        def mirror_x(x: float) -> float:
            return FIELD_X_MAX - x

        for agent in self.state.agents:
            agent.x = mirror_x(agent.x)
            agent.vx = -agent.vx
            agent.ax = -agent.ax
            agent.heading_deg = (180.0 - agent.heading_deg) % 360.0
            if agent.target is not None:
                tx, ty = agent.target
                agent.target = (mirror_x(tx), ty)

        self.state.ball.x = mirror_x(self.state.ball.x)
        self.state.field_position_x = mirror_x(self.state.field_position_x)

        self.events.append({
            "type": "half_time", "t": self.state.clock_seconds,
            "score_home": self.state.score_home, "score_away": self.state.score_away,
        })

    def _restart_after_score(self, kickoff_team: str) -> None:
        """Reset all 30 agents to a kickoff-like formation and give the ball
        to `kickoff_team`'s scrum-half, so the match keeps playing after a
        score instead of ending or lingering in a scored-but-unresolved state.
        """
        for team_side in ("home", "away"):
            layout = starting_positions(team_side)
            for agent in self.state.active_agents_for(team_side):
                x, y = layout[agent.position]
                agent.x, agent.y = x, y
                agent.vx, agent.vy = 0.0, 0.0
                agent.target = None
                agent.state = PlayerState.HOLDING_POSITION
                agent.carry_anchor_y = None
                agent.post_ruck_immunity_ticks = 0
                agent.post_ruck_distribute_ticks = 0
                agent.tackle_cooldown_ticks = 0
                agent.lineout_jump_until = None

        scrum_half = next(a for a in self.state.agents if a.team_side == kickoff_team and a.position == Position.SCRUM_HALF)
        self.state.ball.carrier = scrum_half
        self.state.ball.owner_team = kickoff_team
        self.state.ball.x, self.state.ball.y = scrum_half.x, scrum_half.y
        self.state.ball.flight_state = BallFlightState.HELD
        self.state.possession = kickoff_team
        self.state.attacking_team = kickoff_team
        self.state.phase_of_play = PhaseOfPlay.OPEN_PLAY

        # Defensive cleanup - a score can't actually occur mid-set-piece given
        # where scoring is checked in step(), but clear this state anyway so
        # nothing stale lingers into the new phase.
        self.state.ruck_started_at = None
        self.state.ruck_joiner_ids = []
        self.state.ruck_point = None
        self.state.scrum_started_at = None
        self.state.scrum_point = None
        self.state.scrum_put_in_side = None
        self.state.lineout_started_at = None
        self.state.lineout_point = None
        self.state.lineout_throwing_side = None
        self.state.maul_started_at = None
        self.state.maul_last_drive_at = None
        self.state.maul_drive_ticks_done = 0
        self.state.maul_consecutive_held_ticks = 0
        self.state.maul_point = None
        self.state.maul_attacking_side = None
        self.state.kick_started_at = None
        self.state.kick_start_point = None
        self.state.kick_landing_point = None
        self.state.kick_kicking_side = None
        self.state.kick_style = None
        self.state.kick_ball_landed = False
        self.state.pass_started_at = None
        self.state.pass_start_point = None
        self.state.pass_end_point = None
        self.state.pass_duration_s = None
        self.state.pass_receiver = None
        self.state.pass_passer_side = None

    @staticmethod
    def _clamp_to_field(agent: PlayerAgent) -> None:
        from .constants import FIELD_X_MAX, FIELD_X_MIN, FIELD_Y_MAX, FIELD_Y_MIN

        agent.x = max(FIELD_X_MIN, min(FIELD_X_MAX, agent.x))
        agent.y = max(FIELD_Y_MIN, min(FIELD_Y_MAX, agent.y))
