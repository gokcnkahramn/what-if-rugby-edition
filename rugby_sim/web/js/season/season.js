/** Season: everything a country or a club plays in a year, and then the next year. */

import { get, getOnce, post } from "../core/api.js";
import { show } from "../core/shell.js";
import { askFirst, working } from "../core/window.js";
import { started } from "../competition/running.js";
import { seedOf } from "../competition/settings.js";
import { deleteGame, savedGames } from "../saved/saved_games.js";
import { RunningSeason } from "./running_season.js";
import { SeasonTeamScreen } from "./team_screen.js";

const ADDRESS = "/api/season";
const WITHOUT_A_SEASON = ["BAR", "LIO", "PAC"];  // sides for one tour or one match
let running = null;

// -- whose season ----------------------------------------------------------------------------------------------

async function openTeams(tab) {
  const found = await working("Getting the teams", () => Promise.all([getOnce("/api/unions"), getOnce("/api/clubs"), savedGames("season")]));
  if (!found) return;
  const [unions, { leagues }, saves] = found;
  const screen = new SeasonTeamScreen({
    nations: unions.filter(({ code }) => !WITHOUT_A_SEASON.includes(code)).map(({ code, name }) => [code, name]), leagues, saves, next: begin, goOn,
    remove: id => askFirst("Delete this season?", "Delete it", async () => {
      if (await working("One moment", () => deleteGame(id)) && running?.state.id === id) running = null;
      openTeams("saved");
    }),
  });
  if (tab) screen.tab = tab;
  show(screen);
}

// -- the season itself -------------------------------------------------------------------------------------------------

/** `plan`: see SeasonTeamScreen. */
async function begin(plan) {
  const { kind, code, year, engine, others } = plan;
  const state = await working(kind === "club" ? "Getting the players of every club ready. The first time takes a little longer" : "Getting your players ready",
    () => post(`${ADDRESS}/open`, { kind, code, year, engine, others, seed: seedOf(plan) }));
  if (!state) return;
  running = new RunningSeason(state, { another: openTeams, plan });
  running.begin();
}

/** Back into a season, also after the game was closed. */
async function goOn(id, intoTheMatch) {
  if (running?.state.id !== id) {
    const state = await working("Getting your season", () => started(get(`${ADDRESS}/${id}`)));
    if (!state) return;
    running = new RunningSeason(state, { another: openTeams });
  }
  return intoTheMatch ? running.play() : running.open();
}

export const season = { open: () => running && !running.isAtItsEnd ? running.open() : openTeams(), goOn };
