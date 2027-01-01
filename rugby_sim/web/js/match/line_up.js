/** The team sheet before a match: fifteen shirts, and under them the bench, the reserves or whoever can't play. */

import { esc, plural } from "../core/html.js";
import { CAN_PLAY_THERE, POSITIONS, fitAt, numberOf, shortPosition } from "../core/rugby.js";
import { aboutButton } from "../components/about.js";
import { smallTabs } from "../components/choice.js";
import { onPage, turnWithTheWheel } from "../components/pages.js";
import { condition, form, mood, shirt, tag } from "../components/player_parts.js";

const ROWS = 8;

const byShirt = (one, other) => POSITIONS.indexOf(one.natural_position) - POSITIONS.indexOf(other.natural_position) || other.natural_fit - one.natural_fit;

export class LineUp {
  below = "bench";  // or "reserves", or "absent"
  page = 0;
  chosen = null;  // the first of two players who change places: his id

  /** `team()`: the side as it is now. `send(command, body)`: tells the match. `changed()`: draw the screen again. */
  constructor({ team, mayChange, send, changed }) {
    Object.assign(this, { team, mayChange, send, changed });
    this.does = {
      "choose-man": ({ player }) => this.choose(+player),
      "show-below": ({ value }) => { this.below = value; this.page = 0; changed(); },
      "turn-below": ({ page }) => { this.page = +page; changed(); },
      "pick-for-me": () => this.tell("pick", {}),
    };
  }

  /** Somebody else's sheet is on the table now. */
  reset() { Object.assign(this, { below: "bench", page: 0, chosen: null }); }

  // -- two players change places ------------------------------------------------------------

  choose(id) {
    if (!this.mayChange()) return;
    const before = this.chosen;
    this.chosen = before === id ? null : id;
    if (before === null || before === id) return this.changed();
    const [first, second] = [before, id].map(one => this.find(one)), starter = [first, second].find(({ from }) => from === "lineup");
    if (first.from === second.from && !starter) return this.changed();  // now it is the second one who is chosen
    if (first.from === "lineup" && second.from === "lineup") return this.tell("swap", { position: first.man.position, other: second.man.position });
    if (starter) return this.tell("substitute", { position: starter.man.position, player_id: (starter === first ? second : first).man.id });
    const [seat, reserve] = first.from === "bench" ? [first, second] : [second, first];
    return this.tell("call_up", { instead_of: seat.man.id, player_id: reserve.man.id });
  }

  find(id) {
    for (const from of ["lineup", "bench", "reserves"]) {
      const man = this.team()[from].find(one => one.id === id);
      if (man) return { man, from };
    }
    return { man: null, from: null };
  }

  /** For his profile. */
  factsAbout(id) {
    const { man } = this.find(id);
    return man ? [[Math.round(man.condition), "Condition"], [form(man.form), "Form"], [mood(man.mood), "Mood"]] : [];
  }

  tell(command, body) {
    this.chosen = null;
    return this.send(command, body);
  }

  // -- the table --------------------------------------------------------------------------------

  html() {
    const { lineup } = this.team();
    return `<div class="players line-up">
      <div class="head"><span></span><span></span><span class="with-button">Player${this.mayChange() ? '<button class="text-button" data-do="pick-for-me" title="The best team on the day, as your assistant sees it">Assistant\'s pick</button>' : ""}</span><span class="right">Fit</span><span>Condition</span></div>
      ${lineup.map(man => this.row(man, numberOf(man.position))).join("")}
      ${this.belowHtml()}</div>`;
  }

  /** The wheel turns the pages of what is below. */
  watch(root) {
    turnWithTheWheel(root.querySelector(".line-up"), by => { this.page += by; this.changed(); });
  }

  belowHtml() {
    const { bench, reserves, absent } = this.team();
    const lists = [["bench", "Bench"], ...(reserves.length ? [["reserves", `Reserves ${reserves.length}`]] : []), ...(absent.length ? [["absent", `Out ${absent.length}`]] : [])];
    if (!lists.some(([key]) => key === this.below)) this.below = "bench";
    const men = this.below === "bench" ? bench.map(man => [man, man.shirt]) : this.inOrder(this.below === "absent" ? absent : reserves).map(man => [man, ""]);
    const { rows, page, pages } = onPage(men, this.page, ROWS), turn = (to, sign, off) => `<button class="text-button" data-do="turn-below" data-page="${to}" ${off ? "disabled" : ""} aria-label="${sign === "‹" ? "Back" : "Next"}">${sign}</button>`;
    this.page = page;
    return `<div class="divider">${smallTabs("show-below", lists, this.below)}${pages > 1 ? `<span class="small-pager">${turn(page - 1, "‹", page === 0)}<span class="number">${page + 1} of ${pages}</span>${turn(page + 1, "›", page === pages - 1)}</span>` : ""}</div>
      ${rows.map(([man, number]) => this.below === "absent" ? absentRow(man) : this.row(man, number)).join("")}${"<div></div>".repeat(ROWS - rows.length)}`;
  }

  /** Whoever suits the shirt that is chosen comes first. */
  inOrder(men) {
    const shirtFor = this.shirtFor();
    return [...men].sort(shirtFor ? (one, other) => fitAt(other, shirtFor) - fitAt(one, shirtFor) : byShirt);
  }

  /** The position somebody is looked for, if a starter is chosen. */
  shirtFor() { return this.chosen === null ? null : this.team().lineup.find(({ id }) => id === this.chosen)?.position; }

  row(man, number) {
    const { captain } = this.team(), waits = !man.position, shirtFor = waits && this.shirtFor(), fit = fitAt(man, man.position || shirtFor || man.natural_position);
    const state = [man.id === this.chosen ? "selected" : "", waits ? "waits" : "", shirtFor ? (fit >= CAN_PLAY_THERE ? "can-swap" : "cannot") : ""].join(" ");
    return `<div class="player ${state}" data-do="choose-man" data-player="${man.id}">
      ${number ? shirt(number) : "<span></span>"}<span class="position">${shortPosition(man.position || man.natural_position)}</span><span class="name">${esc(man.name)}</span>
      <span class="number right"><b>${Math.round(fit)}</b></span>
      ${condition(man.condition)}${form(man.form)}${mood(man.mood)}<span>${man.id === captain ? tag("C", "Captain") : ""}</span>${aboutButton(man)}</div>`;
  }
}

const absentRow = man => `<div class="cannot-play"><span></span><span class="position">${shortPosition(man.natural_position)}</span><span class="name">${esc(man.name)}</span>
  <span class="number right">${Math.round(man.natural_fit)}</span><span class="why">${man.reason === "suspension" ? "suspended" : "injured"}, ${plural(man.matches, "match", "matches")}</span>${aboutButton(man)}</div>`;
