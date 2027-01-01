/** The saved games of every mode, and how a list of them looks. To go on with one see modes.js. */

import { get, remove } from "../core/api.js";
import { esc, plural } from "../core/html.js";
import { competitionLogo, crest, hasCompetitionLogo, logoOf, trophy } from "../core/pictures.js";
import { byColumns } from "../components/columns.js";
import { tableIn } from "../components/pages.js";
import { clockText } from "../match/clock.js";

const SIZE = 40;
const PHASES = { protect: "protecting and poaching", done: "both squads are complete" };

/** Under the title, for a game that isn't in the middle of a match. */
const competition = ({ finished, stage, played }) => `${finished ? "over" : stage || "about to begin"}, ${plural(played, "match", "matches")} played`;

/** By mode: [its picture, what is said about it]. */
const LOOKS = {
  match: ({ match, page }) => [match ? crest(match.home, SIZE) : "", page.occasion?.name || "Classic Match"],
  draft: ({ phase, picked, each }) => [competitionLogo("hof", SIZE), PHASES[phase] || `${picked} of ${each} players picked`],
  cup: ({ picked, places, won, matches, finished }) => [trophy("draft_cup", "small"), finished ? `over, ${won} of ${matches} won` : picked < places ? `${picked} of ${places} players picked` : `${won} of ${matches} won`],
  tournament: save => [hasCompetitionLogo(logoOf(save.code, save.year)) ? competitionLogo(logoOf(save.code, save.year), SIZE) : "<span></span>", competition(save)],
  season: save => [crest(save.my_team, SIZE), competition(save)],
};

/** "Ireland 10–7 Wales, 54'" */
const matchWords = ({ home, away, score, ...clock }) => clock.kicked_off ? `${home.name} ${score.join("–")} ${away.name}, ${clockText(clock)}` : `${home.name} v ${away.name}, not kicked off yet`;

/** The most recent first, all of them or those of one `mode`, each with its `picture` and what it is `about`. */
export async function savedGames(mode) {
  const { saves } = await get("/api/saves");
  return saves.filter(save => !mode || save.mode === mode).map(save => {
    const [picture, about] = LOOKS[save.mode](save);
    return { ...save, picture, about: save.match ? matchWords(save.match) : about };
  });
}

export const deleteGame = id => remove(`/api/saves/${id}`);

const button = (does, label) => ["", "96px", ({ id }) => `<button class="button" data-do="${does}" data-id="${id}">${label}</button>`, "right"];

/** Fills a screen. The buttons call the screen's `go-on` and `delete` with data.id. */
export function drawSavedGames(root, title, note, games) {
  root.innerHTML = `<div class="panel saved-games"><header><b>${title}</b><span class="note">${note}</span></header><div class="pages" id="saved"></div></div>`;
  tableIn(root, "#saved", byColumns([
    ["", "44px", ({ picture }) => picture, ""], ["", "minmax(0, 1fr)", game => `<b>${esc(game.title)}</b><span class="muted">${esc(game.about)}</span>`, "game"],
    button("delete", "Delete"), button("go-on", "Open"),
  ], { rows: games, least: 52, most: 60 }));
}
