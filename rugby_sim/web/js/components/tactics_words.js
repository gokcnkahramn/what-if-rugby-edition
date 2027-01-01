/** The words for everything a manager can ask of his team, and for what a plan builds on. */

const LEFT_TO_THE_TEAM = ["", "Auto", "The players decide"];

/** [what the server calls it, label, [[value, label, what it means], ...]]. The plan at 1 comes first, see engine/rules/tactics.py. */
export const AXES = [
  ["attack_shape", "Attack", [LEFT_TO_THE_TEAM,
    ["forward_heavy", "Forward-heavy", "Carries near the ruck, costs the pack energy"],
    ["balanced", "Balanced", "No part of the team is favoured"],
    ["backs_heavy", "Backs-heavy", "The ball goes wide early"]]],
  ["defensive_style", "Defence", [LEFT_TO_THE_TEAM,
    ["blitz", "Blitz", "Rushes up: less time for them, more room behind"],
    ["balanced", "Balanced", "Up together, no risk"],
    ["drift", "Drift", "Pushes them to the touchline, gives metres"]]],
  ["kick_tendency", "Playing style", [LEFT_TO_THE_TEAM,
    ["kick_heavy", "Kick-heavy", "Plays for territory"],
    ["balanced", "Balanced", "Kicks when it helps"],
    ["ball_in_hand", "Ball in hand", "Keeps the ball, risks more errors"]]],
  ["kick_style", "Kick", [LEFT_TO_THE_TEAM,
    ["grubber", "Grubber", "Along the ground, behind a flat line"],
    ["chip", "Chip", "Over the first defenders"],
    ["cross_field", "Cross-field", "To the wing on the far side"],
    ["box_kick", "Box kick", "High from the scrum-half, to win it back"],
    ["drop_goal", "Drop goal", "Three points when the line holds"]]],
];

/** What a side can be better at, by the server's names (engine/rules/matchups.py). */
export const ABILITIES = {
  power: "strength up front", front_line: "tackling up front", running: "running with the backs", cover: "defending with the backs",
  technique: "tackle technique", hands: "keeping the ball", reading: "reading the game", kicking: "kicking from hand",
  catching: "the high ball", tackling: "tackling", scrum: "the scrum", lineout: "the line-out",
};
