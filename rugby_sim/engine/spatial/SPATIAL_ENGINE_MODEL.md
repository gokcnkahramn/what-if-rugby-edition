# How the spatial engine actually decides a match

Companion reference to `rugby_sim/engine/MATCH_ENGINE_MODEL.md`, but for the
independent 30-agent continuous simulation in this package instead of the
drive-by-drive `MatchEngine`. Same purpose: document what currently drives
each mechanic's behavior, attribute-by-attribute and outcome-by-outcome, so
nobody has to reverse-engineer the code from scratch — and document
honestly what is NOT modeled, not just what is. This is a REFERENCE for the
engine's current state, not a development diary; for "why was it built this
way / what was tried and reverted," ask about the specific history if
needed - the day-to-day planning doc this used to point to has since been
retired now that the rules-compliance pass it tracked is complete.

## What kind of simulation this is

Each team fields 15 individually-simulated `PlayerAgent`s (30 total) with
real x/y pitch coordinates, updated at a fixed tick rate. Every tick,
`utility_ai.py`'s `update_decisions()` looks at the whole match state once
and assigns each agent an intent (`PlayerState`) and a movement target;
`simulation.py`'s main loop then moves agents toward their targets and
resolves whatever mechanical outcome that tick's state transitions trigger
(a tackle attempt, a pass, a ruck/scrum/lineout/maul phase, a kick, a
score). This is structurally closer to a real physical simulation than
`match_engine.py`'s drive/phase abstraction — real continuous positions,
real per-agent movement, a genuine steering/evasion layer — but it is
**not** a full physics engine: contact resolution is still probability-roll
based (see "Tackling" below), not collision/force simulation.

**Known structural tension, not fully resolved**: because every tick is a
real decision point for 30 agents, a full 80-minute match generates far
more discrete contact/phase events than either real rugby or
`match_engine.py`'s drive abstraction produces for the same duration — by
one measurement, roughly **25-30x** more total events for an otherwise
comparable matchup. Tackle/ruck volume in particular remains roughly
**1.5-2.4x real-world rates** even after calibration (see "Tackling" and
"Set pieces" below) — an accepted, documented residual, not something
silently hidden.

## Movement & steering

`steering.py` provides the base seek/arrive/separation primitives every
agent's movement target resolves through. Separation forces keep teammates
from overlapping; a tighter same-team vs. cross-team separation radius
(`radius=4.0/strength=7.0` same-team vs. `radius=1.2/strength=4.0`
cross-team) keeps opposing players from endlessly repelling each other at
an unrealistic standoff distance once one is actively pressing the other.

`_carrier_evasion_offset()` gives the ball carrier a real, attribute-driven
lateral jink (derived from `agility`/`footwork`) when a defender is closing
in PRESSING state — a defender's PRESSING target also gets a reaction-lag
smoothing (40%-per-tick exponential toward the carrier's actual position,
not an instant snap), so a chase looks like a real pursuit rather than a
teleporting lock-on.

## Tackling & contact resolution

