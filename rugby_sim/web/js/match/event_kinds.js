/**
 * What a line of the commentary is about. The server says so with `kind` (the keys of PHRASES in
 * rugby_sim/engine/phrases.py); the sentence itself is only there to be read. `team` is the side
 * the sentence is about, which is not always the side with the ball.
 */

/** Scrums and line-outs: who puts the ball in, the line's "own" side or the "other" one. */
const SET_PIECES = {
  knock_on: ["scrum", "other"], forward_pass: ["scrum", "other"], scrum: ["scrum", "own"], try_scrum: ["scrum", "own"],
  scrum_choice: ["scrum", "own"], scrum_choice_lost: ["scrum", "other"], scrum_lost: ["scrum", "other"],
  to_the_corner: ["lineout", "own"], to_touch: ["lineout", "own"], penalty_to_touch: ["lineout", "other"],
  kick_into_touch: ["lineout", "own"], into_touch: ["lineout", "other"], maul: ["lineout", "own"], try_maul: ["lineout", "own"],
  lineout_lost: ["lineout", "other"],
};

/** Lines about the side without the ball, or about the one that has just lost it. */
const ABOUT_THE_DEFENCE = [
  "big_tackle", "knock_on", "forward_pass", "loose_ball", "penalty", "penalty_to_touch", "defence",
  "yellow_card", "red_card", "second_yellow_card",
];

export const KICKS_AT_GOAL = {
  conversion: true, conversion_missed: false, penalty_goal: true, penalty_missed: false, drop_goal: true, drop_goal_missed: false,
};

/** {made, tried} from the tee and from hand, of one side. */
export function kicksAtGoal(events, side, sideOf) {
  const kicks = events.filter(({ kind, team }) => kind in KICKS_AT_GOAL && sideOf(team) === side);
  return { made: kicks.filter(({ kind }) => KICKS_AT_GOAL[kind]).length, tried: kicks.length };
}

/** Lines that aren't about play: the picture stays as it is. */
export const NOT_PLAY = ["substitution", "swap", "injury", "injury_without_cover"];

export const RESTARTS = ["half_time", "extra_time", "sudden_death"];

const other = side => side === "home" ? "away" : "home";

/** Which side has the ball when this is told, from the side the line is about. */
export const withTheBall = (kind, side) => ABOUT_THE_DEFENCE.includes(kind) ? other(side) : side;

/** ["scrum" or "lineout", the side that puts the ball in], or nothing. */
export function setPieceOf(kind, side) {
  const [piece, by] = SET_PIECES[kind] || [];
  return piece && [piece, by === "own" ? side : other(side)];
}
