/** A single match between any two teams. The exhibition is one with two special teams in it. */

import { keep, recall } from "../core/keep.js";
import { show } from "../core/shell.js";
import { working } from "../core/window.js";
import { MatchClient } from "../match/client.js";
import { MatchDay } from "../match/match_day.js";
import { Squad } from "../squad/squad.js";
import { SquadScreen } from "../squad/squad_screen.js";
import { TeamsScreen } from "./teams.js";

const FIRST_TEAMS = { home: { kind: "nation", team: "IRE" }, away: { kind: "nation", team: "NZL" } };
const EXHIBITION = { home: { kind: "legends" }, away: { kind: "dream_team" } };
const SIDES = ["home", "away"];
const WORDS = {
  friendly: { name: "Friendly", about: "any two teams of any time" },
  exhibition: { name: "Exhibition", about: "the greatest of all time against the best of today" },
};

class Friendly {
  /** `mode`: the entry of the menu, also the name the choices are kept by. `plan`: see TeamsScreen. */
  constructor(mode, plan) {
    this.mode = mode;
    this.plan = { managed: { home: "you", away: "computer" }, engine: recall("engine", "old"), ground: "home", weather: "dry", level: "draw", ...plan, seed: "" };
    this.squads = {};  // the ones a person picks
    this.teams = new TeamsScreen(this.plan, {
      frame: this.frame("teams"), words: WORDS[mode], next: { label: "Continue", does: () => this.goOn("teams") }, changed: side => { delete this.squads[side]; },
    });
  }

  open() { show(this.teams); }

  // -- the steps: the teams, a squad for each side somebody manages, the match ---------------

  get steps() { return ["teams", ...SIDES.filter(side => this.plan.managed[side] === "you")]; }

  frame(tab) {
    return { mode: this.mode, tab, openTab: step => this.openStep(step), tabs: () => this.steps.map(step => [step, step === "teams" ? "Teams" : this.nameOf(step), step !== "teams" && !this.teams.isReady]) };
  }

  nameOf(side) { return this.squads[side]?.name || this.teams.about[side]?.name || "Squad"; }

  openStep(step) { return step === "teams" ? this.open() : show(this.squadScreen(step)); }

  goOn(step) {
    keep(this.mode, { ...this.plan, seed: undefined });
    keep("engine", this.plan.engine);
    const next = this.steps[this.steps.indexOf(step) + 1];
    return next ? this.openStep(next) : this.start();
  }

  squadScreen(side) {
    const about = this.teams.about[side], isLast = this.steps.at(-1) === side;
    this.squads[side] ||= new Squad(about);
    return new SquadScreen(this.squads[side], {
      frame: this.frame(side), side, source: this.plan[side], about: `${about.name} ${about.words}`,
      next: { label: isLast ? "To the match" : "Continue", does: () => this.goOn(side) },
    });
  }

  async start() {
    const occasion = { name: WORDS[this.mode].name, competition: boardOf(this.plan), ground: this.teams.ground };
    const match = await working("The teams are getting ready", async () => {
      const { plan, teams } = this, squads = SIDES.map(side => plan.managed[side] === "you" ? this.squads[side] : teams.best[side]);
      const { home: { words: then }, away: { words: now } } = teams.about, twins = squads[0].name === squads[1].name;
      const home = await squads[0].register();
      const away = await squads[1].register(twins ? `${squads[1].name} ${now === then ? "B" : now}` : undefined);
      return MatchClient.start({
        home_team_id: home, away_team_id: away, engine: plan.engine, seed: parseInt(plan.seed, 10) || null, weather: plan.weather,
        managed_sides: SIDES.filter(side => plan.managed[side] === "you"), decide_winner: plan.level === "extra_time",
        home_advantage_for: plan.ground === "home" ? squads[0].name : null, page: { mode: this.mode, occasion },
      });
    });
    if (match) matchDay(this.mode, match, occasion).open();
  }

  /** Straight to the match: the computer picks both squads. */
  async quick() {
    await Promise.all(SIDES.map(side => this.teams.pickers[side].choose()));
    this.squads.home = this.teams.best.home;
    return this.teams.isReady && this.start();
  }
}

/** What the boards along the pitch are about: a league two clubs share, a test match, or one of the great teams. */
function boardOf({ home, away }) {
  const kinds = [home.kind, away.kind];
  if (kinds.includes("legends")) return "hof";
  if (kinds.includes("dream_team")) return "world_rugby";
  if (kinds.every(kind => kind === "club")) return home.league === away.league ? home.league : null;
  return kinds.includes("club") ? null : "international_test_matches";
}

const matchDay = (mode, match, occasion) => new MatchDay(match, { mode, occasion, next: { label: "New match", does: () => MODES[mode].open() } });

function mode(name, teams) {
  let played = null;
  return {
    open: () => (played ||= new Friendly(name, { ...teams, ...recall(name, {}) })).open(),
    goOnMatch: (match, { occasion }) => matchDay(name, match, occasion).open(),
  };
}

const MODES = { friendly: mode("friendly", FIRST_TEAMS), exhibition: mode("exhibition", EXHIBITION) };
export const exhibition = MODES.exhibition;
export const friendly = {
  ...MODES.friendly,
  /** Two countries, by their codes. */
  quick: (home, away) => new Friendly("friendly", { home: { kind: "nation", team: home }, away: { kind: "nation", team: away } }).quick(),
};
