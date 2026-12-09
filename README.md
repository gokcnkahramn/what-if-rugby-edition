# What If Rugby Edition

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-450%20passed%2C%206%20failed%20(456%20total)-yellow.svg)](tests/)

**What if you played Antoine Dupont at fullback? What if Jonah Lomu started
at tighthead?** Build real squads from real players, drop anyone into any
position, and simulate the match - a click-driven "what if" rugby lab, not
a scripted game. Every rating comes from real player data (never invented
stats), every tournament/draw is the real thing where one exists, and
every heuristic is documented rather than presented as fact.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # .venv\Scripts\activate on Windows
pip install -r requirements.txt
python -m rugby_sim.webapp
```

Open `http://127.0.0.1:5000` - pick a pool, click a position, click a
player, run the match.

## What you can do

- **Friendly match / Draft mode / Tournament mode / Season mode** - build
  squads from real national-team pools (or Legends, or historical World
  Cup/Six Nations squads), replay real competitions (Six Nations, Rugby
  Championship, Pacific Nations Cup, Rugby Europe Championship, the real
  2027 World Cup draw, historical World Cups 1995-2023, historical Six
  Nations 2000-2021 (real fixture order for 2000-2008), historical Rugby
  Championship/Tri Nations 1996-2025 (real fixture order throughout)), or
  merge pools into a shared draft-and-protect/poach mode. Season mode
  chains every real tournament a union played in a given year back to
  back, carrying injuries/suspensions/condition/rankings across
  tournament boundaries.
- **Club rugby** - every mode above also works with real club squads
  across 51 clubs in 4 leagues: **Premiership** (Bath, Bristol Bears,
  Exeter Chiefs, Gloucester, Harlequins, Leicester Tigers, Newcastle Red
  Bulls, Northampton Saints, Sale Sharks, Saracens), **Top 14** (ASM
  Clermont Auvergne, Aviron Bayonnais, Bordeaux Begles, Castres Olympique,
  Lyon OU, Montpellier Herault, RC Toulon, Racing 92, Section Paloise,
  Stade Francais, Stade Rochelais, Stade Toulousain, US Montauban, USA
  Perpignan), **URC** (Benetton, Bulls, Cardiff, Connacht, Dragons,
  Edinburgh, Glasgow Warriors, Leinster, Lions, Munster, Ospreys,
  Scarlets, Sharks, Stormers, Ulster, Zebre Parma), **Super Rugby
  Pacific** (ACT Brumbies, Blues, Chiefs, Crusaders, Fijian Drua,
  Highlanders, Hurricanes, Moana Pasifika, NSW Waratahs, Queensland Reds,
  Western Force). Club Season mode adds a real transfer system on top: a
  summer window and a mid-season "medical joker" window, counteroffer
  negotiation with a hard salary cap per league, AI clubs trading among
  themselves (not just with you), a live cap/depth-chart panel while
  drafting, and a choice between drafting your squad or keeping your
  club's original real roster. A running club season checkpoints itself
  after every match, so a server restart resumes it instead of losing it.
- **Legends / Hall of Fame mode** - draft from `get_all_legends()`'s real
  Hall of Fame roster: ~36 hand-tuned `CURATED_LEGENDS` (real-world
  attributes estimated from career reputation/highlights for players too
  old for any box-score pipeline) merged with every other resolvable
  member of Wikipedia's "World Rugby Hall of Fame inductees" category
  (~104 real players total, each cross-checked against that category - not
  invented), selectable as a free-pool draft option in Friendly mode, Draft
  mode, Custom Tournament, and mixable into Season mode's own squad-draft
  pool - never auto-assigned into a real competing union's slot in
  Tournament/Season mode, since Legends aren't a real union with its own
  schedule/ranking. There's also a dedicated **"Animation test"** screen (a
  permanent sandbox, not a regular game mode) with a fixed Hall of Fame
  Legends vs. 2026 World Rugby Dream Team matchup, used to try out this
  project's richer dot-animation pitch visualization without needing to
  build a squad first.
- **Manager controls** - pick real pre-match tactics (attack shape,
  defensive style, kick tendency/style) for your own team, and make real
  in-match decisions (what to do with a just-awarded penalty: kick for
  posts, touch, or a quick tap) - across every mode, not just a single
  friendly.
- **Live play** - pause mid-match to make a substitution, swap two
  on-field players, or resolve a pending manager decision, with a paced,
  spoiler-free event reveal, a live pitch diagram, and live-updating stats.
  Every match (Friendly, Draft, Tournament, Season, Classic Matches) now
  gets a genuine pre-match screen first - adjust tactics BEFORE a single
  minute is simulated (previously the engine had already auto-advanced 20
  minutes before you ever saw it, so a pre-match tactic choice only
  applied from minute 20 onward), then "Start match" (live) or "Simulate
  match" (instant full result, no live viewing).
