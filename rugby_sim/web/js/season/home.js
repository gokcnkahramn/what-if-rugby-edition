/** What a manager looks at first: the next match, his messages, his matches, his squad and his board. */

import { esc, plural } from "../core/html.js";
import { competitionLogo, crest, logoOf, photoCredit, trophy } from "../core/pictures.js";
import { shortPosition } from "../core/rugby.js";
import { byColumns } from "../components/columns.js";
import { tableIn } from "../components/pages.js";
import { rating } from "../components/player_parts.js";
import { cupsOf, nextMatchHtml, ownHtml } from "../competition/overview.js";
import { TIRED, nowHtml } from "../competition/own_squad.js";
import { bestPlayerHtml } from "../competition/players.js";
import { teamHtml } from "../competition/tables.js";
import { boardHtml } from "./board.js";
import { shortDay } from "./dates.js";

const IN_FORM = 7, NAMED = 5;  // so many of those in form
const DAY = "calc(3.5 * var(--size))";
const manyFacts = facts => `<div class="big-numbers" style="--facts:${facts.length}">${facts.map(([value, label]) => `<div><b>${value}</b><span>${label}</span></div>`).join("")}</div>`;

export function drawHome(root, { running }) {
  const { state, fixture, isOver, myTeam } = running, { calendar, inbox, squad } = state, next = calendar.findIndex(({ score }) => !score);
  root.innerHTML = `<div class="panel ${fixture ? "fixture" : "the-end"}">${fixture ? nextMatchHtml(running) : isOver ? endHtml(running) : sceneHtml(running)}
      ${isOver ? "" : `${squadHtml(running)}<div class="pages" id="squad-news"></div>`}</div>
    <div class="panel"><header><b>Inbox</b><span class="note">${plural(inbox.length, "message")}</span></header><div class="pages" id="inbox"></div></div>
    <div class="column"><div class="panel"><header><b>Your matches</b><span class="note">${playedWords(calendar, myTeam)}</span></header><div class="pages" id="my-matches"></div></div>${boardHtml(state)}</div>`;
  tableIn(root, "#inbox", inboxTable(inbox, running));
  tableIn(root, "#my-matches", matchesTable(calendar, running, next));
  tableIn(root, "#squad-news", squadNews(squad));
}

// -- left: what comes next, or how it has ended ----------------------------------------------------------

/** In the summer with what they can win, and while a window is open. */
function sceneHtml({ state: { competitions, year }, isSummer, myTeam }) {
  const cups = isSummer ? competitions.filter(({ mine }) => mine).map(({ code }) => trophy(code)).join("") : "";
  return `<div class="scene"><div class="cups">${cups}</div>
    <p>${crest(myTeam, 58)}<b>${esc(myTeam)}</b><span>${isSummer ? `The summer before season ${year}` : "The transfer window is open"}</span></p>${photoCredit()}</div>`;
}

function endHtml({ now, myTeam, state: { competitions, year, squad, career: { end } } }) {
  const best = squad.find(({ name }) => name === end.best_player), cups = cupsOf(competitions, myTeam);
  return `<div class="scene"><div class="cups">${cups}</div><p>${crest(myTeam, 58)}<b>${esc(myTeam)}</b><span>${cups ? `Winners in season ${year}` : `The end of season ${year}`}</span></p>${photoCredit()}</div>
    ${ownHtml(now, myTeam)}${bestPlayerHtml(best && { ...best, team: myTeam }, "Your player of the season")}`;
}

// -- below it: the squad ------------------------------------------------------------------------------------

function squadHtml({ state: { squad }, isSummer, isClub }) {
  const count = belongs => squad.filter(belongs).length, years = ({ contract_years_left: left }) => left;
  const facts = [
    [count(({ out }) => !out), "can play"], ...(isSummer ? [] : [[count(({ out }) => out), "out"], [count(({ out, condition }) => !out && condition < TIRED), "tired"]]),
    ...(isClub ? [...(isSummer ? [[count(man => years(man) === 0), "without a contract"]] : []), [count(man => years(man) === 1), "in their last year"]] : []),
  ];
  return `<header><b>Your squad</b></header>${manyFacts(facts)}`;
}

