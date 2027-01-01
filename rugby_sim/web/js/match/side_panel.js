/** Right of the pitch: the commentary, the numbers of both teams and the forecast. */

import { $ } from "../core/html.js";
import { smallTabs } from "../components/choice.js";
import { boxScore } from "../components/versus.js";
import { Commentary } from "./commentary.js";
import { Forecast } from "./forecast.js";

const TABS = [["words", "Commentary"], ["numbers", "Stats"], ["forecast", "Forecast"]];

export class SidePanel {
  constructor(match) {
    this.match = match;
    this.tab = "words";
    this.commentary = new Commentary(name => match.sideOf(name));
    this.forecast = new Forecast(match, () => this.show());
    this.does = { "words-tab": ({ value }) => { this.tab = value; this.draw(this.root); }, ...this.forecast.does };
  }

  /** A wide window has room for the commentary and the numbers at the same time. */
  draw(root) {
    this.root = root;
    const panel = (key, body) => `<div class="panel ${this.tab === key ? "open" : ""}" data-panel="${key}"><header><b>${TABS.find(([k]) => k === key)[1]}</b>${smallTabs("words-tab", TABS, this.tab)}</header>${body}</div>`;
    root.innerHTML = panel("words", '<div class="told"></div>') + panel("numbers", '<div class="fills" data-numbers></div>') + panel("forecast", '<div class="fills" data-forecast></div>');
    this.commentary.draw($(".told", root));
    this.show();
  }

  show() {
    if (!this.root) return;
    const { state, events } = this.match;
    this.commentary.tell(events, state.view === "moments");
    $("[data-numbers]", this.root).innerHTML = boxScore(state.stats, this.match.goals);
    $("[data-forecast]", this.root).innerHTML = this.forecast.html();
  }

  showLine(index) {
    if (this.tab !== "words") {
      this.tab = "words";
      this.draw(this.root);
    }
    this.commentary.goTo(index);
  }
}
