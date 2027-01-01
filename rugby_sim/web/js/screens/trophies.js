/** The cabinet: every trophy of the game, the won ones with who won them and when. */

import { esc, plural } from "../core/html.js";
import { TROPHIES, emptyTheShelf, trophiesWon } from "../core/cabinet.js";
import { crest, trophy } from "../core/pictures.js";
import { drawAgain, show } from "../core/shell.js";
import { askFirst, openWindow, windowHead } from "../core/window.js";

const WINS_SHOWN = 2;

const winHtml = ({ year, team }) => `<p>${crest(team, 22)}<b>${esc(year || "")}</b><span>${esc(team || "")}</span></p>`;
/** The score of the last match of that year says which team it was. */
const fullWinHtml = ({ team, year, scoreline }) => `<p>${crest(team, 22)}<b>${esc(year || "")}</b><em>${esc(scoreline || team || "")}</em></p>`;

const cabinet = {
  id: "trophies",
  mode: "trophies",
  title: () => ({ name: "Trophies", about: `${plural(Object.keys(trophiesWon()).length, "trophy", "trophies")} of ${TROPHIES.length} won` }),
  aside: () => `<button class="button" data-do="empty" ${Object.keys(trophiesWon()).length ? "" : "disabled"}>Empty the cabinet</button>`,
  draw(root) {
    const won = trophiesWon();
    root.innerHTML = TROPHIES.map(([id, name]) => {
      const wins = won[id] || [], more = wins.length - WINS_SHOWN;
      return `<button class="cup ${wins.length ? "won" : ""}" data-do="wins" data-trophy="${id}" ${wins.length ? "" : 'tabindex="-1"'}>
        ${trophy(id, wins.length ? "won" : "")}<b>${esc(name)}</b>
        <div>${wins.slice(-WINS_SHOWN).reverse().map(winHtml).join("") || '<span class="muted">Not won yet</span>'}${more > 0 ? `<span class="muted">and ${more} more</span>` : ""}</div></button>`;
    }).join("");
  },
  does: {
    wins: ({ trophy: id }) => {
      const wins = trophiesWon()[id];
      if (wins) openWindow(`${windowHead(TROPHIES.find(([one]) => one === id)[1], plural(wins.length, "time"))}<div class="wins">${wins.map(fullWinHtml).join("")}</div>`);
    },
    empty: () => askFirst("Take every trophy off the shelf? They can't be brought back.", "Empty the cabinet", () => { emptyTheShelf(); drawAgain(); }),
  },
};

export const trophies = { open: () => show(cabinet) };
