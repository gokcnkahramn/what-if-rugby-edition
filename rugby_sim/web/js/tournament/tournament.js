/** Tournament: a real competition of any year, or one of your own, from the draw to the trophy. */

import { get, getOnce, post } from "../core/api.js";
import { putOnTheShelf } from "../core/cabinet.js";
import { RESERVES } from "../core/rugby.js";
import { show } from "../core/shell.js";
import { askFirst, working } from "../core/window.js";
import { Running, started } from "../competition/running.js";
import { seedOf } from "../competition/settings.js";
import { deleteGame, savedGames } from "../saved/saved_games.js";
import { Squad } from "../squad/squad.js";
import { SquadScreen } from "../squad/squad_screen.js";
import { playersOf, withFits } from "../squad/sources.js";
import { CompetitionsScreen } from "./competitions_screen.js";
import { CustomScreen } from "./custom_screen.js";
import { EditionScreen } from "./edition_screen.js";

const ADDRESS = "/api/tournament";
let running = null, custom = null;

const ids = players => players.map(({ id }) => id);

class RunningTournament extends Running {
  constructor(state) { super("tournament", ADDRESS, state); }

  again() { return { label: "New tournament", does: () => openCompetitions() }; }
  get others() { return { label: "All tournaments", does: () => openCompetitions() }; }

  ended() {
    const { now, winner, myTeam, state, code } = this;
    if (!myTeam || winner !== myTeam) return;
    const { home, away, score } = now.results.findLast(match => [match.home, match.away].includes(myTeam));
    putOnTheShelf(code, { year: state.year, scoreline: `${home} ${score[0]}-${score[1]} ${away}`, team: myTeam });
  }
}

// -- choosing one -----------------------------------------------------------------------------------------

async function openCompetitions(tab) {
  const found = await working("Getting the competitions", () => Promise.all([getOnce(`${ADDRESS}/competitions`), savedGames("tournament")]));
  if (!found) return;
  const screen = new CompetitionsScreen({
    competitions: found[0], saves: found[1], choose: openEdition, own: openCustom, goOn,
    remove: id => askFirst("Delete this tournament?", "Delete it", async () => {
      if (await working("One moment", () => deleteGame(id)) && running?.state.id === id) running = null;
      openCompetitions("saved");
    }),
  });
  if (tab) screen.tab = tab;
  show(screen);
}

/** The shell's part of the screens up to the start. `steps`: [[key, label, open], ...]. */
const frame = (steps, tab) => ({
  mode: "tournament", tab, tabs: () => steps.map(([key, label, open]) => [key, label, !open && key !== tab]), openTab: key => steps.find(([one]) => one === key)[2]?.(),
});
const ALL = ["all", "All competitions", () => openCompetitions()];

function openEdition(competition) {
  const steps = [ALL, ["edition", competition.name, () => show(screen)], ["squad", "Your squad"]];
  const screen = new EditionScreen(competition, { frame: frame(steps, "edition"), next: async plan => {
    if (!plan.team || plan.squad !== "yours") return start(plan);
    const { setup, team, year } = plan;
    const pool = await working("Getting the players", async () => withFits(await getOnce(`${ADDRESS}/squad?${new URLSearchParams({ ...setup, team })}`)));
    if (!pool) return;
    const squad = new Squad({ name: team });
    show(new SquadScreen(squad, {
      frame: frame(steps, "squad"), pool, about: `${team}, ${competition.name} ${year}. The others are your reserves`,
      next: { label: "Start", does: () => start(plan, async () => ({ squad_player_ids: { [team]: ids(pool) }, lineup: squad.ids() })) },
    }));
  } });
  show(screen);
}

/** `teams()`: what the server has to know about them, if they don't come with their real squads. */
async function start(plan, teams = async () => ({})) {
  const state = await working(plan.team ? "The first matches are played" : "They play the whole tournament",
    async () => started(post(`${ADDRESS}/start`, { ...plan.setup, my_team: plan.team || null, engine: plan.engine, seed: seedOf(plan), ...await teams() })));
  if (!state) return;
  custom = null;
  running = new RunningTournament(state);
  if (running.isOver) running.ended();
  running.open();
}

// -- one of your own ------------------------------------------------------------------------------------------

function openCustom() {
  const steps = [ALL, ["own", "Your own", () => show(custom)], ["squad", "Squad"]];
  const openSquad = (team, next) => {
    const squad = team.squad || new Squad(team.about);
    // Which of the teams is whose may have changed since then.
    Object.assign(squad, { name: custom.nameOf(team), travelling: team === custom.mine ? RESERVES : 0 });
    show(new SquadScreen(squad, { frame: frame(steps, "squad"), source: team.source, about: `for ${custom.plan.title}`, next: next(squad) }));
  };
  const done = team => squad => ({ label: "Done", does: () => { team.squad = squad; show(custom); } });
  const isMissing = () => custom.mine && custom.plan.squad === "yours" && !custom.mine.squad;
  custom ||= new CustomScreen({
    frame: frame(steps, "own"), pick: team => openSquad(team, done(team)),
    next: {
      label: () => isMissing() ? "Pick your squad" : "Start",
      does: () => isMissing() ? openSquad(custom.mine, squad => ({ label: "Start", does: () => { custom.mine.squad = squad; startCustom(); } })) : startCustom(),
    },
  });
  show(custom);
}

function startCustom() {
  const { plan, teams, mine, names } = custom, name = team => names[teams.indexOf(team)];
  const { title, format, pool_count, ...how } = plan, codes = Object.fromEntries(teams.filter(({ about }) => about.code).map(team => [name(team), team.about.code]));
  return start({ ...how, team: mine && name(mine), setup: { type: "custom", title, format, pool_count: +pool_count, codes } }, async () => {
    // The others play every match with the line-up that was picked for them, my own squad has its reserves.
    const team_ids = {}, squad_player_ids = {}, own = mine?.squad;
    for (const team of teams.filter(({ squad }) => squad && squad !== own)) team_ids[name(team)] = await team.squad.register(name(team));
    await Promise.all(teams.filter(({ squad }) => !squad).map(async team => { squad_player_ids[name(team)] = ids(await playersOf(team.source)); }));
    if (own) squad_player_ids[name(mine)] = ids(own.everybody);
    return { team_ids, squad_player_ids, lineup: own?.ids() };
  });
}

// -- one that is saved -----------------------------------------------------------------------------------------------

async function goOn(id, intoTheMatch) {
  if (running?.state.id !== id) {
    const state = await working("Getting your tournament", () => started(get(`${ADDRESS}/${id}`)));
    if (!state) return;
    running = new RunningTournament(state);
  }
  return intoTheMatch ? running.play() : running.open();
}

export const tournament = { open: () => running && !running.isOver ? running.open() : openCompetitions(), goOn };
