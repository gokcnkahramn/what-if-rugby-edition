/** How matches between these two line-ups end. It says nothing about the one that is on. */

import { esc, optionsHtml } from "../core/html.js";
import { openWindow, windowHead } from "../core/window.js";

/** So many are played, and how long that takes. A match on the Spatial Engine is a hundred times the work. */
const MATCHES = { old: [200, "a few seconds"], spatial: [32, "about half a minute"] }, PLAYERS_SHOWN = 4;

export class Forecast {
  /** `changed()` is called when there is something new to show. */
  constructor(match, changed) {
    Object.assign(this, { match, changed, result: null, running: false, problem: "", changes: 0 });
    this.does = { "run-forecast": () => this.run(), "show-distribution": () => this.openNumbers("points") };
  }

  get matches() { return MATCHES[this.match.state.engine]; }

  /** The line-ups, the tactics or the engine are different now. */
  forget() {
    this.result = null;
    this.changes++;
  }

  async run() {
    if (this.running) return;
    const { changes, matches: [matches] } = this;
    Object.assign(this, { running: true, problem: "" });
    this.changed();
    try {
      const result = await this.match.forecast(matches);
      if (changes === this.changes) this.result = result;
    } catch (problem) {
      this.problem = problem.message;
    }
    this.running = false;
    this.changed();
  }

  html() {
    const [matches, time] = this.matches;
    if (!this.result) {
      return `<div class="forecast"><p class="muted">Plays ${matches} matches between these two line-ups, from kick-off, and counts how they end. It takes ${time}.</p>
        <button class="button" data-do="run-forecast" ${this.running ? "disabled" : ""}>${this.running ? `Playing ${matches} matches` : "Make a forecast"}</button>
        ${this.problem ? `<p class="problem">${esc(this.problem)}</p>` : ""}</div>`;
    }
    const { home, away } = this.match.state, { home_win, draw, away_win } = this.result.outcome_pct;
    const best = this.result.player_of_the_match_distribution.slice(0, PLAYERS_SHOWN);
    return `<div class="forecast"><div class="chances">
        <div class="words"><span><b>${home_win}%</b>${esc(home.name)} win</span><span><b>${draw}%</b>Draw</span><span><b>${away_win}%</b>${esc(away.name)} win</span></div>
        <div class="bar-of-three"><i class="home" style="flex:${home_win}"></i><i style="flex:${draw}"></i><i class="away" style="flex:${away_win}"></i></div></div>
      <p class="muted">${matches} matches between these line-ups, from kick-off. It says nothing about how one of them goes on.</p>
      <dl><dt>Most often player of the match</dt>${best.map(({ name, pct }) => `<dd><span>${esc(name)}</span><span class="number">${pct}%</span></dd>`).join("")}</dl>
      <button class="button" data-do="show-distribution">Points and all other numbers</button></div>`;
  }

  /** How often each team ends up with how much of something. */
  openNumbers(shown) {
    const { home, away } = this.match.state, { score_distribution: points, team_stats_distribution: others, runs } = this.result;
    const all = { points: { [home.name]: points[home.name], [away.name]: points[away.name] } };
    for (const key of Object.keys(others[home.name] || {})) all[key] = { [home.name]: others[home.name][key], [away.name]: others[away.name][key] };
    const column = (side, name) => `<div class="${side}"><b>${esc(name)}</b>${(all[shown][name] || []).map(({ label, pct }) =>
      `<p><span>${esc(label)}</span><i style="--value:${pct}%"></i><span class="number right">${pct}%</span></p>`).join("")}</div>`;
    openWindow(`${windowHead("Forecast", `${runs} matches`)}
      <label class="window-row">How much of <select class="pick" data-change="choose-number">${optionsHtml(Object.keys(all).map(key => [key, inWords(key)]), shown)}</select></label>
      <div class="distribution">${column("home", home.name)}${column("away", away.name)}</div>`,
    { size: "wide", does: { "choose-number": value => this.openNumbers(value) } });
  }
}

const inWords = key => key.replace(/_/g, " ").replace(" pct", " %");
