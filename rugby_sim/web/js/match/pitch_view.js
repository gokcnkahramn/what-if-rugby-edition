/** What the pitch looks like on both engines: thirty men, a ball, one name and one sentence. */

import { $, $$, esc } from "../core/html.js";
import { numberOf, sheetNames } from "../core/rugby.js";
import { at, wholePitch } from "../components/pitch.js";
import { shirt } from "../components/player_parts.js";
import { minuteText } from "./clock.js";

const SIDES = ["home", "away"];
const NUMBERS = Array.from({ length: 15 }, (_, i) => i + 1);

export class PitchView {
  constructor(match) { this.match = match; }

  draw(root) {
    this.root = root;
    root.innerHTML = `${wholePitch()}${SIDES.flatMap(side => NUMBERS.map(number =>
      `<div class="on-pitch ${side}" data-man="${side}${number}">${shirt(number)}</div>`)).join("")}
      <div class="ball"></div><div class="telling"></div>`;
    this.men = Object.fromEntries($$(".on-pitch", root).map(man => [man.dataset.man, man]));
    this.ball = $(".ball", root);
  }

  /** How long a move takes to be drawn. 0: everything is somewhere else at once. */
  moveIn(seconds) { this.root.style.setProperty("--moves", `${seconds}s`); }

  put(element, [x, y]) { element.style.cssText = at(x, y); }

  /** Nobody stands on the pitch who is in the sin bin, sent off or hurt. */
  hideWhoIsOff(state) {
    for (const side of SIDES) {
      for (const man of state[side].lineup) this.men[side + numberOf(man.position)].hidden = Boolean(man.off || man.card);
    }
  }

  /** The one man whose name is shown. */
  point(who, name) {
    if (this.pointed && this.pointed !== this.men[who]) {
      this.pointed.classList.remove("key");
      $("span", this.pointed)?.remove();
    }
    this.pointed = this.men[who];
    if (!this.pointed) return;
    this.pointed.classList.add("key");
    const label = $("span", this.pointed) || this.pointed.appendChild(document.createElement("span"));
    if (label.textContent !== name) label.textContent = name;
  }

  /** The name as it is on the team sheet, and where he plays. */
  find(playerName) {
    for (const side of SIDES) {
      const { lineup, bench } = this.match.state[side], man = lineup.find(({ name }) => name === playerName);
      if (man) return { who: side + numberOf(man.position), name: sheetNames([...lineup, ...bench])[man.name] };
    }
    return null;
  }

  /** The sentence at the lower edge. */
  say(minute, side, text, big = false) {
    const html = `<i></i><b>${minuteText(minute)}</b><span>${esc(text)}</span>`, telling = $(".telling", this.root);
    if (telling.dataset.said === html) return;
    telling.dataset.said = html;
    telling.className = `telling ${side || ""} ${big ? "scored" : ""}`;
    telling.innerHTML = html;
  }
}
