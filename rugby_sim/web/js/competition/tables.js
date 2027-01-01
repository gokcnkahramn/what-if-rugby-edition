/**
 * What there is to know about a competition, table by table. Every function takes rows of the
 * server's `now` (see competition_json.py) and returns the options of a PagedTable.
 */

import { esc, plural } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { shortPosition } from "../core/rugby.js";
import { byColumns } from "../components/columns.js";
import { rating } from "../components/player_parts.js";

const N = "number right", ALL = "minmax(0, 1fr)";
export const teamHtml = (name, size = 20) => `${crest(name, size)}<b>${esc(name)}</b>`;
const signed = value => `${value > 0 ? "+" : ""}${value}`;
const change = value => `<span class="${value > 0 ? "up" : value < 0 ? "down" : "muted"}">${value > 0 ? "+" : ""}${value.toFixed(1)}</span>`;
const placed = rows => rows.map((row, i) => ({ ...row, place: i + 1 }));
const toReport = ({ match }) => `data-do="open-report" data-match="${match}" title="Open the report"`;
const mine = team => row => row.team === team ? "mine" : "";

// -- teams ------------------------------------------------------------------------------------

/** `short`: for a pool among others, or beside something else. */
export function standings(rows, myTeam, short = false) {
  const count = (word, width, value) => short ? [`<abbr title="${word}">${word[0]}</abbr>`, "26px", value, N] : [word, width, value, N];
  const more = short ? [] : [["For", "46px", row => row.points_for, N], ["Against", "58px", row => row.points_against, N]];
  // Only the French leagues take points away, at the end of the season.
  const penalty = rows.some(row => row.penalty_points) ? [["Taken", "50px", row => row.penalty_points ? `<span class="down">–${row.penalty_points}</span>` : "", N]] : [];
  return byColumns([
    ["", "22px", row => row.place, "number muted"], ["Team", ALL, row => teamHtml(row.team), "team"],
    count("Played", "50px", row => row.played), count("Won", "36px", row => row.won), count("Drawn", "44px", row => row.drawn), count("Lost", "36px", row => row.lost),
    ...more, ["Diff", "44px", row => signed(row.points_diff), N], ...penalty, [short ? "Pts" : "Points", short ? "32px" : "48px", row => `<b>${row.table_points}</b>`, N],
  ], { rows: placed(rows), classes: mine(myTeam), most: 46 });
}

export const teamNumbers = (rows, myTeam) => byColumns([
  ["Team", ALL, row => teamHtml(row.team), "team"], ["Played", "48px", row => row.played, N], ["Tries", "44px", row => row.tries, N],
  ["Conversions", "78px", row => row.conversions, `${N} wide`], ["Penalties", "62px", row => row.penalty_goals, N], ["Drop goals", "72px", row => row.drop_goals, `${N} wide`],
  ["Territory", "62px", row => `${row.territory}%`, N], ["Turnovers", "66px", row => row.turnovers_won, N], ["Errors", "46px", row => row.handling_errors, N],
  ["Conceded", "62px", row => row.penalties_conceded, N], ["Cards", "48px", row => `<span title="yellow, red">${row.yellow_cards}/${row.red_cards}</span>`, N],
  ["Injuries", "56px", row => row.injuries, `${N} wide`],
], { rows, classes: mine(myTeam), most: 40 });

export const worldRanking = (rows, myTeam) => byColumns([
  ["", "22px", row => row.place, "number muted"], ["Team", ALL, row => teamHtml(row.team), "team"],
  ["Won", "36px", row => row.won, N], ["Drawn", "44px", row => row.drawn, N], ["Lost", "36px", row => row.lost, N],
  ["Rating", "52px", row => `<b>${row.rating.toFixed(1)}</b>`, N], ["Change", "56px", row => change(row.change), N],
], { rows: placed(rows), classes: mine(myTeam), most: 40 });

/** How many home-grown players the clubs have named on average. */
export const homeGrown = (rows, myTeam) => byColumns([
  ["Club", ALL, row => teamHtml(row.club), "team"], ["Average", "60px", row => `<b>${row.average.toFixed(1)}</b>`, N], ["Needed", "54px", row => row.threshold, N],
  ["", "92px", row => row.compliant ? '<span class="up">enough</span>' : `<span class="down">${row.penalty_kind === "points_deduction" ? `–${plural(row.penalty_points, "point")}` : "too few"}</span>`, "right"],
], { rows, classes: row => row.club === myTeam ? "mine" : "", most: 40 });

