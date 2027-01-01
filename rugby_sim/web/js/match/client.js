/** One match on the server: how it stands, and what can be done in it. */

import { get, post } from "../core/api.js";
import { tellProblem } from "../core/window.js";
import { kicksAtGoal } from "./event_kinds.js";

const ADDRESS = "/api/match_session";
const LOOK_EVERY_MS = { old: 300, spatial: 125 };

export class MatchClient {
  constructor(state) {
    this.state = state;
    this.events = state.events;
    this.changed = () => {};
    this.watching = false;
    this.asked = this.taken = 0;
  }

  /** `options`: home_team_id, away_team_id and what else the server's `start` knows. `page`, {mode, ...}, comes back with the saved game. */
  static async start(options) { return new MatchClient(await post(ADDRESS, options)); }

  static async find(id) { return new MatchClient(await get(`${ADDRESS}/${id}`)); }

  get id() { return this.state.id; }

  sideOf(teamName) { return teamName === this.state.away.name ? "away" : "home"; }

  /** The kicks at goal of both sides so far. */
  get goals() {
    const of = side => kicksAtGoal(this.events, side, name => this.sideOf(name));
    return { home: of("home"), away: of("away") };
  }

  manages(side) { return this.state.managed_sides.includes(side); }

  /** Does the clock run by itself? */
  get plays() {
    const { kicked_off, paused, finished, pending_penalty } = this.state;
    return kicked_off && !paused && !finished && !pending_penalty;
  }

  // -- watching ------------------------------------------------------------------------

  /** `changed(new lines)` is called after every look and every command. */
  watch(changed) {
    this.changed = changed;
    this.watching = true;
    this.lookAgain();
  }

  stopWatching() {
    this.watching = false;
    this.changed = () => {};
    clearTimeout(this.timer);
    if (this.plays) this.do("pause");
  }

  lookAgain() {
    clearTimeout(this.timer);
    if (this.watching && this.plays) this.timer = setTimeout(() => this.look(), LOOK_EVERY_MS[this.state.engine]);
  }

  look() { return this.answer(told => get(`${ADDRESS}/${this.id}?told=${told}`)); }

  /** One of the commands of `api_match_sessions.py`. True if it was possible. */
  do(command, body = {}) { return this.answer(told => post(`${ADDRESS}/${this.id}/${command}`, { ...body, told })); }

  async answer(ask) {
    const turn = ++this.asked;
    try {
      const state = await ask(this.events.length);
      if (turn > this.taken) {
        this.taken = turn;
        this.changed(this.take(state));
      }
      this.lookAgain();
      return true;
    } catch (problem) {
      tellProblem(problem);
      if (problem.status === 409) this.lookAgain();
      return false;
    }
  }

  /** Two answers may tell the same lines. */
  take(state) {
    const first = state.told - state.events.length;
    const news = state.events.slice(this.events.length - first);
    this.events = [...this.events, ...news];
    this.state = state;
    return news;
  }

  // -- the same match, seen otherwise -----------------------------------------------------

  report() { return get(`${ADDRESS}/${this.id}/report`); }

  /** What the manager of `side` should know about the other one. */
  scouting(side) { return get(`${ADDRESS}/${this.id}/scouting?side=${side}`); }

  /** How matches between these two line-ups end. */
  forecast(matches) { return post(`${ADDRESS}/${this.id}/forecast`, { n: matches }); }
}
