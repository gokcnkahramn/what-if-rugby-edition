/** Three rounds after the draft: each side keeps one of its own for good and may take one of the other's. */

import { $, esc } from "../core/html.js";
import { eraOf } from "../core/rugby.js";
import { drawFrame } from "../core/shell.js";
import { fit, shirt, tag } from "../components/player_parts.js";

const ROWS = 23;

export class ProtectScreen {
  id = "draft-protect";

  /** `draft`: as in the PickScreen. `play({protect, poach})`: this round, by the players' ids. */
  constructor({ frame, draft, play }) {
    Object.assign(this, frame, { draft, play, chosen: { protect: null, poach: null } });
    const choose = what => ({ player }) => { this.chosen[what] = this.chosen[what] === +player ? null : +player; drawFrame(); this.drawLists(); };
    this.does = { ...frame.does, protect: choose("protect"), poach: choose("poach") };
  }

  title() { return { name: "Protect and poach", about: `round ${this.draft.round + 1} of ${this.draft.rounds}` }; }
  hint() { return "Left the one you keep, right the one you want. Whoever is protected can't be taken any more."; }

  go() {
    return { label: `Play round ${this.draft.round + 1}`, off: this.chosen.protect ? "" : "Protect one of your players.",
      does: () => { const chosen = this.chosen; this.chosen = { protect: null, poach: null }; this.play(chosen); } };
  }

  changed() { drawFrame(); this.drawLists(); }

  draw(root) {
    root.innerHTML = '<div class="panel home" id="own-players"></div><div class="panel story" id="protect-story"></div><div class="panel away" id="their-players"></div>';
    this.drawLists();
  }

  drawLists() {
    const { yours, theirs, safe, told } = this.draft;
    $("#own-players").innerHTML = this.list("Your players", "protect", yours, safe);
    $("#their-players").innerHTML = this.list("The computer's players", "poach", theirs, safe);
    const nameOf = (players, id) => esc(players.find(player => player.id === id)?.name || "nobody yet");
    $("#protect-story").innerHTML = `<header><b>Round ${this.draft.round + 1}</b></header><div class="body">
      <p>You keep<b>${nameOf(yours, this.chosen.protect)}</b></p><p>You take<b>${nameOf(theirs, this.chosen.poach)}</b></p>
      <h3>So far</h3>${told.slice(-9).map(line => `<p class="line">${esc(line)}</p>`).join("")}</div>`;
  }

  list(title, what, players, safe) {
    const shows = this.draft.ratings === "shown", rows = [...players].sort((one, other) => other.natural_fit - one.natural_fit);
    const row = player => {
      const kept = safe.includes(player.id), chosen = this.chosen[what] === player.id;
      return `<div class="player ${chosen ? "selected" : ""} ${kept ? "cannot" : ""}" ${kept ? "" : `data-do="${what}" data-player="${player.id}"`}>
        ${shirt("")}<span class="name">${esc(player.name)}</span><span class="position">${player.natural_position}</span><span class="season">${esc(eraOf(player))}</span>
        <span>${kept ? tag("Safe", "Protected: nobody can take him") : ""}</span>${shows ? fit(player.natural_fit) : "<span></span>"}</div>`;
    };
    return `<header><b>${title}</b><span class="note">${players.length} players</span></header>
      <div class="players">${rows.map(row).join("")}${"<div></div>".repeat(Math.max(0, ROWS - rows.length))}</div>`;
  }
}
