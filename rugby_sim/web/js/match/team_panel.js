/** A team during the match: who is on the field and how he plays, the bench, the tactics. */

import { esc } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { CAN_PLAY_THERE, fitAt, numberOf, sheetNames, shortPosition } from "../core/rugby.js";
import { aboutButton, openProfile } from "../components/about.js";
import { smallTabs } from "../components/choice.js";
import { card, condition, form, mood, rating, shirt } from "../components/player_parts.js";
import { tacticsActions, tacticsHtml } from "../components/tactics.js";
import { planActions, planHtml } from "./plan.js";
import { Scouting } from "./scouting.js";

const TABS = [["team", "Team"], ["tactics", "Tactics"], ["changes", "Changes"]];

export class TeamPanel {
  /** `changed()`: draw the screen again. */
  constructor(match, changed) {
    this.match = match;
    this.changed = changed;
    this.side = match.state.managed_sides[0] || "home";
    this.tab = "team";
    this.chosen = null;  // the first of two players who change places: his id
    this.scouting = new Scouting(match, () => this.root?.isConnected && this.draw());
    this.does = {
      "team-side": ({ value }) => { this.side = value; this.chosen = null; this.draw(); },
      "team-tab": ({ value }) => { this.tab = value; this.draw(); },
      "choose-man": ({ player }) => this.choose(+player),
      about: ({ player }) => openProfile(+player, this.factsAbout(+player)),
      ...planActions(() => this.team, changes => this.match.do("plan", { side: this.side, changes })),
      ...tacticsActions((axis, value) =>
        this.match.do("tactics", { side: this.side, tactics: { ...this.team.tactics, [axis]: value } })),
    };
  }

  get team() { return this.match.state[this.side]; }
  get mayChange() {
    const { finished, simulating } = this.match.state;
    return this.match.manages(this.side) && !finished && !simulating;
  }

  // -- a replacement or a change of positions ------------------------------------------------

  choose(id) {
    if (!this.mayChange) return;
    const { lineup, bench } = this.team, first = this.chosen;
    this.chosen = first === id ? null : id;
    if (first === null || first === id) return this.draw();
    const onField = [first, id].map(one => lineup.find(man => man.id === one)), waits = bench.find(man => man.id === first || man.id === id);
    if (onField[0] && onField[1]) return this.send("swap", { position: onField[0].position, other: onField[1].position });
    const comesOff = onField[0] || onField[1];
    if (!comesOff || !waits) return this.draw();
    return this.send("substitute", { position: comesOff.position, player_id: waits.id });
  }

  send(command, body) {
    this.chosen = null;
    this.match.do(command, { side: this.side, ...body });
  }

  // -- the panel ----------------------------------------------------------------------------

  draw() {
    const { managed_sides, home, away } = this.match.state;
    const sides = [["home", home], ["away", away]].map(([side, team]) =>
      `<button class="crest-button" data-do="team-side" data-value="${side}" aria-pressed="${side === this.side}" title="${esc(team.name)}">${crest(team, 20)}</button>`).join("");
    const tabs = managed_sides.includes(this.side) ? smallTabs("team-tab", TABS, this.tab) : "";
    const html = `<header>${sides}<b>${esc(this.team.name)}</b>${tabs}</header>${tabs ? this.tabHtml() : this.playersHtml()}`;
    if (html === this.drawn && this.drawnIn === this.root) return;  // a <select> that is open stays open
    this.root.className = `panel my-team ${this.side}`;
    this.root.innerHTML = html;
    Object.assign(this, { drawn: html, drawnIn: this.root });
  }

  tabHtml() {
    if (this.tab === "tactics") return `<div class="tactics">${tacticsHtml(this.team, this.scouting.of(this.side))}</div>`;
    return this.tab === "changes" ? planHtml(this.team) : this.playersHtml();
  }

  factsAbout(id) {
    const man = [...this.team.lineup, ...this.team.bench].find(one => one.id === id);
    return man ? [...(man.rating == null ? [] : [[rating(man.rating), "Match rating"]]), [Math.round(man.condition), "Condition"], [form(man.form), "Form"], [mood(man.mood), "Mood"]] : [];
  }

  playersHtml() {
    const { lineup, bench, subs_used } = this.team, names = sheetNames([...lineup, ...bench]);
    const chosen = lineup.find(({ id }) => id === this.chosen), left = this.match.state.max_substitutions - subs_used;
    return `<div class="players">
      ${lineup.map(man => this.onTheField(man, names)).join("")}
      <div class="divider"><span></span><span>Bench, ${subs_used} of ${this.match.state.max_substitutions} used</span></div>
      ${bench.map(man => this.onTheBench(man, names, chosen, left)).join("")}
      ${"<div></div>".repeat(Math.max(0, 8 - bench.length))}</div>`;
  }

  onTheField(man, names) {
    const state = man.off ? "off" : man.leaving ? "leaving" : "", mark = man.card ? card(man.card, man.back_in) : man.off ? '<span class="tag" title="He can\'t go on">off</span>' : "";
    return this.row(man, numberOf(man.position), names, `${state} ${man.id === this.chosen ? "selected" : ""}`, mark || rating(man.rating));
  }

  onTheBench(man, names, chosen, left) {
    const fits = chosen && fitAt(man, chosen.position) >= CAN_PLAY_THERE;
    const state = !left || (chosen && !fits) ? "cannot" : chosen ? "can-swap" : "";
    return this.row(man, man.shirt, names, `waits ${state} ${man.id === this.chosen ? "selected" : ""}`,
      `<span class="number right muted">${Math.round(chosen ? fitAt(man, chosen.position) : man.natural_fit)}</span>`);
  }

  row(man, number, names, classes, last) {
    return `<div class="player ${classes}" ${this.mayChange ? `data-do="choose-man" data-player="${man.id}"` : ""} title="${esc(man.name)}, ${man.position || man.natural_position}">
      ${shirt(number)}<span class="name">${esc(names[man.name])}</span><span class="position extra">${shortPosition(man.position || man.natural_position)}</span>
      ${condition(man.condition)}<span class="extra">${form(man.form)}</span><span class="extra">${mood(man.mood)}</span>${last}${aboutButton(man)}</div>`;
  }
}
