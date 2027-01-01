/** Where a competition stands, on one screen: the next match or the winners, the table, the latest results. */

import { esc, plural } from "../core/html.js";
import { competitionLogo, crest, hasCompetitionLogo, photoCredit, trophy } from "../core/pictures.js";
import { ordinal } from "../core/rugby.js";
import { smallTabs } from "../components/choice.js";
import { tableIn } from "../components/pages.js";
import { shirt } from "../components/player_parts.js";
import { bracketHtml } from "./bracket.js";
import { bestPlayerHtml, bestWords } from "./players.js";
import { missing, results, scorers, standings } from "./tables.js";

const RECENT = 5, KNOCKOUT = "Knockout", ROUNDS_SHOWN = 2;

export function drawOverview(root, hub) {
  const { running } = hub, { now, myTeam, competitions } = running, part = partShown(hub), fixture = running.isPlayed || !running.isNow ? null : running.fixture;
  root.innerHTML = `${fixture ? fixtureHtml(running) : running.isPlayed ? endHtml(running) : betweenHtml(running)}
    <div class="panel"><header><b>${part.name}</b>${part.tabs}</header>${part.html || '<div class="pages" id="part"></div>'}</div>
    <div class="column">${competitions ? competitionsHtml(competitions) : ""}${now.results.length ? `
      <div class="panel"><header><b>Latest results</b></header><div class="pages" id="latest"></div></div>
      ${competitions ? "" : '<div class="panel"><header><b>Most points</b></header><div class="pages" id="most-points"></div></div>'}` : prizeHtml(running)}</div>`;
  if (part.table) tableIn(root, "#part", part.table);
  if (fixture) tableIn(root, "#missing", missing(now, fixture.home === myTeam ? [fixture.home, fixture.away] : [fixture.away, fixture.home]));
  tableIn(root, "#latest", results(now.results, myTeam, { short: true, widest: Infinity }));
  tableIn(root, "#most-points", scorers(now.scorers, myTeam, { short: true, most: 28 }));
}

// -- the middle: a table, a pool, or who is still in it ------------------------------------------------

function partShown({ part: chosen, running: { now, myTeam } }) {
  const tables = now.pools || (now.standings ? { Table: now.standings } : {}), names = Object.keys(tables);
  const parts = [...names, ...(now.bracket.length ? [KNOCKOUT] : [])];
  if (!parts.length) return { name: "Our matches", tabs: "", table: results(now.results.filter(({ home, away }) => [home, away].includes(myTeam)), myTeam) };
  const own = names.find(name => tables[name].some(({ team }) => team === myTeam));
  const name = parts.includes(chosen) ? chosen : now.bracket.length ? KNOCKOUT : own || parts[0];
  const tabs = parts.length > 1 ? smallTabs("choose-part", parts.map(one => [one, parts.length > 4 ? one.replace("Pool ", "") : one]), name) : "";
  if (name === KNOCKOUT) return { name, tabs, html: bracketHtml(now.bracket.slice(-ROUNDS_SHOWN), myTeam) };
  return { name: esc(name), tabs, table: standings(tables[name], myTeam, true) };
}

// -- the next match ---------------------------------------------------------------------------------------

const fixtureHtml = running => `<div class="panel fixture">${nextMatchHtml(running)}
  <header><b>Out of this match</b></header><div class="pages" id="missing"></div></div>`;

/** Both teams in front of the stadium, and how their last matches went. */
export function nextMatchHtml({ fixture: { home, away }, now, stage, logo, date }) {
  const side = (team, where) => `<span class="${where}">${crest(team, 72)}<b>${esc(team)}</b><i>${shirt(10)}</i></span>`;
  return `<div class="scene"><div class="occasion">${hasCompetitionLogo(logo) ? competitionLogo(logo, 46) : ""}<p><b>${esc(stage)}</b><span>${[now.name, date].filter(Boolean).map(esc).join(", ")}</span></p></div>
      <div class="sides">${side(home, "home")}<em>v</em>${side(away, "away")}</div>${photoCredit()}</div>
    <div class="recent">${[home, away].map(team => recentHtml(now, team)).join("")}</div>`;
}

/** The last matches of a team as it has seen them: [{how: "W", score: [ours, theirs], against, match}, ...]. */
function lastMatches(rows, team, count) {
  return rows.filter(({ home, away }) => [home, away].includes(team)).slice(-count).reverse().map(({ home, away, score, winner, match }) => ({
    how: !winner ? "D" : winner === team ? "W" : "L", score: home === team ? score : [...score].reverse(), against: home === team ? away : home, match,
  }));
}

