/** Before the match: the line-up in a table and on the pitch, the tactics and the other side. */

import { esc } from "../core/html.js";
import { crest, photoCredit } from "../core/pictures.js";
import { UNITS, average, fitAt, numberOf, sheetNames } from "../core/rugby.js";
import { keep } from "../core/keep.js";
import { drawAgain, isShown } from "../core/shell.js";
import { openProfile } from "../components/about.js";
import { segments, smallTabs } from "../components/choice.js";
import { teamOnPitch } from "../components/pitch.js";
import { shirt } from "../components/player_parts.js";
import { tacticsActions, tacticsHtml, tacticsInWords } from "../components/tactics.js";
import { versus } from "../components/versus.js";
import { Forecast } from "./forecast.js";
import { LineUp } from "./line_up.js";
import { reportHtml } from "./opponent_report.js";
import { planActions, planHtml } from "./plan.js";
import { Scouting } from "./scouting.js";

const ENGINES = [["old", "Old Engine"], ["spatial", "Spatial Engine"]];
const OTHER = { home: "away", away: "home" };
const WEATHER = { dry: "dry weather", wet: "rain", windy: "strong wind" };
const PLANS = [["tactics", "Tactics"], ["changes", "Changes"]];
const PANELS = [["report", "Report"], ["team", "Their team"], ["lines", "Line by line"], ["forecast", "Forecast"]];

export class PreMatchScreen {
  id = "pre-match";

  constructor(day) {
    Object.assign(this, day.frame("line-up"));
    this.day = day;
    this.match = day.match;
    this.side = this.match.state.managed_sides[0] || "home";  // whose line-up is on the table
    this.plans = "tactics";
    this.panel = "report";
    const changed = () => isShown(this) && drawAgain(), send = (command, body) => this.command(command, { side: this.side, ...body });
    this.forecast = new Forecast(this.match, changed);
    this.scouting = new Scouting(this.match, changed);
    this.lineUp = new LineUp({ team: () => this.team, mayChange: () => this.mayChange, send, changed });
    this.does = {
      "show-side": ({ side }) => { this.side = side; this.lineUp.reset(); drawAgain(); },
      "choose-engine": ({ value }) => { keep("engine", value); this.command("engine", { engine: value }); },
      "show-plans": ({ value }) => { this.plans = value; drawAgain(); },
      "show-panel": ({ value }) => { this.panel = value; drawAgain(); },
      about: ({ player }) => openProfile(+player, this.lineUp.factsAbout(+player)),
      ...this.lineUp.does, ...this.forecast.does,
      ...planActions(() => this.team, changes => send("plan", { changes })),
      ...tacticsActions((axis, value) => send("tactics", { tactics: { ...this.team.tactics, [axis]: value } })),
    };
  }

  get team() { return this.match.state[this.side]; }
  get theirs() { return this.match.state[OTHER[this.side]]; }
  get mayChange() { return this.match.manages(this.side); }

  async command(name, body) {
    await this.match.do(name, body);
    this.forecast.forget();
    if (isShown(this)) drawAgain();
  }

  // -- the bar --------------------------------------------------------------------------

  title() { return this.day.title("Before the match"); }

  middle() {
    const button = (html, side) => `<button class="side-button" data-do="show-side" data-side="${side}" aria-pressed="${side === this.side}">${html}</button>`;
    return this.day.scoreboard('<span class="muted">v</span>', undefined, button);
  }

  aside() { return segments("choose-engine", ENGINES, this.match.state.engine); }

  hint() {
    return this.mayChange ? "Click two players and they change places, in the table or on the pitch."
      : `${esc(this.team.name)} have a manager of their own.`;
  }

  go() { return { label: "Kick off", does: () => this.kickOff() }; }

  async kickOff() {
    if (await this.match.do("kick_off")) this.day.open();
  }

  // -- the stage ----------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = `
      <div class="panel ${this.side}">${this.lineUp.html()}</div>
      ${this.pitchHtml(this.side, this.mayChange)}
      <div class="column">${this.mayChange ? this.tacticsPanel() : ""}${this.otherPanel()}${this.venue()}</div>
      ${this.pitchHtml(OTHER[this.side], false, "wide-only")}`;
    this.lineUp.watch(root);
  }

  pitchHtml(side, mayChange, extra = "") {
    const team = this.match.state[side], names = sheetNames([...team.lineup, ...team.bench]);
    return teamOnPitch(side, position => {
      const man = team.lineup.find(player => player.position === position);
      return man && {
        name: names[man.name], value: fitAt(man, position), condition: man.condition,
        classes: this.lineUp.chosen === man.id ? "selected" : "",
        data: mayChange ? `data-do="choose-man" data-player="${man.id}" data-position="${position}"` : 'tabindex="-1"',
      };
    }, extra);
  }

  tacticsPanel() {
    const { plan } = this.team, tabs = PLANS.map(([key, label]) => [key, key === "changes" && plan.length ? `${label} (${plan.length})` : label]);
    return `<div class="panel tactics ${this.side}"><header>${smallTabs("show-plans", tabs, this.plans)}<span class="note">${this.plans === "tactics" ? "▲ pays against them" : "they come on by themselves"}</span></header>
      ${this.plans === "tactics" ? tacticsHtml(this.team, this.scouting.of(this.side)) : planHtml(this.team)}</div>`;
  }

  otherPanel() {
    const body = { report: () => reportHtml(this.scouting.of(this.side), this.theirs), team: () => this.theirTeam(), lines: () => this.lineByLine(), forecast: () => this.forecast.html() }[this.panel];
    return `<div class="panel their-panel ${OTHER[this.side]}"><header>${crest(this.theirs, 20)}${smallTabs("show-panel", PANELS, this.panel)}</header>${body()}</div>`;
  }

  theirTeam() {
    const { lineup } = this.theirs, names = sheetNames(lineup);
    const half = men => `<div class="players">${men.map(man => `<div>${shirt(numberOf(man.position))}<span class="name">${esc(names[man.name])}</span>
      <span class="number right">${Math.round(fitAt(man, man.position))}</span></div>`).join("")}${men.length < 8 ? "<div></div>" : ""}</div>`;
    return `<div class="body halves">${half(lineup.slice(0, 8))}${half(lineup.slice(8))}</div>`;
  }

  lineByLine() {
    const { home, away } = this.match.state;
    const strength = (team, numbers) => Math.round(average(team.lineup.filter(man => numbers.includes(numberOf(man.position))).map(man => fitAt(man, man.position))));
    const everyone = UNITS.flatMap(([, numbers]) => numbers);
    return versus([...UNITS, ["Starting XV", everyone]].map(([label, numbers]) => [label, strength(home, numbers), strength(away, numbers)]));
  }

  venue() {
    const { occasion, match: { state } } = this.day;
    const about = [state.home_advantage_for ? `${state.home_advantage_for} at home` : "Neutral ground", WEATHER[state.weather],
      state.decide_winner ? "extra time if it is level" : "", `referee ${state.referee}`];
    return `<div class="venue"><div>${this.day.title("").picture}<p><b>${esc(occasion.name)}</b>${esc(about.filter(Boolean).join(", "))}</p>
      ${this.mayChange ? "" : `<p>${tacticsInWords(this.team.tactics)}</p>`}</div>${photoCredit()}</div>`;
  }
}
