/**
 * A competition that is being played: the overview between the matches, and every match of
 * the user's team in between. A tournament and a season add what is special about them.
 */

import { Problem, get, post } from "../core/api.js";
import { competitionLogo, groundFor, groundOf, hasCompetitionLogo, knowTeams, logoOf, showStadium, worldCupGround } from "../core/pictures.js";
import { show } from "../core/shell.js";
import { working } from "../core/window.js";
import { dress } from "../components/kit.js";
import { MatchClient } from "../match/client.js";
import { MatchDay } from "../match/match_day.js";
import { ReportScreen } from "../match/report.js";
import { HubScreen } from "./hub.js";

const FINALS = ["Final", "Grand Final"];

/** `asked`: get or post, for what plays matches. Something can go wrong after it has begun as well. */
export async function started(asked) {
  const state = await asked;
  if (state.status === "error") throw new Problem(state.error);
  return state;
}

export class Running {
  /** `mode`: the entry of the menu. `address`: where its endpoints are. `state`: what they answer. */
  constructor(mode, address, state, Hub = HubScreen) {
    Object.assign(this, { mode, address });
    this.hub = new Hub(this);
    this.take(state);
  }

  take(state) {
    this.state = state;
    this.client = this.ground = null;
    knowTeams(state.setup?.codes);
  }

  /** Where the server has this one. */
  get home() { return `${this.address}/${this.state.id}`; }

  // -- what the screens ask for ------------------------------------------------------------------

  /** The competition that is shown, see competition_json.py. */
  get now() { return this.state.now; }
  get myTeam() { return this.state.my_team; }
  get isOver() { return this.state.status === "finished"; }
  /** Is the next match one of the competition that is shown? */
  get isNow() { return true; }
  /** The match that waits for the user: {home, away, match}. */
  get fixture() { return this.state.status === "paused" ? this.state.fixture : null; }
  /** Of its logo, its boards and its trophy. */
  get code() { return this.state.code; }
  get logo() { return logoOf(this.code, this.state.year); }

  /** In a sentence. A name somebody has thought up himself has no article. */
  get called() { return `${this.code === "custom" ? "" : "the "}${this.now.name}`; }

  /** Is the competition that is shown over? */
  get isPlayed() { return this.isOver; }

  /** A competition without a final is won by whoever is on top of the table. */
  get winner() { return this.isPlayed ? this.now.champion || this.now.standings?.[0].team || null : null; }

  /** "Round 2 of 5". Matches of one round may have names of their own, the final and the one for the third place. */
  get stage() {
    const { fixture, now } = this;
    const tie = fixture && now.bracket.flatMap(({ matches }) => matches).find(({ match, home, away }) => !match && home === fixture.home && away === fixture.away);
    return tie?.stage || now.stage;
  }

  title() {
    return { picture: hasCompetitionLogo(this.logo) ? competitionLogo(this.logo, 32) : "", name: this.now?.name || this.state.title, about: this.isPlayed ? "over" : this.stage };
  }

  go() {
    return this.fixture ? { label: this.fixture.kicked_off ? "Back to the match" : "To the match", does: () => this.play() } : this.again();
  }

  // -- playing -----------------------------------------------------------------------------------

  /** Of the next match, and of the champion after the last one. A World Cup never leaves the country of its hosts. */
  pickGround(home) {
    const { fixture } = this, inItsCountry = this.code === "world_cup" && worldCupGround(this.state.year);
    return inItsCountry || (fixture ? groundFor(home, fixture.away, fixture.at_home) : groundOf(home));
  }

  /** The hub, in the colours and on the ground of the next match. */
  open() {
    const { fixture, winner, myTeam } = this, home = fixture?.home || winner || myTeam;
    dress(home, fixture?.away);
    this.ground = showStadium(this.ground || this.pickGround(home));
    show(this.hub);
  }

  async play() {
    this.client ||= await working("The teams are getting ready", () => this.findMatch());
    if (this.client) this.matchDay(this.client).open();
  }

  async findMatch() {
    try {
      return await MatchClient.find(this.fixture.match);
    } catch (problem) {
      if (problem.status !== 404) throw problem;
      // The game was closed in between, and the match that waits is another one now.
      this.take(await started(get(this.home)));
      return MatchClient.find(this.fixture.match);
    }
  }

  matchDay(client) {
    if (this.day?.match === client) return this.day;
    const { stage, now: { name }, called, code, ground } = this, isFinal = FINALS.includes(stage);
    return this.day = new MatchDay(client, {
      mode: this.mode, tabs: [["hub", name, () => this.open()]],
      occasion: { name, stage, competition: hasCompetitionLogo(this.logo) ? this.logo : null, ground, ...(isFinal ? { trophy: code, champions: `the winners of ${called}` } : {}) },
      next: { label: "Continue", does: () => this.goOn() },
    });
  }

  /** Hands the match in: the others play, up to the user's next one. */
  goOn() { return this.move("The others play their matches", `${this.home}/resume`); }

  async move(words, path, body) {
    const state = await working(words, () => started(post(path, body)));
    if (!state) return;
    this.take(state);
    this.hub.tab = this.hub.first;
    if (this.isOver) this.ended();
    this.open();
  }

  /** Called once, when the last match has been played. */
  ended() {}

  // -- a match that has been played -----------------------------------------------------------------

  /** What a match that has been played was about: {name, stage, competition}, the last one for its logo. */
  occasionOf(match) {
    const { stage } = this.now.results.find(result => result.match === match) || {};
    return { name: this.now.name, stage, competition: hasCompetitionLogo(this.logo) ? this.logo : null };
  }

  async openReport(match) {
    const report = await working("Getting the report", () => get(`/api/match/${match}/report`));
    if (!report) return;
    const { hub } = this;
    dress(report.home, report.away);
    show(new ReportScreen(report, {
      mode: this.mode, tab: hub.tab, tabs: () => hub.tabs(), openTab: tab => hub.openTab(tab),
      occasion: this.occasionOf(match),
      go: () => ({ label: "Back", icon: "◀", does: () => this.open() }),
    }));
  }
}
