/** What was won: the cup itself when it was a final, otherwise who won and how. */

import { esc } from "../core/html.js";
import { crest, trophy } from "../core/pictures.js";

const OTHER = { home: "away", away: "home" };

function winnerOf({ score, shootout }) {
  if (shootout) return shootout.winner;
  return score.home > score.away ? "home" : score.away > score.home ? "away" : null;
}

/**
 * Nothing for a draw. `occasion.trophy` is the cup, `occasion.champions` what the winners are now.
 * `occasion.cupFor`: the only side that can win it with this match, if it isn't a final.
 */
export function prizeHtml(report, { trophy: prize, cupFor = null, champions = "champions", name: event, words = "" }) {
  const winner = winnerOf(report), cup = !cupFor || cupFor === winner ? prize : null;
  if (!winner || (!cup && !words && !report.shootout)) return "";
  const { name } = report[winner], kicks = report.shootout ? `Level after extra time, ${esc(name)} win the kicking competition.` : "";
  return `<div class="champions ${winner}">${cup ? trophy(cup) : ""}
    <div><span class="muted">${esc(event)}</span><b>${esc(name)} ${cup ? `are ${esc(champions)}` : `beat ${esc(report[OTHER[winner]].name)}`}</b><span class="muted">${kicks || esc(words)}</span></div>${crest(report[winner], 52)}</div>`;
}