function recentHtml(now, team) {
  const last = lastMatches(now.results, team, RECENT);
  return `<div><p>${standingOf(now, team)}</p>${last.map(({ how, score, against, match }) => `<button data-do="open-report" data-match="${match}" title="Open the report">
    <i class="how ${how}">${how}</i><span class="number">${score.join("–")}</span>${crest(against, 18)}<span class="name">${esc(against)}</span></button>`).join("")}${"<span></span>".repeat(RECENT - last.length)}</div>`;
}

/** "2nd in Pool A, 9 points". */
function standingOf({ standings: table, pools, results: { length: played } }, team) {
  if (!played) return "The first match";
  const [pool, rows] = Object.entries(pools || { "": table || [] }).find(([, all]) => all.some(row => row.team === team)) || ["", []];
  const place = rows.findIndex(row => row.team === team);
  return place < 0 ? "" : `<b>${ordinal(place + 1)}</b>${pool ? ` in ${esc(pool)}` : ""}, ${plural(rows[place].table_points, "point")}`;
}

/** It isn't over, but the next match is one of another competition, or a transfer window is open. */
const betweenHtml = ({ now, myTeam, isTrading }) => `<div class="panel the-end"><div class="scene"><p>${crest(myTeam, 58)}<b>${esc(myTeam)}</b><span>${isTrading ? "The transfer window is open" : "The next match is one of another competition"}</span></p>${photoCredit()}</div>${ownHtml(now, myTeam)}</div>`;

/** Before the first match there is nothing to tell yet, but what they play for. */
const prizeHtml = ({ code, now }) => `<div class="panel what-for">${trophy(code)}<p>${esc(now.name)}</p></div>`;

// -- the end of it ------------------------------------------------------------------------------------------

function endHtml(running) {
  const { now, winner, code, called, myTeam, competitions } = running;
  const cups = winner ? trophy(code) : cupsOf(competitions, myTeam);
  return `<div class="panel the-end">
    <div class="scene"><div class="cups">${cups}</div><p>${winner ? `${crest(winner, 58)}<b>${esc(winner)}</b><span>won ${esc(called)}</span>` : `${crest(myTeam, 58)}<b>${esc(myTeam)}</b><span>${esc(now.name)}</span>`}</p>${photoCredit()}</div>
    ${myTeam ? ownHtml(now, myTeam, winner) : ""}
    ${bestPlayerHtml(now.best_player, bestWords(running))}</div>`;
}

/** The trophies a team has won in a season. */
export const cupsOf = (competitions = [], team) => competitions.filter(({ winner }) => winner === team).map(({ code }) => trophy(code)).join("");

export function ownHtml(now, team, winner) {
  const own = lastMatches(now.results, team, Infinity), count = letter => own.filter(({ how }) => how === letter).length, sum = i => own.reduce((all, { score }) => all + score[i], 0);
  const lost = now.bracket.findLast(({ matches }) => matches.some(({ home, away }) => [home, away].includes(team)));
  const how = !own.length ? "didn't take part" : winner === team ? "Champions" : lost ? `Out in the ${lost.matches.find(({ home, away }) => [home, away].includes(team)).stage.toLowerCase()}` : standingOf(now, team);
  const facts = [["Won", count("W")], ["Drawn", count("D")], ["Lost", count("L")], ["Scored", sum(0)], ["Conceded", sum(1)]];
  return `<div class="own"><p>${crest(team, 30)}<b>${esc(team)}</b><span>${how}</span></p>
    <div class="big-numbers">${facts.map(([label, value]) => `<div><b>${value}</b><span>${label}</span></div>`).join("")}</div></div>`;
}

// -- the competitions of a season --------------------------------------------------------------------------------

/** `competitions`: [{name, code or team, mine, winner, when: "over", "now" or "later", which, shown}, ...]. */
const competitionsHtml = competitions => `<div class="panel"><header><b>The season</b></header><div class="calendar">${competitions.map(({ name, code, team, mine, winner, when, which, shown }) =>
  `<button data-do="look-at" data-which="${which}" class="${mine ? "mine" : ""}" aria-pressed="${shown}" ${when === "later" ? "disabled" : ""}>${team ? crest(team, 26) : competitionLogo(code, 26)}<span class="name">${esc(name)}</span>
    ${winner ? `${crest(winner, 22)}<em>${esc(winner)}</em>` : `<em>${when}</em>`}</button>`).join("")}</div></div>`;
