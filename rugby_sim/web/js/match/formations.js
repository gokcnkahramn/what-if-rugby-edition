/**
 * Where thirty men stand when all that is known is what has just happened and roughly where.
 * In metres on a pitch with both in-goals: 120 long, 70 wide. The home side plays to the right.
 *
 * Every formation returns {home, away, ball}: two maps from the number on the shirt to [x, y].
 * `plans`: {home, away}, for each axis of the tactics a number from -1 to 1.
 */

import { KICKS_AT_GOAL, RESTARTS, setPieceOf, withTheBall } from "./event_kinds.js";

const ZONES = { home_tryline: 17, home_22: 30, midfield: 60, away_22: 90, away_tryline: 103 };
const LANES = { left: 14, middle: 35, right: 56 };
const POSTS = { home: 110, away: 10 };  // the ones each side kicks at
const OTHER = { home: "away", away: "home" };
const forwards = side => side === "home" ? 1 : -1;

/** `event`: a line of the commentary. `side`: the side it is about. */
export function formationFor(event, side, plans) {
  const x = ZONES[event.zone] ?? 60, y = LANES[event.side] ?? 35;
  if (RESTARTS.includes(event.kind)) return kickOff("home");
  if (event.kind in KICKS_AT_GOAL && !event.kind.startsWith("drop")) return kickAtGoal(x, y, side, KICKS_AT_GOAL[event.kind]);
  const [piece, by] = setPieceOf(event.kind, side) || [];
  if (piece === "scrum") return scrum(x, y, by);
  if (piece === "lineout") return lineOut(x, y, by);
  const play = openPlay(x, y, withTheBall(event.kind, side), plans);
  if (event.kind in KICKS_AT_GOAL) play.flies = behindThePosts(side, KICKS_AT_GOAL[event.kind]);
  if (event.kind.startsWith("try_")) play.flies = [POSTS[side] + 3 * forwards(side), y];
  return play;
}

/** Collects places, none of them off the pitch. */
function places() {
  const found = { home: {}, away: {} };
  const put = (side, number, x, y) => found[side][number] = [Math.max(2, Math.min(118, x)), Math.max(2, Math.min(68, y))];
  return { found, put };
}

/** A ruck: the attack in pods with its backs deep on the open side, the defence in one line. */
function openPlay(x, y, attack, plans) {
  const { found, put } = places(), defence = OTHER[attack], d = forwards(attack);
  const open = y <= 35 ? 1 : -1, room = open > 0 ? 66 - y : y - 4, narrow = open > 0 ? y - 4 : 66 - y;
  const wide = share => y + open * room * share, blind = share => y - open * narrow * share;
  const [openWing, blindWing] = open > 0 ? [14, 11] : [11, 14];

  // Through the forwards the pods stay close to the ruck. Out to the backs the full-back is one of the line.
  const { attack_shape: shape, kick_tendency: kicks } = plans[attack], pod = share => wide(share * (1 - .3 * shape)), joins = Math.max(0, -shape);
  const deep = metres => metres * (1 + .2 * kicks);
  [[5, 1, y + 1], [8, -1.5, y + 4.5], [7, 2, y - 4], [9, 5, y + open * 1.5], [10, deep(10), wide(.24)],
    [1, 6.5, wide(.13)], [3, 7, pod(.34)], [2, 6.5, blind(.45)], [4, 12 - 3 * Math.abs(shape), pod(.4)], [6, 8, pod(.62)],
    [12, deep(13), wide(.55 + .07 * joins)], [13, deep(15), wide(.76 - .02 * joins)], [openWing, deep(17), wide(.96)], [blindWing, deep(13), blind(.92)],
    [15, 24 - 7 * joins, wide(.3 + .56 * joins)],
  ].forEach(([number, back, across]) => put(attack, number, x - d * back, across));

  // A blitz stands close and narrow, a drift gives ground, most of all further out. Who kicks a lot waits for the ball to come back.
  const { defensive_style: blitz, kick_tendency: ready } = plans[defence], leans = share => 4 * Math.max(0, -blitz) * Math.abs(share);
  const line = [blindWing, 2, 4, 8, 5, 1, 3, 7, 6, 10, 12, 13, openWing];
  const across = [-.95, -.5, -.16, 0, .1, .2, .3, .4, .5, .6, .7, .82, .95].map(share => share * (1 - .12 * blitz));
  line.forEach((number, i) => {
    const away = Math.abs(across[i]) < .12 ? 3.4 - .8 * blitz : 5.5 - 1.6 * blitz + (i % 2) * (1.2 - blitz) + leans(across[i]);
    const waits = [openWing, blindWing].includes(number) ? 7 * Math.max(0, ready) : 0;
    put(defence, number, x + d * (away + waits), across[i] < 0 ? blind(-across[i]) : wide(across[i]));
  });
  put(defence, 9, x + d * 11, y + open * 3);
  put(defence, 15, x + d * (25 + 5 * ready), wide(.4));
  return { ...found, ball: [x, y] };
}

