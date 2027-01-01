/** Whose season it is, a country's or a club's, and which year with everything that is played in it. */

import { getOnce } from "../core/api.js";
import { TROPHIES } from "../core/cabinet.js";
import { esc } from "../core/html.js";
import { keep, recall } from "../core/keep.js";
import { competitionLogo, crest, groundOf, showStadium, trophy } from "../core/pictures.js";
import { drawAgain } from "../core/shell.js";
import { working } from "../core/window.js";
import { segments } from "../components/choice.js";
import { shirtOf } from "../components/kit.js";
import { teamCards } from "../components/team_cards.js";
import { drawSavedGames } from "../saved/saved_games.js";
import { settingsActions, settingsHtml } from "../competition/settings.js";

const OTHERS = ["others", "The other clubs", [["real", "Real squads"], ["random", "Dealt out anew"]], { real: "With transfers of their own", random: "Every player somewhere else" }];
const GUESTS = ["guests", "Guests in your squad", [["nobody", "Nobody"], ["dream_team", "The Dream Team"]], { nobody: "Only players of your country", dream_team: "The best of the world play for you" }];
const FIRST = { kind: "nation", nation: "IRE", league: "premiership", club: null, year: null, squad: "everybody", others: "real", guests: "nobody", engine: "old" };

export class SeasonTeamScreen {
  id = "season-team";
  mode = "season";

  /**
   * `nations`: [[code, name], ...]. `leagues`: see /api/clubs. `saves`: see saved_games.js.
   * `next(plan)`: {kind, code, name, year, squad, others, guests, engine, seed}.
   */
  constructor({ nations, leagues, saves, next, goOn, remove }) {
    this.plan = { ...FIRST, ...recall("season", {}), engine: recall("engine", "old"), seed: "" };
    Object.assign(this, { nations, leagues, saves, next, tab: this.plan.kind, years: null });
    this.does = {
      ...settingsActions(this.plan, ["others", "guests"]),
      team: ({ team }) => this.choose({ [this.plan.kind === "club" ? "club" : "nation"]: team }),
      league: ({ value }) => this.choose({ league: value, club: null }),
      year: ({ value }) => { this.plan.year = value; drawAgain(); },
      "go-on": ({ id }) => goOn(id), delete: ({ id }) => remove(id),
    };
  }

  get isClub() { return this.plan.kind === "club"; }
  get league() { return this.leagues.find(({ key }) => key === this.plan.league) || this.leagues[0]; }
  /** [[code, name], ...] of the teams that can be chosen now. */
  get teams() { return this.isClub ? this.league.clubs.map(({ code, name }) => [code, name]) : this.nations; }
  get code() { return this.isClub ? this.plan.club : this.plan.nation; }
  get name() { return this.teams.find(([code]) => code === this.code)?.[1]; }
  get season() { return this.years?.find(({ year }) => year === this.plan.year); }

  // -- the bar ------------------------------------------------------------------------------------------

  title() { return { name: "Season", about: "a whole year with a country or a club" }; }
  tabs() { return [["nation", "Country"], ["club", "Club"], ...(this.saves.length ? [["saved", `Saved seasons (${this.saves.length})`]] : [])]; }

  openTab(tab) {
    this.tab = tab;
    return tab === "saved" ? drawAgain() : this.choose({ kind: tab });
  }

  go() {
    if (this.tab === "saved") return null;
    const label = this.isClub ? "To the transfer window" : this.plan.squad === "yours" ? "Pick your squad" : "Start the season";
    return { label, does: () => this.goOn(), off: !this.code ? "Choose your club." : !this.season ? "Looking what they play" : "" };
  }

  goOn() {
    const { plan, code, name } = this;
    keep("season", { ...plan, seed: undefined, engine: undefined });
    keep("engine", plan.engine);
    this.next({ ...plan, code, name });
  }

  // -- another team ---------------------------------------------------------------------------------------

  async choose(change) {
    Object.assign(this.plan, change);
    this.years = null;
    drawAgain();
    const { code, plan: { kind } } = this;
    if (!code) return;
    showStadium(groundOf(code));
    const years = await working("Looking what they play", () => getOnce(`/api/season/years?kind=${kind}&code=${code}`));
    if (!years || code !== this.code) return;
    this.years = years;
    if (!this.season) this.plan.year = years[0]?.year;
    drawAgain();
  }

  // -- the stage --------------------------------------------------------------------------------------------

  draw(root) {
    root.dataset.tab = this.tab === "saved" ? "saved" : "team";
    if (this.tab === "saved" && this.saves.length) return drawSavedGames(root, "Saved seasons", "every match is saved by itself", this.saves);
    if (this.tab === "saved") this.tab = this.plan.kind;
    if (!this.asked) { this.asked = true; return this.choose({}); }  // draws again, now and when the years are there
    const { plan, isClub } = this;
    root.innerHTML = `<div class="panel">${isClub ? this.leaguesHtml() : "<header><b>Your country</b></header>"}${teamCards("team", this.teams, this.code)}</div>
      <div class="column">${this.teamHtml()}${this.calendarHtml()}${this.cupsHtml()}</div>
      ${settingsHtml(plan, { extra: [isClub ? OTHERS : GUESTS] })}`;
  }

  leaguesHtml() {
    const short = key => TROPHIES.find(([id]) => id === key)?.[2];
    return `<div class="leagues">${this.leagues.map(({ key, name }) => `<button data-do="league" data-value="${key}" aria-pressed="${key === this.league.key}" title="${esc(name)}">${competitionLogo(key, 30)}<span>${esc(short(key) || name.replace(" Rugby", ""))}</span></button>`).join("")}</div>`;
  }

  teamHtml() {
    const { code, name, years, plan } = this;
    if (!code) return '<div class="panel"><p class="empty">Choose your club.</p></div>';
    return `<div class="panel"><div class="team-name">${crest(code, 74)}<p><b>${esc(name)}</b><span>${years && !years.length ? "They have no matches in these years." : ""}</span></p><span class="shirts" title="At home and away">${shirtOf(code)}${shirtOf(code, { away: true })}</span></div>
      ${years?.length ? `<div class="year-row">${segments("year", years.map(({ year }) => [year, year]), plan.year)}</div>` : ""}</div>`;
  }

  /** Everything that is played in that year; the others play it without the user. */
  calendarHtml() {
    const rows = this.season?.competitions || [];
    return `<div class="panel"><header><b>The season</b><span class="note">${rows.length > 1 ? "in this order" : ""}</span></header><div class="calendar">${rows.map(({ name, code, mine }) =>
      `<div class="${mine ? "mine" : ""}">${competitionLogo(code, 26)}<span class="name">${esc(name)}</span><em>${mine ? "you play" : ""}</em></div>`).join("")}</div></div>`;
  }

  cupsHtml() {
    const cups = (this.season?.competitions || []).filter(({ mine }) => mine).map(({ code }) => trophy(code)).join("");
    return cups && `<div class="panel cups"><header><b>What you can win</b></header><div>${cups}</div></div>`;
  }
}
