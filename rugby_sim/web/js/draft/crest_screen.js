/** The squad is there, now it needs a crest. It wears the shirts that go with it. */

import { esc } from "../core/html.js";
import { crest, nameOfCode } from "../core/pictures.js";
import { drawAgain } from "../core/shell.js";
import { dress, shirtOf } from "../components/kit.js";
import { lineBars, squadOnPitch } from "../squad/squad_parts.js";

export class CrestScreen {
  id = "crests";

  /** `offered`: codes of teams. `choose(code)`. */
  constructor({ frame, squad, offered, choose }) {
    Object.assign(this, frame, { squad, offered, choose, chosen: null });
    this.does = { ...frame.does, crest: ({ code }) => { this.chosen = code; dress(code, null); drawAgain(); } };
  }

  title() { return { picture: this.chosen ? crest(this.chosen, 32) : "", name: "Pick your crest", about: "your squad wears its shirts" }; }
  go() { return { label: "Meet the rivals", does: () => this.choose(this.chosen), off: this.chosen ? "" : "Pick a crest first." }; }

  draw(root) {
    root.innerHTML = `<div id="squad-pitch">${squadOnPitch("home", this.squad)}</div>
      <div class="column"><div class="crest-choices">${this.offered.map(code => `
        <button class="crest-choice" data-do="crest" data-code="${code}" aria-pressed="${code === this.chosen}">${crest(code, 132)}${shirtOf(code)}<b>${esc(nameOfCode(code))}</b></button>`).join("")}</div>
        <div class="panel home"><header><b>Your squad</b></header>${lineBars(this.squad)}</div></div>`;
  }
}
