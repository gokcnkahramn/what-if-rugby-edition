/** Everything about a competition while it is played, and when it is over. */

import { $, esc } from "../core/html.js";
import { drawAgain, isShown } from "../core/shell.js";
import { smallTabs } from "../components/choice.js";
import { tableIn } from "../components/pages.js";
import { bracketHtml } from "./bracket.js";
import { drawOverview } from "./overview.js";
import { drawSquad, squadActions } from "./own_squad.js";
import { drawPlayers } from "./players.js";
import { cards, homeGrown, injuries, results, standings, teamNumbers, worldRanking } from "./tables.js";

export const panel = (id, title, extra = "") => `<div class="panel"><header><b>${title}</b>${extra}</header><div class="pages" id="${id}"></div></div>`;
const WHOSE = [["all", "Everybody"], ["ours", "Ours"]];

/** The tabs about one competition: [key, label, is there anything in it?, draws it]. */
export const OF_A_COMPETITION = [
  ["overview", "Overview", () => true, drawOverview],
  ["table", "Table", ({ standings: table, pools }) => table || pools, drawTable],
  ["knockout", "Knockout", ({ bracket }) => bracket.length, (root, { running: { now, myTeam } }) => { root.innerHTML = bracketHtml(now.bracket, myTeam); }],
  ["results", "Results", now => now.results.length, drawResults],
  ["players", "Players", now => now.rated.length, drawPlayers],
  ["teams", "Teams", now => now.results.length, drawTeams],
  ["missing", "Injuries and cards", now => now.injuries.length || now.cards.length, drawMissing],
];
export const SQUAD = ["squad", "Squad", (_, state) => state.squad?.length, drawSquad];

export class HubScreen {
  id = "hub";
  first = "overview";  // the tab it comes back to after every match
  tab = "overview";
  whose = "all";
  part = null;  // of the overview: which pool, or the knockout rounds
  man = null;  // of the user's squad: the id of the one who is shown

  /** `running`: see running.js. */
  constructor(running) {
    Object.assign(this, { running, mode: running.mode });
    this.does = {
      "open-report": ({ match }) => running.openReport(match),
      "choose-part": ({ value }) => { this.part = value; drawAgain(); },
      whose: ({ value }) => { this.whose = value; drawAgain(); },
      "look-at": ({ which }) => running.lookAt(which),
      others: () => running.others.does(),
      ...squadActions(this),
    };
  }

  title() { return this.running.title(); }
  go() { return this.running.go(); }
  /** When it is over, the green button goes there. */
  aside() { return this.running.isOver ? "" : `<button class="button" data-do="others">${this.running.others.label}</button>`; }

  openTab(tab) {
    this.tab = tab;
    if (isShown(this)) drawAgain();
    else this.running.open();
  }

  /** Every tab it can have. */
  get all() { return [OF_A_COMPETITION[0], SQUAD, ...OF_A_COMPETITION.slice(1)]; }
  get views() { return this.all.filter(([, , has]) => has(this.running.now, this.running.state)); }
  tabs() { return this.views.map(([key, label]) => [key, label]); }

  draw(root) {
    const { views } = this, [key, , , draw] = views.find(([one]) => one === this.tab) || views[0];
    this.tab = root.dataset.view = key;
    draw(root, this);
  }

  /** "Everybody" or "Ours" in the head of a panel. */
  whoseHtml() { return this.running.myTeam ? smallTabs("whose", WHOSE, this.whose) : ""; }
  only(rows, belongs) { return this.whose === "ours" && this.running.myTeam ? rows.filter(belongs) : rows; }
}

// -- the tabs -------------------------------------------------------------------------------------

function drawTable(root, { running: { now, myTeam } }) {
  const tables = now.pools ? Object.entries(now.pools) : [["Table", now.standings]];
  root.dataset.tables = tables.length;
  root.innerHTML = tables.map(([name], i) => panel(`table-${i}`, esc(name))).join("") + (tables.length === 1 ? panel("table-results", "Results") : "");
  tables.forEach(([, rows], i) => tableIn(root, `#table-${i}`, standings(rows, myTeam, tables.length > 1)));
  if (tables.length === 1) tableIn(root, "#table-results", results(now.results, myTeam));
}

function drawResults(root, hub) {
  const { now, myTeam } = hub.running;
  root.innerHTML = panel("all-results", "Results", hub.whoseHtml());
  tableIn(root, "#all-results", results(hub.only(now.results, ({ home, away }) => [home, away].includes(myTeam)), myTeam));
}

function drawTeams(root, { running: { now, myTeam } }) {
  const more = now.ranking.length ? ["World ranking", now.ranking_starts_level ? "everybody starts level" : "", worldRanking(now.ranking, myTeam)]
    : now.quota.length ? ["Home-grown players", "named for a match, on average", homeGrown(now.quota, myTeam)] : null;
  root.innerHTML = panel("team-numbers", "Team by team") + (more ? panel("ranking", more[0], `<span class="note">${more[1]}</span>`) : "");
  tableIn(root, "#team-numbers", teamNumbers(now.teams, myTeam));
  if (more) tableIn(root, "#ranking", more[2]);
}

function drawMissing(root, { running: { now, myTeam } }) {
  root.innerHTML = panel("injuries", "Injuries", '<span class="note">whoever is still out comes first</span>') + panel("cards", "Cards");
  tableIn(root, "#injuries", injuries(now.injuries, myTeam));
  tableIn(root, "#cards", cards(now.cards, myTeam));
}
