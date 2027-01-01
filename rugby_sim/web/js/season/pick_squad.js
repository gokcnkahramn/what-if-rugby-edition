/** Who goes along: the squad screen as a tab of a season, in its summer. */

import { get, getOnce } from "../core/api.js";
import { RESERVES } from "../core/rugby.js";
import { show } from "../core/shell.js";
import { working } from "../core/window.js";
import { Squad } from "../squad/squad.js";
import { SquadScreen } from "../squad/squad_screen.js";
import { withFits } from "../squad/sources.js";

/** The best of the world of that year, or of the last one before it. */
async function dreamTeam(season) {
  const { years } = await getOnce("/api/dream_team/years");
  const year = Math.max(...years.map(Number).filter(one => one <= season), Math.min(...years.map(Number)));
  return getOnce(`/api/dream_team/${year}`);
}

/** Everybody a country can pick. */
async function callUps({ home, plan, isNew, state: { year } }) {
  const [{ pool }, guests] = await Promise.all([get(`${home}/call_ups`), isNew && plan.guests === "dream_team" ? dreamTeam(year) : []]);
  return [...pool, ...guests];
}

/** The same ones every time it is asked for. */
export const guestsOf = async running => running.pool ||= await callUps(running);

export async function pickSquad(running) {
  await running.refresh();
  const { isClub, hub, state: { code, my_team: name, year, squad: own } } = running;
  const pool = await working("Getting the players", async () => withFits(isClub ? own : await guestsOf(running)));
  if (!pool) return;
  const squad = running.squad ||= new Squad({ name, code, travelling: isClub ? 0 : RESERVES }), there = new Set(pool.map(({ id }) => id));
  for (const player of squad.everybody) if (!there.has(player.id)) squad.drop(player);  // he was sold in the meantime
  show(new SquadScreen(squad, {
    frame: { mode: running.mode, tab: "squad", tabs: () => hub.tabs(), openTab: tab => hub.openTab(tab) },
    pool, about: `${name} ${year}${isClub ? ". The others are your reserves" : ""}`, next: { label: "Start the season", does: () => running.start() },
  }));
}
