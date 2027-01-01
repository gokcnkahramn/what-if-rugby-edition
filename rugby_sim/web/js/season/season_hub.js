/** A season on its tabs: what a manager looks at first, his own club, and every competition. */

import { esc } from "../core/html.js";
import { competitionLogo, crest } from "../core/pictures.js";
import { HubScreen, OF_A_COMPETITION, SQUAD } from "../competition/hub.js";
import { drawCareer } from "./career.js";
import { drawHome } from "./home.js";
import { drawMarket, marketActions } from "./market/market_view.js";
import { drawTransfers } from "./transfers.js";

const HOME = ["home", "Home", () => true, drawHome], MARKET = ["market", "Transfer window", () => true, drawMarket];
const TRANSFERS = ["transfers", "Transfers", (_, { transfers }) => transfers.length, drawTransfers];
const CAREER = ["career", "Career", (_, { career: { past, end } }) => past.length || end, drawCareer];
const ABOUT_ONE = OF_A_COMPETITION.map(([key, label, ...more]) => [key, key === "overview" ? "Competitions" : label, ...more]);

export class SeasonHub extends HubScreen {
  first = "home";
  tab = "home";

  constructor(running) {
    super(running);
    Object.assign(this.does, marketActions(this));
  }

  get all() {
    const { isTrading, now } = this.running;
    return [HOME, ...(isTrading ? [MARKET] : []), SQUAD, ...(now ? ABOUT_ONE : []), TRANSFERS, CAREER];
  }

  /** Is the tab about one of the competitions? */
  get isAboutOne() { return ABOUT_ONE.some(([key]) => key === this.tab); }

  title() {
    const { running } = this, { myTeam, date, isSummer, state: { year } } = running;
    return this.isAboutOne ? running.title() : { picture: crest(myTeam, 32), name: myTeam, about: [`Season ${year}`, isSummer ? "summer" : date].filter(Boolean).join(", ") };
  }

  /** Before the first match there is a way back to the choice of the team. */
  tabs() { return [...(this.running.isNew ? [["team", "Your team"]] : []), ...super.tabs()]; }

  async openTab(tab) {
    const { running } = this;
    if (tab === "team") return running.another();
    if (tab === "squad" && running.isSummer) return running.pickSquad();
    if (tab !== "market") await running.refresh();
    if (tab === "home") running.lookAtTheNext();
    return super.openTab(tab);
  }

  aside() { return this.running.isNew || this.running.isAtItsEnd ? "" : `<button class="button" data-do="others">${this.running.others.label}</button>`; }

  /** The competitions, each by its logo. The tabs are about the one that is pressed. */
  hint() {
    if (this.tab === "market") return "Click a player to talk to him.";
    if (!this.isAboutOne) return "";
    return `<span class="which">${this.running.competitions.map(({ name, code, team, which, shown, when }) =>
      `<button data-do="look-at" data-which="${which}" aria-pressed="${shown}" title="${esc(name)}" aria-label="${esc(name)}" ${when === "later" ? "disabled" : ""}>${team ? crest(team, 24) : competitionLogo(code, 24)}</button>`).join("")}</span>`;
  }
}
