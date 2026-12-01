# What If Rugby Edition

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](<https://img.shields.io/badge/tests-435%20passing-brightgreen.svg>)](tests/)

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
  2027 World Cup draw, historical World Cups (1995-2023), historical Six
  Nations (2000-2021, real fixture order for 2000-2008), historical Rugby
  Championship/Tri Nations (1996-2025, real fixture order throughout)), or merge pools
  into a shared draft-and-protect/poach mode. Season mode chains every
  real tournament a union played in a given year back to back, carrying
  injuries/suspensions/condition/rankings across tournament boundaries.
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

## Project layout

| Path                                         | What's there                                                            |
| -------------------------------------------- | ----------------------------------------------------------------------- |
| `rugby_sim/models/`                        | `Player`, `Position`, `Team`/`Lineup` - the squad-building core |
| `rugby_sim/engine/`                        | `MatchEngine` - the phase-by-phase match simulator                    |
| `rugby_sim/data/`                          | Real player pools, Legends, the rugbydata/Wikipedia data pipeline       |
| `rugby_sim/tournament/`                    | Real & synthetic tournament formats, standings, rankings, season        |
| `rugby_sim/webapp.py` + `rugby_sim/web/` | The Flask API + clickable web UI (no rugby logic in JS)                 |
| `rugby_sim/interactive_cli.py`             | A terminal-only alternative to the web UI                               |
| `tests/`                                   | 435 tests across data, tournaments, the engine, and the web API         |

Run the tests with `pip install pytest && pytest -q`.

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

Two re-runnable scripts keep the rating pipeline honest:
`scripts/calibrate_ratings.py` (auto-drafts real 2024 Six Nations squads,
simulates every fixture, compares modal winner against the real result -
currently 10/15 same-season, 9/15 out-of-sample with
`calibrate_ratings_out_of_sample.py`'s leakage-free prior-season setup) and
`scripts/analyze_rating_distributions.py` (position-by-position
mean/median/std-dev across every Tier 1 union's real pool - currently 291
real Tier 1 players, mean 68.0, stdev 8.2, widest spread at scrum-half,
tightest at loosehead prop, with regression guards in
`tests/test_rating_distributions.py`). Neither is chased to a perfect
score - real rugby has upsets on purpose; they exist to catch regressions
when the model changes.

**Known gap, investigated and left as-is (not silently papered over):**
the engine produces noticeably fewer draws than real rugby - a same-squad-
vs-itself simulation (400+ runs) draws about 1.2-1.5% of the time, vs.
roughly 6.7% in a real 2024 Six Nations sample (1 of 15 matches). Root
cause: the AI's own posts-vs-touch penalty decision was purely zone/
kicker-skill based, with no awareness of the live scoreline/clock - a real
team trailing by a kickable margin (1-3 points) late in the match almost
always takes the sure three points to tie rather than chasing a try. A
targeted fix for exactly that case was added (`LATE_GAME_TIE_MINUTE`/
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

- **Run the suite**: `pytest -q` (see the badge above for the current count).
- **Touching ratings/attributes/the data pipeline?** Read
  `rugby_sim/data/sources/ATTRIBUTE_MAPPING.md` first, then re-run the two
  calibration scripts above after your change.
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