A defender within `TACKLE_RANGE_M` (1.5m) of the ball carrier doesn't
automatically tackle — `_contact_engagement_chance()`
(`utility_ai.py`) rolls once per `CONTACT_DECISION_INTERVAL_S` (0.2s, via
each agent's own `contact_decision_at` timestamp, not every tick) using
three real, bounded terms:

```
closing_speed_edge = defender.effective_max_speed_ms() - carrier.effective_max_speed_ms()
speed_term  = clamp(closing_speed_edge / 10.0 * 0.2, -0.2, 0.2)
contain     = (defender.tackling + defender.strength) / 2.0
evasion     = (carrier.agility + carrier.footwork) / 2.0
skill_term  = clamp((contain - evasion) / 100.0 * 0.3, -0.3, 0.3)
stamina_term = clamp((defender.stamina - 50.0) / 100.0 * 0.3, -0.15, 0.15)
chance = clamp(CONTACT_BASE_CHANCE + speed_term + skill_term + stamina_term, 0.1, 0.9)
```

A failed roll keeps the defender in PRESSING state to re-roll at the next
interval rather than bouncing back to a generic drift. Only a defender
within `PRESS_TRIGGER_RANGE_M` (10.0m) actively closes/chases at all;
beyond that range a defender holds the defensive line instead (scaled by
`defensive_style`, see "Tactics" below).

`tackling.py`'s `is_dangerous_tackle()` can flag a tackle as foul play
(feeding the card system, see "Cards" below) — a real attribute-driven
check, not a fixed rate: a discipline-gap term plus a second,
`tackle_technique`-driven term (added 2026-12-23 in the recent
rules-compliance pass) as a cheap tackle-height/technique proxy — a
technically poor tackler is
independently more likely to go in high/reckless, on top of (not instead
of) low discipline.

**Known residual**: even after multiple calibration passes (narrowed
separation radius, the probabilistic engagement model above replacing an
earlier guaranteed-contact trigger, and lengthened set-piece dead-time —
see "Set pieces"), tackle counts land around **1.5-2.4x real-world per-match
rates**. Root cause understood (continuous-tick architecture structurally
generates more contact opportunities than a phase-abstraction model or real
rugby's own dead-time between phases), not a bug to "fix" with another
probability tweak — documented and accepted.

## Passing

A pressured carrier re-evaluates pass-or-carry at most once per
`PASS_DECISION_INTERVAL_S` (0.6s, via `pass_decision_at`), not every tick —
`PASS_CHANCE_PER_TICK` (0.3) is the chance PER DECISION, not per tick.
Pass-lane openness suppresses this quadratically
(`effective_chance = PASS_CHANCE_PER_TICK * max(OPEN_LANE_PASS_SUPPRESSION_FLOOR, (1 - openness) ** 2)`)
so a genuinely open lane is far less likely to trigger a reflexive pass than
a contested one. A short no-immediate-return-pass cooldown prevents a
pass-receive-pass-back oscillation between the same two players. A
knock-on mechanic exists (handling-attribute-driven chance of a dropped
pass), distinct from a clean turnover.

**Known residual**: pass volume remains somewhat above real per-match rates
for the same structural reason as tackling — more decision ticks per match
than a phase-abstraction model produces. Re-confirmed directly (3-seed
sample of full 80-minute matches): 174-208 passes/match, with a maximum
consecutive-pass chain length of only 3 (no long 10+-pass chains) — a
later "AI passing looks abnormal" complaint was checked against this and
found consistent with this same already-accepted residual, not a new or
distinct issue.

## Set pieces

### Ruck
`ruck.py`/`simulation.py` resolve a ruck as a short contest once formed
(tackled carrier stays on feet long enough for support to bind, or goes to
ground and recycles). `RUCK_PLACEHOLDER_DURATION_S` (15.0s) is the fixed
dead-time a ruck holds play for before resolving — deliberately lengthened
twice during calibration (11.0 → 15.0s) specifically to reduce total
match-wide event volume (see "Known structural tension" above), not because
15s is independently "the correct" ruck duration.

**Ruck offside line**: `_enforce_ruck_offside_line()` (`simulation.py`)
hard-clamps defending agents behind the real offside line the instant a
ruck forms, closing an earlier bug where separation forces/one-tick state
transients could let a defender drift ahead of the ball at a ruck. Verified
at 0 offside violations across large sample runs post-fix. This pattern was
NOT successfully generalized to scrum/maul/lineout (attempted and reverted
2026-12-23 in the recent rules-compliance pass) — it only works here because
`_step_ruck_in_progress` excludes its own engaged `ruck_joiner_ids` before
clamping; a shared version with no equivalent per-phase exclusion fought
each phase's own legitimate engaged-forwards formation targets instead of
catching real violations.

**Ruck fouls**: two DISTINCT infringement types, both rolled during
`ruck.resolve_ruck_contest()`, mutually exclusive per ruck. (1) The
original attacking-side off-feet/not-releasing roll (`RUCK_INFRINGEMENT_CHANCE`,
unchanged) resolves to a scrum with the defending side's put-in. (2) **New,
2026-12-23**, from the recent rules-compliance pass: `ruck.resolve_ruck_defender_foul()` - the
single defender contesting the ball (the "jackal") can independently commit
a hands-in-the-ruck/off-feet foul, driven by their own `discipline`
(`RUCK_DEFENDER_FOUL_BASE_CHANCE = 0.008`, roughly a third of the scrum
foul's base rate). Only rolled when (1) didn't already fire. On a foul,
`_resolve_ruck()` clears `ball.carrier` (the ball is dead/held up at this
point, same reasoning as the scrum/lineout foul call sites - this also
correctly excludes it from the advantage-law branch, see "Cards & referee"
below) and awards a real penalty to the attacking side.

### Scrum
`scrum.py`: a single weighted put-in contest using the real
`scrummaging` attribute average of each side's 8 forwards
(`SCRUM_PUT_IN_ADVANTAGE = 25.0` logistic bias strongly favoring the
feeding side, same real-world skew as actual rugby scrums).
`SCRUM_DURATION_S` (13.0s, lengthened from 10.0s during calibration) is the
fixed dead-time before resolution.

**Scrum fouls**, added in the recent rules-compliance pass: before the put-in contest runs,
`scrum.resolve_scrum_foul(put_in_side_forwards, other_side_forwards, rng)`
rolls independently per pack for a collapse/early-engagement-style
infringement, using the same narrow discipline-driven pattern as
`tackling.py`'s `is_dangerous_tackle()`: `SCRUM_FOUL_BASE_CHANCE = 0.025`
plus a discipline-gap term (`max(0, 70-discipline)*
SCRUM_FOUL_DISCIPLINE_SCALE`) and a technique-gap term
(`max(0, 60-scrummaging)*SCRUM_FOUL_TECHNIQUE_SCALE`) per pack. If both
packs roll a foul, exactly one is attributed (whichever rolled
proportionally further inside its own chance). A detected foul resets the
scrum to open play and awards the non-offending side a real penalty via the
existing `_award_penalty()` machinery (same marker/pause behavior as any
other penalty). This models the foul concept narrowly (one roll, not a
crouch/bind/set micro-phase state machine) rather than the full physical
sequence — knock-on/forward-pass detection, wheeling beyond the legal
angle, and crooked-feed detection specifically remain unmodeled.

**Uncontested scrums**, added in the recent rules-compliance pass: `_resolve_scrum()` now checks,
before the foul roll above even runs, whether either side can field all 3
front-row positions (loosehead/hooker/tighthead) among its currently active
agents. If not — front-row cover exhausted by injuries/cards/subs, a rare
edge case — the scrum goes uncontested per real law: no foul roll, no
put-in contest, the put-in side automatically keeps the ball. Verified
directly (forcing a front-row gap via sin-binning the only active hooker
produces a `scrum_uncontested` event and leaves the ball with the put-in
side); not expected to fire in a normal full-bench match.

### Lineout
`_lineout_formation_targets()` (`simulation.py`) gives each side's forwards
a genuine two-parallel-column tunnel formation with per-position depth
stagger based on real jumping order, rather than every forward converging
on one identical point (an earlier bug). `LINEOUT_DURATION_S` (10.0s,
lengthened from 8.0s during calibration) is the fixed dead-time before
resolution.

**Known residual**: lineout frequency dipped slightly below real-world rates
(roughly 5-9/match vs. a real ~15-25/match) as a side effect of lengthening
all three set-piece durations to reduce overall event volume — a genuine
tradeoff, not independently tuned.

**Lineout fouls**, added in the recent rules-compliance pass: before the jump contest runs,
`lineout.resolve_lineout_foul(throwing_side_agents, rng)` rolls once for a
crooked throw — always the throwing side's own infringement under real law,
unlike the two-sided scrum foul roll above, so there is no "which side"
attribution step. Same discipline+skill-gap logistic shape as the scrum
foul (`LINEOUT_FOUL_BASE_CHANCE = 0.02` plus a discipline-gap term and a
`lineout_throwing`-gap term). On a foul, the lineout is scrapped and a real
penalty is awarded to the non-throwing side. Measured over 7 full matches:
2-7 lineouts/match, 0-1 fouls/match.

**5m-from-try-line check**, added 2026-12-23 in the recent rules-compliance pass:
`_start_lineout()` clamps the lineout point's X coordinate to at least
`LINEOUT_MIN_DISTANCE_FROM_TRY_LINE_M` (5.0m) from whichever try line is
nearer - a carry/kick-out right next to the line no longer forms a lineout
closer than real law allows. Only the along-pitch X is adjusted; the
touchline Y the ball actually went out at is unchanged.

### Maul
`maul.py`: deliberately simple placeholder depth, explicitly NOT real
multi-agent maul physics per its own docstring. Each short interval, a
single weighted "drive" contest (`_drive_power()`, real `strength`/
`fitness` averages for each pack) decides a net gain, stalemate, or
turnover for that tick. The advantage/turnover-chance formula is symmetric
both ways (a genuine fix — an earlier version discarded a dominant
DEFENDING pack's advantage entirely, capping the gained-chance at a flat
35% regardless of mismatch; now `turnover_chance`/`gained_chance` both
scale with `advantage` in either direction, with `advantage == 0`
reproducing the exact original 8%/35% baseline so normal-matchup
calibration is unaffected). Note: `maul.py`'s own module-level
`MAUL_MAX_TICKS_HELD = 3` constant is unused dead code — the real caps live
in `simulation.py` (below).

**"Maul held up -> turnover"**, added in the recent rules-compliance pass (`simulation.py`): a
maul that stops GAINING ground is now ruled a turnover independently of
total elapsed ticks, matching real law, instead of only ever resolving via
the per-tick advantage roll or a fixed overall cap. New
`maul_consecutive_held_ticks` state resets to 0 on any `"gained"` tick and
increments on any `"held"` tick; `MAUL_STALLED_TICKS_FOR_TURNOVER = 2`
consecutive `"held"` ticks ends the maul as a turnover (possession to the
defending side) — the same real-law outcome as an explicit `"turnover"`
roll. `MAUL_MAX_DRIVE_TICKS` (raised 3 -> 8) is now purely an absolute
safety cap for a maul that keeps genuinely advancing; only that rare case
still hands possession to the attacking side on expiry. Verified by
inspecting real per-maul outcome sequences over a full match: sequences
correctly stop at 2 consecutive `held`s or an explicit `turnover`, never
drift past the cap without cause.

**Not modeled**: truck-and-trailer, intentionally collapsing a maul as a
foul.

## Scoring & celebration sequencing

`scoring.py`: `try_scored()` is a real boundary check against the actual
try-line x-coordinate (`HOME_TRY_LINE_X`/`AWAY_TRY_LINE_X`) for the
carrier's current position — structurally more precise than
`match_engine.py`'s zone model, though an earlier rendering-layer bug (now
fixed) had the FRONTEND drawing the try line 4.5 units off from where the
engine's own coordinates actually scored it; the underlying engine logic
was always correct.

`goal_kick_success_chance(kicker, distance_m)` is a real, bounded function
of the kicker's own `goal_kicking` attribute and distance from the posts —
not a flat rate. A try triggers `post_try_pending` state: conversion +
restart are DEFERRED until the celebration window elapses (not resolved in
the same tick as the try), specifically to avoid an earlier bug where
~26 agents from both teams would be instantly repositioned for the restart
in the same tick as 4 agents starting to celebrate, producing a visual
"scrum pile." During celebration, every non-celebrating agent on BOTH
teams (not just the scoring side) gets a real walking target toward their
kickoff-formation spot — the conceding team visibly resets formation
instead of freezing or teleporting.

`CELEBRATION_MAX_PLAYERS` (15 — the full active side) determines how many
nearby teammates join the scorer's celebration; walking, not teleporting,
to the scorer's position (an earlier cap of 4 was a now-unneeded leftover
from when celebrants WERE teleported and a larger count would have caused a
visible instant pile-up).

**Fixed, Phase 7.19**: the live-controlled screen previously had no visual
kick-marker for a conversion attempt, unlike the pre-existing penalty-kick
marker. `post_try_pending` now carries `try_x` alongside `try_y`
(`_score_try()`), serialized through `match_state_to_json()`, and the
live-controlled renderer (`app_spatial_demo.js`) draws a gold dashed-ring
marker at the real try point plus a "Try! Conversion pending..." status line
for the deferral window.

**Open-play offside / penalties**: `find_offside_defender()` distinguishes
an accidental offside infringement (resolved as a scrum) from a
penalizable one (resolved as a penalty) via a small per-tick roll
(`OFFSIDE_PENALTY_CHANCE_PER_TICK = 0.00025`) — an approximate, not a full
implementation of the real offside law (no distinction between a
kick-chase offside and a general-play one). A drop-goal attempt chance
exists as its own small per-tick roll (`DROP_GOAL_CHANCE_PER_TICK =
0.00012`).

**Advantage law**, added in the recent rules-compliance pass: `_award_penalty()` defers
resolution into `self.advantage_pending` instead of immediately awarding a
penalty, but only for the two call sites where the awarded side already
has the ball in open play (offside, dangerous tackle) — a scrum/lineout
foul has no carrier to play advantage with, so those still resolve
immediately. Per real law (and exactly as specified): advantage ends the
instant the offending side regains clean possession (`step()` checks the
carrier every tick) or when the advantaged side's own carrier is driven
into touch (a kick to touch does NOT count as advantage realized — the
lineout-formation call site intercepts this and reverts to the original
penalty instead of forming the lineout) — in both cases
`_resolve_deferred_penalty()` brings back the original penalty choice.
Otherwise, after `ADVANTAGE_WINDOW_S` (10s) with no turnover, or
immediately on a try, advantage is realized and the penalty is discarded
entirely. Scoped out of `manual_penalty_sides` — a live-controlled human
manager keeps the original immediate pause-for-decision behavior
unchanged. Known limitation: a knock-on by the advantaged side during the
window forms a scrum rather than reverting instantly (the turnover check
only fires once that scrum resolves to a new carrier, a few seconds
later than the real-law instant) — not worth the added complexity to
close.

## Cards & referee

`cards.py` mirrors `match_engine.py`'s real mechanism: the real
`discipline` attribute drives the chance, a 12%-red-else-yellow split
decides severity, and a second yellow for the same player in the same match
auto-escalates to red (Law 19.2). Unlike the team-level old engine — which
only ever models a card as a team-wide rating penalty — this engine
actually removes the carded `PlayerAgent` from play for its duration
(`sin_bin_until`/`sent_off`), parking them off the touchline
(`SIN_BIN_Y = -5.0`) so they stop participating immediately, a genuine
player-down situation rather than a multiplier.

**Not modeled**: an advantage-law interaction with cards (a card is issued
immediately, with no "did the attack already profit from the infringement"
check the way `match_engine.py`'s own advantage mechanic has).

## Substitutions

`_start_substitution_animation()`/`_step_substitution_animations()`
(`simulation.py`) genuinely walk both the outgoing and incoming agent's
REAL positions — no teleport. Both the automatic AI-driven substitution
decision (`_maybe_tactical_sub`, stamina/fatigue-triggered) and a manual,
user-initiated substitution in the live-controlled screen go through this
exact same animation mechanism — there is no separate "instant" path.

**Phase 7.19**: the walk-off/walk-on is now explicitly **sequential** rather
than both agents walking at once. Stage 1 ("walk_off") targets the outgoing
agent at the nearest CORNER (not just the nearest touchline point); once
that stage's timer elapses the outgoing agent is genuinely removed from
`state.agents` — this is the actual mechanism that lets it disappear from
the rendered pitch, since `_clamp_to_field()` unconditionally holds any
agent still present in the roster within the pitch rectangle regardless of
its target, so position alone could never produce a real "exits the frame"
effect for an agent still in the list. Only once the outgoing agent is
removed does stage 2 ("walk_on") spawn the incoming `PlayerAgent` at that
same exit point and walk it back to the vacated spot. The opposing team is
untouched by any of this.

Each stage's duration is no longer a fixed split of
`SUBSTITUTION_ANIM_DURATION_S` - a corner can be up to the full pitch
diagonal away (much farther than the original touchline-only exit point), so
a fixed cutoff could remove the outgoing agent before it actually arrived,
making it vanish mid-pitch instead of visibly exiting at the corner (a real
bug caught during verification, not just a theoretical risk). Each stage's
duration is now estimated from the real distance that specific agent must
cover at a jog pace derived from its own `effective_max_speed_ms()`
(`SUBSTITUTION_JOG_FACTOR = 0.8`, deliberately a bit slower than its actual
top speed so the estimate errs toward "arrives a little early and stands
briefly" rather than risking a premature cutoff), with
`SUBSTITUTION_ANIM_DURATION_S / 2` kept only as a floor for short hops.

**Also caught during verification**: `_step_ruck_in_progress()` (the
per-tick movement step for every agent while a ruck is open, up to
`RUCK_PLACEHOLDER_DURATION_S` = 15s) previously repositioned EVERY agent in
`state.agents` unconditionally, including one mid-substitution — completely
overriding the walk-off/walk-on target back to the ruck formation shape
every tick, observed as the outgoing player visibly reversing direction
mid-walk instead of continuing to the corner. Fixed by skipping any agent
`is_active_at()` returns False for (substituting, sin-binned, sent-off,
celebrating) in that loop, letting it keep moving toward whatever target
its own owning mechanism assigned instead. The analogous one-time
`_start_scrum()`/`_start_lineout()` formation setters have the same
theoretical exposure if a scrum/lineout forms during a substitution window
- a narrower race, not reproduced, left as a known edge case.

A `substituting`/`celebrating` boolean is streamed per-agent in every
snapshot (`snapshots.py`); the shared `playerDotMarkup` frontend primitive
draws an optional colored highlight ring (orange for substituting, gold for
celebrating) around an agent in that state — this ring is what makes the
animation visually legible, not a separate rendering path.

**FIXED**, in the recent rules-compliance pass: the uncontested-scrum
fallback is now modeled — see the "Uncontested scrums" entry under "Scrum"
above.

**Not modeled**: blood-bin temporary replacements, HIA replacements — a
substitution here is always a permanent 1-for-1 swap.

## Injuries

`injuries.py` reuses `match_engine.py`'s own injury taxonomy directly
(`INJURY_SEVERITY_TIERS`, `INJURY_TYPES`, and the concussion return-to-play
rule — a concussion never resolves to a same-match zero-layoff "knock",
always re-rolled from the tiers that actually carry a lay-off) rather than
inventing a second one — the real-world injury profile doesn't change with
the engine simulating the contact.

This engine has no "drive" concept, so there's no single
`P_INJURY_PER_DRIVE` analogue to port verbatim. Instead the roll is gated at
this engine's own recurring contact-resolution events: ruck resolution
(`RUCK_INJURY_CHANCE`, the same per-resolution cadence the periodic card roll
already piggybacks on), scrum resolution (`SCRUM_INJURY_CHANCE`), maul drive
ticks (`MAUL_DRIVE_INJURY_CHANCE`, gated at `MAUL_DRIVE_INTERVAL_S`, not per
animation frame), and open-field tackles (`TACKLE_INJURY_CHANCE`, rolled
independently for both the tackler and the carrier — real contact involves
both). At a ruck/scrum, the victim is a fatigue-weighted pick among the
agents actually contesting it (`pick_fatigue_weighted_victim`, same
weighting `match_engine.py`'s own `_apply_injury` uses: a more tired player
is more likely to be the one who gets hurt, floored so even a fresh player
keeps some chance); at a tackle, the victim is whichever of the two named
participants the roll actually picks.

On a triggered injury (`SpatialSimulation._apply_injury`): the agent is
marked `PlayerAgent.injured = True` — a separate field from `sent_off`, even
though both make `is_active_at()` return False, since an injury carries
different reporting/adapter semantics than a disciplinary card — and the
detail is appended to `SpatialMatchState.injuries` in a shape mirroring the
old engine's `injury_details` (`clock`, `team`, `player`, `position`, `type`,
`severity`, `layoff_matches`). If the team has bench cover left at that
position, the replacement is routed through the EXACT SAME
`_start_substitution_animation` walk-off/walk-on machinery
`_maybe_tactical_sub`/`manual_substitute` already use (tagged
`reason: "injury"` on the resulting substitution event, vs. `"fatigue"` for
the existing automatic path) — no second substitution path was built. With
no cover left, the agent is parked off the pitch immediately (same visual
treatment `cards.py` gives a red card with no replacement), and the team
plays the rest of the match a player down.

Calibrated via `scripts/calibrate_spatial_injuries.py` against the old
engine's own baseline rate (`P_INJURY_PER_DRIVE=0.012` × ~32 drives/match ×
2 teams ≈ 0.7-1.3/match once its own fatigue multiplier is folded in) —
measured at **1.08 injuries/match** over a 12-match sample at the landed
constants (`TACKLE_INJURY_CHANCE=0.0009`, `RUCK_INJURY_CHANCE=0.0027`,
`SCRUM_INJURY_CHANCE=0.004`, `MAUL_DRIVE_INJURY_CHANCE=0.0027`), inside the
target band.

**Not modeled**: injuries never feed back into `TournamentAvailability`
layoff-tracking or any other mode's post-match bookkeeping yet — this is a
single-match mechanic only, same scope boundary as every other spatial-engine
mechanic until the `MatchResult` adapter (a separate, later piece of work)
exists to carry `injury_details` out of a finished `SpatialSimulation`.

## Match-day form

Added for parity with `match_engine.py`'s own per-match "form" mechanic, at
the user's explicit request after noticing the old engine's bench UI already
had a form-arrow indicator (`formArrowHtml`, `app_live_match.js`) that this
engine had no equivalent for.

The `PLAYER_FORM_LEVELS = (-2, -1, 0, 1, 2)` / `PLAYER_FORM_WEIGHTS = (5, 20,
50, 20, 5)` bell-curve roll and the `PLAYER_FORM_RATING_DELTA = 4` scale are
imported directly from `match_engine.py` (same precedent as `simulation.py`
already importing `PENALTY_CHOICES` from there) rather than duplicated, so
both engines share one source of truth. `SpatialSimulation.__init__` rolls
ONE level per player — starters AND bench, both sides — right after
`self.rng = random.Random(seed)` and before anything else consumes the RNG
stream, keyed by `id(player)` in `self._player_form`. A bench player isn't
wrapped in a `PlayerAgent` until they actually come on, hence the `id()`
keying rather than storing it on the agent from the start; `PlayerAgent`
itself carries a `form_level: int` field (default 0), set from
`self._player_form` at every `PlayerAgent.from_player(...)` call site (the
initial starting XV and the substitution walk-on).

`player_agent.form_adjusted(agent, raw_value)` applies `raw_value +
agent.form_level * PLAYER_FORM_RATING_DELTA`, clamped to `[1, 100]` — mirrors
`match_engine.py`'s own `_form_adjusted`. It is applied once, to each
contest function's final blended skill value (not to every individual
attribute read separately), at every performance-roll call site: tackling's
`tackler_power`/`carrier_evasion_power`, scrum's `_pack_power`, lineout's
`_best_jumper_power`, ruck's `_support_power`/`_jackal_power`, maul's
`_drive_power`, kicking's chaser/receiver aerial contest, passing's
`knock_on_chance`, and scoring's `goal_kick_success_chance`. It is
deliberately **not** applied to discipline/foul-chance rolls (`_pack_discipline`,
`resolve_scrum_foul`, `resolve_lineout_foul`, `resolve_ruck_defender_foul`) or
to any *selection* decision (e.g. `scoring.best_kicker`'s `max()` over
`goal_kicking`) — selection must always read the real, unmodified attribute;
only the performance roll for whoever was already selected is form-adjusted.
Same convention as the old engine.

