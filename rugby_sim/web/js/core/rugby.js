/** Positions and names, as they are written on a team sheet. */

/** In the order of the shirts, 1 to 15. */
export const POSITIONS = [
  "Loosehead Prop", "Hooker", "Tighthead Prop", "Lock (4)", "Lock (5)", "Blindside Flanker", "Openside Flanker", "Number 8",
  "Scrum-half", "Fly-half", "Left Wing", "Inside Centre", "Outside Centre", "Right Wing", "Fullback",
];
const SHORT = ["LHP", "HK", "THP", "L4", "L5", "BF", "OF", "N8", "SH", "FH", "LW", "IC", "OC", "RW", "FB"];

/** The parts of a team, by the numbers on their shirts. */
export const UNITS = [
  ["Front row", [1, 2, 3]], ["Second row", [4, 5]], ["Back row", [6, 7, 8]],
  ["Half-backs", [9, 10]], ["Centres", [12, 13]], ["Back three", [11, 14, 15]],
];

export const SIDES = ["home", "away"];
export const BENCH_SIZE = 8;
/** So many more go along to a competition: a second man for every shirt. */
export const RESERVES = 15;
/** From here on somebody is good enough for a position to be sent there. */
export const CAN_PLAY_THERE = 50;
export const numberOf = position => POSITIONS.indexOf(position) + 1;
export const shortPosition = position => SHORT[POSITIONS.indexOf(position)] || "";

/** Everything after the first name: "van der Merwe". */
export const surname = name => name.split(" ").slice(1).join(" ") || name;

/** The names on a team sheet: two brothers need their initials. */
export function sheetNames(players) {
  const count = {};
  for (const { name } of players) count[surname(name)] = (count[surname(name)] || 0) + 1;
  return Object.fromEntries(players.map(({ name }) =>
    [name, count[surname(name)] > 1 ? `${name[0]}. ${surname(name)}` : surname(name)]));
}

/** "'26" is how the data says 2026, "'95" is 1995. Not everybody has a season he is from. */
export const eraOf = ({ era }) => (era || "").replace(/^'(\d\d)$/, (_, year) => `${year < 50 ? 20 : 19}${year}`);

/** How good he is in a position, from the server's list of all fifteen. */
export const fitAt = (player, position) => player.fits?.[numberOf(position) - 1] ?? player.natural_fit;

export const average = numbers => numbers.length ? numbers.reduce((sum, n) => sum + n, 0) / numbers.length : 0;

/** "1st", "2nd", "3rd", "50th". */
export function ordinal(n) {
  const last = n % 100 > 10 && n % 100 < 14 ? 0 : n % 10;
  return `${n}${["th", "st", "nd", "rd"][last] || "th"}`;
}