/** Who is out or needs a contract, who is in form, and who is tired. */
function squadNews(squad) {
  const rows = (belongs, order, why) => squad.filter(belongs).sort(order).map(man => ({ ...man, why: why(man) }));
  return byColumns([
    ["", "34px", man => shortPosition(man.natural_position), "muted"], ["", "minmax(0, 1fr)", man => `<b>${esc(man.name)}</b>`, "team"], ["", "auto", ({ why }) => why, "right"],
  ], {
    rows: [
      ...rows(man => man.contract_years_left === 0, (one, other) => other.natural_fit - one.natural_fit, () => '<span class="down">contract is over</span>'),
      ...rows(man => man.out, (one, other) => other.out.matches - one.out.matches, nowHtml),
      ...rows(man => !man.out && man.matches > 1 && man.rating >= IN_FORM, (one, other) => other.rating - one.rating, man => `<span class="muted">in form</span> ${rating(man.rating)}`).slice(0, NAMED),
      ...rows(man => !man.out && man.condition < TIRED, (one, other) => one.condition - other.condition, nowHtml),
    ],
    data: ({ id }) => `data-do="about" data-player="${id}" title="All about him"`, least: 23, most: 28, empty: "Everybody is fit.",
  });
}

// -- the middle: his messages ----------------------------------------------------------------------------------

/** `inbox`: see inbox.py, the latest first. */
const inboxTable = (inbox, { myTeam, state: { year } }) => byColumns([
  ["", "32px", ({ team, code }) => team ? crest(team, 30) : competitionLogo(logoOf(code, year), 30), ""],
  ["", "minmax(0, 1fr)", ({ title, words }) => `<b title="${esc(title)}">${esc(title)}</b><small title="${esc(words)}">${esc(words)}</small>`, "letter"],
  ["", "24px", ({ team, code }) => team && code ? competitionLogo(logoOf(code, year), 22) : "", ""], ["", DAY, ({ day }) => shortDay(day), "muted right"],
], {
  rows: inbox, data: ({ match }) => match ? `data-do="open-report" data-match="${match}" title="Open the report"` : "", least: 44, most: 56,
  classes: ({ kind, team }) => kind === "board" || kind === "title" && team === myTeam ? "mine" : "", empty: "No messages.",
});

// -- right: all of his matches ------------------------------------------------------------------------------------

/** How one match has ended for a team: "W", "D" or "L". */
const ended = ({ winner }, team) => !winner ? "D" : winner === team ? "W" : "L";

function playedWords(calendar, team) {
  const played = calendar.filter(({ score }) => score), count = how => played.filter(row => ended(row, team) === how).length;
  return played.length ? `${count("W")} won, ${count("D")} drawn, ${count("L")} lost` : plural(calendar.length, "match", "matches");
}

/** `next`: the number of the next one, its page is open. */
const matchesTable = (calendar, { myTeam, state: { year } }, next) => byColumns([
  ["", DAY, ({ date }) => shortDay(date), "muted"], ["", "22px", ({ code, name }) => `<span title="${esc(name)}">${competitionLogo(logoOf(code, year), 20)}</span>`, ""],
  ["", "12px", ({ home }) => `<span title="${home === myTeam ? "At home" : "Away"}">${home === myTeam ? "H" : "A"}</span>`, "muted"],
  ["", "minmax(0, 1fr)", ({ home, away }) => teamHtml(home === myTeam ? away : home), "team"],
  ["", "44px", ({ score, home }) => score ? (home === myTeam ? score : [...score].reverse()).join("–") : "", "number right"],
  ["", "18px", row => row.score ? `<i class="how ${ended(row, myTeam)}">${ended(row, myTeam)}</i>` : "", ""],
], {
  rows: calendar, shows: Math.max(0, next), data: ({ match }) => match ? `data-do="open-report" data-match="${match}" title="Open the report"` : "",
  classes: row => row === calendar[next] ? "mine" : "", least: 26, most: 32, empty: "No matches are known yet.",
});
