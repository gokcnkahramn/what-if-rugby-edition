/** The seasons of a career: how each of them went, and every trophy of them. */

import { esc } from "../core/html.js";
import { competitionLogo, crest, logoOf, trophy } from "../core/pictures.js";
import { byColumns } from "../components/columns.js";
import { tableIn } from "../components/pages.js";
import { rating } from "../components/player_parts.js";
import { panel } from "../competition/hub.js";
import { confidenceHtml } from "./board.js";

const N = "number right";
const withCapital = words => words.charAt(0).toUpperCase() + words.slice(1);

const competitionsHtml = ({ competitions, year }) => `<div class="ended" style="--across:${Math.min(3, competitions.length)}">${competitions.map(({ name, code, ended, won }) =>
  `<span class="${won ? "won" : ""}" title="${esc(name)}: ${esc(ended)}">${won ? trophy(code) : competitionLogo(logoOf(code, year), 22)}<small>${esc(withCapital(ended))}</small></span>`).join("")}</div>`;

/** `seasons`: see career_json.py, the first one first. */
const seasonsTable = seasons => byColumns([
  ["Season", "50px", ({ year }) => `<b class="number">${year}</b>`, "year"], ["Competitions", "minmax(0, 2.1fr)", competitionsHtml, ""],
  ["Won", "34px", ({ won }) => won, N], ["Drawn", "40px", ({ drawn }) => drawn, `${N} wide`], ["Lost", "34px", ({ lost }) => lost, N],
  ["What the board wanted", "minmax(0, 1.2fr)", ({ goal, verdict: { reached, words } }) => `<b title="${esc(goal)}">${esc(goal || "Nothing")}</b><small class="${reached ? "up" : "down"}">${esc(words)}</small>`, "letter"],
  ["Its confidence", "112px", ({ confidence, verdict: { change } }) => confidenceHtml(confidence, change), ""],
  ["Best player", "minmax(0, .9fr)", ({ best_player: name, best_rating: best }) => name ? `<b>${esc(name)}</b>${rating(best)}` : "", "best"],
], { rows: [...seasons].reverse(), least: 54, most: 84 });

export function drawCareer(root, { running: { state: { career: { past, end } }, myTeam } }) {
  const seasons = end ? [...past, end] : past, won = seasons.flatMap(({ year, competitions }) => competitions.filter(one => one.won).map(({ code, name }) => ({ code, name, year })));
  const sum = what => seasons.reduce((all, season) => all + season[what], 0), facts = [["Seasons", seasons.length], ["Won", sum("won")], ["Drawn", sum("drawn")], ["Lost", sum("lost")]];
  root.innerHTML = `${panel("seasons", "Season by season")}
    <div class="panel all-won"><div class="who-he-is">${crest(myTeam, 40)}<p><b>${esc(myTeam)}</b><span>${end?.over ? esc(end.over) : "Your career so far"}</span></p></div>
      <div class="big-numbers" style="--facts:${facts.length}">${facts.map(([label, value]) => `<div><b>${value}</b><span>${label}</span></div>`).join("")}</div>
      ${won.length ? `<div class="shelf" style="--across:${Math.min(3, Math.ceil(Math.sqrt(won.length)))}">${won.map(({ code, name, year }) => `<span title="${esc(name)}">${trophy(code)}<b class="number">${year}</b></span>`).join("")}</div>` : '<p class="empty">The first trophy is still to be won.</p>'}</div>`;
  tableIn(root, "#seasons", seasonsTable(seasons));
}
