/** Whom the two sides draft from: any number of squads, put together into one pool. */

import { $, esc, plural } from "../core/html.js";
import { competitionLogo, crest } from "../core/pictures.js";
import { drawFrame } from "../core/shell.js";
import { tell, working } from "../core/window.js";
import { onPage, pager, turnWithTheWheel } from "../components/pages.js";
import { SourcePicker } from "../squad/source_picker.js";
import { KINDS, aboutSource, playersOf } from "../squad/sources.js";
import { READY_POOLS } from "./ready_pools.js";

const SQUADS_A_PAGE = 24;
const same = (one, other) => JSON.stringify(one) === JSON.stringify(other);

export class PoolScreen {
  id = "draft-pool";

  /** `each`: how many players a side picks. `start(player ids, seed)`. */
  constructor({ frame, each, start }) {
    Object.assign(this, frame, { each, start, squads: [], page: 0, seed: "" });
    this.picker = new SourcePicker({ kind: "nation", team: "NZL" }, () => this.drawPicker());
    this.does = {
      ...this.picker.does,
      add: () => this.add([this.picker.source]),
      ready: ({ pool }) => this.add(READY_POOLS[pool][3], true),
      remove: ({ squad }) => { this.squads.splice(+squad, 1); this.changed(); },
      clear: () => { this.squads = []; this.changed(); },
      seed: value => { this.seed = value; },
      "squads-page": ({ page }) => this.goTo(+page),
    };
  }

  /** Everybody once, also somebody who is in two of the squads. */
  get people() { return new Map(this.squads.flatMap(({ players }) => players).map(player => [player.name, player])); }
  get needed() { return 2 * this.each; }

  title() { return { name: "Draft", about: "take turns with the computer to pick two squads" }; }
  hint() { return "The coin decides who picks first."; }
  go() {
    const missing = this.needed - this.people.size;
    return { label: "Flip the coin", does: () => this.start([...this.people.values()].map(({ id }) => id), parseInt(this.seed, 10) || null),
      off: missing > 0 ? `Two squads of ${this.each} need ${plural(missing, "player")} more in the pool.` : "" };
  }

  /** `instead`: of everything that is in the pool. */
  async add(sources, instead = false) {
    if (instead) this.squads = [];
    const fresh = sources.filter(source => !this.squads.some(squad => same(squad.source, source)));
    if (!fresh.length) return tell("That squad is in the pool already.");
    await working(fresh.length > 1 ? "Getting the squads" : "Getting the squad", async () => {
      const squads = await Promise.all(fresh.map(async source => ({ source, ...await aboutSource(source), players: await playersOf(source) })));
      this.squads.push(...squads);
    });
    this.page = Infinity;
    return this.changed();
  }

  changed() {
    drawFrame();
    this.drawSquads();
  }

  goTo(page) { this.page = page; this.drawSquads(); }

  // -- the stage --------------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = `
      <div class="column">
        <div class="panel"><header><b>Add a squad</b><button class="button small" data-do="source-any">Surprise me</button></header>
          <div class="fields" id="pool-picker"></div>
          <div class="field-row"><input class="pick" data-input="seed" inputmode="numeric" placeholder="Draft number: any" title="The same number gives the same coin" value="${esc(this.seed)}"><button class="button" data-do="add">Add to the pool</button></div></div>
        <div class="ready-pools">${READY_POOLS.map(([name, about, logo], i) =>
          `<button class="tile" data-do="ready" data-pool="${i}">${competitionLogo(logo, 52)}<span><b>${name}</b>${about}</span></button>`).join("")}</div>
      </div>
      <div class="panel" id="pool-squads"></div>`;
    this.started ||= this.picker.choose();
    this.drawPicker();
    this.drawSquads();
    turnWithTheWheel($("#pool-squads", root), by => this.goTo(this.page + by));
  }

  drawPicker() { if ($("#pool-picker")) $("#pool-picker").innerHTML = this.picker.html(); }

  drawSquads() {
    const element = $("#pool-squads"), { rows, page, pages } = onPage(this.squads, this.page, SQUADS_A_PAGE);
    this.page = page;
    if (!element) return;
    const card = ({ source, name, code, words, players }, i) => `<div class="squad-card">${crest(code || name, 40)}<p><b>${esc(name)}</b><span>${esc(words)}, ${plural(players.length, "player")}</span></p>
      <button class="button small" data-do="remove" data-squad="${i + page * SQUADS_A_PAGE}" aria-label="Remove ${esc(name)} ${esc(words)}" title="${esc(KINDS[source.kind].label)}">Remove</button></div>`;
    element.innerHTML = `<header><b>The pool</b><span class="note">${plural(this.people.size, "player")}, ${this.needed} are needed</span><button class="button small" data-do="clear" ${this.squads.length ? "" : "disabled"}>Clear</button></header>
      ${rows.length ? `<div class="squad-cards">${rows.map(card).join("")}</div>${pager("squads-page", page, pages)}` : '<p class="empty">Nobody yet. Start with one of the ready pools, or add squads one by one: countries and clubs of any season, World Cup squads, Dream Teams and legends.</p>'}`;
  }
}
