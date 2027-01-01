/** The draft of the Draft Cup: five players for each of the 23 places, and one of them stays. */

import { $, esc } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { POSITIONS, eraOf } from "../core/rugby.js";
import { drawFrame } from "../core/shell.js";
import { fit, shirt } from "../components/player_parts.js";
import { squadOnPitch, whole } from "../squad/squad_parts.js";

/** [name, the first and the last of their numbers] */
const PARTS = [["Forwards", 1, 8], ["Backs", 9, 15], ["Bench", 16, 23]];
const ROWS = 8;

export class CandidatesScreen {
  id = "candidates";

  /** `cup`: the state of the draft, see cup.js. `take(player)`. */
  constructor({ frame, cup, take }) {
    Object.assign(this, frame, { cup });
    this.does = { ...frame.does, take: ({ player }) => take(+player) };
  }

  /** The number of the shirt that is given away now. */
  get number() { return this.cup.state.slot_index + 1; }
  get place() { return POSITIONS[this.number - 1] || `Bench, shirt ${this.number}`; }

  title() { return { name: "Draft Cup", about: "a squad out of five players for every place" }; }
  middle() { return `<span class="team"><b>${this.place}</b></span><span class="points"><span class="clock">${this.number} of ${this.cup.state.total_slots}</span></span>`; }
  hint() { return "You see how good somebody is once he is in your squad."; }

  draw(root) {
    root.innerHTML = '<div id="squad-pitch"></div><div class="column"><div class="offered" id="offered"></div><div class="panel" id="squad-so-far"></div></div>';
    this.drawAll();
  }

  /** After a pick. */
  changed() { drawFrame(); this.drawAll(); }

  drawAll() {
    if (!$("#offered")) return;
    const { state, squad } = this.cup;
    $("#squad-pitch").innerHTML = squadOnPitch("home", squad, { active: POSITIONS[this.number - 1] });
    $("#offered").innerHTML = state.options.map(player => `<button class="candidate home" data-do="take" data-player="${player.id}">
      ${shirt(this.number)}<b>${esc(player.name)}</b><span>${esc(player.club || player.nation)}</span><span>${esc(eraOf(player))}</span><em>${player.positions.join(", ")}</em></button>`).join("");
    $("#squad-so-far").innerHTML = `<header><b>Your squad so far</b><span class="note">starting XV ${whole(squad.strength())}</span></header><div class="three">${PARTS.map(part => this.part(...part)).join("")}</div>`;
  }

  part(name, first, last) {
    const row = i => {
      const number = first + i, man = this.cup.state.roster_so_far[number - 1];
      if (number > last) return "<p></p>";
      return `<p class="${number === this.number ? "now" : ""}"><span class="number">${number}</span>${man ? `${crest(man.crest_code, 20)}<b title="${esc(man.name)}">${esc(man.name)}</b>${fit(this.worth(number, man))}` : ""}</p>`;
    };
    return `<div class="picks"><h3>${name}</h3>${Array.from({ length: ROWS }, (_, i) => row(i)).join("")}</div>`;
  }

  /** In the shirt he has got. */
  worth(number, man) { return this.cup.squad.at(POSITIONS[number - 1] ?? number - 16)?.fits?.[number - 1] ?? man.natural_fit; }
}
