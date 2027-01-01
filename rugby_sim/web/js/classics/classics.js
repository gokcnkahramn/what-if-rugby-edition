/** Classic Matches: a real match of the past once more, and stars for doing what the real team did, or didn't. */

import { get, post } from "../core/api.js";
import { recall } from "../core/keep.js";
import { logoOf, stadiumFor } from "../core/pictures.js";
import { drawAgain, show } from "../core/shell.js";
import { askFirst, working } from "../core/window.js";
import { MatchClient } from "../match/client.js";
import { MatchDay } from "../match/match_day.js";
import { Squad } from "../squad/squad.js";
import { SquadScreen } from "../squad/squad_screen.js";
import { withFits } from "../squad/sources.js";
import { BrowseScreen } from "./browse_screen.js";
import { VerdictScreen } from "./verdict_screen.js";

const ADDRESS = "/api/classic_matches";
/** [tournament, name, its logo] */
const GROUPS = [["rwc", "Rugby World Cup", "world_cup"], ["six_nations", "Six Nations", "six_nations"], ["rugby_championship", "Rugby Championship", "rugby_championship"]];
const IS_FINAL = /World Cup Final$/;

class Classics {
  constructor() {
    this.tab = GROUPS[0][0];
    this.places = {};  // where somebody is in each group
    this.browser = new BrowseScreen({ classics: this, play: match => this.choose(match), frame: this.frame() });
  }

  async load() {
    const { mode, tournaments } = await get(ADDRESS);
    this.tournaments = tournaments;
    this.mostStars = +mode;
  }

  // -- all the matches -----------------------------------------------------------------------

  frame() {
    return { mode: "classics", tabs: () => GROUPS.map(([id, name]) => [id, name]), openTab: id => { this.tab = id; drawAgain(); }, hint: () => "Turn the wheel, drag, or press the arrow keys. After the last one the first one comes again." };
  }

  get group() { return this.tournaments[this.tab]; }
  get all() { return Object.values(this.tournaments).flat(); }
  get at() { return this.places[this.tab] ??= Math.floor(Math.random() * this.group.length); }
  set at(index) { this.places[this.tab] = index; }

  logoOf({ tournament, year }) { return logoOf(GROUPS.find(([id]) => id === tournament)[2], year); }

  groundOf({ venue }) { return stadiumFor(venue); }

  async setMostStars(mode) {
    if (await working("One moment", () => post(`${ADDRESS}/settings`, { mode }))) this.mostStars = +mode;
    drawAgain();
  }

  reset() {
    askFirst("Give back every star you have earned?", "Give them back", () => working("One moment", async () => {
      await post(`${ADDRESS}/reset_progress`, {});
      await this.load();
      drawAgain();
    }));
  }

  // -- one of them ---------------------------------------------------------------------------------

  async choose(match) {
    const setup = await working("Getting the real players", () => post(`${ADDRESS}/${match.id}/start`, {}));
    if (!setup) return;
    const { focus, auto, weather } = setup, squad = new Squad(focus);
    show(new SquadScreen(squad, {
      side: match.focus_team, pool: await withFits(focus.pool), about: `${match.display_name}, against ${auto.name}`,
      frame: { mode: "classics", tab: "squad", tabs: () => [["matches", "Classic Matches"], ["squad", "Your squad"]], openTab: () => show(this.browser) },
      next: { label: "To the match", does: () => this.play(match, squad, auto.team_id, weather.real_conditions) },
    }));
  }

  async play(match, squad, theirs, weather) {
    const yours = match.focus_team, client = await working("The teams are getting ready", async () => {
      const ours = await squad.register();
      return MatchClient.start({
        home_team_id: yours === "home" ? ours : theirs, away_team_id: yours === "home" ? theirs : ours, managed_sides: [yours], weather,
        engine: recall("engine", "old"), decide_winner: match.must_have_winner, home_advantage_for: match.home_advantage_for,
        page: { mode: "classics", classic: match.id },
      });
    });
    if (client) this.matchDay(client, match).open();
  }

  matchDay(client, match) {
    const verdict = (score, frame) => new VerdictScreen({ match, score, frame, logo: this.logoOf(match), more: () => show(this.browser), again: () => this.choose(match) });
    return new MatchDay(client, {
      mode: "classics",
      occasion: {
        name: match.display_name, competition: this.logoOf(match), ground: this.groundOf(match), words: `The real score was ${match.real_score}.`,
        ...(IS_FINAL.test(match.display_name) ? { trophy: "world_cup", champions: "world champions" } : {}),
      },
      ended: ({ score }) => {
        this.verdict = verdict([score.home, score.away], { mode: "classics" });
        this.counting = post(`${ADDRESS}/${match.id}/complete`, { match_session_id: client.id });
      },
      next: { label: "The verdict", does: async () => {
        const says = await working("Counting the stars", () => this.counting);
        if (!says) return;
        await this.load();
        show(this.verdict);
        this.verdict.says(says);
      } },
    });
  }
}

let shown = null;

async function find() {
  if (shown) return shown;
  const found = new Classics();
  await found.load();
  return shown = found;
}

export const classics = {
  async open() {
    const found = await working("Getting the matches", find);
    if (found) show(found.browser);
  },
  async goOnMatch(client, { classic }) {
    const found = await working("Getting the matches", find), match = found?.all.find(({ id }) => id === classic);
    if (!match) return;
    found.tab = match.tournament;
    found.at = found.group.indexOf(match);
    found.matchDay(client, match).open();
  },
};
