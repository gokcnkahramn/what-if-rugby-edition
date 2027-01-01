# The Spatial Engine

How a match is played by 30 players on a real pitch, what decides it, and what
to change to make it play differently. The Old Engine is explained in
[`../MATCH_ENGINE_MODEL.md`](../MATCH_ENGINE_MODEL.md). Both share the rules in
[`../rules/`](../rules/): what is said about those there holds here as well.

Which module does what is listed at the top of [`simulation.py`](simulation.py).

## What kind of simulation this is

Thirty players with a place, a speed and a direction, and a ball. Ten times a
second everybody takes a step. Nobody rolls dice for "a try": a try is somebody
with the ball in his hands who gets over the line because nobody has stopped him.

What is real in it:

- **Where everybody is.** Gaps, overlaps and breaks come from places and speeds.
  A side that has lost the ball is out of position because it really is.
- **The contests**: one tackler against one runner, two packs, two jumpers, a kicker
  and the posts. Each is one roll of the dice, and the abilities of those who are
  in it decide how it is loaded.

What is not:

- No bodies. A tackle, a ruck and a scrum are points with players around them.
- Players don't plan. The side with the ball picks a play after every ruck; the
  defence reacts to the ball.
- No weather. A referee only has a name.

A match takes about four seconds to compute. Nothing in it depends on real time: the
same teams and the same seed give the same match, step by step
(`tests/test_fixed_seed_results.py`).

## The course of a match

A match is one **phase** after the other (`phase.py`). Each is an object that moves
everybody until it is over, and then says what has happened. `next_phase.py` turns
that into what comes next.

```
          kick-off ── kick in the air ── open play ──┬── ruck ── open play ...
                                                     ├── maul
      ┌──────────────────────────────────────────────┴── ball dead
      └── stoppage ── scrum | lineout | kick at goal | quick tap | drop-out | kick-off
```

A **stoppage** is the time in which nobody plays. The clock runs on, everybody walks
to where the next phase needs him, and replacements come on. The lengths in
`next_phase.py` (62 seconds for a scrum, 29 for a lineout, 75 for a conversion ...)
are what makes the ball be in play for some 39 of the 80 minutes, as in a real match.
For somebody who watches live, stoppages pass six times as fast
(`DEAD_BALL_FASTER` in `rugby_sim/match_sessions/spatial_game.py`).

After a try the nearest team-mates run to the scorer first and celebrate with him for
some seconds of that time (`celebration.py`).

A half ends as soon as the ball is dead after its time is up, but not before a
penalty or a conversion has been played (`periods.py`). A match that needs a winner
goes on with extra time, sudden death and a kicking competition
(`rules/knockout.py`).

For the engine the home side attacks towards large x all match long. The teams change
ends only on the screen (`shown_at` in `periods.py`), so half-time can't change
anything.

## With the ball

**After a ruck** the scrum-half takes the ball away, and the side picks a play
(`attack.choose_play`): pick and go, a snipe, a pass to a forward, or out to the
backs. Close to the line it is the first two more often. The plan "through the
forwards" or "through the backs" shifts the shares.

**Lines.** Those who aren't in the ruck stand where `shapes.py` puts them: forwards
in small groups close to the ball, backs in a staggered line. They run onto the ball
at a part of their top speed, because nobody hits a line at full speed.

The plan can be seen in it. `formations.py` has three drawings each for a ruck, a scrum
and a lineout. Through the forwards both groups stand close to the ruck and the full-back
stays at home; out to the backs the line is wide and he is one of it. A plan in between
stands in between. A side that likes to kick keeps its backs deeper, one that keeps the
ball in hand stands flatter.

**Whoever gets the ball** decides once whether he means to pass (`means_to_pass`, by
his position). Then he runs to where there is room. An opponent right in front of him
can make him pass after all. The receiver is one of those behind the ball and further
out; close ones are more likely, and so is the manager's favourite.

**Passes** fly at 12.5 m/s. They can be dropped (more under pressure and with poor
hands), go forward or be intercepted (`open_play.py`).

**Kicks** (`kicking.py`): how often a side kicks at a ruck depends on where it is,
from three times in four on its own line to almost never close to the other one, and on
its plan. The kick depends on that as well: out of trouble, for ground, or behind the
defence. Somebody who has caught a kick with time to spare mostly sends it back.
In front of the posts a side may go for a drop goal (`rules/goal_kicks.py`): late in
a match that three points level or win, or when the manager likes them, and hardly
ever otherwise.

**In the air** (`kicks.py`) three of each side run for the place where the ball comes
down. Who has waited for it wins it two times in three against a chaser, more or less by
what both are worth in the air. A ball nobody reaches bounces on, and a kick that
goes over the line is a try for whoever gets there first, or a drop-out.

## Without the ball

`defence.py`: the nearest one goes for the ball. The others stay in line and slide
with the ball; the scrum-half sweeps behind them, the full-back and the far wing
wait for a kick.

This plan can be seen as well. A blitz stands closer to the ruck and closer together,
comes up faster and further and slides less, but it misses more tackles and goes for the
wrong man more often. A drift gives ground and covers the whole field, and the further
out somebody stands, the further back he waits. A side that likes to kick expects one
back: its wings drop back earlier, and all three wait deeper.

A break needs a gap, and there are three ways to get one:

- a tackle that is missed,
- somebody in the line who goes for the wrong man when a pass is caught in front of him
  (`FOOLED`),
- nobody in position, because the ball has just changed hands (`is_loose`).

