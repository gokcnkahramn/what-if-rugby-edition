/** The knockout rounds next to each other, from the first one to the final. */

import { esc } from "../core/html.js";
import { crest } from "../core/pictures.js";

const lineHtml = (match, side, i, myTeam) => {
  const name = match[side], how = !match.winner ? "" : match.winner === name ? "winner" : "loser";
  return `<span class="${how} ${name === myTeam ? "mine" : ""}">${crest(name, 22)}<b>${esc(name)}</b><em class="number">${match.score ? match.score[i] : ""}</em></span>`;
};

/** `named`: with the match's own name, where a round has a final and a match for the third place. */
function tieHtml(match, myTeam, named = false) {
  const inside = `${named ? `<small>${esc(match.stage)}</small>` : ""}${lineHtml(match, "home", 0, myTeam)}${lineHtml(match, "away", 1, myTeam)}`;
  return match.match ? `<button class="tie" data-do="open-report" data-match="${match.match}" title="Open the report">${inside}</button>` : `<div class="tie">${inside}</div>`;
}

const roundHtml = ({ stage, matches }, myTeam) => {
  const named = matches.some(match => match.stage !== stage);
  return `<div class="round" style="--ties:${matches.length}"><header><b>${esc(stage)}</b></header><div>${matches.map(match => tieHtml(match, myTeam, named)).join("")}</div></div>`;
};

export const bracketHtml = (rounds, myTeam) => `<div class="bracket" style="--rounds:${rounds.length}">${rounds.map(round => roundHtml(round, myTeam)).join("")}</div>`;
