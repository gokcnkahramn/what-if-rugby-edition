/** The commentary, the newest line first, as many lines as there is room for. */

import { $$, esc } from "../core/html.js";
import { turnWithTheWheel } from "../components/pages.js";
import { minuteText } from "./clock.js";

const LINES_A_TURN = 6, DRAWN = 30;
const IMPORTANT = ["try", "goal", "missed", "yellow_card", "red_card", "injury", "period"];

export class Commentary {
  /** `sideOf(team name)`; `first`: "last" for a match that is on, "first" for one to read. */
  constructor(sideOf, first = "last") {
    Object.assign(this, { sideOf, first, lines: [], from: 0 });
  }

  draw(root) {
    this.root = root;
    turnWithTheWheel(root, by => { this.from += by * LINES_A_TURN; this.show(); });
    this.show();
  }

  tell(events, momentsOnly) {
    this.all = events;
    const shown = momentsOnly ? events.filter(({ moment }) => moment && moment !== "break") : events;
    this.lines = this.first === "last" ? [...shown].reverse() : shown;
    this.show();
  }

  /** The line with this index in the whole commentary comes to the top. */
  goTo(index) {
    this.from = this.lines.indexOf(this.all[index]);
    this.show();
  }

  show() {
    if (!this.root) return;
    this.from = Math.max(0, Math.min(this.from, this.lines.length - LINES_A_TURN));
    this.root.innerHTML = this.lines.slice(this.from, this.from + DRAWN).map(line => this.lineHtml(line)).join("");
    const end = this.root.getBoundingClientRect().bottom;
    for (const line of $$("article", this.root)) line.classList.toggle("beyond", line.getBoundingClientRect().bottom > end);
  }

  lineHtml({ minute, team, text, moment, score_home, score_away }) {
    const score = ["try", "goal"].includes(moment) ? `<b>${score_home}–${score_away}</b> ` : "";
    return `<article class="${team ? this.sideOf(team) : ""} ${IMPORTANT.includes(moment) ? "key" : ""}"><time>${minuteText(minute)}</time><i></i><p>${score}${esc(text)}</p></article>`;
  }
}