`form_level` is streamed per on-field agent in every snapshot
(`snapshots.py`) and per bench player in the live-controlled session's
`/state` payload (`api_spatial_demo.py`, via `sim._player_form`). The
spatial demo's manager-controls panel (`app_spatial_demo.js`) shows it as a
▲/▼ suffix (doubled for ±2) next to each player's name in the position and
bench `<select>` options — a plain-text analogue of the old engine's colored
arrow marker, since this panel's roster UI is `<option>` text rather than
the old engine's drag-drop pitch markup.

## Tactics

`team_tactics.py`'s `TacticalStance` has three axes (`attack_shape`,
`defensive_style`, `kick_tendency`) plus `favored_player` and `kick_style`
(wired in the recent rules-compliance pass, see `kicking.py`). `kicking.py` implements a single
generic kick type (a territorial box/clearance kick); `kick_style` doesn't
add new trajectory physics but biases how that one kick plays out:
`KICK_STYLE_DISTANCE_M` gives each style its own kick distance (grubber
18m, chip 12m, cross_field 30m, box_kick = the base `KICK_DISTANCE_M`),
`cross_field` additionally aims the landing point toward whichever touchline
is further from the carrier (a real diagonal kick-pass, not just a longer
straight kick), and `KICK_STYLE_CHASER_ADVANTAGE_DELTA` shifts the chasing
side's recovery odds per style (grubber +4, chip +3, cross_field -2,
box_kick +0 — a bouncing grubber/chip is genuinely harder to field cleanly
than a well-flighted box kick, while a long cross-field ball gives the
defense more time to realign). `box_kick` also gets a real frequency boost
(`KICK_STYLE_FREQUENCY_BOOST = 1.4x`) in `should_consider_kick()`, mirroring
`match_engine.py`'s own `_kick_style_boost` for a matching preference. The
chosen style is carried on `SpatialMatchState.kick_style` for the duration
of the kick's flight so the `_resolve_kick()` fallback attribute contest
still applies the right chaser-advantage delta.