Once no more than three of them are in front of the runner he is through. Then he
sprints, and six of them chase him.

## Contact

`contact.py`. A tackler gets hold of the runner within 1.2 m, or dives from up to 1.9 m
if he won't get any closer. Between equals about one tackle in eight is missed, fewer with
somebody next to him, many more with a dive. How much better the runner is counts by
`ABILITY_COUNTS`: attack of the one, tackling of the other, and what the plans of both
sides are worth against each other.

A tackle that is made mostly ends in a ruck, some two metres further on, or little more
than one when two tacklers have hold of the runner. It can also end in an offload, a
knock-on, a high tackle, a maul, over the touchline or, on the try line, with the ball
held up.

**Rucks** (`ruck.py`) take 5.6 seconds on average: the ball is placed, support gets there,
it is cleared out. A jackal makes it slower and wins the ball now and then; without
support in time that is two and a half times as likely. Both sides can give a
penalty away.

**Scrums and lineouts** are won by `rules/set_pieces.py`, as in the Old Engine. A
lineout is followed by a maul in one of six, close to the line in more than half of
them. **Mauls** move by the strength of both packs.

## Penalties and points

After an offence of the defence play goes on in nearly half of the cases
(`penalties.py`). Ten seconds or fifteen metres later the advantage is over. If the
side loses the ball before that, play goes back to the mark.

What to do with a penalty is up to the manager of that side: the match waits
(`pending_penalty`). Otherwise the side kicks at goal by how far out it is and by how
good its kicker is, and always if three points level or win a match late on.

Kicks at goal get harder by the metre and by the degree (`scoring.chance_of_a_goal`),
from 93 % in front of the posts for a good kicker.

A penalty costs a card in 2 % of the cases, three times as often close to the own line
and in 13 % of the high tackles. The player walks off and is back after ten minutes, or
not at all. His side plays with one less, which means a gap in the line and no extra
rule.

## What a player is worth right now

`on_the_day.py`, the only place where abilities are read:

    (ability + form + momentum of the player and of his side + home advantage) × what tiredness leaves

Form, momentum, tiredness and home advantage are the ones of the Old Engine
(`rules/form.py`, `rules/fatigue.py`, `rules/match_day.py`). Whoever plays all 80 minutes
gets as tired as there (`movement.TIRES_PER_METRE`): in a season both engines decide
who is fresh for the next match. A tired player also runs more slowly.

Who is picked for something never depends on the day: the kicker stays the kicker.

## The manager

- **Tactics** (`team_tactics.py`): the same choices as in the Old Engine. They change where
  the players stand and what they do, and they pay or cost by what both sides are good at
  (`rules/matchups.py`). Between equal sides no plan is better than the others.
- **Replacements** (`personnel.py`) wait for the ball to be dead. The player walks off
  through the nearest corner, and the new one appears when he is gone. A side without a
  manager follows the same bench plan as in the Old Engine, and a manager can plan his own
  changes (`rules/replacements.py`).
- Before kick-off changes are team selection and cost nothing.

## What comes out of it

`box_score.py` counts everything where it happens and gives match ratings by
`rules/match_rating.py`. `story.py` writes the commentary with the phrases of the Old
Engine. `result_adapter.py` puts both into a `MatchResult`, so tables, reports, lay-offs
and tournaments don't know which engine has played a match.

A match that somebody watches is a session (`rugby_sim/match_sessions/`), the same for
both engines: `clock.py` lets the time pass, and `spatial_game.py` says what there is to
draw at any moment.

## Is it like real rugby?

Yes, in everything that is measured: the table and how often the real winner wins stand in
[`../MATCH_ENGINE_MODEL.md`](../MATCH_ENGINE_MODEL.md#is-it-like-real-rugby), for both engines side by side.
`python scripts/realism.py --old 600 --spatial 200` makes it anew. "Years of winning", which the Old Engine
adds for matches between other teams, don't exist here: only the players count.

What to change if something is off:

| off | change |
|---|---|
| minutes in play, number of phases | the seconds in `next_phase.py`, `PLACES_IT_S` and `CLEARS_OUT_S` in `ruck.py` |
| margins; strong sides win too often or not often enough | `contact.ABILITY_COUNTS` |
| tries, points, metres | `contact.KEEPS_OF_HIS_SPEED`, `contact.MISSED`, `defence.FOOLED` |
| passes and carries by position | `_AFTER_A_RUCK` and `_PASSES_ON` in `attack.py` |
| kicks | `_KICKS_FROM` in `kicking.py` |
| knock-ons, lost rucks | `contact.KNOCK_ON`, `open_play.DROPPED`, `ruck.LOST` |
| penalties, cards | `ruck.PENALTY_AGAINST_...`, `contact.HIGH_TACKLE`, `cards.CARD` |
| mauls, lineouts lost | `lineout.DRIVES`, `rules/set_pieces.py` (both engines!) |
| tired players | `movement.TIRES_PER_METRE`, `TIRES_PER_CONTACT` |

Most of these pull at each other: more missed tackles are also longer runs, more tries and
fewer rucks. So measure the whole table again after every change, with at least 80
matches. The margin of a single match has a spread of about 20 points: how many matches
end close or one-sided only shows after several hundred.

## Known limits

- Full-backs and fly-halves see more of the ball than in real matches, props make
  too many metres, and wings pass too rarely.
- No 50:22, no free kicks, no crooked feeds or reset scrums.
- Players don't learn during a match: the defence doesn't adapt to a side that keeps
  going wide.
