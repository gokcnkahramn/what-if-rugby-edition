/** A tournament somebody makes up: any teams of any time, in any of three formats. */

import { esc, plural } from "../core/html.js";
import { recall } from "../core/keep.js";
import { crest } from "../core/pictures.js";
import { drawAgain, drawFrame, isShown } from "../core/shell.js";
import { segments } from "../components/choice.js";
import { across } from "../components/team_cards.js";
import { settingsActions, settingsHtml } from "../competition/settings.js";
import { SourcePicker } from "../squad/source_picker.js";
import { aboutSource } from "../squad/sources.js";

const FIRST_TEAMS = ["IRE", "NZL", "RSA", "FRA", "ENG", "ARG", "SCO", "AUS", "ITA", "WAL", "FIJ", "JPN", "GEO", "SAM", "USA", "TGA"];
const FEWEST = 3, POOLS_FROM = 6, FOUR_POOLS_FROM = 12;
const FORMATS = { round_robin: "Everybody plays everybody once", round_robin_home_away: "Everybody plays everybody twice", pool_knockout: "The best two of each pool go on" };

export class CustomScreen {
  id = "custom";

  /**
   * `frame`: the shell's parts. `next`: {label(), does()}, the button. `pick(team)`: opens the
   * squad of one of the `teams`: [{picker, source, about: {name, code, words}, squad}, ...];
   * `squad` is there as soon as somebody has picked one.
   */
  constructor({ frame, next, pick }) {
    Object.assign(this, frame, { next });
    this.plan = { title: "My tournament", format: "round_robin", pool_count: 2, squad: recall("squad_of", "yours"), engine: recall("engine", "old"), seed: "" };
    this.teams = [];
    for (let i = 0; i < 4; i++) this.add();
    this.mine = this.teams[0];
    this.does = {
      ...frame.does, ...settingsActions(this.plan, ["format", "pool_count"]),
      "tournament-title": value => { this.plan.title = value; drawFrame(); },
      more: () => { this.add(); this.changed(); },
      fewer: () => { if (this.teams.pop() === this.mine) this.mine = null; this.changed(); },
      mine: ({ team }) => { this.mine = this.mine === this.teams[team] ? null : this.teams[team]; this.changed(); },
      "pick-squad": ({ team }) => pick(this.teams[team]),
    };
    // The fields of every team, also of one that is added later.
    this.does = new Proxy(this.does, { get: (own, name) => own[name] || this.teams.map(({ picker }) => picker.does[name]).find(Boolean) });
  }

  add() {
    const number = this.teams.length, team = { source: { kind: "nation", team: FIRST_TEAMS[number] }, about: {}, squad: null };
    team.picker = new SourcePicker(team.source, async source => {
      Object.assign(team, { source, squad: null, about: await aboutSource(source) });
      if (isShown(this)) this.changed();
    }, { name: `team-${number}` });
    this.teams.push(team);
    team.picker.choose();
  }

  changed() {
    const { plan, teams: { length } } = this;
    if (length < POOLS_FROM && plan.format === "pool_knockout") plan.format = "round_robin";
    if (length < FOUR_POOLS_FROM) plan.pool_count = 2;
    drawAgain();
  }

  /** What the teams are called: two Irelands need their years, and the same one twice a letter. */
  get names() {
    const plain = this.teams.map(({ about }) => about.name || ""), isTwice = (name, all) => all.indexOf(name) !== all.lastIndexOf(name);
    const dated = this.teams.map(({ about }, i) => isTwice(plain[i], plain) ? `${plain[i]} ${about.words}` : plain[i]);
    return dated.map((name, i) => isTwice(name, dated) ? `${name} ${String.fromCharCode(65 + dated.slice(0, i).filter(one => one === name).length)}` : name);
  }

  nameOf(team) { return this.names[this.teams.indexOf(team)]; }

  // -- the bar ----------------------------------------------------------------------------------------

  title() { return { name: this.plan.title || "Your own tournament", about: "any teams of any time" }; }
  hint() { return this.mine ? `${esc(this.nameOf(this.mine) || "")} are your team.` : "You only watch. Make one of the teams yours if you want to play."; }

  go() {
    const ready = this.teams.every(({ about }) => about.name);
    return { label: this.next.label(), does: this.next.does, off: !ready ? "Getting the teams" : !this.plan.title.trim() ? "Give your tournament a name." : "" };
  }

  // -- the stage ----------------------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = `<div class="column"><div class="panel format"><header><b>Your tournament</b></header><div class="body">${this.formatHtml()}</div></div>${settingsHtml(this.plan, { ownTeam: Boolean(this.mine) })}</div>
      <div class="custom-teams" style="--across:${across(this.teams.length)}">${this.teams.map((team, i) => this.teamHtml(team, i)).join("")}</div>`;
  }

  formatHtml() {
    const { plan, teams: { length } } = this;
    const formats = [["round_robin", "Once"], ["round_robin_home_away", "Home and away"], ["pool_knockout", "Pools and knockout", length < POOLS_FROM && `Takes ${POOLS_FROM} teams or more`]];
    return `<label class="choice"><span><b>Name</b></span><input class="pick" data-input="tournament-title" value="${esc(plan.title)}" maxlength="40"></label>
      <div class="choice"><span><b>Teams</b></span><div class="stepper"><button class="button" data-do="fewer" ${length <= FEWEST ? "disabled" : ""}>–</button><b class="number">${length}</b><button class="button" data-do="more" ${length >= FIRST_TEAMS.length ? "disabled" : ""}>+</button></div></div>
      <div class="choice"><span><b>Format</b><small>${FORMATS[plan.format]}</small></span>${segments("set-format", formats, plan.format)}</div>
      ${plan.format === "pool_knockout" ? `<div class="choice"><span><b>Pools</b></span>${segments("set-pool_count", [[2, "Two"], [4, "Four", length < FOUR_POOLS_FROM && `Takes ${FOUR_POOLS_FROM} teams or more`]], plan.pool_count)}</div>` : ""}`;
  }

  teamHtml(team, i) {
    const { about, squad, picker } = team;
    return `<div class="panel custom-team"><div>${crest(about.code || about.name, 30)}<b>${esc(this.names[i])}</b><button class="button small" data-do="mine" data-team="${i}" aria-pressed="${team === this.mine}">Yours</button></div>
      <div class="fields">${picker.html()}</div>
      <div><span class="muted">${squad ? `${plural(squad.everybody.length, "player")}, picked by you` : "The best who are fit"}</span><button class="button small" data-do="pick-squad" data-team="${i}">${squad ? "Change" : "Pick them"}</button></div></div>`;
  }
}
