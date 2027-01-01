/** Picking a squad: the players left, the team on the pitch, what it is worth right. */

import { get, post } from "../core/api.js";
import { readJson, saveFile } from "../core/files.js";
import { $, esc } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { BENCH_SIZE, POSITIONS, eraOf, fitAt, surname } from "../core/rugby.js";
import { drawFrame } from "../core/shell.js";
import { working } from "../core/window.js";
import { aboutButton } from "../components/about.js";
import { tableIn } from "../components/pages.js";
import { gradeOfFit } from "../components/player_parts.js";
import { SourcePicker } from "./source_picker.js";
import { squadPanelHtml } from "./squad_panel.js";
import { squadOnPitch } from "./squad_parts.js";
import { aboutSource, playersOf, withFits } from "./sources.js";
import { Squad } from "./squad.js";

// On a wide window the table says how good somebody is everywhere, by the number of a shirt.
const EVERYWHERE = [["PR", 1], ["HK", 2], ["LK", 4], ["FL", 6], ["N8", 8], ["SH", 9], ["FH", 10], ["CE", 12], ["WG", 11], ["FB", 15]];

export class SquadScreen {
  id = "squad";

  /**
   * `frame`: the shell's parts of the screen. `next`: {label, does}, the button. `side`: whose colours.
   * `source`: where the first players come from, `kinds`: where others may come from; or `pool`: these and no others.
   * `about`: the words behind the title.
   */
  constructor(squad, { frame, next, side = "home", source, kinds, pool = null, about = "" }) {
    Object.assign(this, frame, { squad, next, side, about, pool: pool || [], isFixed: Boolean(pool), search: "", place: squad.free ?? POSITIONS[0] });
    this.picker = source && new SourcePicker(source, chosen => this.load(chosen), { kinds });
    this.does = {
      ...frame.does, ...this.picker?.does,
      search: value => { this.search = value; this.drawPool(); },
      place: ({ position, seat }) => this.choosePlace(position || +seat),
      "place-list": ({ value }) => this.choosePlace(value === "reserves" ? BENCH_SIZE + Math.min(squad.reserves.length, squad.travelling - 1) : Math.min(squad.bench.length, BENCH_SIZE - 1)),
      pick: ({ player }) => this.pick([...squad.bench, ...squad.reserves, ...this.pool].find(({ id }) => id === +player)),
      drop: () => this.changed(() => squad.drop(squad.at(this.place)), this.place),
      captain: () => this.changed(() => { squad.captain = squad.at(this.place); }, this.place),
      "team-name": value => { squad.name = value; },
      fill: () => working("Picking the best of them", async () => { await squad.fillFrom(this.pool); this.changed(() => {}); }),
      clear: () => this.changed(() => squad.clear()),
      "save-team": () => working("Saving the team", () => this.save()),
      "load-team": (_, field) => working("Loading the team", () => this.open(field)),
    };
  }

  // -- the bar -------------------------------------------------------------------------------

  title() { return { picture: crest(this.squad.code || this.squad.name, 32), name: "Pick your squad", about: this.about }; }

  hint() { return "Click a shirt, then a player. The next empty shirt comes by itself."; }

  go() {
    const { missing, name } = this.squad;
    const off = missing.length ? `Pick ${missing.length} more for the starting XV, or let “Fill the rest” do it.` : !name.trim() ? "Give your team a name." : "";
    return { label: this.next.label, does: () => this.goOn(), off };
  }

  /** Whoever goes along to a competition without having been chosen is the assistant's choice. */
  async goOn() {
    const { squad, pool } = this, ready = squad.travelling && !squad.isFull ? working("Your assistant names the others", () => squad.fillFrom(pool).then(() => true)) : true;
    if (await ready) this.next.does();
  }

  // -- what can be done ------------------------------------------------------------------------

  async load(source) {
    const { words, name } = await aboutSource(source);
    this.words = `${name} ${words}`;
    this.pool = await working("Getting the players", () => playersOf(source)) || [];
    if (this.root?.isConnected) this.draw(this.root);
  }

  choosePlace(place) {
    this.place = this.squad.nearest(place);
    this.drawTeam();
    this.drawPool();
  }

  pick(player) { if (player) this.changed(() => this.squad.pick(this.place, player)); }

  /** Something about the squad is different now. `place`: where to go on, or the next free one. */
  changed(change, place) {
    change();
    const { squad } = this;
    this.place = squad.nearest(place ?? squad.free ?? this.place);
    drawFrame();
    this.drawTeam();
    this.drawPool();
  }

