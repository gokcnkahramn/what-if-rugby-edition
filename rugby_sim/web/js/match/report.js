/** A finished match: both teams player by player, the numbers, the commentary. */

import { $, esc, plural } from "../core/html.js";
import { competitionLogo, crest } from "../core/pictures.js";
import { numberOf, sheetNames } from "../core/rugby.js";
import { smallTabs } from "../components/choice.js";
import { rating, shirt } from "../components/player_parts.js";
import { timeline } from "../components/timeline.js";
import { boxScore } from "../components/versus.js";
import { minuteText } from "./clock.js";
import { Commentary } from "./commentary.js";
import { kicksAtGoal } from "./event_kinds.js";
import { prizeHtml } from "./prize.js";

const TABS = [["numbers", "The two teams"], ["words", "Commentary"], ["trouble", "Injuries and cards"]];
const COLUMNS = [
  ["Min", "minutes"], ["Try", "tries"], ["Pts", "points", "extra"], ["Run", "carries"], ["Mtr", "metres_gained"],
  ["Tackle", ({ tackles_made: made, tackles_missed: missed }) => missed ? `${made}/${made + missed}` : made],
  ["Pass", "passes", "extra"], ["Beat", "defenders_beaten", "extra"], ["Won", "turnovers_won", "extra"], ["Pen", "penalties_conceded", "extra"],
];
const ROWS = 23;

export class ReportScreen {
  id = "report";

  /** `frame`: the shell's parts of the screen, with `go` for the button and the match's `occasion`. */
  constructor(report, frame) {
    Object.assign(this, frame, { report, part: "numbers" });
    this.commentary = new Commentary(name => this.sideOf(name), "first");
    this.does = {
      ...frame.does,
      "report-part": ({ value }) => { this.part = value; this.drawPart(); },
      "show-line": ({ line }) => { this.part = "words"; this.drawPart(); this.commentary.goTo(+line); },
    };
  }

  sideOf(name) { return name === this.report.away.name ? "away" : "home"; }

  title() {
    const { name, stage, competition } = this.occasion;
    return { picture: competition ? competitionLogo(competition, 32) : "", name: "Full time", about: [name, stage].filter(Boolean).join(", ") };
  }

  middle() {
    const { score, home, away } = this.report;
    const team = one => `<span class="team">${crest(one)}<b>${esc(one.name)}</b></span>`;
    return `${team(home)}<span class="points"><span>${score.home}</span><span class="clock">Full time</span><span>${score.away}</span></span>${team(away)}`;
  }

  draw(root) {
    root.innerHTML = `${this.teamHtml("home")}
      <div class="column report-middle">${prizeHtml(this.report, this.occasion)}${this.bestPlayer()}
        <div class="timeline">${this.timeline()}</div><div class="panel" id="report-part"></div></div>
      ${this.teamHtml("away")}`;
    this.drawPart();
  }

  timeline() {
    const { events, home, away } = this.report;
    return timeline(events, events.at(-1)?.minute || 80, { home: home.short_code, away: away.short_code }, name => this.sideOf(name));
  }

  teamHtml(side) {
    const { name, players } = this.report[side], names = sheetNames(players), best = this.report.player_of_the_match;
    const cell = (value, extra = "") => `<span class="right ${extra} ${value ? "" : "muted"}">${value}</span>`;
    const row = player => `<div class="player ${player.id === best?.id ? "of-the-match" : ""}" title="${esc(player.name)}">${shirt(numberOf(player.position) || "")}<span class="name">${esc(names[player.name])}</span>${rating(player.rating)}
      ${COLUMNS.map(([, value, extra]) => cell(typeof value === "function" ? value(player) : player[value], extra)).join("")}</div>`;
    return `<div class="panel after ${side}"><header>${crest(this.report[side], 20)}<b>${esc(name)}</b><span class="note">best first</span></header>
      <div class="players"><div class="head"><span></span><span>Player</span><span></span>${COLUMNS.map(([label, , extra = ""]) => `<span class="right ${extra}">${label}</span>`).join("")}</div>
        ${players.slice(0, ROWS).map(row).join("")}${"<div></div>".repeat(Math.max(0, ROWS - players.length))}</div></div>`;
  }

  bestPlayer() {
    const best = this.report.player_of_the_match;
    if (!best) return "";
    const did = [best.tries && plural(best.tries, "try", "tries"), best.points && !best.tries && plural(best.points, "point"), plural(best.tackles_made, "tackle"),
      `${plural(best.metres_gained, "metre")} in ${plural(best.carries, "run")}`, best.turnovers_won && `${plural(best.turnovers_won, "turnover")} won`];
    return `<div class="best-player ${best.side}">${shirt(numberOf(best.position) || "")}<div><b>${esc(best.name)}</b><span class="muted">Player of the match. ${did.filter(Boolean).join(", ")}</span></div>${rating(best.rating)}</div>`;
  }

  // -- the part that can be changed ----------------------------------------------------------

  drawPart() {
    const part = $("#report-part"), body = { numbers: () => this.numbers(), words: () => '<div class="told"></div>', trouble: () => this.trouble() }[this.part]();
    part.innerHTML = `<header>${smallTabs("report-part", TABS, this.part)}</header>${body}`;
    if (this.part !== "words") return;
    this.commentary.draw($(".told", part));
    this.commentary.tell(this.report.events);
  }

  numbers() {
    const tries = side => this.report.events.filter(({ moment, team }) => moment === "try" && this.sideOf(team) === side)
      .map(({ player, minute }) => `${esc(player ? sheetNames([{ name: player }])[player] : "Penalty try")} ${minuteText(minute)}`).join(", ") || "no tries";
    const goals = side => kicksAtGoal(this.report.events, side, name => this.sideOf(name));
    return `${boxScore(this.report.stats, { home: goals("home"), away: goals("away") })}<div class="scorers"><p><b>Tries</b> ${tries("home")}</p><p>${tries("away")}</p></div>`;
  }

  trouble() {
    const { injuries, cards } = this.report;
    const injury = ({ side, player, minute, severity, layoff_matches: out }) =>
      `<p class="${side}"><i></i><span>${minuteText(minute)}</span><b>${esc(player)}</b><span>${esc(severity)}${out ? `, misses ${plural(out, "match", "matches")}` : ""}</span></p>`;
    const shown = ({ side, player, minute, card_type }) => `<p class="${side}"><i></i><span>${minuteText(minute)}</span><b>${esc(player)}</b><span>${card_type === "red" ? "sent off" : "ten minutes in the sin bin"}</span></p>`;
    return `<div class="trouble"><h3>Injuries</h3>${injuries.map(injury).join("") || "<p>Nobody was hurt.</p>"}<h3>Cards</h3>${cards.map(shown).join("") || "<p>No cards.</p>"}</div>`;
  }
}
