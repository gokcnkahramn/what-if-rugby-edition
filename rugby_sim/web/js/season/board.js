/** What the board wants from the manager, and how much it still believes in him. */

import { esc } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { brief } from "./money.js";

const GRADES = [20, 40, 60, 80];
const signed = change => change ? ` <small class="${change > 0 ? "up" : "down"}">${change > 0 ? "+" : "–"}${Math.abs(change)}</small>` : "";

/** 0 to 100, as a bar. `change`: by the last season. */
export const confidenceHtml = (confidence, change = 0) => `<span class="confidence"><i style="--value:${confidence}%;--grade:var(--grade-${1 + GRADES.filter(step => confidence >= step).length})"></i>
  <b class="number">${confidence}</b>${signed(change)}</span>`;

/** `state`: of the season. Games from before there was a board have none. */
export function boardHtml({ board, career: { budget, end }, team_kind: kind, my_team: team }) {
  if (!board) return "";
  const { confidence, change, words } = end ? { confidence: end.confidence, ...end.verdict } : { confidence: board.confidence, words: board.now };
  return `<div class="panel board"><header>${crest(team, 20)}<b>The board wants</b><span class="note">${esc(words)}</span></header>
    <p class="goal">${esc(board.goal)}</p>
    <p><span>Its confidence in you</span>${confidenceHtml(confidence, change)}</p>
    ${kind === "club" ? `<p><span>Your transfer budget</span><b class="number">${brief(budget)}</b></p>` : ""}</div>`;
}
