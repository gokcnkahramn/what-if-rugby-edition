/** Beside the players of a transfer window: the money, what other clubs offer, and what has happened so far. */

import { esc } from "../../core/html.js";
import { crest } from "../../core/pictures.js";
import { brief } from "../money.js";
import { transfersTable } from "../transfers.js";

/** `window`: see market_json.py. */
export function budgetHtml({ budget, cap, room, quota, squad, has_marquee: hasMarquee, problem }) {
  const star = squad.find(one => one.is_marquee), spent = cap - room;
  return `<div class="panel budget">
    <div class="big-numbers" style="--facts:2"><div><b>${brief(budget)}</b><span>for transfers</span></div><div class="${room < 0 ? "problem" : ""}"><b>${brief(Math.abs(room))}</b><span>${room < 0 ? "over the salary cap" : "left of the salary cap"}</span></div></div>
    <div class="cap-bar ${room < 0 ? "over" : ""}" style="--value:${Math.min(100, 100 * spent / cap)}%"></div>
    <p>Salaries of a season<b>${brief(spent)} of ${brief(cap)}</b></p>
    ${quota ? `<p>Foreign players<b class="${quota.have > quota.limit ? "problem" : ""}">${quota.have} of ${quota.limit}</b></p>` : ""}
    ${hasMarquee ? `<p>Marquee player, outside of the cap<b>${star ? esc(star.name) : "nobody"}</b></p>` : ""}
    ${problem ? `<p class="problem">${esc(problem)}</p>` : ""}</div>`;
}

export const offersHtml = ({ offers, squad }) => `<div class="panel offers"><header><b>Offers for your players</b></header>${offers.map(({ key, club, fee }) => `
  <div>${crest(club, 30)}<p><b>${esc(squad.find(one => one.key === key)?.name)}</b><span>${esc(club)}, <b class="number">${brief(fee)}</b></span></p>
    <button class="button small" data-do="refuse" data-key="${key}">Keep</button><button class="button small" data-do="sell" data-key="${key}">Sell</button></div>`).join("")}</div>`;

/** The latest first. */
export function dealsTable({ deals, club }) {
  const how = ({ from_club: from, to_club: to }) => from === to ? ["D", "stays"] : to === club ? ["W", "in"] : ["L", "out"];
  const { head, ...table } = transfersTable([...deals].filter(one => [one.from_club, one.to_club].includes(club)).reverse(), club);
  return {
    ...table, head: "", columns: "36px minmax(0, 1fr) auto", least: 24, most: 27, empty: "Nothing yet.",
    row: deal => { const [kind, words] = how(deal); return `<div class="line"><i class="how ${kind}">${words}</i><span class="team"><b>${esc(deal.player_name)}</b></span><span class="muted number">${deal.fee ? brief(deal.fee) : ""}</span></div>`; },
  };
}
