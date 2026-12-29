# What If Rugby Edition

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](<https://img.shields.io/badge/tests-482%20passed%2C%206%20failed%20(488%20total)-yellow.svg>)](tests/)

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

### Playing without installing Python

Anyone else can play with no Python install of their own - build a
standalone EXE via [PyInstaller](https://pyinstaller.org/):

```
pip install pyinstaller
pyinstaller rugby_sim.spec
```

This produces `dist/RugbyEdition/RugbyEdition.exe` plus an `_internal`
folder (a "onedir" build, chosen for faster startup than a single-file
"onefile" build) - share the whole `RugbyEdition` folder together, the EXE
won't run with `_internal` missing. Double-clicking the EXE starts the
server and opens the browser automatically, same as running from source.
Season checkpoints, Classic Matches progress, and the Wikipedia/rugbydata
scrape cache persist in `%LOCALAPPDATA%\WhatIfRugbyEdition\` between runs of
the EXE (see `rugby_sim/paths.py`) - not next to the EXE itself, which (in a
"onefile" build especially) is re-extracted fresh on every launch and would
silently lose anything written there.

**Known limitation**: the built EXE fails to start
(`Failed to load Python DLL ...`) if its folder path contains non-ASCII
characters - a PyInstaller Windows-bootloader limitation, not a bug in this
app. Extract/install it to a plain-ASCII path (e.g. `C:\RugbyEdition\`, not
a path nested under a Windows username with accented letters).

### Sharing a live link to play from any device

To let someone play against your own running copy from their phone/browser
with nothing installed on their end at all (no EXE, no code), expose your
local server with a tunnel - e.g. [Cloudflare
Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/):

```
cloudflared tunnel --url http://127.0.0.1:5000
```

This prints a temporary public URL that proxies straight to your own
machine - share that link. Your computer and the app need to stay running
for the link to work, and a free "quick tunnel" like this one gets a new URL
every time you start it.

## What you can do

- **Friendly match / Draft mode / Tournament mode / Season mode** - build
  squads from real national-team pools (or Legends, or historical World
  Cup/Six Nations squads), replay real competitions (Six Nations, Rugby
  Championship, Pacific Nations Cup, Rugby Europe Championship, the real
  2027 World Cup draw, the real announced-but-unplayed 2027 Six Nations
  fixture list, historical World Cups 1995-2023, historical Six Nations
  2000-2021 (real fixture order for 2000-2008), historical Rugby
  Championship/Tri Nations 1996-2025 (real fixture order throughout)), or
  merge pools into a shared draft-and-protect/poach mode. Season mode
  chains every real tournament a union played in a given year back to
  back, carrying injuries/suspensions/condition/rankings across
  tournament boundaries.
- **Draft Cup** - a FIFA-Ultimate-Team-"Draft"-style mode: draft your own
  23-man squad one slot at a time (5 random, position-fitting real players
  offered per slot - nation, club, Hall of Fame Legend, any World Rugby
  Dream Team of the Year edition, any nation's squad from a past Rugby World
  Cup/Six Nations/Rugby Championship, or a real-but-never-capped ("uncapped")
  club player can all turn up - essentially every squad selectable anywhere
  else in this project, with at least 3 of the 5 options always being a
  genuine natural fit for that slot's position), pick a crest, then face
  4 independently random-drafted AI opponents (each with its own distinct
  crest) in a best-of-4 neutral-venue series. One loss or draw anywhere
  ends the run; win all four and the (fictional, not a real trophy) Draft
  Cup is added to your Trophy Cabinet. Every one of the 5 squads in a run
  draws independently from the same full player catalog, so the same real
  player can legitimately turn out on more than one squad - this is a
  "what if" sandbox, not an exclusive fantasy draft.
- **Club rugby** - every mode above also works with real club squads
  across 88 clubs in 7 leagues: **Premiership** (Bath, Bristol Bears,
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
  Western Force), **Pro D2** (Biarritz Olympique, SU Agen, Stade
  Aurillacois, AS Beziers Herault, US Carcassonne, Colomiers Rugby, US
  Dax, FC Grenoble, Stade Montois, Provence Rugby, Soyaux Angouleme XV
  Charente, USON Nevers, Valence Romans Drome Rugby, Oyonnax, Brive,
  Vannes), **Currie Cup** (Cheetahs, Blue Bulls, Golden Lions, Griquas,
  Kavaliers, Pumas, Sharks XV, Western Province - four of these (Blue
  Bulls, Golden Lions, Sharks XV, Western Province) are modeled as
  separate club entries from their URC first-team counterparts (Bulls,
  Lions, Sharks, Stormers), the real-world split between a union's URC
  squad and its own, separately-rostered Currie Cup development side, not
  a duplicate), and **Japan Rugby League One** (Black Rams Tokyo,
  Hanazono Kintetsu Liners, Kobelco Kobe Steelers, Kubota Spears, Mie
  Honda Heat, Mitsubishi Sagamihara Dynaboars, Saitama Wild Knights,
  Shizuoka Blue Revs, Tokyo Sungoliath, Toshiba Brave Lupus Tokyo, Toyota
  Verblitz, Yokohama Canon Eagles, Urayasu D-Rocks). All 3 are selectable
  in Tournament mode too, each scoped to whichever real seasons rugbydata
  actually covers for it (Pro D2 2024-2026, Currie Cup 2023-2026, Japan
  Rugby League One 2022-2025 - narrower than the original 4 leagues'
  2022-2026 span, but no longer a single frozen season); every club/year
  picker across every mode (including Tournament mode's own competition
  picker) only ever offers years that competition/club actually has real
  data for - see "Where fixtures and data come from" below. Every club's
  real home and (where distinct) away kit colors and pattern (striped,
  hooped, checked, sash, etc.) are rendered on its players in both match
  engines. Club Season mode adds a real transfer system on top: a
  summer window and a mid-season "medical joker" window, counteroffer
  negotiation with a real or best-estimate salary cap for all 7 leagues
  (hard figures for the Premiership and Top 14, clearly-labeled heuristics
  elsewhere - see `tournament/transfers.py`'s module docstring), the
  Premiership's real "Marquee Player" cap exemption (one chosen squad
  player's salary excluded from the cap entirely), AI clubs trading among
  themselves (not just with you), a live cap/depth-chart panel while
  drafting, and a choice between drafting your squad or keeping your
  club's original real roster. A running club season checkpoints itself
  after every match, so a server restart resumes it instead of losing it.
  Each club player now also carries a real individual nationality
  (`Player.real_nation`, distinct from `nation`, which stays each player's
  club identity - see `club_pool_builder.py`), sourced live from that
  player's own club's current Wikipedia squad listing and matched by name
  (confirmed live match rate: roughly 76-84% of a club's own squad across
  Premiership/Top 14/URC/Currie Cup; 0% for Japan Rugby League One, whose
  Wikipedia squad pages don't carry the same parseable rows). This powers a
  real-ish per-club foreign-player quota, approximating (never a 1:1 match,
  see `tournament/transfers.py`'s module docstring for the caveats) each
  league's real eligibility rule: Top 14/Pro D2's JIFF cap (max 13
  non-French), URC's per-union sub-rules (Irish clubs strictest at 3, South
  African/Welsh at 5, Scottish/Italian at 6), Super Rugby's per-union caps
  (New Zealand/Australian clubs at 3; Fijian Drua/Moana Pasifika
  deliberately left uncapped, same as their real multi-nation Pacific
  squads), and Currie Cup's cap at 5 non-South-African. A player whose
  `real_nation` couldn't be confidently matched is never counted as foreign
  (an honest data gap, not a guess). A separate, SEASON-LONG rule sits on
  top of that squad-wide cap for the 3 leagues whose real eligibility rule
  is actually a matchday-23 average rather than a registration limit:
  Premiership's EQP (season average >=15 real-nation-ENG players per
  matchday squad) and Top 14/Pro D2's JIFF (>=16, or 14 in a club's first
  season in that league) are computed read-only, after the fact, straight
  off each already-played regular-season match's own matchday-23 (never
  feeding back into squad selection or match simulation, same "display-only
  derived stat" rule `rating10` follows) - visible live as a running average
  while the season plays out and as a final compliance report once it ends.
  Top 14/Pro D2 apply the real sanction, a genuine league-table points
  deduction (2-6 points, scaled by shortfall); the Premiership's real
  sanction is a federation revenue cut this project has no club-finance
  system to apply, so a non-compliant Premiership club is shown as a
  reported compliance flag only, never a fake points deduction. Japan
  Rugby League One's A1/A2/B/C category system remains unimplemented - a
  multi-season-tenure/real-caps fact this project has no equivalent data
  for, not just a nationality gap. Also deliberately out of scope: Super
  Rugby Pacific's real "a New Zealand/Australian player who signs abroad
  stops being selected for the All Blacks/Wallabies" rule - this isn't a
  club-transfer mechanic at all, it's a national-squad ELIGIBILITY rule, so
  fixing it would mean every mode's national-pool builder (Tournament,
  Season, Friendly, Draft, Classic Matches - not just Season mode's own
  club flow) querying a player's current real club contract live, a real
  architectural link this project's deliberately-decoupled club/national
  systems don't have today (national players carry no contract state at
  all - confirmed, `contract_years_left`/`salary` are always `None` for
  them) - a genuinely separate, larger feature if ever tackled, not a
  Season-mode phase.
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
  schedule/ranking. There's also a dedicated **"Old Engine Demo"** screen (a
  permanent sandbox, not a regular game mode) with a fixed Hall of Fame
  Legends vs. 2026 World Rugby Dream Team matchup, used to try out this
  project's richer dot-animation pitch visualization without needing to
  build a squad first.
- **Manager controls** - pre-match tactics (attack shape, defensive style,
  kick tendency/style) and real in-match decisions (posts/touch/quick tap
  off a penalty) for your own team, in every mode.
- **Live play** - a real pre-match tactics screen before kickoff, then pause
  mid-match for substitutions/swaps/pending decisions with a paced event
  feed, live pitch diagram, and live stats - or skip straight to an instant
  "Simulate match" result.
- **Stamina, injuries, cards** - a four-input fatigue model, named injury
  types with real matches-missed tiers, and real World Rugby card rules.
- **Team rankings** - a real World-Rugby-formula ranking plus a separate
  squad-quality score, updated after every match. Historical replays start
  every team level instead, since no reliable historical ranking snapshot
  exists for those dates.
- **Monte Carlo "what-if" comparison** - run the same two lineups many times
  and see real percentage distributions (outcome, scoreline spread, Player
  of the Match, every stat) instead of one collapsed result.
- **Real competition/team logos and crests** - pulled from each
  competition's/union's own Wikipedia page, shown as a large watermark
  rather than a small icon.
- **Real 2007 EA Sports Rugby 08 ratings** for pre-2018 historical players,
  overlaid on this project's own archetype baseline wherever a real 1:1
  attribute match exists.
- **World Rugby Dream Team of the Year** (2026) - the real, officially
  announced Men's 15s best XV, draftable in Friendly/Draft/Custom
  Tournament/Season.
- **Team of the Season / Player of the Season** - the same per-tournament
  "best average performance" award, computed across every real block a
  full interactive Season played that year.

See the module docstrings (`rugby_sim/engine/MATCH_ENGINE_MODEL.md`,
`rugby_sim/engine/spatial/SPATIAL_ENGINE_MODEL.md` for the experimental
continuous-simulation spatial engine behind the Old Engine Demo/Spatial
Engine Demo screens, `rugby_sim/data/sources/ATTRIBUTE_MAPPING.md`, and the
code itself) for the full, honest details on any feature above - they're
written to be the real documentation, not just comments.

## How to play: a quick tutorial on every in-match choice

Every choice below is a REAL lever on the simulation (see
`rugby_sim/engine/MATCH_ENGINE_MODEL.md` for the exact formula behind each
one) - this section explains what each one actually does, in plain language.

- **Pre-match tactics** (attack shape / defensive style / kick tendency /
  kick style) - pick one of 3 settings per axis, or leave it unset. Left
  unset, a team's tendency is derived live from its own lineup and shifts
  as you sub players; picking a setting REPLACES that derived value for the
  rest of the match. Kick style is a softer preference - it raises the odds
  of that kick type being attempted, never guarantees it.
- **Captain** - required to field a valid lineup (real rugby law), but has
  **no mechanical effect on the simulation at all**.
- **"Favor this player"** - one named starter per team gets a real, bounded
  boost to how often they're chosen as ball-carrier/scorer - a steering
  wheel for the story you want to watch, not a win-more button.
- **A just-awarded penalty** (posts / touch / quick tap / scrum) - real,
  zone-gated choices ("posts" isn't offered pinned in your own 22): posts
  banks 3 sure points, touch trades them for an attacking lineout, quick tap
  keeps the ball alive with no stoppage, scrum trades the kick for a put-in.
- **Substitutions** - stamina/condition decays continuously and really
  affects outcomes; watch a player's live condition/live rating (shown next
  to their name) and sub before it drags their effective rating down too far.
- **Injuries and cards** - an injury auto-replaces the player from your bench
  immediately; with no bench cover left at that position, the team plays a
  man down for the rest of the match. A yellow card is a real 10-minute sin
  bin; a red card is for the rest of the match, no replacement.

## Project layout

| Path                                                                  | What's there                                                                                                                                                                                                                                                                                                          |
| --------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `rugby_sim/models/`                                                 | `Player`, `Position`, `Team`/`Lineup` - the squad-building core                                                                                                                                                                                                                                               |
| `rugby_sim/engine/`                                                 | `MatchEngine` - the phase-by-phase match simulator                                                                                                                                                                                                                                                                  |
| `rugby_sim/data/`                                                   | Real player pools, Legends, the rugbydata/Wikipedia data pipeline                                                                                                                                                                                                                                                     |
| `rugby_sim/tournament/`                                             | Real & synthetic tournament formats, standings, rankings, season                                                                                                                                                                                                                                                      |
| `rugby_sim/webapp.py` + `rugby_sim/api_*.py` + `rugby_sim/web/` | The Flask API (a thin entry point registering one Blueprint per mode - team builder, classic matches, single/live match, tournament, season, draft, draft cup, plus `api_catalog.py` for read-only reference data) + clickable web UI (no rugby logic in JS, split into several `app_*.js` files loaded in order) |
| `rugby_sim/interactive_cli.py`                                      | A terminal-only alternative to the web UI                                                                                                                                                                                                                                                                             |

## Where fixtures and data come from

This project never invents a real-world fixture, pairing, or roster - every
real season replay is grounded in one of these real sources, picked by what's
actually available for that competition/season:

```mermaid
flowchart LR
    RD["rugbydata\nreal match logs, 2018-2026\n(rugby_data_client.py)"]
    GH["transientlunatic/Rugby-Data\nGitHub repo, per-match JSON\n(club_fixtures_rugby_data_repo.py)"]
    WK["Wikipedia\nlive-fetched, disk-cached\n(wikipedia_squad.py)"]

    RD -->|primary: fixtures, already played| NAT["National tournaments\nSix Nations, Rugby Championship,\nAutumn Nations Series, past World Cups"]
    RD -->|fallback when GitHub repo\ndoesn't cover that league/season| CLUB["Club leagues\nPremiership, Top 14, URC"]
    RD -->|unioned across every domestic\nleague's clubs that season| EURO["European cross-league cups\nChampions Cup, Challenge Cup"]
    GH -->|primary: fixtures| CLUB

    WK -->|current roster, every competition| SQUADS["Real squads/rosters\n(every mode)"]
    WK -->|real draw + R16 bracket,\ncaptured once| WC27["2027 Rugby World Cup\n(not yet played)"]
    WK -->|live fixture list,\nrugbydata has no rows yet| NC26["2026 Nations Championship"]
    WK -->|live fixture list,\nrugbydata has no rows yet| SN27["2027 Six Nations"]

    SQUADS -.->|merged with rugbydata\ncareer stats| RD
```

| Competition state                                                                                                   | Source                                                                        | Module                                                                                                                                                                                                                                                 |
| ------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Already played (Six Nations, Rugby Championship, past club-league/European Cup seasons, past Rugby World Cups, ...) | **rugbydata** real match logs                                           | `real_fixtures.load_real_fixtures`/`load_real_club_fixtures` - real chronological order; knockout **shape** comes from the real bracket, but who advances always comes from this simulation's own results (see `tournament.run_real_club`) |
| Club leagues (Premiership, Top 14, URC) specifically                                                                | **`transientlunatic/Rugby-Data`** GitHub repo                         | `club_fixtures_rugby_data_repo.py` - primary source for these 3 leagues; the rugbydata path above is the fallback                                                                                                                                    |
| European cross-league cups (Champions Cup, Challenge Cup)                                                           | **rugbydata**, unioned across every domestic league's clubs that season | same `load_real_club_fixtures` path, since the field is drawn from several domestic leagues at once                                                                                                                                                  |
| Real squads/rosters (every competition/mode)                                                                        | **Wikipedia**, live-fetched and disk-cached                             | `wikipedia_squad.py` builds each nation's/club's current roster; merged with rugbydata career stats by `uncapped_pool.py`/`club_pool_builder.py`                                                                                                 |
| 2027 Rugby World Cup (not yet played)                                                                               | **Wikipedia**, captured once                                            | `world_cup_2027.py` - the real pool draw + R16 permutation table are frozen in; everything simulated is ours                                                                                                                                         |
| 2026 Nations Championship / 2027 Six Nations (not yet played / in progress)                                         | **Wikipedia**, live-fetched and disk-cached                             | `nations_championship_2026.py` / `six_nations_2027.py` parse the live page's own fixture list - rugbydata has no rows for these yet                                                                                                                |

Every Wikipedia-sourced fixture list is scoped to exactly the one
competition/season it was built for, and is meant to be retired once
rugbydata's own dataset catches up with real coverage for that season.

Pro D2, Currie Cup, and Japan Rugby League One (added after the table
above was last measured) source both fixtures and rosters straight from
**rugbydata** - the same path Super Rugby Pacific already uses, since
none of these three is covered by the `transientlunatic/Rugby-Data`
GitHub repo. Each has real coverage for a narrower span of seasons than
the original 4 leagues (Pro D2 2024-2026, Currie Cup 2023-2026, Japan
Rugby League One 2022-2025; Pacific Nations Cup similarly only
2024-2025), not a single frozen season - `/api/tournament/real/seasons`
and `/api/tournament/real_club/seasons` compute the real span for each
competition/club by actually trying each year through the real fixture
loaders, rather than from a hand-maintained table, so every season picker
in the UI (Tournament mode's competition picker, and every club+year
picker in Friendly/Draft/Season mode) always matches true data coverage,
including for individual defunct clubs (e.g. London Irish only has real
data through 2022).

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

**Metric: Monte Carlo win-rate accuracy.** Each real fixture is simulated many
times with different seeds; the headline number is the mean, across all
fixtures, of the fraction of runs that backed the real winner - the model's
own implied win-probability for the side that really won (a modal-vote
accuracy is also printed, but this is the number to read).

### Team-strength signal

`MatchEngine.team_legacy_rating` blends each side's real-world strength
into the match engine's edge calculation:

- **National teams** (`rankings.blended_national_rating`): a hand-entered,
  dated snapshot of World Rugby ranking points (`WR_RANKING_SEED`) blended
  with this match's own real squad quality (`Lineup.squad_quality_score()`,
  derived from real rugbydata box-score stats):

  ```
  rating = ranking_points * 0.30 + squad_quality * 0.70
  ```
- **Club teams** (`club_strength.club_legacy_rating`): clubs have no
  official world ranking, so this blends three real, derivable signals
  instead:

  ```
  rating = squad_quality * 0.8 + pct_capped_internationals * 0.1 + sport_eden_elo * 0.1
  ```

  - `squad_quality` - same `Lineup.squad_quality_score()` as above.
  - `pct_capped_internationals` - share of a club's starting XV who are a
    real, currently-capped international.
  - `sport_eden_elo` - a real, dated Elo rating from
    [Sport Eden&#39;s rugby Elo dataset](https://sporteden.com/rankings/elo/rugby/download)
    (CC BY 4.0, vendored under `rugby_sim/data/sport_eden_elo/`), rescaled
    onto the same band as `WR_RANKING_SEED`. Real coverage: all 10
    Premiership and all 14 Top 14 clubs, 12 of 16 URC clubs, and **zero**
    Super Rugby Pacific clubs (not in the dataset). Clubs with no safe match
    honestly renormalize onto just the other two signals (`0.8/0.1` ->
    `0.89/0.11`) rather than inventing a number.

Both are a bounded edge hook (`TEAM_LEGACY_MAX_BONUS`, +/-0.12), so a side's
real-world strength nudges the simulation rather than deciding it outright.

Club-league fixture schedules (Premiership, Top 14, URC) are sourced from
[transientlunatic/Rugby-Data](https://github.com/transientlunatic/Rugby-Data)
on GitHub - used with the maintainer's permission for this personal,
non-commercial project. Super Rugby Pacific keeps using this project's own
rugbydata-derived fixture list instead (Rugby-Data's own files for that
league stop before the real finals each year).

### Thin-sample (injury-return) blending

A real injury-return season (e.g. a player back from injury for only 3
recorded matches) is a noisy sample on its own. Below
`pool_builder.THIN_SAMPLE_MATCHES` (6) matches, that season's rates are
blended with the player's own most recent prior season with >= 6 matches,
weighted toward the current season in proportion to how close it already is
to that threshold - e.g. a 3-match season blends 50/50 with the last healthy
one. Falls back to the thin season as-is if no qualifying prior season
exists. Shared by the national and club pipelines.

### Real, measured results

- **`scripts/calibrate_ratings_full_history.py`** - the broadest, most
  current check: every real, scored fixture (2022-2026) this project can
  pull live from rugbydata, both for national unions (152 fixtures) and for
  all four club leagues (1491 fixtures), 21 seeded runs each, plus a small
  weight grid-search for both blends:

  |                                        | Without combined signal | With combined signal (current weights) |
  | -------------------------------------- | ----------------------- | -------------------------------------- |
  | National Monte Carlo win-rate accuracy | 53.2%                   | 55.5% (`w_rank=0.30`)                |
  | Club Monte Carlo win-rate accuracy     | 47.1%                   | 47.6% (`0.8/0.1/0.1`)                |

  The weights above are the grid-search's best point on this data, not the
  first defaults tried. For nations, squad quality now carries most of the
  blend - the single current-day WR ranking value has no per-season history
  to match real fixtures against. For clubs, neither `%capped internationals` nor the Sport Eden Elo signal moved the metric much;
  they're kept at a small, non-zero weight rather than dropped to zero.
- **`scripts/calibrate_ratings.py`** / **`scripts/calibrate_club_ratings.py`**

  - narrower, faster single-season checks for quick iteration.
- **`calibrate_ratings_out_of_sample.py`** reruns the Six Nations set with a
  leakage-free prior-season roster.
- **`scripts/calibrate_ratings_broad.py`** runs the same metric against all
  90 real fixtures in this project's Classic Matches catalog (1995-2026).
- **`scripts/ablation_study.py`** - a diagnostic, not a calibration check:
  re-runs the 90-match Classic Matches set with one situational subsystem
  (per-match form, tactics derivation, home advantage, stamina decay) at a
  time surgically disabled, to see how much each actually moves accuracy on
  its own, isolated from the others.
- **`scripts/monte_carlo_tournament.py`** - a different question again: not
  "is each match's winner predicted correctly," but "if a whole real
  tournament (fresh squads auto-drafted match to match, same as Tournament
  mode) is replayed hundreds of times, what's the real percentage
  distribution of who wins it." Deliberately not wired into the web app
  itself - Tournament mode stays single-outcome "what if" by design.

**Reading these numbers honestly:** neither blend is chased to a high score -
real rugby has upsets on purpose. The combined signal is a real, measured
(if modest) improvement for nations, and close to neutral for clubs, which is
why both are kept. `TEAM_LEGACY_MAX_BONUS` (+/-0.12) still bounds how far
either blend can move any single match's probabilities.

### Spatial engine

**`scripts/calibrate_spatial_ratings_full.py`** runs the SAME real national
fixtures `calibrate_ratings_full_history.py` pulls (2022-2026, 152 real
fixtures) and the same Monte Carlo win-rate metric, through the Spatial
Engine instead of the Old Engine. A full 80-minute spatial match costs real
wall-clock time (re-measured: ~52s/match), so the old engine's full
152-fixture x 21-seed scale is infeasible here (~41 hours); this instead
strides every 5th real fixture (31 fixtures, spanning all 5 real seasons) x
3 seeds (93 matches, ~80 minutes) - a much larger, more representative
sample than the original 5-fixture feasibility probe, though still smaller
than the old engine's:

```mermaid
xychart-beta
    title "Monte Carlo win-rate accuracy, national fixtures (higher = better)"
    x-axis ["Old Engine (152 fixtures x 21 seeds)", "Spatial Engine (31 fixtures x 3 seeds)"]
    y-axis "Accuracy %" 0 --> 100
    bar [55.5, 48.4]
```

**Honest answer to "has it actually improved": no, not on this bigger,
fairer sample** - 48.4% is below both the Old Engine's number and the
earlier tiny 70% feasibility reading (which was noise from only 10 matches).
A separate, more concerning pattern showed up in the same run: across all 31
real fixtures, every single one of the 3 seeded runs picked the SAME winner
(93/93 unanimous) - real rugby (and this project's own Monte Carlo design
elsewhere) expects some seed-to-seed outcome variance even for a clear
favorite. This suggests the Spatial Engine's win/loss outcome is currently
driven almost entirely by relative squad strength with too little genuine
match-to-match randomness in WHO wins (only in the score), which is a real,
open question worth its own investigation, not something this run attempted
to fix.

**Abnormal-score check** (`scripts/spatial_abnormal_score_check.py`): separately
checked whether the Spatial Engine ever produces an unrealistic SCORELINE
(not just the wrong winner) across 4 real matchup types - data-rich-vs-rich,
data-rich-vs-poor, data-poor-vs-poor (Legends vs Dream Team), and club-vs-club,
8 seeds each (32 matches). Zero were abnormal by this project's own
realistic-elite-rugby ceiling (a side reaching 90+, or a 70+ margin) - the
worst case sampled was a 62-point total and a 50-point margin (Legends vs
Dream Team), both inside bounds. So: scorelines stay realistic in magnitude
across every data type tried; the open issue above is about win/loss
predictability, not score blowouts.

**By data-source tier** (`scripts/calibrate_by_data_source.py`): player
attributes come from three tiers of real-data richness (see
`rugby_sim/data/sources/ATTRIBUTE_MAPPING.md`) - Rugby08 (pre-2018
historical/Legends ratings), 2022+ real rugbydata box-scores (current
national/club rosters), and Wikipedia-only archetype estimates (Hong Kong,
Zimbabwe - no real box-score stats at all). Only the 2022+ tier has a real
recorded fixture to check predictions against; the other two have no real
match this project tracks between those specific sides, so only cross-seed
**agreement** (not accuracy) is measurable there:

```mermaid
xychart-beta
    title "Monte Carlo win-rate accuracy, 2022+ real fixtures only (3 fixtures, small sample)"
    x-axis ["Old Engine (21 seeds)", "Spatial Engine (3 seeds)"]
    y-axis "Accuracy %" 0 --> 100
    bar [34.9, 55.6]
```

Small-sample caveat: only 3 real fixtures, not a replacement for the
152/31-fixture headline numbers above - just the same metric isolated to
this one tier. For the two tiers with no ground truth, cross-seed
winner-agreement was: Legends v Dream Team (Rugby08) 71% old / 80% spatial;
Hong Kong v Zimbabwe (Wikipedia-only) 48% old / 60% spatial - both engines
disagree across seeds noticeably more here than on the 2022+ sample, which
reads as thinner/noisier underlying data rather than either engine being
specifically broken on it.

**Winner-variance re-check, after the match-day form mechanic**: re-ran the
exact 31-fixture x 3-seed Spatial Engine check above now that the per-player
match-day form mechanic (+/-8 rating points, see "Recent rules-compliance
pass" below) exists. Result: barely moved. 2 of 31 fixtures now show seed
disagreement (both already-close real fixtures), the other 29 are still a
unanimous 3/3, and accuracy is flat at 46.2% (was 48.4%, within noise for
this sample size):

```mermaid
xychart-beta
    title "Spatial Engine: fixtures with any seed disagreement, out of 31"
    x-axis ["Before form mechanic", "After form mechanic"]
    y-axis "Fixtures" 0 --> 31
    bar [0, 2]
```

Honest conclusion: the form mechanic is real (it moves individual player
ratings every match) but +/-8 points on a handful of players isn't enough to
flip most fixtures' outcome distribution - the Spatial Engine's winner is
still driven almost entirely by relative squad strength, with only slightly
more wiggle room in genuinely close matchups. The open question above (too
little match-to-match randomness in WHO wins) stands.

## Two match engines, and how they compare

This project now ships two complete match engines and is moving toward
letting every mode pick either one:

- **Old Engine** (`rugby_sim/engine/match_engine.py`) - the original
  drive-by-drive simulator every mode has always used. No positional
  modeling, but calibrated (see below) and fast.
- **Spatial Engine** (`rugby_sim/engine/spatial/`) - a from-scratch,
  30-agent continuous simulation: real steering/passing/tackling AI, real
  rucks/scrums/lineouts/mauls/kicking/cards/substitutions playing out tick
  by tick on an actual pitch, not an abstraction. See
  `rugby_sim/engine/spatial/SPATIAL_ENGINE_MODEL.md` for the full mechanic-
  by-mechanic writeup.

A global **Old Engine / Spatial Engine** switch sits top-right on the main
menu, with an **Extras** shortcut next to it (the engine-specific sandboxes
and your Trophy Cabinet). Every mode where you play your own match now
genuinely respects the switch - **Friendly match, Draft mode, Draft Cup,
Classic Matches, and Tournament/Season mode's own paused fixture** all run
through the Spatial Engine when selected, with the Spatial Engine's pre-match
and live screens now showing the same information the Old Engine's always
has (named positions, fit/condition, tactics, bench, a live 1-10 rating, a
form-arrow badge, and the momentum badge below). All AI-vs-AI background
simulation - every OTHER fixture in a tournament/season, and Monte Carlo
previews on the Old Engine - still always runs on the Old Engine regardless
of the switch; this is a permanent, intentional choice (a full Spatial match
costs ~50x an Old Engine one, far too slow to run in bulk), not a gap. The
Spatial Engine does have its own, much smaller-scale Monte Carlo "what-if"
(8 runs by default, 16 max, a real multi-minute wait clearly shown in the
UI) rather than the Old Engine's ~100 runs in well under 30 seconds.

Every pitch view, either engine, every mode, now also renders purely
cosmetic stadium-style advertising boards along the top/bottom touchlines
via one shared function (`pitchFrameSvg`) - no gameplay effect, just
matching the broadcast look real match footage has. Each screen shows the
*specific* real banner for its own actual competition (e.g. a Six Nations
fixture shows the Six Nations board, a Top 14 one the Top 14 board, a
specific year's Classic Match shows that edition's own Rugby World Cup
board), not a generic rotation - resolved through the same competition key
the scoreboard's own center logo already uses. Modes with no single real
competition (Friendly, Draft, Draft Cup, the Hall of Fame exhibition's own
fixed banner aside) fall back to a generic "International Test Match"
board. The boards sit flush at the pitch's true outer edge, with a visible
touchline line and a real grass gap (about one player marker's width)
between the touchline and the board, so a player near the touchline (e.g.
a lineout throw-in) never renders on top of the banner artwork.

Fit, condition, the form-arrow badge, and the momentum badge are only ever
shown for a side you actually control - an AI-controlled opponent shows
only name/position/match-rating, since that's the real limit of what a
manager could know about the other side. Match rating itself stays visible
for both sides (public, observable performance, not squad intel).

**Head-to-head benchmark** (6 seeds x 5 matchup types, measured directly, no
UI layer): on score-margin consistency the two engines are close overall
(~18.4 vs ~20.3 std-dev, Spatial slightly lower). The real difference is
**blowout frequency** (|margin| > 30, a non-competitive result) - close for
data-rich matchups, but concentrated in **data-poor matchups** (e.g. Hall of
Fame Legends, who are missing several real per-player attributes that modern
squads have):

```mermaid
xychart-beta
    title "Blowout-margin (>30pt) matches, out of 30 sampled, by engine"
    x-axis ["Old Engine", "Spatial Engine"]
    y-axis "% of matches" 0 --> 100
    bar [20, 47]
```

The Old Engine's rating formula dilutes a data gap across many weighted
fields; Spatial's AI reads a few of those fields in isolation, so a missing
value hits it harder. This was narrowed (not eliminated, since the real data
gap is genuine) with a damped attribute backfill for Legends - see
`rugby_sim/data/legends.py`'s
`fill_missing_from_overall(..., damping=0.15)` - which brought the fixed
Legends-vs-2026-Dream-Team matchup from blowouts as wide as 0-64 down to a
realistic worst case of 0-33, while the Legends side still (honestly) loses
every sampled seed.

## Match ratings and momentum (both engines)

**Match rating** - the live/post-match 1-10 badge (`PlayerMatchStats.rating10`,
also what the post-match "Top performers" table and the new Tournament/Season
"Top performers (match rating)" view now show, replacing a raw unscaled
internal score) is built entirely from a player's own real recorded
contributions (tries, carries, tackles, turnovers, missed tackles - defensive
stats were weighted up so a real defensive shift moves a rating about as much
as an attacking one does), plus a small, capped nudge from how the player's
own team is currently doing on the scoreboard - a side pulling away trends
its players up even on a quiet personal game, one collapsing trends down.
Read-only and display-only; it never feeds back into any match probability.
The Spatial Engine now has its own equivalent, reusing the same `rating10`
dataclass so both engines' numbers mean the same thing - with an honestly
disclosed gap: penalty-kick events and ruck/scrum/lineout turnovers aren't
individually credited yet (no kicker/turnover-winner name is tracked for
those specific event types in the spatial event log today), so those
categories don't move the Spatial Engine's rating the way they do the Old
Engine's.

**Momentum** - a new, separate mechanic from the pre-existing "form" roll
(±2 tiers, rolled once at kickoff, representing day-to-day attribute
variation). Momentum is a 5-tier (-2 to +2) in-match system: scoring/
conceding, a missed or made kick, a turnover won, or a card nudges a
player's or team's momentum, shown as a smiley-face badge next to the
existing form arrow. It also starts with its OWN random roll at kickoff
(same bell-curve shape as form, rolled independently - a player can carry
personal momentum into the match unrelated to anything that happens in it),
then decays back toward neutral on a fixed clock (every 10 match-minutes)
regardless of events, specifically so it can't snowball - an earlier attempt
at making fatigue itself swing ratings this way was abandoned after real
testing showed it either got diluted to nothing or spiralled into unrealistic
blowouts; momentum's bounded, clock-based decay was designed to avoid both.
The Old Engine also has a "discipline spiral" trigger (repeated penalties
conceded dent momentum further); the Spatial Engine doesn't have this one yet
(a disclosed, not-yet-built gap, not an oversight).

## Recent rules-compliance pass (both engines)

A systematic pass through World Rugby's law book was made against both
engines' actual code (not assumed), tracked rule-by-rule. Spatial-engine
highlights: scrum fouls (previously unmodeled entirely), lineout
throw-straightness fouls and a 5m-from-try-line check, a maul "held up ->
turnover" rule distinct from its advantage roll, a ruck hands-in-ruck foul,
a tackle-height/technique dimension on top of the existing discipline roll,
per-kick-style distance/landing/recovery differentiation, fullback-only
kick-chase coverage and winger hold-width, an uncontested-scrum fallback
when a side can't field a front row, and a real event-driven **advantage
law** (play continues after a foul unless the offending side regains the
ball or the advantaged side kicks to touch for a lineout, which doesn't
count as advantage gained). The same advantage law was also added to the
**Old Engine**, reusing probabilities it already computes per phase rather
than adding any new positional state. A few investigated gaps were
deliberately left open rather than force-fixed after real attempts
overcorrected or needed state neither engine tracks (maul/scrum/lineout
offside lines, truck-and-trailer, lineout numbers-choice) - all documented
for a future round. Every change was verified with multi-seed before/after
measurement against already-accepted realism ranges, not guessed.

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
- **Touching the experimental spatial engine** (`rugby_sim/engine/spatial/`,
  the independent 30-agent continuous simulation behind the Old Engine Demo
  screen's dot-animation mode and the Spatial Engine Demo)? Read
  `rugby_sim/engine/spatial/SPATIAL_ENGINE_MODEL.md` first - same honest,
  per-mechanic convention, plus its own documented known residuals (tackle/
  ruck volume above real rates, unmodeled scrum fouls, etc.).

## Keeping real data fresh

Every real pull (rugbydata match logs, Wikipedia squad/historical pages)
is cached to disk forever - the simulator never needs the network once a
union's been pulled. For unions whose real roster can change between real
Test windows, force a refresh with `python scripts/refresh_cache.py --unions ENG,FRA,NZL` (or `--all`) - restart the web app afterward to pick
it up. Historical sources (Classic Matches, historical World Cups/Six
Nations/Rugby Championship, Legends, venues, team crests) are real,
unchanging history and are deliberately never touched by this script.

Draft Cup's full player catalog (every union + every club + every Legend +
every Dream Team of the Year edition + every nation's squad from every past
Rugby World Cup/Six Nations/Rugby Championship edition + every supported
union's uncapped club players - i.e. every squad selectable anywhere else in
this project) is its own separate
disk cache (`rugby_sim/data/cache/master_player_catalog.json`, built once in
the background at server startup - see `data/sources/master_catalog.py`).
Delete that one file to force it to rebuild from the latest underlying data
next time the server starts (takes a few minutes cold, same as any other
first-time real pull).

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
