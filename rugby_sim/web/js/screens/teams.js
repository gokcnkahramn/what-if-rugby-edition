/** Who plays whom, where, and who manages them: the first step of a single match. */

import { $, esc } from "../core/html.js";
import { crest, groundFor, photoCredit, showStadium } from "../core/pictures.js";
import { UNITS, fitAt, numberOf, sheetNames } from "../core/rugby.js";
import { drawFrame } from "../core/shell.js";
import { working } from "../core/window.js";
import { segments } from "../components/choice.js";
import { dress } from "../components/kit.js";
import { shirt } from "../components/player_parts.js";
import { SourcePicker } from "../squad/source_picker.js";
import { Squad } from "../squad/squad.js";
import { lineBars } from "../squad/squad_parts.js";
import { aboutSource, playersOf } from "../squad/sources.js";

const SIDES = [["home", "Home side"], ["away", "Visitors"]];
const ALWAYS_DRY = "It never rains on the Spatial Engine";
const MANAGERS = [["you", "You"], ["computer", "The computer"]];
const BEST_SHOWN = 6;

/** [setting, label, options, what the chosen one means] */
const SETTINGS = [
  ["engine", "Engine", [["old", "Old Engine"], ["spatial", "Spatial Engine"]], { old: "Phase by phase, both teams in formation", spatial: "Every player moves by himself" }],
  ["ground", "Played", [["home", "At home"], ["neutral", "Neutral ground"]], { home: "The crowd is behind the home side", neutral: "Nobody has an advantage" }],
  ["weather", "Weather", [["dry", "Dry"], ["wet", "Rain"], ["windy", "Wind"]], { dry: "Nothing gets in the way", wet: "More dropped balls, fewer tries", windy: "Less clear who wins the ball" }],
  ["level", "If it is level", [["draw", "Draw"], ["extra_time", "Extra time"]], { draw: "It stays a draw after 80 minutes", extra_time: "Until somebody wins" }],
];

export class TeamsScreen {
  id = "teams";

  /**
   * `plan`: {home, away: sources; managed: {home, away}; engine, ground, weather, level, seed}.
   * It is changed here. `changed(side)`: the team of that side is another one. `words`: {name,
   * about}, for the bar.
   */
  constructor(plan, { frame, words, next, changed = () => {} }) {
    Object.assign(this, frame, { plan, words, next, changed, best: {}, about: {} });
    this.pickers = Object.fromEntries(SIDES.map(([side]) => [side, new SourcePicker(plan[side], source => this.load(side, source), { name: side })]));
    this.does = {
      ...this.pickers.home.does, ...this.pickers.away.does,
      manager: ({ value }, button) => { plan.managed[button.closest("[data-side]").dataset.side] = value; this.drawSides(); drawFrame(); },
      seed: value => { plan.seed = value; },
      "change-ends": () => this.changeEnds(),
      ...Object.fromEntries(SETTINGS.map(([setting]) => [setting, ({ value }) => { plan[setting] = value; this.drawSettings(); }])),
      ground: ({ value }) => { plan.ground = value; this.wear(); },  // another stadium
    };
  }

  title() { return this.words; }
  go() { return { label: this.next.label, does: this.next.does, off: this.isReady ? "" : "Getting the players" }; }
  get isReady() { return SIDES.every(([side]) => this.best[side]); }

  /** A new team for one side. */
  async load(side, source) {
    this.plan[side] = source;
    this.best[side] = null;
    this.changed(side);
    this.about[side] = await aboutSource(source);
    this.drawSides();
    drawFrame();
    const best = new Squad(this.about[side]), players = await working("Getting the players", () => playersOf(source));
    if (!players || this.plan[side] !== source) return;  // something else was chosen meanwhile
    await working("Picking the best of them", () => best.fillFrom(players));
    this.best[side] = best;
    this.wear();
    this.drawSides();
    drawFrame();
  }

  async changeEnds() {
    const { plan, pickers, best, about } = this;
    for (const pair of [plan, plan.managed, best, about]) [pair.home, pair.away] = [pair.away, pair.home];
    for (const [side] of SIDES) await pickers[side].choose(plan[side]);
  }

  wear() {
    const [home, away] = SIDES.map(([side]) => this.about[side]?.code || this.about[side]?.name);
    dress(home, away);
    this.ground = showStadium(groundFor(home, away, this.plan.ground === "home" && home));
    this.drawSettings();
  }

  // -- the stage -------------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = `<div class="panel one-team home" data-side="home"></div><div class="column" id="settings"></div><div class="panel one-team away" data-side="away"></div>`;
    this.drawSettings();
    this.drawSides();
    this.started ||= SIDES.map(([side]) => this.pickers[side].choose());
    if (this.isReady) this.wear();
  }

  drawSides() {
    for (const [side, label] of SIDES) {
      const card = $(`#teams [data-side="${side}"]`);
      if (card) card.innerHTML = this.cardHtml(side, label);
    }
  }

  cardHtml(side, label) {
    const { name = "", code, words = "" } = this.about[side] || {}, squad = this.best[side];
    return `<header><b>${label}</b><button class="button small" data-do="${side}-any">Surprise me</button></header>
      <div class="team-name">${crest(code || name, 92)}<p><b>${esc(name)}</b><span>${esc(words)}</span></p>${shirt(10)}</div>
      <div class="fields">${this.pickers[side].html()}</div>
      <div class="field-row"><span>Manager</span>${segments("manager", MANAGERS, this.plan.managed[side])}</div>
      ${squad ? this.strengths(squad) : '<p class="empty">Getting the players</p>'}`;
  }

  strengths(squad) {
    const names = sheetNames(squad.everybody), starters = Object.entries(squad.slots).sort(([p1, a], [p2, b]) => fitAt(b, p2) - fitAt(a, p1));
    return `${lineBars(squad, [["Starting XV", undefined], ...UNITS])}
      <div class="best-men">${starters.slice(0, BEST_SHOWN).map(([position, man]) => `<span title="${esc(man.name)}, ${position}">${shirt(numberOf(position))}<b>${esc(names[man.name])}</b><em class="number">${Math.round(fitAt(man, position))}</em></span>`).join("")}</div>`;
  }

  settingHtml([setting, label, options, means]) {
    const { plan } = this, isDry = setting === "weather" && plan.engine === "spatial", chosen = isDry ? "dry" : plan[setting];
    const shown = isDry ? options.map(([value, name]) => [value, name, value === chosen ? "" : ALWAYS_DRY]) : options;
    return `<div class="choice"><span><b>${label}</b><small>${isDry ? ALWAYS_DRY : means[chosen]}</small></span>${segments(setting, shown, chosen)}</div>`;
  }

  drawSettings() {
    const { plan } = this, element = $("#settings");
    if (!element) return;
    element.innerHTML = `<div class="photo"><div><p><b>${esc(this.about.home?.name || "")}</b>v<b>${esc(this.about.away?.name || "")}</b></p></div>${photoCredit()}</div>
      <div class="panel settings"><header><b>The match</b><button class="button small" data-do="change-ends">Change ends</button></header><div class="body">
        ${SETTINGS.map(setting => this.settingHtml(setting)).join("")}
        <label class="choice"><span><b>Match number</b><small>The same number gives the same match again</small></span>
          <input class="pick" data-input="seed" inputmode="numeric" placeholder="Any" value="${esc(plan.seed ?? "")}"></label></div></div>`;
  }
}