/** Eight against eight, the scrum-halves next to them, the backs five metres behind. */
export function scrum(x, y, feeds) {
  const { found, put } = places(), open = y <= 35 ? 1 : -1;
  const [openWing, blindWing] = open > 0 ? [14, 11] : [11, 14];
  const wide = share => y + open * (open > 0 ? 64 - y : y - 6) * share;
  for (const side of ["home", "away"]) {
    const d = forwards(side), back = side === feeds ? 0 : 3;
    [[1, 1.4, -d * 2.4], [2, 1.4, 0], [3, 1.4, d * 2.4], [4, 3.8, -d * 1.2], [5, 3.8, d * 1.2], [6, 4.2, -d * 3.8], [7, 4.2, d * 3.8], [8, 6.2, 0]]
      .forEach(([number, behind, across]) => put(side, number, x - d * behind, y + across));
    put(side, 9, x - d * (side === feeds ? .5 : 2.5), y - open * 4.6);
    [[10, 9 + back, .3], [12, 11 + back, .5], [13, 12 + back, .7], [openWing, 13 + back, .95], [blindWing, 14, -.3], [15, 24, .3]]
      .forEach(([number, behind, across]) => put(side, number, x - d * behind, across < 0 ? y - open * 11 : wide(across)));
  }
  return { ...found, ball: [x, y - open * 2.2] };
}

/** Two lines of seven from the nearest touchline, the backs ten metres away. */
function lineOut(x, y, throws) {
  const { found, put } = places(), left = y <= 35, touch = left ? 0 : 70, inwards = left ? 1 : -1;
  const [near, far] = left ? [11, 14] : [14, 11];
  for (const side of ["home", "away"]) {
    const d = forwards(side);
    [1, 4, 3, 6, 5, 7, 8].forEach((number, i) => put(side, number, x - d * 1.1, touch + inwards * (6 + 2.6 * i)));
    if (side === throws) put(side, 2, x, touch + inwards * 2); else put(side, 2, x - d * 3, touch + inwards * 3.5);
    put(side, 9, x - d * 4, touch + inwards * 13);
    [[10, 11, 24], [12, 13, 32], [13, 14, 41], [far, 15, 56], [near, 13, 8], [15, 25, 30]]
      .forEach(([number, behind, across]) => put(side, number, x - d * behind, touch + inwards * across));
  }
  return { ...found, ball: [x, touch + inwards * 1] };
}

/** Everybody behind the ball, the others on their line. `flies`: where the ball ends up. */
function kickAtGoal(x, y, kicks, goesOver) {
  const { found, put } = places(), d = forwards(kicks), defence = OTHER[kicks];
  const mark = Math.abs(POSTS[kicks] - x) < 20 ? POSTS[kicks] - d * 24 : x;
  put(kicks, 10, mark - d * 2.5, y + (y <= 35 ? 1.5 : -1.5));
  const others = [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15];
  others.forEach((number, i) => put(kicks, number, mark - d * (7 + 4 * (i % 3)), 7 + 4.2 * i));
  others.concat(10).forEach((number, i) => put(defence, number, POSTS[kicks] - d * (i % 2 ? .5 : 2), 5 + 4.2 * i));
  return { ...found, ball: [mark, y], flies: behindThePosts(kicks, goesOver) };
}

const behindThePosts = (kicks, goesOver) => [POSTS[kicks] + forwards(kicks) * 6, goesOver ? 35 : 42];

/** Both sides in their own half, the ball in the middle. */
export function kickOff(kicks) {
  const { found, put } = places();
  for (const side of ["home", "away"]) {
    const d = forwards(side), first = side === kicks ? 2 : 12;
    [1, 2, 3, 4, 5, 6, 7, 8].forEach((number, i) => put(side, number, 60 - d * (first + 5 * (i % 2)), 6 + 8 * i));
    [[9, 14, 30], [10, side === kicks ? 1 : 22, 35], [11, 24, 9], [12, 20, 27], [13, 20, 46], [14, 24, 61], [15, 36, 35]]
      .forEach(([number, behind, y]) => put(side, number, 60 - d * behind, y));
  }
  return { ...found, ball: [60, 35] };
}