`attack_shape` scales backline width in `utility_ai.py`
(`lane = agent.lane_offset * (1.0 - attack_shape * 0.3)` — up to ±30%).
`defensive_style` scales both how far out the closest defender's active
press-trigger range extends (`PRESS_TRIGGER_RANGE_M * (1 + defensive_style * 0.3)`,
±30%) and the defensive hold-depth (`8.0 * (1 - defensive_style * 0.25)`,
±25%). These are real, live effects confirmed by reading the decision
functions directly — but genuinely small-magnitude, likely too subtle for
a user to perceive by eye during normal play without a side-by-side
comparison. Increasing the magnitude is a real option but risks disturbing
the existing tackle/ruck/try-rate calibration (see "Known structural
tension" above) and hasn't been attempted. The live-controlled UI
(`app_spatial_demo.js`) instead shows a 4-second confirmation banner
("Tactics applied - backline width/press-range adjusted for the rest of
the match.") right after "Apply tactics change" is clicked, so the user
gets visible feedback that the change took effect even though its
magnitude on the pitch stays subtle — a presentation-only cue, doesn't
touch `attack_shape`/`defensive_style` themselves.

**Decoy/support runs**: a `SUPPORTING`/`RUNNING_LINE` attacker's lane target
is biased toward whichever defender is currently PRESSING the carrier
(`_decoy_bias()`, up to 2.5m, distance-weighted so only the nearest runner(s)
move meaningfully). This does not give defenders any new "notice nearby
attackers" logic — it relies on the existing cross-team separation force
(see "Movement & steering") already pushing apart two opposing agents that
get close: nudging a support runner's body into the gap between the presser
and the carrier makes that runner a real physical obstacle the presser's own
separation force has to react to, genuinely slowing/deflecting the press.
Measured effect: mean nearest-defender-to-carrier distance +6.9% with this
bias on vs. off (same seed, 2000-tick sample) — real, modest, directionally
correct. (Note: a literal American-football-style "block" has no legal
equivalent in real rugby either — obstruction is itself a penalty — so this
models a decoy/dummy run, not a blocking mechanic per se.)

## AI decision-making (`utility_ai.py`)

Each tick, `update_decisions()` makes one global pass assigning every
agent's `PlayerState` + movement target — not per-agent-isolated, since
"who is the nearest defender to the carrier" is inherently a whole-state
question. Only `PRESSING_DEFENDER_COUNT` (1) defender actively presses/
chases the carrier at a time; every other defender either holds the
defensive line (beyond `PRESS_TRIGGER_RANGE_M`) or occupies a
`PlayerState.DRIFTING`/`SUPPORTING` role. A defender's `DRIFTING` target is
computed with a real `+attack_direction` sign (a flipped-sign version of
this was a genuine, confirmed bug that put most defenders on the wrong side
of the carrier at all times — fixed; this was the single highest-leverage
fix in the engine's whole calibration history, dropping try rate from
87-120/match to a realistic 3-9/match on its own).

**Phase 7.19 — defensive "shadow marking" fix**: a defender's lateral
DRIFTING target previously used `_fold_lane_y(carrier.y, agent.lane_offset)`
directly — and since `LANE_OFFSET_BY_POSITION` (`player_agent.py`) is the
exact same map for both attacking and defending sides, a defending Left
Wing always held the identical lane offset as the attacking Left Wing: a
rigid 1:1 positional mirror with no width-scaling or overlap-awareness,
unlike `_decide_attacker()` which already scales width by `overlap`. This
produced the user-reported feel of the defense being a fixed "shadow" the
attack could never find a gap through. Fixed by compressing the defending
line's lane offset by `DEFENSIVE_LANE_COMPRESSION` (0.85, narrower than the
attack's own width) and shading the whole line toward the numerically
stronger attacking side by `overlap * DEFENSIVE_OVERLAP_SHIFT_M` (3.0m per
player of overlap), reusing the same `overlap` signal already computed for
the attacking side's own width scaling — a real, number-advantage-aware gap
should now open on the side with more attackers than defenders.

**Coordinated defensive line-speed**, added in a recent calibration round:
before this fix, each defender's `hold_depth` while DRIFTING was independent of what the
single PRESSING defender was doing — the line never visibly advanced as a
unit even as its presser closed in on the carrier. `_line_advance_m()` is
computed once per team per tick in `update_decisions()` (not per-agent):
0m once the nearest defender is beyond `LINE_SPEED_TRIGGER_RANGE_M` (6.0m)
from the carrier, scaling up to `LINE_SPEED_ADVANCE_MAX_M` (1.5m) as that
gap closes to zero. This value is subtracted uniformly from every DRIFTING
defender's `hold_depth` in `_decide_defender()`, so the whole line steps
forward together rather than each defender reacting in isolation.
Deliberately leaves `PRESS_TRIGGER_RANGE_M` and
`_contact_engagement_chance()` untouched — only drifting positioning
changes, not tackle-outcome math. Calibration re-checked over 5 seeds of a
full 80-minute match (England sample vs. itself): tackles 301-334/match,
ruck resolutions 230-235/match, tries 1/match, lineouts 5-12/match — all
within the already-accepted residual ranges, no regression; kept.

**Positional depth**, added in the recent rules-compliance pass: each `Position` carries its
own fixed, individually unique `lane_offset`/`depth_offset`
(`player_agent.py`), and there's a real behavioral split between forwards
(`SUPPORTING`) and backs (`RUNNING_LINE`, with overlap-aware width-scaling
forwards don't get). **FIXED**: two `Position`-keyed biases added on top of
that generic split:
- Fullback kick-coverage (`_execute_kick()`, `simulation.py`): the active
  fullback (or the nearest active receiving-side player, if the fullback is
  off) is now the sole designated catcher steering straight to the kick's
  landing point; every other receiving-side player only closes part of the
  way (40% x / 20% y), holding width/depth instead of the whole backline
  converging on one spot.
- Winger hold-width (`_decide_attacker()`): on the non-advantaged side of a
  real numerical overlap, wingers apply only half of
  `OVERLAP_NARROW_FACTOR`'s tuck-in — reflecting a real winger's instinct to
  hold the touchline rather than collapse in as readily as an inside back.

## Live-controlled speed control

**Added, Phase 7.19**: the live-controlled match viewer previously ticked in
genuine real time with no fast-forward, making a full 80-minute match
impractical to watch start-to-finish in that mode. `/api/spatial_demo/<id>/state`
now accepts an optional `?speed=` query param (1/2/4/8, anything else falls
back to 1) and runs `TICKS_PER_POLL * speed` ticks per poll instead of a
fixed count (`api_spatial_demo.py`) — the frontend's own 150ms poll cadence
is unchanged, so a higher multiplier genuinely advances more sim time per
real second rather than just polling more often. Deliberately doesn't touch
`SIM_DT` or any duration constant measured in wall-clock seconds (e.g.
`SUBSTITUTION_ANIM_DURATION_S`, `RUCK_PLACEHOLDER_DURATION_S`), so every
other mechanic's timing is unaffected by the chosen speed.

## Game-mode integration (the global engine switch)

**Phase 1** wired the header's old-vs-spatial toggle (`app_engine_choice.js`)
into Friendly match only: the human-played, human-watched match itself,
mounted into a generalized `startSpatialControlledSession`/
`renderSpatialControlledMatch` (`app_spatial_demo.js`) reused from the
Extras tech-demo screen.

**Phase 2** extended the same toggle into every other mode's own
human-played fixture - Draft mode, Draft Cup's series, Classic Matches'
replay, and (the architecturally hardest one) Tournament/Season mode's own
`my_team` fixture, which is started and polled SERVER-SIDE (`pause_hook` in
`api_tournament.py`/`api_season.py`), not by a frontend button click. Every
AI-vs-AI auto-simmed fixture (every other fixture in a tournament/season,
every Monte Carlo preview) stays on the old engine unconditionally,
regardless of the switch - this was a deliberate, explicitly-scoped-out
decision from Phase 1 that Phase 2 did not revisit.

Two pieces of new infrastructure made this possible without duplicating the
simulation itself:

- **`engine/spatial/result_adapter.py`**: `spatial_result_to_match_result(sim)`
  converts a finished `SpatialSimulation` into a real `engine.match_engine.MatchResult`
  - `score_home`/`score_away`, `stats[team].tries`/`.yellow_cards`/`.red_cards`/
  `.injuries` (counted from `sim.events`/`sim.state.cards`/`sim.state.injuries`),
  `injured_players`/`carded_players`/`injury_details`/`card_details` (the
  actual `Player` objects, looked up by name in `sim.state.agents`). Left
  empty/unset on purpose: `events` (no `CommentaryEvent` text model here),
  `player_stats`/`player_of_the_match` (no per-player scoring model yet),
  `defensive_zone_interventions`. This is what lets `tournament/standings.py`'s
  `add_result()` and `tournament/availability.py`'s `record_match()` - both
  written only against `MatchResult`'s shape - accept a spatial-engine match
  with zero changes to either file.
- **`resolve_spatial_knockout_tie(result)`**: for a `decide_winner=True`
  knockout fixture that comes out level, reuses the Old Engine's own
  `MatchEngine._run_kicking_competition` place-kick-competition math
  directly on the same two squads (a throwaway `MatchEngine` instance, never
  `.run()`, just that one method) rather than building a second shootout
  implementation or a full spatial extra-time simulation - a deliberately
  scoped tie-break, not a real extra-time mechanic (the spatial engine still
  has none of its own).

Known Phase 2 limitations (every mode, same shape as Friendly's own Phase 1
cuts): no full box-score report at full time for a spatial match in any
mode (final score only); Classic Matches objectives that read a
`TeamMatchStats` field the adapter doesn't populate, or any `player_stats`
entry, simply can't be satisfied on the Spatial Engine (shown as an unmet
objective, not a crash - there is no separate "not available" messaging per
objective); no pre-match tactics picker outside Friendly match's own
balanced-stance default.

## What's deliberately out of scope / not modeled at all

- Scrum collapse/early-engagement micro-phases, knock-on/forward-pass
  infringement detection, wheeling beyond the legal angle, and crooked-feed
  detection specifically (see "Scrum" above — the foul concept itself is now
  modeled via a single narrow pre-resolution roll, not these finer-grained
  mechanics).
- Decoy/dummy-runner attacking behavior (see "Tactics" above).
- Offside-line enforcement for maul/scrum/lineout (attempted and reverted
  2026-12-23 in the recent rules-compliance pass - see "Ruck offside line"
  above for why the ruck's own approach didn't generalize safely).
- Maul truck-and-trailer detection (investigated 2026-12-23) - would need
  genuinely new per-agent binding-order/position-history state the engine
  doesn't track at all today; no cheap proxy using existing data was found.
- Blood-bin/HIA temporary replacements (investigated 2026-12-23) - every
  substitution here is a permanent 1-for-1 swap; a real temporary-
  replacement path needs changes to both the simulation engine's
  substitution state and the bench-accounting layer the API/UI read from.
- Lineout numbers-choice (a team calling a shorter lineout, deliberately
  deferred 2026-12-23) and explicit 10m-back enforcement for lineout
  non-participants (low priority - existing formation logic already
  approximates it).
- A Monte-Carlo "how might this end" preview, unlike every mode built on
  `match_engine.py`.
- A data-completeness gap for the fixed "Hall of Fame Legends vs. 2026
  World Rugby Dream Team" matchup specifically: most Legends roster
  entries have `agility`/`footwork`/`handling` at or near the bare
  attribute default (50) because no real per-attribute historical source
  exists for most Hall of Fame inductees, while the Dream Team roster has
  full real per-player data for the same fields. Because this engine reads
  these three fields directly and in isolation (unlike `match_engine.py`'s
  rating formula, which dilutes the same gap across many weighted
  attributes), this biases the score toward Dream Team for that one
  specific fixed matchup — a real data limitation, not an engine logic bug
  (confirmed via control-check: the same two rosters produce normal,
  competitive scores through `match_engine.py`). The MAGNITUDE of this bias
  is addressed (not eliminated) via `Attributes.fill_missing_from_overall`'s
  damped backfill, wired into `CURATED_LEGENDS`/`EA_RATED_PLAYERS` with
  `damping=0.15` (`legends.py`'s `CURATED_LEGENDS_BACKFILL_DAMPING`,
  reopened and fixed 2026-12-23) — Dream Team still wins clearly/consistently (the
  honest reflection of the real data gap), but no individual match score or
  margin exceeds realistic elite-union bounds any more (empirically: max
  total 43, max margin 33 across 6 seeds, vs. an unscoped/undamped fill's
  92-173 or the pre-fix baseline's up-to-64-point single-side scores).
  Accepted as a known, now-realistically-bounded residual for that matchup
  specifically.
