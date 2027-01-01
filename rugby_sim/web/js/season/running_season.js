/** A season that is being played: several competitions at a time, a club's transfer windows, and the next year. */

import { get } from "../core/api.js";
import { putOnTheShelf } from "../core/cabinet.js";
import { plural } from "../core/html.js";
import { crest, hasCompetitionLogo, logoOf } from "../core/pictures.js";
import { drawAgain } from "../core/shell.js";
import { askFirst, working } from "../core/window.js";
import { Running } from "../competition/running.js";
import { longDay } from "./dates.js";
import { Market } from "./market/market.js";
import { guestsOf, pickSquad } from "./pick_squad.js";
import { SeasonHub } from "./season_hub.js";

const EVERYTHING = "all";
/** What the button says on the way to the next step of a summer. */
const TO = { market: "To the transfer window", squad: "Pick your squad" };

export class RunningSeason extends Running {
  /** `another()`: chooses the team of another season. `plan`: what was chosen there, see SeasonTeamScreen. */
  constructor(state, { another, plan = {} }) {
    super("season", "/api/season", state, SeasonHub);
    Object.assign(this, { another, plan });
  }

  take(state) {
    super.take(state);
    this.lookAtTheNext();
    this.market = this.isTrading ? new Market(this.home) : null;
    this.squad = null;  // that is being picked
    this.hub.first = state.status === "transfer_window" ? "market" : "home";
    this.collect();
  }

  /** What the user's team has won so far goes to the other trophies. */
  collect() {
    const { competitions, my_team: team, year } = this.state;
    for (const { winner, code, name } of competitions) if (team && winner === team) putOnTheShelf(code, { year: String(year), scoreline: `${name}, in a season`, team });
  }

  /** After a deal there are other players, other messages and less money. */
  async refresh() {
    if (!this.market?.hasChanged) return;
    const state = await working("One moment", () => get(this.home));
    if (!state) return;
    this.state = state;
    this.market.hasChanged = false;
  }

  // -- how far it is ------------------------------------------------------------------------------------------

  get isClub() { return this.state.team_kind === "club"; }
  get isSummer() { return this.state.status === "summer"; }
  /** Nothing has been played yet, and no season before this one. */
  get isNew() { return this.isSummer && !this.state.career.past.length; }
  get isTrading() { return this.isClub && ["summer", "transfer_window"].includes(this.state.status); }
  /** There is no season after this one. */
  get isAtItsEnd() { return Boolean(this.state.career.end?.over); }
  /** The day of the next match. */
  get date() { return longDay(this.state.calendar.find(({ score }) => !score)?.date); }

  // -- which competition is shown -------------------------------------------------------------------------

  get now() { return this.other || this.state.now; }
  get shown() { return this.state.competitions[this.looksAt]; }
  get code() { return this.shown?.code || null; }
  get isPlayed() { return this.isOver || this.shown?.when === "over"; }
  get isNow() { return this.looksAt === this.state.index; }
  get winner() { return this.isPlayed ? this.shown?.winner || null : null; }

  get competitions() {
    const { state: { competitions }, isOver, looksAt, myTeam } = this;
    const all = competitions.map((one, i) => ({ ...one, which: i, shown: i === looksAt }));
    return isOver ? [{ name: "The whole season", team: myTeam, mine: true, which: EVERYTHING, shown: looksAt === EVERYTHING, when: "" }, ...all] : all;
  }

  lookAtTheNext() { Object.assign(this, { other: null, looksAt: this.state.index ?? EVERYTHING }); }

  /** `which`: its number, or "all" when the season is over. */
  async lookAt(which) {
    const at = which === EVERYTHING ? which : +which, isNext = at === (this.state.index ?? EVERYTHING);
    const other = isNext ? null : await working("One moment", () => get(`${this.home}/competition/${which}`));
    if (other === undefined) return;
    Object.assign(this, { other, looksAt: at });
    drawAgain();
  }

  title() { return this.shown ? super.title() : { picture: crest(this.myTeam, 32), name: this.now.name, about: this.myTeam }; }

  /** The calendar has the matches of all of his competitions. */
  occasionOf(match) {
    const row = this.state.calendar.find(one => one.match === match);
    if (!row) return super.occasionOf(match);
    const logo = logoOf(row.code, this.state.year);
    return { name: row.name, stage: row.stage, competition: hasCompetitionLogo(logo) ? logo : null };
  }

  // -- a summer -------------------------------------------------------------------------------------------------

  /** Right after the team was chosen. */
  begin() {
    if (this.isClub) return this.hub.openTab("market");
    return this.plan.squad === "yours" ? this.hub.openTab("squad") : this.start();
  }

  /** The tabs on the way to the first match. */
  get steps() { return ["home", ...(this.isClub ? ["market"] : []), ...(this.plan.squad === "yours" ? ["squad"] : [])]; }
  pickSquad() { return pickSquad(this); }

  /** Who goes along, if the user has decided it. */
  async whoGoes() {
    const ids = players => players.map(({ id }) => id), { squad, plan, isClub, isNew } = this;
    if (squad && !squad.missing.length) return { lineup: squad.ids(), ...(isClub ? {} : { squad_ids: ids(squad.everybody) }) };
    return !isClub && isNew && plan.guests === "dream_team" ? { squad_ids: ids(await guestsOf(this)) } : {};
  }

  async start() {
    await this.refresh();
    const over = this.isClub ? this.state.squad.filter(({ contract_years_left: years }) => !years).length : 0;
    const begin = async () => this.move("Every team gets its squad ready", `${this.home}/start`, await this.whoGoes());
    return over ? askFirst(`${plural(over, "player")} without a contract will leave you. Start the season?`, "Start the season", begin) : begin();
  }

  // -- what comes next --------------------------------------------------------------------------------------

  get others() { return { label: "All seasons", does: () => this.another() }; }

  go() {
    const { isSummer, isTrading, steps, hub } = this, goTo = tab => ({ label: TO[tab], does: () => hub.openTab(tab) });
    if (isSummer) {
      const next = steps[Math.max(0, steps.indexOf(hub.tab)) + 1];
      return next ? goTo(next) : { label: "Start the season", does: () => this.start(), off: this.market?.window?.problem };
    }
    if (!isTrading) return super.go();
    return hub.tab === "market" ? { label: "Close the window", does: () => this.move("The season goes on", `${this.home}/close_window`) } : goTo("market");
  }

  again() {
    return this.isAtItsEnd ? { label: "New season", does: () => this.another() }
      : { label: "Next season", does: () => this.move("The summer goes by", `${this.home}/next`) };
  }
}
