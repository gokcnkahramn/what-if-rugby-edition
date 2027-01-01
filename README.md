# What If Rugby Edition

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-1438%20passed-brightgreen.svg)](tests/)

**What if you played Antoine Dupont at fullback?** A rugby manager in your
browser, with real players, real squads and real competitions. Put anybody
into any shirt, play a single match or a whole career, and see what becomes
of it.

![The line-ups before a match, with the report on the opponent](docs/images/line-ups.jpg)

| The Spatial Engine: 30 players on a real pitch | A career: one season after the other |
| --- | --- |
| ![A live match](docs/images/live-match.jpg) | ![The home screen of a season](docs/images/season.jpg) |

## Start it

```bash
python -m venv .venv && source .venv/bin/activate   # .venv\Scripts\activate on Windows
pip install -r requirements.txt
python -m rugby_sim.webapp
```

The page opens by itself (`http://127.0.0.1:5000`). A fresh clone downloads
its data in the background, and until it has done so some squads take a while.

**Without Python** (Windows): `pip install pyinstaller && pyinstaller rugby_sim.spec`
makes the folder `dist/RugbyEdition/`. Pass on the whole folder and start
`RugbyEdition.exe`. It brings along all squads and fixture lists that your copy
has downloaded, and needs no internet. Saved games are in
`%LOCALAPPDATA%\WhatIfRugbyEdition\`.

**On another device:** put a tunnel in front of it, for example
`cloudflared tunnel --url http://127.0.0.1:5000`.

## What you can do

- **Friendly** - any two squads: 34 countries and invitational sides, 96 clubs,
  the squads of old World Cups, Six Nations and Rugby Championships, the Hall
  of Fame, or a team of your own.
- **Draft** and **Draft Cup** - take turns with the computer to pick from the
  greatest, or put together a 23 from everybody there is and beat four
  stronger and stronger teams.
- **Tournament** - World Cups since 1995 and the draw of 2027, Six Nations,
  Rugby Championship, the European cups, seven leagues and more, with their
  real fixtures, or one of your own.
- **Season** - a country or a club, one year after the other until 2030. The
  board sets a goal and gives you a budget. Players age, get hurt and tired,
  contracts run out, and the clubs trade nearly 4,000 players under the real
  rules of their leagues (salary caps, foreigners, home-grown players). The
  table decides who goes to Europe, and in France who goes up and down.
- **Classic Matches** - 90 real matches since 1995 to play again, with three
  stars to win in each.
- **Match day** is the same in every mode: read the report on your opponent,
  pick team and tactics, plan your changes, then watch the match or only its
  key moments. Penalties wait for your decision. No tactic is the best against
  everybody, and a player's match rating comes from what that player did in
  the match, not from ability.
- **Everything is saved by itself**, also in the middle of a match, and every
  screen fits without scrolling, from 1366x768 to an ultra-wide monitor.

## Two match engines

- The **Old Engine** plays a match as a series of possessions and takes a few
  hundredths of a second. Matches between other teams always use it.
- The **Spatial Engine** moves 30 players and a ball over a real pitch, ten
  steps a second. Nobody rolls dice for a try: somebody has to get over the
  line. It takes about four seconds a match.

You choose between them before a match, or for a whole tournament or season.
Both share one set of rules (form, momentum, tiredness, set pieces, injuries,
cards, replacements, tactics, ratings), and both are measured against 62 real
Six Nations matches, from winning margins down to tackles and passes.
How they decide a match, how close they come and where their limits are:
[Old Engine](rugby_sim/engine/MATCH_ENGINE_MODEL.md),
[Spatial Engine](rugby_sim/engine/spatial/SPATIAL_ENGINE_MODEL.md).

## Where the data comes from

No fixture, draw or squad is invented. Only the later years of a career repeat
the latest real fixture lists with the clubs that have qualified in your game.

- Squads, appearances and results: rugbydata match logs and Wikipedia.
  League fixtures: [transientlunatic/Rugby-Data](https://github.com/transientlunatic/Rugby-Data),
  used with the maintainer's permission for this personal, non-commercial
  project. Please keep that in mind before you pass a packaged game on.
- Abilities: worked out from what a player really did on the pitch
  ([how](rugby_sim/data/sources/ATTRIBUTE_MAPPING.md)), for older squads also
  from EA Sports Rugby 08. Legends are rated by hand.
- Club strength: [Sport Eden Elo](https://sporteden.com/rankings/elo/rugby/download)
  (CC BY 4.0). Dates of birth: Wikidata (CC0). Home and away shirts: Wikipedia.
  Photos of 135 stadiums, cut to size, so that nearly every team plays at home
  on its own ground: Wikimedia Commons, with their credits on screen and in
  `rugby_sim/web/backgrounds/photos.json`.

Downloads are kept for good. `python scripts/refresh_cache.py --teams ENG,BAT`
(or `--all`) fetches squads that have changed since.

## For developers

| Path | What is there |
| --- | --- |
| `rugby_sim/models/` | Player, position, line-up, team |
| `rugby_sim/engine/` | `match_engine.py` and `old/`: the Old Engine, `spatial/`: the Spatial Engine, `rules/`: what both share |
| `rugby_sim/data/` | Squads, legends and Classic Matches; `sources/` downloads and rates, `club_list.py` has the clubs |
| `rugby_sim/tournament/` | Formats, tables, the world ranking, all competitions of a year by date |
| `rugby_sim/career/` | From one season to the next: market, contracts, ageing, the board |
| `rugby_sim/match_sessions/` | A match somebody watches, the same for both engines |
| `rugby_sim/webapp.py`, `api_*.py` | The server, one module per mode |
| `rugby_sim/web/` | The page: plain ES modules and styles, no build step, no rugby rules |
| `rugby_sim/interactive_cli/` | The game in a terminal: `python -m rugby_sim.interactive_cli` |

```bash
python scripts/run_tests.py          # everything, in parallel: a few minutes
python scripts/run_tests.py --fast   # without the slow and the browser tests
python scripts/realism.py            # both engines next to real matches
python scripts/manager_effect.py     # does it pay to prepare for a match?
```

The tests need `pytest`, those in the browser `playwright` as well. They stay
offline and read the data cache, so on a fresh clone run them once with
`RUGBY_SIM_TEST_NETWORK=1`. After an intended change to an engine, store the
new results of the fixed seeds with `python -m tests.test_fixed_seed_results`.
No file is longer than 400 lines and no function longer than 60, and a test
watches over it.

`RUGBY_SIM_OFFLINE=1` keeps the app offline, `RUGBY_SIM_SAVE_DIR` puts saved
games somewhere else.

Finished squads are worked out again, in the background, after every change in
`rugby_sim/data` or `rugby_sim/models`.

## License

[MIT](LICENSE) for the code. Crests, logos and photos belong to their owners.