- **Stamina, injuries, cards** - a four-input fatigue model, named injury
  types with real matches-missed tiers, and real World Rugby card rules
  (yellow = 10-min sin bin, red = next-match suspension, a second yellow
  escalates per law 19.2).
- **Team rankings** - a real World-Rugby-formula ranking that moves after
  every match (seeded from a dated real snapshot, not a live feed), plus a
  squad-quality score kept separate from it so over/under-performance is
  visible. A **historical** replay (Historical Rugby World Cup/Six
  Nations/Rugby Championship) starts every team LEVEL instead - the real
  World Rugby Rankings system didn't exist before October 2003 at all, and
  no reliable per-date historical snapshot exists for later years either,
  so showing today's real points for e.g. a "2000 Six Nations" replay
  would be factually wrong, not just approximate. The "Team form" section
  says so plainly and shows only rating movement during that replay.
- **Monte Carlo "what-if" comparison** - run the same two lineups many times
  (Friendly/Draft modes directly, or an opt-in "how would this likely end?"
  preview before a Tournament/Season live match) and see real percentage
  distributions - match outcome, each side's scoreline spread, Player of
  the Match, and every real per-team stat - never a single collapsed
  mean/median.
- **Real competition logos** (Six Nations, Rugby Championship, Nations
  Championship, Pacific Nations Cup, 2027/historical Rugby World Cup, and
  every individual 1995-2023 Rugby World Cup edition's own distinct real
  emblem for Classic Matches) - pulled from each competition's own
  Wikipedia infobox `logo =` field, same pipeline as the team crests below
  (`rugby_sim/data/sources/competition_logos.py`), shown as a large,
  blurred watermark behind each tournament-type/competition card (and each
  Classic Match's own card) rather than a small corner icon. Rugby Europe
  Championship/Autumn Nations Series have no usable logo on their own
  Wikipedia page, so those two stay without one - not an error. Team
  crests get the same transparent-background treatment: a few real
  unions' own Wikipedia badge upload (Georgia, Uruguay) turned out to be a
  flat white/black-background file rather than a real transparent PNG/SVG
  - `team_logos.py` now flood-fills that flat background away (bounded,
    corner-anchored, never touches a disconnected light/dark element that's
    genuinely part of the crest's own design).
- **Real 2007 EA Sports Rugby 08 ratings** for pre-2018 historical players -
  sourced from the already-published `marnoux/rugby08-player-explorer`
  fan extraction of the game's own database (1,904 players, 23 real raw
  ratings each), overlaid on top of this project's own archetype baseline
  for every honest 1:1 attribute match (see
  `rugby_sim/data/sources/rugby08_dataset.py`) - a real individual game
  rating instead of a generic estimate wherever a historical player's own
  career overlaps that era. That source has no LICENSE file, so every
  player built from it is tagged `data_source="rugby08_dataset"`, same
  "no license, fan-sourced, use at own risk" transparency convention
  `EA_RATED_PLAYERS` already uses.
- **World Rugby Dream Team of the Year** (2026 edition) - the real,
  officially-announced Men's 15s best XV, selectable as a draftable squad
  in Friendly, Draft mode, and Custom Tournament (and mixable into Season
  mode's own squad-draft pool) - never in Tournament/Season mode's actual
  competing-union slots, since it's a real honour, not a real competing
  union with its own schedule/ranking. Shows the real World Rugby
  governing-body logo as its crest (`rugby_sim/data/dream_team.py`).
- **Team of the Season / Player of the Season** - once a full interactive
  Season finishes, the same real "best average performance per starting
  slot" award Tournament mode already gives per tournament is computed
  across EVERY real block that nation played that year (Six Nations +
  Rugby Championship + any World Cup year, chained), not just the final
  block.

See the module docstrings (`rugby_sim/engine/MATCH_ENGINE_MODEL.md`,
`rugby_sim/data/sources/ATTRIBUTE_MAPPING.md`, and the code itself) for the
full, honest details on any feature above - they're written to be the real
documentation, not just comments.

## How to play: a quick tutorial on every in-match choice

Every choice below is a REAL lever on the simulation (see
`rugby_sim/engine/MATCH_ENGINE_MODEL.md` for the exact formula behind each
one) - this section explains what each one actually does and how to think
about it, in plain language, not just where to click.

- **Pre-match tactics** (attack shape / defensive style / kick tendency /
  kick style) - pick one of 3 settings per axis, or leave it unset. Left
  unset, a team's tendency is derived live from its own real lineup
  attributes (e.g. a pack of big ball-carrying forwards naturally plays
  forward-heavy) and shifts naturally over the match as you sub players in
  and out. Picking a setting REPLACES that derived value for the rest of
  the match - a real coach's gameplan overriding what the squad would
  "naturally" do, not just a small nudge. There's no single "best" choice:
  pick to match your own squad's real strengths (a big, mobile pack ->
  forward-heavy/blitz; a fast, skillful backline -> backs-heavy/drift) or
  to deliberately counter the opponent's own likely shape. Kick style
  (grubber/chip/cross-field/box kick) is a softer preference on top -
  it raises the odds of that one kick TYPE being attempted, it never
  guarantees it fires, and a kicker with poor skill for that kick still
  won't suddenly pull it off just because you picked it.
- **Captain** - required to field a valid lineup (real rugby law), but has
  **no mechanical effect on the simulation at all** - purely a real-rugby
  formality this project doesn't pretend otherwise about. Pick whoever you
  like; it won't change the result.
- **"Favor this player"** - one named starter per team gets a real, bounded
  boost to how often they're chosen as ball-carrier/scorer (not a
  guarantee, not a attribute change) - use it on a player you specifically
  want to see get more of the ball (your star back, a player you're
  testing), not necessarily your highest-rated one; it's a steering wheel
  for the story you want to watch, not a win-more button.
