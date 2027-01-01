/** Which tournament: every competition with its logo and its trophy, and the saved ones. */

import { $, esc } from "../core/html.js";
import { competitionLogo, logoOf, showStadium, trophy } from "../core/pictures.js";
import { drawFrame } from "../core/shell.js";
import { across } from "../components/team_cards.js";
import { drawSavedGames } from "../saved/saved_games.js";

const KINDS = [["nation", "National teams"], ["club", "Clubs"]];

export class CompetitionsScreen {
  id = "competitions";
  mode = "tournament";
  tab = "nation";

  /**
   * `competitions`: see editions.py. `saves`: see saved_games.js.
   * `own`: opens the one the user makes up. `choose(competition)`, `goOn(id)`, `remove(id)` do what they say.
   */
  constructor({ competitions, saves, own, choose, goOn, remove }) {
    Object.assign(this, { competitions, saves, own });
    this.does = {
      choose: ({ code }) => choose(competitions.find(competition => competition.code === code)),
      "go-on": ({ id }) => goOn(id),
      delete: ({ id }) => remove(id),
    };
  }

  title() { return { name: "Tournament", about: "round by round to the trophy, or watch the others" }; }
  tabs() { return [...KINDS, ["own", "Your own"], ...(this.saves.length ? [["saved", `Saved (${this.saves.length})`]] : [])]; }

  openTab(tab) {
    if (tab === "own") return this.own();
    this.tab = tab;
    drawFrame();
    this.draw($("#competitions"));
  }

  draw(root) {
    if (this.tab === "saved" && !this.saves.length) this.tab = "nation";
    if (!this.drawn) showStadium();
    this.drawn = true;
    if (this.tab === "saved") drawSavedGames(root, "Saved tournaments", "every match is saved by itself", this.saves);
    else root.innerHTML = this.competitionsHtml();
  }

  competitionsHtml() {
    const shown = this.competitions.filter(({ kind }) => kind === this.tab);
    return `<div class="competitions" style="--across:${across(shown.length)}">${shown.map(({ code, name, editions }) => `
      <button class="competition" data-do="choose" data-code="${code}">${trophy(code)}<span class="about">${competitionLogo(logoOf(code, editions[0].year), 54)}<b>${esc(name)}</b><span>${yearsOf(editions)}</span></span></button>`).join("")}</div>`;
  }
}

/** "2027, 2023 … 1995" */
function yearsOf(editions) {
  const years = editions.map(({ year }) => year);
  return years.length > 4 ? `${years[0]} back to ${years.at(-1)}` : years.join(", ");
}
