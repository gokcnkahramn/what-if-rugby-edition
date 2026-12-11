# What If Rugby Edition

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](<https://img.shields.io/badge/tests-450%20passed%2C%206%20failed%20(456%20total)-yellow.svg>)](tests/)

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

