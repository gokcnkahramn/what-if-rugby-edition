/** The players of a competition: who scores, who plays best, and the best fifteen of all. */

import { esc, plural } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { sheetNames } from "../core/rugby.js";
import { shirtOf } from "../components/kit.js";
import { tableIn } from "../components/pages.js";
import { teamOnPitch } from "../components/pitch.js";
import { rating } from "../components/player_parts.js";
import { bestRated, scorers } from "./tables.js";

/** The best player at every position, each in the shirt of his team. */
function bestTeamHtml(men) {
  const names = sheetNames(men);
  return teamOnPitch("home", (position, number) => {
    const man = men.find(one => one.position === position);
    return man && {
      name: names[man.name], wears: shirtOf(man.team, { number }), data: `tabindex="-1" title="${esc(man.name)}, ${esc(man.team)}"`,
      below: `<span class="sub">${crest(man.team, 16)}${rating(man.rating)}</span>`,
    };
  }, "best-team");
}

export const bestPlayerHtml = (best, words) => best ? `<div class="best-player">${crest(best.team, 40)}<div><b>${esc(best.name)}</b>
  <span class="muted">${words}. ${plural(best.matches, "match", "matches")} for ${esc(best.team)}${best.points ? `, ${plural(best.points, "point")}` : ""}</span></div>${rating(best.rating)}</div>` : "";

export const bestWords = ({ isPlayed, winner }) => !isPlayed ? "The best so far" : winner ? "Player of the tournament" : "Player of the season";

export function drawPlayers(root, { running }) {
  const { now, myTeam } = running;
  root.innerHTML = `<div class="panel"><header><b>Most points</b></header><div class="pages" id="scorers"></div></div>
    <div class="column">${bestPlayerHtml(now.best_player, bestWords(running))}
      <div class="panel"><header><b>Best match ratings</b><span class="note">on average</span></header><div class="pages" id="rated"></div></div></div>
    ${bestTeamHtml(now.best_team)}`;
  tableIn(root, "#scorers", scorers(now.scorers, myTeam));
  tableIn(root, "#rated", bestRated(now.rated, myTeam));
}
