# The Old Engine

How a match is played as a series of possessions, what decides it, and what to change
to make it play differently. It is the engine of every match between two sides without
a manager, and the usual one for the manager's own. The other one, with 30 players on a real
pitch, is explained in [`spatial/SPATIAL_ENGINE_MODEL.md`](spatial/SPATIAL_ENGINE_MODEL.md).

Which module does what is listed at the top of [`match_engine.py`](match_engine.py).
The numbers in this document are those of two equal, ordinary sides. The abilities of
the players and their plans move every one of them.

## What kind of simulation this is

A match is about 32 **drives**: possessions that can decide something. Each has a few
**phases**, and in every phase one roll of the dice says what happens. How the dice
are loaded comes from the two line-ups on the field at that moment.

What is real in it:

- Every chance follows from abilities, form, tiredness, plans and the place on the pitch.
  With a team of locks at scrum-half everything gets worse.
- Contests that belong to certain players are theirs: a scrum to the front rows, a lineout
  to hooker and jumpers, a kick at goal to the kicker, a snipe to the scrum-half.

What is not:

- Nobody has a place on the pitch. The ball is in one of five zones and on one of three
  sides. What the browser shows between the zones is drawn from the phases.
- The commentary describes what the dice have said. It decides nothing.

A match takes a few hundredths of a second. The same teams with the same seed always give
the same match (`tests/test_fixed_seed_results.py`). There are two sets of dice: one for
what decides a match, and one for statistics and words, so a new sentence in the
commentary never changes a result.

## From one drive to the next

`MatchEngine._advance_one_drive`, again and again until time is up:

1. One to four minutes pass. Players get tired, cards run out.
2. Routine play fills these minutes (see below).
3. The drive is played (`drives.py`).
4. Its end says who has the ball next, and how play starts again (`possession.py`).
5. Injuries and replacements.

| A drive ended with | next |
|---|---|
| points | the other side kicks off; 15 % of the kicks are won back |
| a steal, a lost set piece, a charged down kick | the other side attacks from there |
| a knock-on | a scrum for the other side |
| a kick for ground, or no way through | the other side has the ball |
| a penalty kicked to touch, or a card | a lineout for the same side, one zone further on |
| a missed kick at goal | a drop-out: the same side attacks again from the middle |

If nothing says how a drive starts, it is a scrum (15 %), a lineout (40 %) or open play.
If nothing says who has the ball, as after half-time, the side with the better kicking,
catching and handling has it more often.

## Where the ball is

`territory.py`. The zones are, seen from the attack: own try line, own 22, midfield, the
other 22, the other try line. In every phase the ball goes one zone up (35 %), one back
(15 %), or stays. A better side gains ground more often, a blitz defence gives less of it
away.

## How much better a side is

`Drive.edge` holds everything the two teams are worth against each other:

    edge = (attack - tackling of the other side + what the plans pay) / 100 × STRENGTH_COUNTS
           + what years of winning are worth

- `attack` and `tackling` are averages over the players who are there for it, on the day.
- "Years of winning" (`team_legacy_rating`) is a small bonus for a side that is worth more
  than the players it names today. For a country it is its points in the world ranking (30 %)
  and the quality of its squad (70 %, `tournament/rankings.py`), for a club its squad (80 %),
  how many of its fifteen have a cap and its Elo rating (10 % each,
  `data/sources/club_strength.py`). 70 is the middle, every point above or below it counts
  1/40, and it stops at 0.12: as much as 2.4 points in every ability. Matches between other
  teams have it. In the manager's own matches only the two line-ups count, as they do in the
  Spatial Engine.
- `STRENGTH_COUNTS` is the one number that says how much the better side is better. With 5,
  one point more in every ability of every player is worth about 2.5 points on the
  scoreboard.

## One drive

Now and then (4.5 %, more with poor discipline) it starts with a card for the defence.
Then comes its scrum or lineout, if it has one, and then up to six phases. After six the
defence has held.

In every phase the first of these that the dice hit ends the drive:

| what | chance per phase | depends on |
|---|---|---|
| a try by the team | 20 % | `edge`, zone, phase |
| a try that one player makes | see below | his abilities, zone |
| a drop goal | nearly never | minute and score, the manager |
| penalty against the defence | 8 % | its discipline |
| the openside flanker steals the ball | 0-4 % | his abilities |
| a ruck is lost | 2 % | tackle technique against handling, blitz |
| penalty against the attack | 4.5 % | its discipline |
| the ball goes forward | 16 % | handling, rain |
| a kick for ground, up to midfield | 0-60 % | half-backs, zone, plan, score |

**Tries.** The 20 % are for the 22 of the other side. On the try line it is a little more, in
midfield less than half of it, and from the own half nearly nothing. In the first phase
the defence is still in order (× 0.3), in the second half-way so (× 0.7). A blitz that is
beaten has nobody behind it (+20 %).

