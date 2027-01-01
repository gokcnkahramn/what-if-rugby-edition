/**
 * Draft Cup: a squad out of five players for every place, a crest, and four matches that all
 * have to be won, each against a stronger side. The server knows how it stands, see draft_cup.py.
 */

import { get, post } from "../core/api.js";
import { putOnTheShelf } from "../core/cabinet.js";
import { recall } from "../core/keep.js";
import { anyTeams } from "../core/pictures.js";
import { POSITIONS } from "../core/rugby.js";
import { show } from "../core/shell.js";
import { working } from "../core/window.js";
import { MatchClient } from "../match/client.js";
import { MatchDay } from "../match/match_day.js";
import { savedGames } from "../saved/saved_games.js";
import { withFits } from "../squad/sources.js";
import { Squad } from "../squad/squad.js";
import { CandidatesScreen } from "./candidates_screen.js";
import { CrestScreen } from "./crest_screen.js";
import { SeriesScreen } from "./series_screen.js";

const ADDRESS = "/api/draft_cup", CRESTS_OFFERED = 5, MATCHES = 4;
const STEPS = [["draft", "Draft"], ["crest", "Crest"], ["series", "The cup"]];

/** `players`: fifteen in the order of their shirts, then the bench. */
async function squadOf({ players, captain, ...about }) {
  const squad = new Squad(about), known = await withFits(players);
  known.slice(0, 15).forEach((man, i) => { squad.slots[POSITIONS[i]] = man; });
  squad.bench = known.slice(15);
  squad.captain = known.find(({ name }) => name === captain) || null;
  return squad;
}

class DraftCup {
  match = null;  // the one that is being played

  // -- the steps -------------------------------------------------------------------------------

  get step() { return !this.state.done ? "draft" : this.state.cup ? "series" : "crest"; }

  frame(tab) {
    return {
      mode: "cup", tab, tabs: () => STEPS.map(([step, label]) => [step, label, step !== this.step]), openTab: () => {},
      // The one that is left stays with the saved games.
      aside: () => this.isOver ? "" : '<button class="button" data-do="another">Another cup</button>',
      does: { another: () => this.again() },
    };
  }

  open() {
    const { step } = this;
    if (step === "draft") return show(this.candidates ||= new CandidatesScreen({ frame: this.frame(step), cup: this, take: id => this.pick(id) }));
    if (step === "crest") return show(this.crests ||= new CrestScreen({ frame: this.frame(step), squad: this.squad, offered: anyTeams(CRESTS_OFFERED), choose: code => this.meetTheRivals(code) }));
    return this.openSeries();
  }

  openSeries(frame = this.match ? this.matchDay().frame("series") : this.frame("series")) {
    show(new SeriesScreen({ frame, cup: this }));
  }

  /** What the server says becomes what the screens show. */
  async take(state) {
    this.squad = await squadOf({ players: state.roster_so_far });
    this.teams = state.cup && await Promise.all(state.cup.teams.map(squadOf));
    this.state = state;
  }

  /** One of the commands of api_draft_cup.py. */
  async send(words, command, body) {
    if (this.sending) return false;  // two quick clicks are one
    this.sending = true;
    const state = await working(words, () => post(`${ADDRESS}/${this.state.id}/${command}`, body));
    this.sending = false;
    if (state) await this.take(state);
    return Boolean(state);
  }

  // -- the draft ----------------------------------------------------------------------------------

  async pick(id) {
    if (!await this.send("One moment", "pick", { player_id: id })) return;
    if (this.step === "draft") this.candidates.changed();
    else this.open();
  }

  async meetTheRivals(crest) {
    if (await this.send("The rivals pick their squads", "rivals", { crests: [crest, ...anyTeams(MATCHES, [crest])] })) this.open();
  }

  // -- the series -------------------------------------------------------------------------------------

  /** [[ours, theirs], ...] */
  get results() { return this.state.cup?.results || []; }
  get matches() { return this.state.cup.matches; }
  get wins() { return this.results.filter(([ours, theirs]) => ours > theirs).length; }
  get isWon() { return this.wins === MATCHES; }
  get isOver() { return this.isWon || this.results.length > this.wins; }
  /** 1 to 4. */
  get number() { return Math.min(this.results.length + 1, MATCHES); }
  /** Was the next match left in the middle of it? */
  get isOn() { return Boolean(this.match || this.state.cup?.match); }

  async play() {
    this.match ||= await working("The teams are getting ready", async () =>
      new MatchClient(await post(`${ADDRESS}/${this.state.id}/match`, { engine: recall("engine", "old") })));
    if (this.match) this.matchDay().open();
  }

  matchDay() {
    const { number, match } = this;
    if (this.day?.match === match) return this.day;
    return this.day = new MatchDay(match, {
      mode: "cup", tabs: [["series", "The cup", () => this.openSeries()]],
      occasion: {
        name: "Draft Cup", stage: `match ${number} of ${MATCHES}`, competition: "draft_cup", ground: this.state.cup.venue.slug,
        trophy: number === MATCHES ? "draft_cup" : null, cupFor: "home", champions: "Draft Cup winners",
      },
      ended: report => { this.counting = this.ended(report); },
      next: { label: "The cup", does: async () => { await this.counting; this.openSeries(); } },
    });
  }

  async ended({ score }) {
    if (!await this.send("One moment", "full_time")) return;
    this.match = null;
    if (this.isWon) putOnTheShelf("draft_cup", { year: String(new Date().getFullYear()), scoreline: `${this.teams[0].name} ${score.home}-${score.away} Rivals ${this.results.length}`, team: this.teams[0].name });
  }

  async again() {
    running = await begin() || running;
    return running?.open();
  }
}

let running = null;

async function find(id) {
  const found = new DraftCup();
  await found.take(await get(`${ADDRESS}/${id}`));
  return found;
}

/** The one somebody was in the middle of, if there is one. */
async function findTheLast() {
  const last = (await savedGames("cup")).find(({ finished }) => !finished);
  return last ? find(last.id) : null;
}

async function begin() {
  const { ready } = await get(`${ADDRESS}/warm_status`), fresh = new DraftCup();
  await working(ready ? "Getting the players" : "Getting every player of the game. The first time after an update that takes a few minutes",
    async () => fresh.take(await post(`${ADDRESS}/start`)));
  return fresh.state ? fresh : null;
}

export const cup = {
  async open() {
    running ||= await working("Looking for your cup", findTheLast) || await begin();
    return running?.open();
  },
  async goOn(id, intoTheMatch) {
    if (running?.state.id !== id) running = await working("Getting your cup", () => find(id));
    return intoTheMatch ? running?.play() : running?.open();
  },
};