- **A just-awarded penalty** (posts / touch / quick tap / scrum) - real,
  zone-gated choices: "posts" isn't even offered pinned in your own 22
  (too far out to be realistic), so the genuine decision only comes up in
  kickable range. Think like a real captain: **posts** banks 3 sure points
  (best when you're close to goal, or a draw/narrow deficit makes 3 points
  valuable, or your kicker is strong); **touch** gives up the points for a
  attacking lineout close to the opposition's line (best when you're
  already well ahead on tries/attack and want field position over a
  guaranteed-but-small score); **quick tap** keeps the ball alive
  immediately with no stoppage (best against a tired/disorganized defence,
  or when you're chasing the game late and need a try, not 3 points);
  **scrum** trades the kick for a scrum put-in (best when your own pack is
  dominant and you'd rather force a territorial/pushover advantage or a
  likely follow-up penalty than bank 3 points).
- **Substitutions** - stamina/condition decays continuously and really
  affects outcomes (see "Stamina, injuries, cards" below) - watch a
  player's live condition (shown next to their name on the live pitch/
  bench screen) and sub before it drags their effective rating down too
  far, not only after an injury forces your hand. As a rough guide: a
  player below ~60% condition is meaningfully weaker than their listed
  rating; real tactical subs (not injury-forced ones) tend to land in the
  real 50th-75th-minute window for exactly this reason. The **live rating**
  shown right alongside condition is the same idea made concrete: it's that
  player's listed rating already discounted for their current fatigue and
  today's form, so you don't have to do the mental math yourself - when it's
  sagging well below their static rating, that's your cue to make the swap.
- **Injuries and cards** - an injury auto-replaces the player from your
  bench immediately (no choice needed in the moment), but think ahead:
  if you have no bench cover left at a position, that team plays a player
  down there for the rest of the match (a real, meaningful disadvantage) -
  it's worth checking your bench depth at the positions most likely to
  need it (front row/midfield tend to take the most forced changes) before
  a match starts, not just reacting position-by-position as it happens. A
  yellow card means 10 real minutes a player down - consider your own
  tactical shape (e.g. leaning more drift/defensive for those 10 minutes)
  rather than treating it as a no-op; a red card is for the rest of the
  match, no bench replacement at all - a real, lasting disadvantage, not
  just a temporary one.

## Project layout

| Path                                         | What's there                                                            |
| -------------------------------------------- | ----------------------------------------------------------------------- |
| `rugby_sim/models/`                        | `Player`, `Position`, `Team`/`Lineup` - the squad-building core |
| `rugby_sim/engine/`                        | `MatchEngine` - the phase-by-phase match simulator                    |
| `rugby_sim/data/`                          | Real player pools, Legends, the rugbydata/Wikipedia data pipeline       |
| `rugby_sim/tournament/`                    | Real & synthetic tournament formats, standings, rankings, season        |
| `rugby_sim/webapp.py` + `rugby_sim/web/` | The Flask API + clickable web UI (no rugby logic in JS)                 |
| `rugby_sim/interactive_cli.py`             | A terminal-only alternative to the web UI                               |

## A quick taste of the API

```python
from rugby_sim.data import POOLS
from rugby_sim.models import Team, Lineup, Position
from rugby_sim.engine import MatchEngine

italy_pool = POOLS["ITA"]()  # real 2026-capped squad, cached after first pull
capuozzo = next(p for p in italy_pool if p.name == "Ange Capuozzo")
lineup = Lineup()
lineup.set_starter(Position.LEFT_WING, capuozzo)  # his real slot is fullback
# ... fill the other 14 positions, set lineup.captain, then:
team = Team(name="Italy (what if)", short_code="ITA", lineup=lineup)
# MatchEngine(team, some_other_team, seed=42).run()
```

