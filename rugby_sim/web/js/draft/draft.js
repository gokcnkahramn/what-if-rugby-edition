/** Draft: a pool, a coin, 23 picks each in turn, three rounds of protecting and poaching, and the match between the two squads. */

import { get, post } from "../core/api.js";
import { keep, recall } from "../core/keep.js";
import { drawAgain, show } from "../core/shell.js";
import { closeWindow, openWindow, working } from "../core/window.js";
import { segments } from "../components/choice.js";
import { MatchClient } from "../match/client.js";
import { MatchDay } from "../match/match_day.js";
import { deleteGame, savedGames } from "../saved/saved_games.js";
import { Squad } from "../squad/squad.js";
import { SquadScreen } from "../squad/squad_screen.js";
import { withFits } from "../squad/sources.js";
import { PickScreen } from "./pick_screen.js";
import { PoolScreen } from "./pool_screen.js";
import { ProtectScreen } from "./protect_screen.js";

const ADDRESS = "/api/draft", EACH = 23;
const STEPS = [["pool", "Pool"], ["drafting", "Draft"], ["protect", "Protect"], ["done", "Squad"]];
const RATINGS = [["shown", "Ratings shown"], ["hidden", "Ratings hidden"]];

class Draft {
  constructor() {
    this.each = EACH;
    this.ratings = recall("draft_ratings", "shown");
    this.best = new Squad({ name: "Your draft XV" });
    this.poolScreen = new PoolScreen({ frame: this.frame("pool"), each: EACH, start: (ids, seed) => this.start(ids, seed) });
  }

  // -- the steps ------------------------------------------------------------------------------------

  frame(tab) {
    return {
      mode: "draft", tab, tabs: () => STEPS.map(([step, label]) => [step, label, step !== this.step]), openTab: () => {},
      aside: () => this.aside(),
      does: {
        ratings: ({ value }) => { this.ratings = value; keep("draft_ratings", value); drawAgain(); },
        another: () => { running = new Draft(); running.open(); },
      },
    };
  }

  /** The draft that is left stays with the saved games. */
  aside() {
    const ratings = ["drafting", "protect"].includes(this.step) ? segments("ratings", RATINGS, this.ratings) : "";
    return this.state ? `${ratings}<button class="button" data-do="another">Another draft</button>` : "";
  }

  get step() { return this.state?.phase || "pool"; }

  open() {
    const { step } = this;
    if (step === "pool") return show(this.poolScreen);
    if (step === "drafting") return show(this.pickScreen ||= new PickScreen({ frame: this.frame("drafting"), draft: this, take: id => this.pick(id) }));
    if (step === "protect") return show(this.protectScreen ||= new ProtectScreen({ frame: this.frame("protect"), draft: this, play: chosen => this.protect(chosen) }));
    return this.openSquad();
  }

  // -- the draft itself --------------------------------------------------------------------------------

  async start(playerIds, seed) {
    const state = await working("Flipping the coin", () => post(`${ADDRESS}/start`, { player_ids: playerIds, seed }));
    if (!state) return;
    await this.take(state);
    const youStart = state.first_picker === "human";
    this.open();
    openWindow(`<h2>${youStart ? "You pick first" : "The computer picks first"}</h2><p>${this.left.length} players are in the pool, each side picks ${EACH} of them.</p>
      <div class="choices one"><button data-do="begin" data-key="1"><kbd>1</kbd><b>Begin</b></button></div>`, {
      closed: () => this.begin(), does: { begin: () => { closeWindow(); this.begin(); } },
    });
  }

  /** The computer waits for a sign before its first pick. */
  begin() { return this.isYourTurn ? undefined : this.send("pick", {}); }

  pick(id) { return this.isYourTurn && this.send("pick", { player_id: id }); }

  protect({ protect, poach }) { return this.send("protect_round", { protect_id: protect, poach_id: poach }); }

  async send(command, body) {
    if (this.sending) return;  // two quick clicks are one pick
    this.sending = true;
    const state = await working("One moment", () => post(`${ADDRESS}/${this.state.id}/${command}`, body));
    this.sending = false;
    if (!state) return;
    const { step } = this;
    await this.take(state);
    if (step !== this.step) return this.open();
    (step === "drafting" ? this.pickScreen : this.protectScreen).changed();
  }

  /** What the server says becomes what the screens show. */
  async take(state) {
    this.state = state;
    [this.left, this.yours, this.theirs] = await Promise.all([state.remaining_pool, state.human_roster, state.ai_roster].map(withFits));
    this.best.clear();
    if (this.yours.length) await this.best.fillFrom(this.yours);
  }

  get isYourTurn() { return this.state.turn === "human"; }
  get round() { return Math.min(this.state.protect_round, this.rounds - 1); }
  get rounds() { return this.state.protect_rounds_total; }
  get safe() { return [...this.state.protected_human, ...this.state.protected_ai]; }
  get told() { return this.state.log; }

  // -- the squad and the match -------------------------------------------------------------------------------

  async openSquad() {
    this.theirTeam ||= await working("The computer picks its team", () => post(`${ADDRESS}/${this.state.id}/finalize_ai`));
    if (!this.theirTeam) return;
    this.squadScreen ||= new SquadScreen(this.best, { frame: this.frame("done"), pool: this.yours, about: `from the ${this.yours.length} players you have`, next: { label: "To the match", does: () => this.play() } });
    show(this.squadScreen);
  }

  async play() {
    const occasion = { name: "Draft match", competition: "hof" };
    const match = await working("The teams are getting ready", async () => MatchClient.start({
      home_team_id: await this.best.register(), away_team_id: this.theirTeam.team_id, engine: recall("engine", "old"), managed_sides: ["home"],
      page: { mode: "draft", occasion, draft: this.state.id },
    }));
    if (match) matchDay(match, { occasion, draft: this.state.id }).open();
  }
}

/** `draft`: the id of the one that made the two squads. It is over with this match. */
const matchDay = (match, { occasion, draft: id }) => new MatchDay(match, {
  mode: "draft", occasion, ended: () => { deleteGame(id); }, next: { label: "New draft", does: () => { running = new Draft(); running.open(); } },
});

let running = null;

/** One that was saved, or a new one. */
async function find(id) {
  const found = new Draft();
  if (id) await found.take(await get(`${ADDRESS}/${id}`));
  return found;
}

export const draft = {
  async open() {
    running ||= await working("Looking for your draft", async () => find((await savedGames("draft"))[0]?.id));
    return running?.open();
  },
  async goOn(id) {
    if (running?.state?.id !== id) running = await working("Getting your draft", () => find(id));
    return running?.open();
  },
  goOnMatch: (match, page) => matchDay(match, page).open(),
};