  async save() {
    const { name, code } = this.squad;
    const { team_id: id } = await post("/api/team", { name, code, ...this.squad.ids() });
    saveFile(`${name.replace(/[^\w-]+/g, "_") || "team"}.json`, JSON.stringify(await get(`/api/team/${id}/export`), null, 2));
  }

  async open(field) {
    const loaded = await post("/api/team/import", await readJson(field));
    const { name, slots, bench, captain } = Squad.from({ ...loaded, pool: await withFits(loaded.pool) });
    this.changed(() => Object.assign(this.squad, { slots, bench, captain, name: this.isFixed ? this.squad.name : name }));
  }

  // -- the stage --------------------------------------------------------------------------------

  draw(root) {
    this.root = root;
    this.started ||= this.picker?.choose();  // draws again when the players are there
    root.innerHTML = `
      <div class="panel pool"><header id="pool-head"></header>
        <div class="filters">${this.picker?.html() || ""}<input data-input="search" placeholder="Search a name" value="${esc(this.search)}" aria-label="Search a name"></div>
        <div class="pages" id="pool-table"></div></div>
      <div id="squad-pitch"></div>
      <div class="panel your-team ${this.side}" id="your-team"></div>`;
    this.table = tableIn(root, "#pool-table", { columns: "var(--pool)", head: this.tableHead(), rows: [], row: player => this.row(player) });
    this.drawTeam();
    this.drawPool();
  }

  get position() { return typeof this.place === "number" ? null : this.place; }
  get placeName() { return this.position || (this.place < BENCH_SIZE ? `Bench, shirt ${16 + this.place}` : `Reserve ${this.place - BENCH_SIZE + 1}`); }

  /** How good he is in the shirt that is open now, or in the one he likes best. */
  here(player) { return this.position ? fitAt(player, this.position) : player.natural_fit; }

  drawPool() {
    const { squad, place } = this, man = squad.at(place), search = this.search.trim().toLowerCase();
    // Somebody from the bench can take a shirt in the starting XV, and a reserve a seat on the bench.
    const waiting = this.position ? [...squad.bench, ...squad.reserves] : place < BENCH_SIZE ? squad.reserves : [], names = new Set(waiting.map(({ name }) => name));
    const taken = new Set(squad.everybody.filter(man => !waiting.includes(man)).map(({ name }) => name)), seen = new Set();
    const best = [...waiting, ...this.pool.filter(({ name }) => !names.has(name))].filter(({ name }) => !taken.has(name) && name.toLowerCase().includes(search))
      .sort((one, other) => this.here(other) - this.here(one))
      .filter(({ name }) => !seen.has(name) && seen.add(name));  // one person from two seasons counts once
    $("#pool-head").innerHTML = `<b>${this.placeName}</b>
      ${man ? `<button class="button small" data-do="drop">Take ${esc(surname(man.name))} off</button>${squad.captain === man || !this.position ? "" : '<button class="button small" data-do="captain">Make him captain</button>'}` : '<span class="muted">best first</span>'}
      <span class="note">${best.length} players</span>`;
    this.table.rows = best;
    this.table.empty = search ? "Nobody left who goes by that name." : "Everybody has a place in the squad already.";
    this.table.goTo(0);
  }

  tableHead() {
    return `<span>Player</span><span>Best position</span><span>Season</span>${EVERYWHERE.map(([label]) => `<span class="everywhere">${label}</span>`).join("")}<span class="right">Here</span><span class="right">Best</span><span></span>`;
  }

  row(player) {
    const everywhere = EVERYWHERE.map(([, number]) => {
      const fit = Math.round(fitAt(player, POSITIONS[number - 1]));
      return `<span class="number everywhere" style="color:${fit >= 50 ? `var(--grade-${gradeOfFit(fit)})` : "var(--line-strong)"}">${fit}</span>`;
    });
    const { bench, reserves } = this.squad, seat = bench.indexOf(player), now = seat >= 0 ? `${16 + seat}, on the bench` : reserves.includes(player) ? "a reserve" : "";
    return `<div class="player" data-do="pick" data-player="${player.id}"><span class="name">${esc(player.name)}${now && `<small>${now}</small>`}</span><span class="position">${player.natural_position}</span>
      <span class="season">${esc(player.club ? `${player.club} ${eraOf(player)}` : eraOf(player))}</span>${everywhere.join("")}
      <span class="number right"><b>${Math.round(this.here(player))}</b></span><span class="number right muted">${Math.round(player.natural_fit)}</span>${aboutButton(player)}</div>`;
  }

  drawTeam() {
    $("#squad-pitch").innerHTML = squadOnPitch(this.side, this.squad, { active: this.place });
    $("#your-team").innerHTML = squadPanelHtml(this.squad, this.place, this.isFixed);
  }
}