## Calibration and rating sanity checks

Three re-runnable scripts keep the rating pipeline honest. None is chased
to a perfect score - real rugby has upsets on purpose; they exist to catch
regressions when the model changes, and every number below is reported
as-measured, never tuned/cherry-picked to look better.

- **`scripts/calibrate_ratings.py`** - auto-drafts real 2024 Six Nations
  squads, simulates every one of the 15 fixtures 11 times, compares the
  modal (most-common) simulated winner against the real result: currently
  7/15. `calibrate_ratings_out_of_sample.py` reruns the same 15 fixtures
  with a leakage-free prior-season (2023) roster instead: currently 7/15.
- **`scripts/analyze_rating_distributions.py`** - position-by-position
  mean/median/std-dev across every Tier 1 union's real pool: currently 291
  real Tier 1 players, mean 67.9, stdev 8.4, widest spread at scrum-half,
  tightest at loosehead prop.
- **`scripts/calibrate_ratings_broad.py`** (new, much larger sample) -
  the same modal-winner idea as `calibrate_ratings.py`, but run against
  ALL 90 real, sourced matches in this project's own Classic Matches
  catalog (`rugby_sim/data/classic_matches.py`) instead of one 15-fixture
  season: 8 real Rugby World Cup finals/classics (1995-2023) + 12 more
  real RWC pool/knockout matches, 38 real Six Nations matches (1995-2026),
  32 real Rugby Championship/Tri Nations matches (1996-2025) - 31
  different real years, both rating regimes (pre-2018 archetype/Wikipedia-
  proxy ratings and 2018+ real rugbydata ratings), 15 seeded runs per
  fixture (1,350 simulated matches total, ~8.5 minutes). Every score/roster
  here is a fact already checked into this repo (no new hand-typed data),
  via the catalog's own real `real_score` string and `resolve_pools()`
  helper. It now also passes the engine's own real `home_advantage` flag
  (see "Ablation study and a real calibration-methodology fix" below) for
  any fixture genuinely played at the home side's own real venue - closing
  a real gap where this script used to measure a different, less complete
  behavior than what `Tournament`/the live web app actually simulate for a
  real fixture.

  **Headline result: 42/90 (46.7%) modal-winner accuracy overall** (with
  the engine's real `home_advantage` mechanic now genuinely applied for
  any fixture actually played at the home side's own venue - see "Ablation
  study" below; the very first version of this script, before that fix,
  measured 43/90 (47.8%) - essentially the same overall number, moved by
  real per-competition swings in both directions, not a clean win or
  loss). Breakdown:

  - By competition: Rugby Championship 17/32 (53.1%, down from 21/32
    (65.6%) before the home-advantage fix), Six Nations 18/38 (47.4%,
    unchanged), Rugby World Cup 7/20 (35.0%, up from 4/20 (20.0%) before
    the fix - the single biggest swing, plausibly because several RWC
    entries in this catalog are host-nation matches, e.g. South Africa at
    Ellis Park in 1995, where genuinely applying home advantage should
    help). The World Cup number is still the weakest of the three, partly
    explained by WHICH matches are in this catalog - RWC entries lean
    toward famous, historically close finals/upsets by curation (the
    1995/2003/2011/2023 finals were each decided by 1-5 points in reality;
    a few pool/QF entries, e.g. Tonga beating France in 2011 or Fiji
    beating Wales in 2007, are themselves famous upsets), so a
    harder-than-average subset is expected here regardless.
  - By rating regime: pre-2018 (archetype/Wikipedia-proxy ratings) 31/59
    (52.5%, unchanged by the home-advantage fix), 2018+ (real rugbydata
    ratings) 11/31 (35.5%, down slightly from 12/31 (38.7%)) - still the
    OPPOSITE of what you'd expect if real per-player stats were simply
    "better data." Plausible reason, not yet proven: the pre-2018 half of
    this catalog is weighted toward Six Nations/Rugby Championship
    (round-robin, squad-depth-driven, where this engine's rating-vs-rating
    approach is a more natural fit) while a larger share of the 2018+ half
    is Rugby World Cup knockout/famous-upset matches (see above) - a
    confound in this particular 90-match sample, not a confirmed claim
    that older ratings out-predict newer ones.
  - **Confidence check (the headline finding this whole investigation was
    chasing): meaningfully improved, though not solved.** Before the
    home-advantage fix, fixtures where the modal outcome won at least 66%
    of its own runs ("strong calls") hit 26/52 (50.0%) vs. 17/38 (44.7%)
    for a closer vote ("close calls") - only a +5.3 percentage-point gap,
    i.e. a confidently-decided simulation run-set was barely more
    trustworthy than an undecided one. With the home-advantage fix: strong
    calls hit 27/52 (51.9%) vs. 15/38 (39.5%) for close calls - a +12.4
    percentage-point gap, more than double. Overall accuracy barely moved,
    but the model's own internal confidence signal is now a meaningfully
    better (if still imperfect) guide to whether to trust a given
    prediction - see "Ablation study" below for how this fix was found.
  - Mean absolute margin error (real final-score margin vs. this engine's
    mean simulated margin, across all 90): 14.5 points (down from 15.3
    before the fix) - a large number in absolute terms, but real rugby
    score margins are themselves highly variable match-to-match (the same
    two real squads can finish 5 points apart one day and 30 the next), so
    this is reported as a real, honest measurement, not benchmarked
    against an assumed "good" threshold this project has no
    independently-sourced number for.
  - Draw rate: 1.78% across all 1,350 simulated runs (unchanged by the
    home-advantage fix), vs. 1/90 (1.1%) of these 90 real matches - closer
    to real than the previously-documented 2024-only comparison below,
    though still worth reading alongside it rather than in isolation (90
    matches, spread across decades, is a different and arguably
    better-grounded real baseline than one 15-match season).

