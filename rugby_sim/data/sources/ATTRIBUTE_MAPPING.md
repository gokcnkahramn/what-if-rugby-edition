# Where a player's abilities come from

Every ability is a number from 1 to 100, and all positions share one scale: a
fly-half's 75 for the kicking game is better than a prop's 30. This page says
what the numbers rest on and how far they can be trusted. The code is the
authority; the constants live in the modules named here.

## The scale

`ability_scale.py` holds a range for each ability and position, from the
weakest to the best professionals who play there. The ranges are the 5th to
97th percentile of each position among the 1,904 players of the game Rugby 08,
the only source that rates everybody on one scale. It doesn't rate `aerial`,
`lineout_throwing`, `offload` and `footwork`; those rows are our own
judgement, and so is `lineout_jumping` for positions that never jump.

A player gets a place between 0 (weakest) and 1 (best) in the range of his
position. Somebody nothing is known about stands at 0.35.

## Which source rates whom

| Player | Rated by | Module |
|---|---|---|
| Internationals and club players since 2018 | his own matches | `attribute_mapping.py` |
| Legends | hand | `rugby_sim/data/legends.py` |
| Squads up to 2013 | the Rugby 08 game, if he is in it | `rugby08_dataset.py` |
| Squads of 2007 and later, squad lists from Wikipedia | his matches since 2018, found by name | `known_players.py` |
| Everybody else | position, plus caps and points if known | `known_players.py` (`estimate`) |

`known_players.rate` tries these from top to bottom. The years matter: a name
from 1995 must not be rated by the matches of today's namesake.

## From matches to abilities

The match data counts tackles, carries and kicks. Nobody measured pace or
strength, so each ability rests on the statistics that show most of it:

| Ability | Shows in | Trust |
|---|---|---|
| `tackling` | tackle success | good |
| `tackle_technique` | dominant tackles, turnovers won | good |
| `handling` | touches without losing the ball | good |
| `passing` | passes, ball kept | fair |
| `offload` | offloads | good |
| `footwork` | defenders beaten | good |
| `kicking_game` | kicks | fair: how often, not how well |
| `goal_kicking`, `place_kicking_range` | goals per match, success rate | good for kickers, low for all others |
| `lineout_jumping` | lineouts won | good |
| `lineout_throwing` | throws won | fair |
| `aerial` | metres (backs), lineouts won (forwards) | weak: high balls aren't counted |
| `scrummaging` | weight, clean record, matches | weak: scrums aren't counted |
| `strength` | weight, dominant tackles, carries | fair |
| `pace`, `acceleration` | line breaks | weak: nobody was timed |
| `agility` | line breaks, defenders beaten | weak |
| `fitness` | tackles and carries per match | weak |
| `discipline` | penalties and cards | good |
| `composure` | ball kept, clean record, goal kicking | weak |
| `game_intelligence`, `positioning` | matches, tackle success, ball kept | weak |
| `leadership` | matches | weak |
| `versatility` | the same for everybody | none |

The steps, in `map_stats_to_attributes`:

1. Totals become values per match or success rates (`evidence_of`).
2. Each value is ranked among everybody who plays the position
   (`peer_groups.py`): internationals among internationals, club players among
   those of their own league.
3. The average rank is pulled towards an unproven player's place. Three
   matches weigh as much as that assumption, so few matches prove little.
4. The result is his place in the range of his position.
5. A smaller union's players lose the same share of every ability
   (`UNION_STRENGTH`), because most of their matches are against other small
   unions. So do the players of a second division, the Currie Cup and Japan
   (`LEAGUE_STRENGTH`): the champion of Pro D2 finishes last in the Top 14.

Only columns that are filled in for every match are used. The data mixes two
providers; the second one's columns (`kicks_from_hand`, `rucks_won` and others)
are empty for nearly all club matches.

## Positions

The matches a player started say where he plays: `position_mapping.py` finds
his main position and the others he covers. Elsewhere `Player.familiarity`
lowers what he can do.

## Ages and countries

Neither has a say in a rating. `rugby_sim/data/birth_dates/` has the day most
players were born, from Wikidata, and the country they play for. A career
needs both: its players get older from year to year (`career/ageing.py`), and
a club may only have so many foreigners (`career/quotas.py`).

## Known gaps

- `UNION_STRENGTH` and `LEAGUE_STRENGTH` are set by hand.
- A legend's numbers are an opinion.
- The age of about one club player in six isn't known, mostly in the second
  divisions.

## How to check a change

`python scripts/realism.py` compares both engines with real matches. The
prepared squads in the cache are worked out again by themselves after any
change under `rugby_sim/data`.