// -- matches ----------------------------------------------------------------------------------

const scoreHtml = ({ score, winner, home, away }) => score
  ? `<span class="${winner === home ? "winner" : ""}">${score[0]}</span><i>–</i><span class="${winner === away ? "winner" : ""}">${score[1]}</span>` : "<i>v</i>";

/** The latest first. `short`: without the round it was played in. */
export const results = (rows, myTeam, { short = false, ...options } = {}) => byColumns([
  ...(short ? [] : [["", "minmax(0, 104px)", row => esc(row.stage), "played-in"]]),
  ["", ALL, row => `<b>${esc(row.home)}</b>${crest(row.home, 20)}`, "team first"], ["", "62px", scoreHtml, "score"], ["", ALL, row => teamHtml(row.away), "team"],
], {
  rows: [...rows].reverse(), data: toReport, widest: 540, most: 30, empty: "Nobody has played yet.",
  classes: ({ home, away }) => [home, away].includes(myTeam) ? "mine" : "", ...options,
});

// -- players ----------------------------------------------------------------------------------

const player = row => `${crest(row.team, 20)}<b>${esc(row.name ?? row.player)}</b>`;

export const scorers = (rows, myTeam, { short = false, ...options } = {}) => byColumns([
  ["", "22px", row => row.place, "number muted"], ["Player", ALL, player, "team"],
  ...(short ? [] : [["Matches", "54px", row => row.matches, `${N} wide`], ["Tries", "42px", row => row.tries, N], ["Conv.", "44px", row => row.conversions, N], ["Pen.", "40px", row => row.penalty_goals, N], ["Drop", "42px", row => row.drop_goals, `${N} wide`]]),
  ["Points", "50px", row => `<b>${row.points}</b>`, N],
], { rows: placed(rows), classes: mine(myTeam), most: 34, empty: "Nobody has scored yet.", ...options });

export const bestRated = (rows, myTeam) => byColumns([
  ["", "22px", row => row.place, "number muted"], ["Player", ALL, player, "team"], ["", "40px", row => shortPosition(row.position), "muted"],
  ["Matches", "54px", row => row.matches, N], ["Rating", "50px", row => rating(row.rating), "right"],
], { rows: placed(rows), classes: mine(myTeam), most: 34, empty: "Nobody has played yet." });

/** Whoever is still out comes first, the latest first among them. */
const stillOut = rows => [...rows].reverse().sort((one, other) => (other.matches_left > 0) - (one.matches_left > 0));
const comesBack = left => left > 0 ? `<span class="down">out for ${plural(left, "match", "matches")}</span>` : '<span class="muted">available</span>';

export const injuries = (rows, myTeam) => byColumns([
  ["Player", ALL, player, "team"], ["Injury", "minmax(0, 150px)", row => esc(row.kind), ""], ["How bad", "104px", row => esc(row.severity), "muted wide"],
  ["Against", "minmax(0, 130px)", row => `${esc(row.against)}, ${row.minute}'`, "muted"], ["Now", "112px", row => comesBack(row.matches_left), ""],
], { rows: stillOut(rows), data: toReport, classes: mine(myTeam), most: 34, empty: "Nobody has been hurt." });

export const cards = (rows, myTeam) => byColumns([
  ["", "20px", row => `<i class="card ${row.card}"></i>`, ""], ["Player", ALL, player, "team"],
  ["Against", "minmax(0, 150px)", row => `${esc(row.against)}, ${row.minute}'`, "muted"], ["Now", "112px", row => row.card === "red" ? comesBack(row.matches_left) : "", ""],
], { rows: stillOut(rows), data: toReport, classes: mine(myTeam), most: 34, empty: "No cards yet." });

/** Who can't play next time. */
export const missing = (now, teams) => byColumns([
  ["", ALL, player, "team"], ["", "minmax(0, 118px)", row => esc(row.kind || "sent off"), "muted"], ["", "76px", row => plural(row.matches_left, "match", "matches"), N],
], {
  rows: teams.flatMap(team => [...now.injuries, ...now.cards].filter(row => row.team === team && row.matches_left > 0).sort((one, other) => other.matches_left - one.matches_left)),
  most: 28, empty: "Everybody can play.",
});
