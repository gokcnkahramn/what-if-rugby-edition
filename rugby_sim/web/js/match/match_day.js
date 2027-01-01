/**
 * A match from the line-ups to the report. It is the same three screens in every mode and on
 * both engines; what comes before and after them is up to the mode.
 */

import { esc } from "../core/html.js";
import { competitionLogo, crest, groundFor, showStadium, trophy } from "../core/pictures.js";
import { show } from "../core/shell.js";
import { tell, working } from "../core/window.js";
import { dress } from "../components/kit.js";
import { LiveScreen } from "./live.js";
import { PreMatchScreen } from "./pre_match.js";
import { ReportScreen } from "./report.js";

export class MatchDay {
  /**
   * `mode`: the entry of the menu.
   * `occasion`: {name, stage, competition, ground, trophy}. `competition` is the code of its
   *   logo and boards, `trophy` the id of what is won with this match.
   * `tabs`: [[key, label, open], ...] of the mode itself, a table for example.
   * `ended(report)`: called once, as soon as the match is over.
   * `next`: {label, does(report)}, what the button does after the report.
   */
  constructor(match, { mode, occasion, tabs = [], ended = () => {}, next }) {
    Object.assign(this, { match, mode, occasion, ownTabs: tabs, ended, next, report: null });
  }

  /** Shows the match as far as it has got. */
  open() {
    const { state } = this.match;
    dress(state.home, state.away);
    this.ground = showStadium(this.ground || this.occasion.ground || groundFor(state.home, state.away, state.home_advantage_for));
    if (state.finished) return this.showReport();
    if (state.begins_again && !state.kicked_off) tell("The game has been updated since you left this match, so it begins again.");
    return show(state.kicked_off ? new LiveScreen(this) : new PreMatchScreen(this));
  }

  async showReport() {
    if (!this.report) {
      this.report = await working("Writing the report", () => this.match.report());
      if (!this.report) return;
      this.ended(this.report);
    }
    show(new ReportScreen(this.report, { ...this.frame("report"), occasion: this.occasion, go: () => ({ label: this.next.label, does: () => this.next.does(this.report) }) }));
  }

  // -- what the three screens have in common ----------------------------------------------

  /** The shell's part of a screen. `part`: "line-up", "match" or "report". */
  frame(part) {
    return { mode: this.mode, tab: part, tabs: () => this.tabs(), openTab: tab => this.openTab(tab) };
  }

  tabs() {
    const { kicked_off, finished } = this.match.state;
    return [
      ["line-up", "Line-up", kicked_off], ["match", "Match", !kicked_off], ["report", "Report", !finished],
      ...this.ownTabs.map(([key, label]) => [key, label]),
    ];
  }

  openTab(tab) {
    const own = this.ownTabs.find(([key]) => key === tab);
    if (own) return own[2]();
    if (tab === "report") return this.showReport();
    return tab === "match" ? show(new LiveScreen(this)) : this.open();
  }

  title(name) {
    const { competition, name: event, stage } = this.occasion;
    return { picture: competition ? competitionLogo(competition, 32) : "", name, about: [event, stage].filter(Boolean).join(", ") };
  }

  /** The two teams in the bar. `between`: HTML, the score or a "v". */
  scoreboard(between, extras = { home: "", away: "" }, wrap = html => html) {
    const { home, away } = this.match.state;
    const team = (side, one) => wrap(`<span class="team">${crest(one)}<b>${esc(one.name)}</b>${extras[side]}</span>`, side);
    return `${team("home", home)}${between}${team("away", away)}`;
  }

  prize(extra) { return this.occasion.trophy ? trophy(this.occasion.trophy, extra) : ""; }
}