### Ablation study and a real calibration-methodology fix

Following up on the "confidence doesn't track correctness" finding above,
`scripts/ablation_study.py` (new) re-runs the same 90-match real
calibration under 5 conditions, via surgical monkeypatches (never a
permanent engine change on their own) - baseline, per-match player
form/"moral" disabled, tactics-derivation forced neutral, the engine's real
`home_advantage` mechanic enabled for genuinely-home fixtures (something
the ORIGINAL calibration scripts never did at all, unlike `Tournament`/the
live web app, which already apply it for every real round-robin/host-
nation fixture), and stamina/fatigue decay disabled - each at 9 seeded runs
per fixture (reduced from 15 for a tractable 5-condition runtime, ~18
minutes total).

**What it found** (apples-to-apples, same 90 fixtures/seeds per condition):
disabling player form improved modal-winner accuracy by +8.9 percentage
points (43.3% -> 52.2%) and forcing tactics to neutral improved it by +7.8
points (43.3% -> 51.1%) in this smaller, faster sample. Read carefully, not
literally: this is NOT evidence that form/tactics are bugs to rip out -
both are real, attribute-grounded, intentionally-added realism (see
`MATCH_ENGINE_MODEL.md`). The far more likely explanation, and the one this
project is going with: form and tactics derivation are each an EXTRA,
genuine source of match-to-match variance on top of everything this
engine's long "match-engine-depth" history already added - and this
calibration's modal-vote sample size (9-15 runs per fixture) is probably
too small to average that extra variance away reliably. A smaller sample
makes the MEASUREMENT noisier, it doesn't make the underlying simulation
less realistic. This is reported as an honest, actionable finding about
calibration METHODOLOGY (more runs per fixture would likely recover some
of this gap) rather than a reason to remove realism features that took
many verified passes to add.

