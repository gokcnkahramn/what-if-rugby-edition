/** Every trophy that can be won, and those that have been. */

import { keep, recall } from "./keep.js";

/** [id, name, what it is called on the shelf] */
export const TROPHIES = [
  ["world_cup", "Rugby World Cup", "World Cup"], ["six_nations", "Six Nations", "Six Nations"],
  ["rugby_championship", "Rugby Championship", "Rugby Ch."], ["nations_championship", "Nations Championship", "Nations Ch."],
  ["pacific_nations_cup", "Pacific Nations Cup", "Pacific"], ["rugby_europe_championship", "Rugby Europe Championship", "Europe Ch."],
  ["champions_cup", "European Champions Cup", "Champions Cup"], ["challenge_cup", "EPCR Challenge Cup", "Challenge Cup"],
  ["premiership", "Premiership Rugby", "Premiership"], ["top14", "Top 14", "Top 14"], ["urc", "United Rugby Championship", "URC"],
  ["super_rugby", "Super Rugby Pacific", "Super Rugby"], ["pro_d2", "Pro D2", "Pro D2"], ["currie_cup", "Currie Cup", "Currie Cup"],
  ["japan_league_one", "Japan Rugby League One", "League One"], ["draft_cup", "Draft Cup", "Draft Cup"],
];

const KEPT = "trophy_cabinet_v1";
const isTrophy = id => TROPHIES.some(([known]) => known === id);

/** {id: [{year, scoreline, team, wonAt}, ...]}, the first one won first. */
export function trophiesWon() {
  const kept = recall(KEPT, {});  // the first version of the game kept one win only
  return Object.fromEntries(Object.entries(kept).map(([id, wins]) => [id, Array.isArray(wins) ? wins : [wins]]).filter(([id]) => isTrophy(id)));
}

/** The same trophy counts once a year. True if it is a new one. */
export function putOnTheShelf(id, { year = null, scoreline = null, team }) {
  const won = trophiesWon(), wins = won[id] || [];
  if (!isTrophy(id) || wins.some(win => win.year === year && year !== null)) return false;
  wins.push({ year, scoreline, team, wonAt: Date.now() });
  wins.sort((one, other) => (parseInt(one.year, 10) || 1e4) - (parseInt(other.year, 10) || 1e4));
  keep(KEPT, { ...won, [id]: wins });
  return true;
}

export const emptyTheShelf = () => keep(KEPT, null);