**One player's tries** (`Chances._individual_breaks`): the snipe of the scrum-half, the wing
on the ball's side, a cross-field kick to the other one, a grubber, and a chip over a
blitz. All of them need abilities above the ordinary and stay below 5 %. A drift defence
is there to stop them, but the ball can go over it.

**Advantage.** After a penalty by the defence the attack plays on for two phases. If it
loses the ball in them, play goes back to the penalty. If it still has the ball, the
advantage was real and is over.

**A ball that goes forward** is a knock-on in two cases of three. The rest are forward passes, and
loose balls that the other side picks up and plays on with.

**Kicks for ground** (`territorial_kicks.py`): four times as often from the own 22 as from
midfield, more with a lead and with a kicking plan. They win one zone and give the ball
away.

## Penalties and points

What to do with a penalty is up to the manager of that side: the match waits
(`resolve_pending_decision`). Otherwise the side takes a shot at goal in about every second
case, more often with a good kicker, never from its own 22, and always if three points
level or win a match late on. If not, it kicks to touch.

| | chance |
|---|---|
| conversion | 35 % + goal kicking / 150 |
| penalty goal | 55 % + goal kicking / 200, and up to 15 % more close to the line |
| drop goal | 55 % at an ability of 60 |

When a side goes for a drop goal is a rule of both engines (`rules/goal_kicks.py`): late in a
match that three points level or win, or when the manager likes them.

## Scrums and lineouts

Both engines share `rules/set_pieces.py`. Only those who do the work count, each with his
part of it and as far as he knows the position. Between equal packs the side with the put-in
wins 74 % of the scrums cleanly and another 13 % by a penalty. It loses 3 % of them and
gives away a penalty in 10 %. One throw in eight goes to the other side.

Close to the line a scrum can end with the number 8 going over (5 %), and a lineout with
a maul try (14 %).

## What a player is worth right now

    (ability + form + his momentum) × what tiredness leaves

| | how much | module |
|---|---|---|
| form | rolled before the match, -2 to 2, 4 points a step | `rules/form.py` |
| momentum, of a player and of a side | moved one step by tries, kicks at goal, steals, cards; 2 points a step; one step back every ten minutes | `rules/form.py` |
| tiredness | condition goes from 100 to about 70 in 80 minutes; at 0 he would have 70 % of his abilities left | `stamina.py`, `rules/fatigue.py` |
| playing at home | 2.5 points for the whole side, about four on the scoreboard | `rules/match_day.py` |
| a player short | 15 % less of everything | `cards.py` |

Momentum wears off by the clock and not by what happens. That keeps a side that has scored
from scoring all the more.

In a single match everybody kicks off with a condition of 100. In a competition it follows from
the minutes he has played in the matches before (`tournament/tiredness.py`): who plays every
week starts at about 86, after a week off at 93.

Who is picked for something never depends on the day: the kicker stays the kicker.

## Plans

`game_plan.py` and `rules/matchups.py`. A side attacks through its forwards or its backs, defends
with a blitz or a drift, and kicks or keeps the ball in hand. Each is a number from -1 to 1.
Without a manager it follows from what the line-up is unusually good at.

A plan pays where one side is further ahead of the other than elsewhere. So no plan is
the right one against everybody, and one that is right against this opponent is worth
about two points on the scoreboard. The same goes for the favourite, the player a manager
wants to see on the ball: he has to be much better with it than the rest.

What a plan is worth against this opponent, and why, stands in the report a manager reads
before the match (`match_sessions/scouting.py`). `python scripts/manager_effect.py` measures
whether it pays to read it.

This engine doesn't know where anybody stands. The pitch in the browser is a drawing of what
has just happened (`web/js/match/formations.js`), and it follows both plans: pods close to the
ruck or a wide line with the full-back in it, a defence that is close and narrow or gives ground.

## Cards, injuries, replacements

- **Cards**: ten minutes for a yellow one, the rest of the match for a red one (12 %) or a
  second yellow.
- **Injuries** (`rules/injuries.py`): about one in every match, and nearly half of them are only
  knocks. Tired players get hurt more often.
- **Replacements** (`rules/replacements.py`): every coach has a plan for his bench: the front
  row soon after half-time, the rest of the pack around the hour, the backs last. A manager
  can plan his own changes before kick-off or during the match. His side only follows the
  coach's plan as well while he doesn't watch.

## Statistics, ratings, commentary

Thirty-two possessions are too few for 150 tackles and 28 kicks a side. `routine_play.py` plays
what lies between them: the ball goes back and forth, with carries, tackles, kicks, some
knock-ons and penalties. It has its own dice, ends as it has begun, and never changes the
score.

Who has done something follows from the share of his position in it in real matches
(`rules/workload.py`) and from his abilities.

A match rating (`rules/match_rating.py`) starts at 6.5, and that is also where a player ends who does
what his position does in an ordinary match. Doing more or less moves it, and a little
how his side has done. How good he is on paper never does.