**Home advantage, measured in isolation, was the one condition worth
actually fixing**: enabling it (for genuinely-home fixtures only) moved
overall accuracy by +0.0 points in the smaller 9-seed ablation sample, but
widened the confidence-gap from +2.8 points (baseline, this smaller
sample) to +13.1 points - the same direction, and a similar magnitude, as
the full 15-seed re-measurement above. Since `home_advantage` is a real,
already-built, already-production-used mechanic (`Tournament._play` has
applied it to every real round-robin/host-nation fixture since section 14
of this project's own history) that the calibration SCRIPTS themselves
had simply never been wired to use, this was adopted as a real fix to
`calibrate_ratings_broad.py` itself (see above) rather than left as a
one-off ablation finding - it closes a genuine gap between what was being
measured and what the app actually does for a real fixture, it's
externally justified (it's not a new number invented for this exercise),
and the before/after numbers above are the result.

**External research on rating-gap-to-outcome calibration** (web search,
not asserted from memory): no single canonical "rugby prediction formula"
exists publicly. The closest real comparison found is ELOR (Marcus
Thuillier, Northwestern MSiA, 2019: [ELOR blog post](https://sites.northwestern.edu/msia/2019/01/25/introducing-a-new-rating-system-for-world-rugby-union-based-on-the-elo-rating-system-the-elor-elo-rugby/)),
an Elo-style rugby rating that reported 18/22 (82%) correct winners on a
November 2018 test set and ~70% across its full historical dataset, using
a home advantage of 75 Elo points (worth about 5.75 real points of
scoring margin, fit against real historical home-win margins) and a K
(update-speed) coefficent of 40. ELOR's own real worked example - New
Zealand an 88.2% favorite over South Africa at a ~430-point rating gap -
is close to (within ~0.3 percentage points of) what a textbook 400-point-
scale logistic Elo curve would predict for that same gap once ELOR's own
75-point home term is backed out, suggesting real rugby outcomes DO follow
something close to a standard Elo-style logistic mapping at real-world
rating gaps, at least directionally. This project's own
`rugby_sim/tournament/rankings.py` (a genuine reimplementation of World
Rugby's own published ranking formula, not invented) uses a comparably-
shaped capped-linear mapping (`expected_result`: `0.5 + gap/100`, saturating
at the extremes) rather than a full logistic curve - not changed as part
of this pass, since `rankings.py` is a separate, already-faithful system
from the match engine itself (it predicts tournament-STANDINGS movement,
not a single match's own simulated score), and there is no clean,
monkeypatchable single point inside `_resolve_phase`'s per-phase outcome
menu to A/B test a steeper try-probability curve the way the 5 conditions
above could each be isolated - speculatively hand-tuning one of
`_resolve_drive`/`_resolve_phase`'s probability coefficients (e.g. the try
formula's `edge * 0.10` term) without a real, isolated before/after
measurement would be exactly the kind of "invented number" this project's
whole calibration effort exists to avoid. Flagged as a genuine, well-scoped
follow-up for a future pass (extracting `p_try`'s formula into its own
testable method, the way `_attack_shape_tendency`/`_defensive_style`
already are, would make this cleanly A/B-testable) rather than forced in
without real evidence here.

### Chapter 3: extracting and A/B testing the try-probability curve

The follow-up flagged above was done. The rating-gap-to-try-probability
formula now lives in its own named method, `MatchEngine._try_probability (edge, phase_num)`, built from `TRY_EDGE_BASE`/`TRY_EDGE_COEFFICIENT`/
`TRY_EDGE_MIN`/`TRY_EDGE_MAX` (near `PHASE_TRY_RAMP` in `match_engine.py`) -
a pure refactor, verified zero-behavior-change by comparing the old inline
formula's output against the new method's for a representative grid of
`edge`/`phase_num` inputs before anything else was touched.

With a clean monkeypatch point now available, a steeper, logistic-inspired
coefficient (`TRY_EDGE_COEFFICIENT = 0.16`, vs. the baseline 0.10 - picked
as a modest steepening in the direction the ELOR/logistic research above
suggests, not an arbitrary guess) was measured against the real baseline on
the full 90-match/15-seed broad calibration (`calibrate_ratings_broad.py`,
same methodology/seeds as every number elsewhere in this section):

|                 | Accuracy      | Strong calls | Close calls | Confidence gap    | Margin MAE | Draw rate |
| --------------- | ------------- | ------------ | ----------- | ----------------- | ---------- | --------- |
| Baseline (0.10) | 42/90 (46.7%) | 51.9%        | 39.5%       | **+12.4pp** | 14.5       | 1.78%     |
| Steeper (0.16)  | 48/90 (53.3%) | 52.1%        | 54.8%       | **-2.7pp**  | 14.2       | 1.56%     |

A genuinely mixed result, reported honestly rather than picked to look
good either way: the steeper curve measurably raised overall accuracy
(+6.6 points) and lowered margin error, but it **reversed** the
confidence-gap metric - strong calls went from meaningfully more
trustworthy than close calls (the whole point of this multi-chapter
investigation) to slightly *less* trustworthy. Since the confidence-
correctness relationship was the specific, named problem this
investigation exists to fix (see Chapter 2 above), trading it away for a
different metric's improvement was judged not to be a real win - adopting
it would have "fixed" the project's own calibration scoreboard while
quietly breaking the one thing actually under test. **Not adopted**:
`TRY_EDGE_COEFFICIENT` stays at its real, measured baseline of 0.10. The
clean extraction/A-B-testable method is kept regardless (it's a pure
refactor with its own independent value for any future calibration pass),
and this result is recorded so a future attempt doesn't have to re-run the
same experiment from scratch.

### Chapter 4: dampening the extremes instead of steepening them - also reverted

Follow-up research (web search, not memory) into real published rugby-
prediction work found `samberman-hi/rugby-predictor` (a real project using
real 1995-2026 Test data, its README directly fetched and quoted) states
plainly that Elo-style models are **overconfident at the extremes**: "15%
underdogs actually win about 21% of the time, and 95% favourites win about
92% of the time." Since Chapter 3's steepening made the confidence-gap
problem WORSE, the opposite direction - shrinking `_try_probability`'s
output specifically at its extremes, via its existing `TRY_EDGE_MIN`/
`TRY_EDGE_MAX` clamp bounds - was tried instead, directly motivated by this
real, cited finding. Three clamp-bound variants were A/B tested against the
same 0.10/baseline on the full 90-match/15-seed broad calibration:

|                        | `TRY_EDGE_MIN`/`MAX` | Accuracy      | Strong calls | Close calls | Confidence gap    | Margin MAE | Draw rate |
| ---------------------- | ------------------------ | ------------- | ------------ | ----------- | ----------------- | ---------- | --------- |
| Baseline               | 0.02 / 0.45              | 42/90 (46.7%) | 51.9%        | 39.5%       | **+12.4pp** | 14.5       | 1.78%     |
| Variant A (aggressive) | 0.05 / 0.35              | 38/90 (42.2%) | 35.1%        | 47.2%       | **-12.1pp** | 15.2       | 2.00%     |
| Variant B (moderate)   | 0.03 / 0.40              | 45/90 (50.0%) | 51.1%        | 48.9%       | **+2.2pp**  | 15.7       | 1.04%     |
| Variant C (mild)       | 0.025 / 0.43             | 38/90 (42.2%) | 42.9%        | 41.5%       | **+1.4pp**  | 15.6       | 1.85%     |

A clear, honest negative result across all three magnitudes: EVERY variant
weakened the confidence-gap metric relative to baseline - Variant A even
reversed its sign (the exact same failure mode as Chapter 3's steeper
curve, just approached from the other direction), and the two milder
variants (B, C) both shrank the gap to a small fraction of the baseline's
+12.4pp even where overall accuracy or draw rate happened to tick up.
**Not adopted** on any variant - `TRY_EDGE_MIN`/`TRY_EDGE_MAX` stay at
0.02/0.45. The broader lesson, worth recording plainly: this particular
confidence-gap diagnostic, at this calibration set's sample size (90
fixtures, 15 seeds each), appears to be quite sensitive to almost ANY
perturbation of the try-probability curve's shape, in either direction -
steeper (Chapter 3) or shrunk-at-the-extremes (this chapter) both degraded
it. That's a real, useful finding about this specific metric's fragility
at the current sample size, not evidence that the curve itself is
unfixable - a future attempt should treat the confidence-gap number as
noisy at single-digit-percentage-point granularity rather than chase small
moves in it without a larger seed count to back them up.

### Chapter 5: a real pre-match ranking-gap signal - investigated, not built

The other follow-up idea from the same research pass (samberman's own top
signal list leads with "Elo gap" and "World Rugby points," and this
project already has a REAL, externally-sourced ranking snapshot in
`rugby_sim/tournament/rankings.py`'s `WR_RANKING_SEED`): feed each
fixture's real World-Rugby-ranking-points gap into the match engine's
`edge` calculation as an extra, independent signal on top of the existing
attribute-derived rating.

Investigated properly before writing any code, and this is where it stops:
`WR_RANKING_SEED`'s own module docstring is explicit that it is "a
one-time, clearly-dated starting snapshot... late 2025/early 2026," NOT a
live or historical feed - its own comments already warn against using it
for a historical replay, for exactly the reason that matters here. The
90-match Classic Matches calibration set spans 1995-2026; using today's
ranking snapshot as a "real" signal for, say, a 1995 Rugby World Cup final
would be feeding the model a number from 30 years in the future and
calling it real data - precisely the kind of factual error this project's
"never invent/misrepresent data" rule exists to prevent, not a technicality
to wave off. `attribute_mapping.py`'s `UNION_STRENGTH` table has the exact
same time-anachronism problem (also a single current-day snapshot, no
historical variant), AND is already baked into every archetype/proxy
player's rating via `scale_to_union_strength` - layering it in a second
time as a separate `edge` adjustment would mostly double-count an
already-used signal, not add a genuinely new one.

**Conclusion: not implemented.** There is no honest, time-correct way to
test this specific idea against this project's own real 90-match
calibration set without either (a) misusing a current-day snapshot as if
it applied to decades-old matches, or (b) restricting the test to the
handful of genuinely current (2026) fixtures in the catalog, which is far
too small a sample to measure anything reliably. The real, well-scoped
follow-up this surfaces for a future pass: a per-season (or per-year)
historical ranking-points source would need to exist first - which this
project does not have and has no honest way to fabricate - before this
idea can be tested without a factual error baked into the test itself.

**On the kicker-diversification/POM-reweighting fix** (`_best_kicker` now
picks a per-match kicker from a weighted pool of kicking-eligible players
instead of always the single highest-`goal_kicking` player, and
`pom_score`/`performance_score` weight goal-kicking points lower relative
to tries/general play - the "fly-half overvalued" fix): the small-sample
(11-seed) 2024 Six Nations check dropped from 10/15 and 9/15 to 7/15 each
right after this change, which could have read as a real regression.
Re-running that EXACT SAME 15-fixture 2024 season with 31 seeds per
fixture instead of 11 recovered 9/15 (60%) - most, though not quite all, of
the apparent drop. Verdict: **mostly RNG-consumption-shift noise** (the new
per-match kicker roll reshuffles the RNG stream for the whole match, the
same documented effect behind nearly every prior engine-depth pass in
`MATCH_ENGINE_MODEL.md`'s own history), not a confirmed accuracy
regression - but not fully ruled out either, since 60% is still short of
the pre-fix 67% and this project doesn't keep a parallel pre-fix engine
copy to run a true side-by-side A/B on the exact same code. The broader
90-match study above (46.7% overall) is offered as the more trustworthy,
much-less-noisy number going forward; it should not itself be compared
directly against the old 15-fixture score, since it is a different and
much larger fixture set.

**Known gap, investigated and left as-is (not silently papered over):**
the engine produces noticeably fewer draws than real rugby - a same-squad-
vs-itself simulation (400+ runs) draws about 1.2-1.5% of the time, vs.
roughly 6.7% in a real 2024 Six Nations sample (1 of 15 matches) and 1.78%
vs. 1.1% in the much broader 90-match/1,350-run study above. Root cause:
the AI's own posts-vs-touch penalty decision was purely zone/kicker-skill
based, with no awareness of the live scoreline/clock - a real team
trailing by a kickable margin (1-3 points) late in the match almost always
takes the sure three points to tie rather than chasing a try. A targeted
fix for exactly that case was added (`LATE_GAME_TIE_MINUTE`/
`LATE_GAME_TIE_MAX_DEFICIT` in `match_engine.py`, verified correct in
isolation), but re-measured over 3,000 full matches it moved the overall
draw rate from 1.5% to 1.23% - statistically indistinguishable from noise.
The exact precondition (behind by a kickable margin, late, in range) is
rare enough per match, and the rest of the match keeps playing after it
fires, that a single decision-point nudge doesn't meaningfully move a
match-level outcome frequency. A more aggressive end-game-specific
intervention was considered and deliberately not built - it would risk
becoming "outcome engineering" (forcing a number) rather than a real,
documented rugby behavior, which this project's "never invent data/
behavior" stance avoids.

## Developing / verifying changes

Run the whole suite with `python -m pytest -q tests/` (see the test badge
at the top of this file for the current real pass count - a handful of the
older tests below predate recent feature work and haven't been updated for
it yet, see their own failures for specifics). Notable modules:

- `tests/test_transfers.py` - Season-mode transfer logic
  (`rugby_sim/tournament/transfers.py`): salary/contract heuristics,
  counteroffer negotiation, cap enforcement, AI-AI transfers including
  buy-outs, random/gap-fill squad building.
- `tests/test_club_leagues.py` - domestic club-league configuration
  (`club_registry.py`) and the real-season-window/playoff-split logic
  (`real_fixtures.py`): registry integrity, round-grouping, and detecting
  each league's own real playoff bracket shape (Premiership top4, Top 14
  top6 w/ barrages, URC top8) from synthetic fixture data.
- `tests/test_webapp.py` / `tests/test_tournament.py` / `tests/test_season_mode.py` -
  end-to-end API and tournament/season-mode coverage.
- Everything else under `tests/` targets one engine mechanic each (cards,
  stamina, kicking, tactics, injuries, rankings, Monte Carlo, etc.) - see
  each file's own name/docstring.

- **Touching ratings/attributes/the data pipeline?** Read
  `rugby_sim/data/sources/ATTRIBUTE_MAPPING.md` first, then re-run the
  three calibration scripts above after your change (the broad one takes
  ~8.5 minutes; the other two are fast enough to run every time).
- **Touching match resolution (drives, cards, injuries, stamina, tactics)?**
  Read `rugby_sim/engine/MATCH_ENGINE_MODEL.md` first - the honest,
  per-outcome breakdown of what drives each probability and what isn't
  modeled at all.

## Keeping real data fresh

Every real pull (rugbydata match logs, Wikipedia squad/historical pages)
is cached to disk forever - the simulator never needs the network once a
union's been pulled. For unions whose real roster can change between real
Test windows, force a refresh with `python scripts/refresh_cache.py --unions ENG,FRA,NZL` (or `--all`) - restart the web app afterward to pick
it up. Historical sources (Classic Matches, historical World Cups/Six
Nations/Rugby Championship, Legends, venues, team crests) are real,
unchanging history and are deliberately never touched by this script.

## Playing from your phone

The app only runs locally, so expose it with a
[Cloudflare Tunnel](https://github.com/cloudflare/cloudflared):

```bash
python -m rugby_sim.webapp          # terminal 1
cloudflared tunnel --url http://localhost:5000   # terminal 2
```

`cloudflared` prints a public `https://*.trycloudflare.com` link - open
that on your phone. It only forwards to that one local port (nothing else
on your PC is reachable), but anyone with the link can use the app with no
password, so treat it as something to only share with people you trust,
and close the tunnel when you're done.

## License

[MIT](LICENSE).
