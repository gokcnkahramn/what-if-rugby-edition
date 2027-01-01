/** Taking turns: who is left on the left, your best team so far on the pitch, both squads on the right. */

import { $, esc } from "../core/html.js";
import { eraOf, fitAt, shortPosition } from "../core/rugby.js";
import { drawFrame } from "../core/shell.js";
import { tableIn } from "../components/pages.js";
import { fit } from "../components/player_parts.js";
import { squadOnPitch } from "../squad/squad_parts.js";

export class PickScreen {
  id = "draft-pick";

  /**
   * `draft`: the state of the draft, see draft.js. `take(player)`. `best`: a Squad, the best team out of
   * those you have. `ratings`: "shown" or "hidden", for those who want to go by the names.
   */
  constructor({ frame, draft, take }) {
    Object.assign(this, frame, { draft, take, search: "", place: null });
    this.does = {
      ...frame.does,
      search: value => { this.search = value; this.drawPool(); },
      place: ({ position }) => { this.place = position === this.place ? null : position; this.drawPool(); this.drawTeam(); },
      pick: ({ player }) => this.take(+player),
    };
  }

  title() { return { name: "Draft", about: this.draft.isYourTurn ? "your turn" : "the computer picks" }; }
  middle() { return `<span class="muted">You</span><span class="points"><span>${this.draft.yours.length}</span><span class="clock">of ${this.draft.each}</span><span>${this.draft.theirs.length}</span></span><span class="muted">The computer</span>`; }
  hint() { return "Click a player to pick him. Click a shirt to see who is best in it."; }

  // -- the stage ----------------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = `
      <div class="panel pool"><header id="pool-head"></header>
        <div class="filters"><input data-input="search" placeholder="Search a name" value="${esc(this.search)}" aria-label="Search a name"></div>
        <div class="pages" id="pool-table"></div></div>
      <div id="squad-pitch"></div>
      <div class="panel two-squads" id="two-squads"></div>`;
    this.table = tableIn(root, "#pool-table", { columns: "var(--pool)", rows: [], row: player => this.row(player), head: "", empty: "Nobody left who goes by that name." });
    this.drawPool();
    this.drawTeam();
  }

  /** After a pick. */
  changed() {
    drawFrame();
    this.drawPool(this.table?.page);
    this.drawTeam();
  }

  worth(player) { return this.place ? fitAt(player, this.place) : player.natural_fit; }
  get shows() { return this.draft.ratings === "shown"; }

  drawPool(page = 0) {
    if (!$("#pool-head")) return;
    const search = this.search.trim().toLowerCase();
    const rows = this.draft.left.filter(({ name }) => name.toLowerCase().includes(search)).sort((one, other) => this.worth(other) - this.worth(one));
    $("#pool-head").innerHTML = `<b>${this.place || "Everybody who is left"}</b><span class="muted">best first</span>
      ${this.place ? `<button class="button small" data-do="place" data-position="${this.place}">Every position</button>` : ""}<span class="note">${rows.length} players</span>`;
    this.table.head = `<span>Player</span><span>Best position</span><span>From</span><span class="right">${this.shows ? (this.place ? "Here" : "Best") : ""}</span>`;
    this.table.rows = rows;
    this.table.goTo(page);
  }

  row(player) {
    return `<div class="player" data-do="pick" data-player="${player.id}"><span class="name">${esc(player.name)}</span><span class="position">${player.natural_position}</span>
      <span class="season">${esc(player.club || player.nation)} ${esc(eraOf(player))}</span>${this.shows ? fit(this.worth(player)) : "<span></span>"}</div>`;
  }

  drawTeam() {
    if (!$("#squad-pitch")) return;
    const { best, yours, theirs } = this.draft;
    $("#squad-pitch").innerHTML = squadOnPitch("home", best, { active: this.place, shows: this.shows });
    const column = (title, players) => `<div class="picks"><h3>${title}</h3>${Array.from({ length: this.draft.each }, (_, i) => players[i]
      ? `<p><span class="number">${i + 1}</span><b title="${esc(players[i].name)}, ${players[i].natural_position}">${esc(players[i].name)}</b><span>${shortPosition(players[i].natural_position)}</span>${this.shows ? fit(players[i].natural_fit) : ""}</p>`
      : `<p><span class="number">${i + 1}</span></p>`).join("")}</div>`;
    $("#two-squads").innerHTML = `<div class="two">${column("You", yours)}${column("The computer", theirs)}</div>`;
  }
}
