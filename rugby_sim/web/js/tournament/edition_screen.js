/** One competition: which year, which team is yours, and how you play it. */

import { getOnce } from "../core/api.js";
import { esc } from "../core/html.js";
import { keep, recall } from "../core/keep.js";
import { competitionLogo, groundOf, logoOf, showStadium, trophy } from "../core/pictures.js";
import { drawAgain } from "../core/shell.js";
import { working } from "../core/window.js";
import { teamCards } from "../components/team_cards.js";
import { settingsActions, settingsHtml } from "../competition/settings.js";

const WATCH = "";  // no team of one's own
const DRAW = ["fixture_mode", "Fixtures", [["specific", "As announced"], ["random", "A new draw"]], { specific: "The pools of the real draw", random: "Other pools every time" }];

export class EditionScreen {
  id = "edition";

  /** `frame`: the shell's parts. `next(plan)`: {year, setup, team, squad, engine, seed}. */
  constructor(competition, { frame, next }) {
    Object.assign(this, frame, { competition, next, at: 0, pools: null, team: null });
    this.plan = { squad: recall("squad_of", "yours"), engine: recall("engine", "old"), fixture_mode: "specific", seed: "" };
    this.does = {
      ...frame.does, ...settingsActions(this.plan),
      year: ({ value }) => this.load(+value),
      team: ({ team }) => this.choose(team),
      watch: () => this.choose(WATCH),
    };
  }

  get edition() { return this.competition.editions[this.at]; }
  get isDrawn() { return this.edition.setup.type === "world_cup_2027"; }

  title() { return { picture: competitionLogo(logoOf(this.competition.code, this.edition.year), 32), name: this.competition.name, about: this.edition.year }; }

  go() {
    const picks = this.team && this.plan.squad === "yours";
    return { label: picks ? "Pick your squad" : "Start", does: () => this.goOn(), off: this.team === null ? "Choose your team, or only watch." : "" };
  }

  goOn() {
    const { edition: { year, setup }, team, plan: { fixture_mode, ...plan } } = this;
    keep("squad_of", plan.squad);
    keep("engine", plan.engine);
    this.next({ ...plan, year, team, setup: this.isDrawn ? { ...setup, fixture_mode } : setup });
  }

  choose(team) {
    this.team = team;
    if (team) {
      keep("tournament_team", { ...recall("tournament_team", {}), [this.competition.kind]: team });
      if (groundOf(team)) showStadium(groundOf(team));
    }
    drawAgain();
  }

  async load(at) {
    this.at = at;
    const { edition } = this, found = await working("Looking who takes part", () => getOnce(`/api/tournament/entrants?${new URLSearchParams(edition.setup)}`));
    if (!found || this.edition !== edition) return;
    this.pools = found.pools;
    const teams = Object.values(found.pools).flat(), last = this.team || recall("tournament_team", {})[this.competition.kind];
    if (this.team !== WATCH) this.team = teams.includes(last) ? last : null;
    drawAgain();
  }

  // -- the stage --------------------------------------------------------------------------------------

  draw(root) {
    this.started ||= this.load(this.at);  // draws again when the teams are there
    const { competition: { code, editions }, edition, plan } = this;
    root.innerHTML = `<div class="column">
        <div class="cup-head">${trophy(code)}<p><b>${esc(this.competition.name)}</b><span>${edition.year}</span></p></div>
        <div class="panel"><header><b>Year</b></header><div class="year-choice">${editions.map(({ year }, i) => `<button data-do="year" data-value="${i}" aria-pressed="${i === this.at}">${year}</button>`).join("")}</div></div>
        ${settingsHtml(plan, { ownTeam: this.team !== WATCH, extra: this.isDrawn ? [DRAW] : [] })}</div>
      <div class="panel"><header><b>Your team</b><span class="note">${this.team ? esc(this.team) : ""}</span>
        <button class="button small" data-do="watch" aria-pressed="${this.team === WATCH}">Only watch</button></header>${this.teamsHtml()}</div>`;
  }

  teamsHtml() {
    if (!this.pools) return '<p class="empty">Looking who takes part</p>';
    const pools = Object.entries(this.pools);
    if (pools.length === 1) return teamCards("team", pools[0][1], this.team);
    return `<div class="pools" style="--across:${pools.length}">${pools.map(([name, teams]) => `<div><h3>${esc(name)}</h3>${teamCards("team", teams, this.team, 1)}</div>`).join("")}</div>`;
  }
}