## Matches that need a winner

`rules/knockout.py`: twenty minutes of extra time, then up to twenty in which the next score wins, then
five kicks at goal for each side.

## Is it like real rugby?

`python scripts/realism.py --old 600 --spatial 200` puts 62 real matches of the Six Nations (2022 to 2026)
next to the same pairings on both engines. On 1 January 2027, with 600 matches on each (from "tries"
on for one side, before that for the match):

| | real | Old Engine | Spatial Engine | should be |
|---|---|---|---|---|
| average winning margin | 15.3 | 15.5 | 16.8 | 14 to 17 |
| decided by 7 points or fewer (%) | 32.3 | 32.0 | 28.2 | 28 to 36 |
| won by more than 30 (%) | 14.5 | 12.8 | 13.8 | 10 to 18 |
| a side fails to score (%) | 6.5 | 3.0 | 2.9 | 0 to 10 |
| points, both sides together | 47.8 | 48.2 | 47.8 | 44 to 52 |
| the stronger side wins (%) | 62.3 | 62.9 | 63.6 |  |
| points ahead for one point of ability more | 3.7 | 3.0 | 3.6 |  |
| tries | 2.9 | 3.0 | 2.9 | 2.6 to 3.3 |
| penalty goals | 1.6 | 1.4 | 1.6 | 1.2 to 2.2 |
| tackles made | 150.2 | 160.1 | 156.6 | 130 to 170 |
| tackles missed | 21.6 | 24.3 | 22.6 | 18 to 27 |
| carries | 118.4 | 128.3 | 111.9 | 100 to 136 |
| metres carried | 417.5 | 466.6 | 440.0 | 355 to 480 |
| passes | 162.3 | 182.7 | 175.9 | 140 to 185 |
| kicks from hand | 29.0 | 28.0 | 29.2 | 24 to 33 |
| lineouts | 14.1 | 13.9 | 13.2 | 12 to 16 |
| mauls | 4.6 | 4.7 | 3.9 | 3 to 6 |
| own rucks lost (%) | 2.0 | 3.7 | 3.2 | 2 to 5 |
| knock-ons | 8.6 | 8.5 | 7.7 | 7 to 10 |
| penalties conceded | 9.6 | 10.5 | 9.9 | 8 to 11 |
| substitutions | - | 7.3 | 7.3 | 6 to 8 |

Nobody can know who wins a single match. How often does the side that really won win here, if all
matches since 2022 with a known result are played again, with the squads of their year and on
neutral ground?

| | matches | of all runs | and more often than not in |
|---|---|---|---|
| countries, Old Engine | 145, 40 times each | 56.3 % | 65.5 % of them |
| countries, Spatial Engine | 145, 4 times each | 57.8 % | 66.9 % of them |
| clubs, Old Engine | 1,775, 12 times each | 50.8 % | 55.3 % of them |

The abilities don't know more than that: the side with the better fifteen on paper really won 63.4 %
of these matches between countries and 55.0 % of those between clubs. Within a league the Elo rating
names the winner of 57 % of the matches, and squad, caps and Elo together, as `club_strength.py` mixes
them, of 58 %. `scripts/calibrate_ratings_full_history.py` tries other mixtures. All of them take the real
results from `scripts/real_results.py`: in the source about one club result in six stands the wrong way round.

What to change if something is off:

| off | change |
|---|---|
| margins; strong sides win too often or not often enough | `STRENGTH_COUNTS` in `drives.py` |
| tries | `TRY_EDGE_BASE` in `chances.py`, `PUSHOVER_TRY` and `MAUL_TRY` in `set_pieces.py` |
| who scores them | `INDIVIDUAL_BREAKS` in `chances.py`, `rules/workload.py` |
| penalty goals | `SHOT_AT_GOAL` in `scoring.py` |
| penalties, cards | `Drives._set_out`, `Drives._card_chance` |
| carries, tackles, passes, kicks, lineouts | `routine_play.py`: the score stays the same |
| scrums and lineouts lost | `rules/set_pieces.py` (both engines!) |
| what a plan is worth | `WORTH` in `rules/matchups.py` (both engines!) |
| home advantage | `HOME_ADVANTAGE` in `rules/match_day.py` (both engines!) |
| tired players | `stamina.py`, `rules/fatigue.py` (the second for both) |

The margin of a single match has a spread of about 20 points: 600 matches give an average
that is right to a point or so.

## Known limits

- The length of a drive is pure chance: no side can slow a match down or speed it up.
- The discipline of the side says how often there is a card, but not who gets it.
- Rain and wind exist only here, not in the Spatial Engine. A friendly offers them, and
  Classic Matches have the weather of the real day: rain means more knock-ons and fewer
  tries, wind makes it more open who has the ball.
- No 50:22 and no free kicks.
